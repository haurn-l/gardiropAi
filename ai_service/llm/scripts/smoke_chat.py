"""Actual loopback HTTP + actual models, generated wardrobe; no Spring/APK claim."""

import argparse
import copy
import functools
import hashlib
import json
import os
import socket
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))
os.environ.update(
    HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", USE_TF="0", PYTHONDONTWRITEBYTECODE="1"
)


class QuietImages(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def free_socket():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    return sock


def make_payloads(data, image_url, revision):
    import numpy as np

    metadata = json.loads((data / "catalog_metadata.json").read_text())
    spec = json.loads((data / "wardrobe_spec.json").read_text())
    images = {i["id"]: i["image"] for i in spec["items"]}
    descriptions = {i["id"]: i["description_en"] for i in spec["items"]}
    with np.load(data / "catalog.npz", allow_pickle=False) as bank:
        vectors = dict(zip(bank["row_ids"].tolist(), bank["vectors"].tolist(), strict=True))
    cases = [
        ("cold_meeting", "Bugün toplantım var. Şık ama rahat, sade bir kombin istiyorum.", 2),
        (
            "mild_dinner",
            "Akşam yemeğine gideceğim. Old money tarzında, şık ama abartısız bir kombin istiyorum.",
            18,
        ),
    ]
    result = []
    for name, prompt, temperature in cases:
        clothes = []
        for i in metadata:
            # Test harness simulates upstream filtering using existing editorial bounds.
            if i.get("temperature_min") is not None and temperature < i["temperature_min"]:
                continue
            if i.get("temperature_max") is not None and temperature > i["temperature_max"]:
                continue
            p = data / images[i["id"]]
            clothes.append(
                {
                    "itemId": i["id"],
                    "category": i["role"],
                    "subCategory": i["subtype"],
                    "title": i["title"],
                    "description": descriptions[i["id"]],
                    "colors": i["colors"],
                    "accessoryType": i["accessory_type"],
                    "attributes": i["attributes"],
                    "styleTags": i["style_tags"],
                    "formality": i["formality"],
                    "embedding": vectors[i["id"]],
                    "embeddingRevision": revision,
                    "embeddingRepresentation": "unit_mean768-v1",
                    "images": {
                        "FRONT": {
                            "url": image_url + "/" + images[i["id"]],
                            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                        }
                    },
                }
            )
        result.append(
            (
                name,
                {
                    "userId": "local-acceptance",
                    "message": prompt,
                    "weather": {"temperatureC": float(temperature), "condition": "CLOUDY"},
                    "wardrobeRevision": "approved51-filtered-" + name,
                    "clothes": clothes,
                },
            )
        )
    return result


def main(config_path, repeats=1, output=None, before_requests=None):
    import httpx
    import uvicorn

    from gardirop_ai_outfits.http_api import create_app
    from gardirop_ai_outfits.measurement import MemorySampler
    from gardirop_ai_outfits.service_runtime import ChatRuntime

    output = Path(output) if output else PROJECT / "outputs/chat_http"
    cfg = json.loads(Path(config_path).read_text())
    runtime_cfg = json.loads(Path(cfg["runtime_config"]).read_text())
    data = Path(runtime_cfg["data"])
    image_server = ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(QuietImages, directory=str(data))
    )
    image_url = f"http://127.0.0.1:{image_server.server_port}"
    cfg["allowed_image_origins"] = [image_url]
    image_thread = threading.Thread(target=image_server.serve_forever, daemon=True)
    image_thread.start()
    sock = free_socket()
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    key = Path(cfg["api_key_file"]).read_text().strip()
    app = create_app(lambda: ChatRuntime(PROJECT, cfg), key)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
    start = time.perf_counter()
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    report = {
        "status": "RUNNING",
        "scope": "Real TCP HTTP + real models. Generated images; no backend/APK network test.",
        "backendConnected": False,
        "trainingRun": False,
        "cases": [],
    }
    try:
        while not server.started:
            if not thread.is_alive() or time.perf_counter() - start > 300:
                raise RuntimeError("Local AI startup failed; inspect model log")
            time.sleep(0.1)
        report["startupSeconds"] = time.perf_counter() - start
        with httpx.Client(base_url=url, timeout=240, trust_env=False) as client:
            assert client.get("/health/ready").status_code == 401
            headers = {"Authorization": "Bearer " + key}
            ready = client.get("/health/ready", headers=headers)
            assert ready.status_code == 200, ready.text
            report["ready"] = ready.json()
            sampler = MemorySampler(report["ready"]["narrator"]["pid"])
            sampler.__enter__()
            if before_requests is not None:
                report["coexistenceProbe"] = before_requests()
            payloads = make_payloads(data, image_url, runtime_cfg["marqo_revision"])
            # Keep a private, directly usable request example, without service key.
            output.mkdir(parents=True, exist_ok=True)
            for n in range(repeats):
                for case_id, payload in payloads:
                    h = {**headers, "Idempotency-Key": f"smoke-{n}-{case_id}"}
                    t = time.perf_counter()
                    response = client.post("/v1/chat", json=payload, headers=h)
                    elapsed = (time.perf_counter() - t) * 1000
                    assert response.status_code == 200, response.text
                    result = response.json()
                    assert result["status"] == "OUTFIT", result
                    allowed = {i["itemId"] for i in payload["clothes"]}
                    assert {i["itemId"] for i in result["outfit"]["items"]} <= allowed
                    assert result["explanation"]
                    assert 2 <= len(result["conversationTitle"].split()) <= 7
                    assert result["conversationTitleSource"] == "model"
                    assert result["narrationStatus"] in {"GENERATED", "FALLBACK"}
                    assert result["tips"] == []
                    replay = client.post("/v1/chat", json=payload, headers=h)
                    assert replay.status_code == 200 and replay.json()["replayed"]
                    assert replay.json()["outfit"] == result["outfit"]
                    assert replay.json()["conversationTitle"] == result["conversationTitle"]
                    changed = copy.deepcopy(payload)
                    changed["message"] += " Başka olsun."
                    assert client.post("/v1/chat", json=changed, headers=h).status_code == 409
                    if n == 0:
                        row = copy.deepcopy(payload)
                        # Image URLs belong to the temporary image fixture and are not production URLs.
                        (output / (case_id + "_request.json")).write_text(
                            json.dumps(row, ensure_ascii=False, indent=2)
                        )
                    report["cases"].append(
                        {
                            "case": case_id,
                            "repeat": n,
                            "httpMilliseconds": elapsed,
                            "filteredItems": len(payload["clothes"]),
                            "result": result,
                            "replayVerified": True,
                            "idempotencyConflictVerified": True,
                        }
                    )
                    print(case_id, result["narrationStatus"], round(elapsed), "ms", flush=True)
            sampler.__exit__()
            report["sampledMemory"] = sampler.summary()
            generated = sum(r["result"]["narrationStatus"] == "GENERATED" for r in report["cases"])
            report["narrationQuality"] = {
                "acceptedQwenOutputs": generated,
                "fallbackOutputs": len(report["cases"]) - generated,
                "scope": "Observed local repetitions only; not general accuracy",
            }
            report["status"] = (
                "REAL_HTTP_AND_MODELS_PASSED"
                if generated == len(report["cases"])
                else "HTTP_PASSED_WITH_EXPLICIT_NARRATION_FALLBACK"
            )
            report["memory"] = {
                "narrator": report["ready"]["narrator"],
                "scope": "Narrator worker RSS + allocator samples, not combined-GPU peak",
            }
            (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
            (output / "openapi.json").write_text(
                json.dumps(app.openapi(), ensure_ascii=False, indent=2)
            )
            print("Report:", output / "report.json")
    finally:
        server.should_exit = True
        thread.join(timeout=30)
        image_server.shutdown()
        image_server.server_close()
        sock.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--config", default=str(PROJECT / "configs/chat_service.local.json"))
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if args.repeats < 1:
        p.error("repeats must be positive")
    main(args.config, args.repeats, args.output)
