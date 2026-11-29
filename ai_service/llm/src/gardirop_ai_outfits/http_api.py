"""Small synchronous HTTP adapter; no database, wardrobe fetch or backend implementation."""

import copy
import hmac
import threading
import time
from collections import OrderedDict
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse

from .embeddings import digest
from .errors import CoreError
from .http_contracts import ChatRequest, ChatResponse

ERROR_STATUS = {
    "SESSION_NOT_FOUND": 404,
    "SESSION_EXPIRED": 404,
    "STALE_REVISION": 409,
    "STALE_CATALOG": 409,
    "STALE_POLICY": 409,
    "STALE_KNOWLEDGE": 409,
    "SESSION_CLOSED": 409,
    "LOCKED_ITEM": 409,
    "CONSTRAINT_CONFLICT": 409,
    "LOCKED_ITEM_UNAVAILABLE": 409,
    "IDEMPOTENCY_CONFLICT": 409,
    "SESSION_CONTEXT_CHANGED": 409,
    "CAPACITY": 503,
    "NOT_READY": 503,
    "SESSION_CAPACITY": 503,
    "ENCODER_MISMATCH": 422,
    "IMAGE_NOT_ALLOWED": 422,
    "IMAGE_INVALID": 422,
    "IMAGE_HASH_MISMATCH": 422,
    "IMAGE_FETCH_FAILED": 502,
}


def create_app(runtime_factory, api_key, receipt_capacity=256):
    if len(api_key) < 32:
        raise ValueError("Use a private service key of at least 32 characters")
    lock = threading.Lock()
    receipts = OrderedDict()

    @asynccontextmanager
    async def lifespan(app):
        app.state.runtime = runtime_factory()
        try:
            yield
        finally:
            app.state.runtime.close()

    app = FastAPI(
        title="GardropAI Outfit Service",
        version="1.0.0",
        lifespan=lifespan,
        description="Backend supplies weather-filtered clothes. One synchronous chat response.",
    )

    @app.exception_handler(CoreError)
    async def core_error(request: Request, exc: CoreError):
        return JSONResponse(
            status_code=ERROR_STATUS.get(exc.code, 500),
            content={"code": exc.code, "message": exc.message},
        )

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        return JSONResponse(
            status_code=500,
            content={
                "code": "INTERNAL_ERROR",
                "message": "AI request failed; see private service log",
            },
        )

    def authorize(value):
        expected = "Bearer " + api_key
        if value is None or not hmac.compare_digest(value.encode(), expected.encode()):
            raise CoreError("UNAUTHORIZED", "Invalid service credential")

    @app.middleware("http")
    async def auth(request, call_next):
        if request.url.path != "/health/live":
            try:
                authorize(request.headers.get("authorization"))
            except CoreError as exc:
                return JSONResponse(status_code=401, content=exc.as_dict())
        # Enforce both declared and actual size before JSON parsing.
        if request.method == "POST":
            data = bytearray()
            async for chunk in request.stream():
                data.extend(chunk)
                if len(data) > 16 * 1024**2:
                    return JSONResponse(status_code=413, content={"code": "REQUEST_TOO_LARGE"})
            request._body = bytes(data)
        return await call_next(request)

    @app.get("/health/live")
    def live():
        return {"status": "ALIVE"}

    @app.get("/health/ready")
    def ready(request: Request):
        if not hasattr(request.app.state, "runtime"):
            raise CoreError("NOT_READY", "Models are not ready")
        return {"status": "READY", **request.app.state.runtime.readiness()}

    @app.post("/v1/chat", response_model=ChatResponse)
    def chat(
        body: ChatRequest,
        request: Request,
        idempotency_key: Annotated[
            str, Header(alias="Idempotency-Key", min_length=1, max_length=150)
        ],
    ):
        # One model execution at a time, bounded admission. No duplicated GPU workers.
        if not lock.acquire(blocking=False):
            raise CoreError("CAPACITY", "Another chat is processing; retry with the same key")
        try:
            now = time.monotonic()
            for old in list(receipts):
                if receipts[old][2] <= now:
                    del receipts[old]
            key = (body.userId, idempotency_key)
            signature = digest(body.model_dump(mode="json"))
            if key in receipts:
                previous, result, _ = receipts[key]
                if signature != previous:
                    raise CoreError("IDEMPOTENCY_CONFLICT", "Key reused with different request")
                request.app.state.runtime.assert_session(body.userId, result["sessionId"])
                return {**copy.deepcopy(result), "replayed": True}
            result = request.app.state.runtime.chat(body, idempotency_key)
            receipts[key] = (signature, copy.deepcopy(result), now + 1800)
            while len(receipts) > receipt_capacity:
                receipts.popitem(last=False)
            return result
        finally:
            lock.release()

    default_openapi = app.openapi

    def documented_openapi():
        schema = default_openapi()
        schema.setdefault("components", {}).setdefault("securitySchemes", {})["ServiceKey"] = {
            "type": "http",
            "scheme": "bearer",
            "description": "Private backend-to-AI service key",
        }
        for path, methods in schema["paths"].items():
            if path != "/health/live":
                for operation in methods.values():
                    operation["security"] = [{"ServiceKey": []}]
        return schema

    app.openapi = documented_openapi
    return app
