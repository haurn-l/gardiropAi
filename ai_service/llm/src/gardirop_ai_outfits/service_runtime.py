"""Resident real-model orchestration for HTTP, receiving only the supplied filtered clothes."""

import json
import sys
import time
from pathlib import Path

import numpy as np

from .contracts import TurnRequest
from .demo import build_harness
from .embeddings import Queries, digest
from .errors import CoreError
from .narration import NarrationService
from .native_features import NativeFeatures
from .presentation import retrieval_text
from .query_runtime import MarqoText, VectorCache
from .qwen_narrator import QwenNarrator
from .text_outfit import file_sha256, select_outfit


class ResidentModels:
    def __init__(self, project, cfg):
        import torch
        from safetensors import safe_open
        from safetensors.torch import load_file
        from transformers import (
            AutoTokenizer,
            CLIPConfig,
            CLIPTextModelWithProjection,
            CLIPTokenizer,
        )

        from .native_text_model import NativeText

        self.project, self.cfg = Path(project), cfg
        source = json.loads((self.project / "configs/decision_model.json").read_text())
        runtime = json.loads(Path(cfg["runtime_config"]).read_text())
        self.assets = Path(runtime["native_assets"])
        torch.set_num_threads(4)
        sys.path.insert(0, str(Path(runtime["clothing_project"]) / "src"))
        from gardirop_ai_clothing.config import get_settings
        from gardirop_ai_clothing.embeddings.marqo import load_marqo_encoder

        t = time.perf_counter()
        self.tokenizer_dir = Path(runtime["marqo_tokenizer"])
        loader = cfg.get("query_loader", "text_only")
        if loader not in {"legacy", "text_only"}:
            raise ValueError("Unknown query loader")
        factory = load_marqo_encoder if loader == "legacy" else MarqoText
        extra = {} if loader == "legacy" else {"tokenizer_directory": self.tokenizer_dir}
        backend = cfg.get("query_backend", "torch")
        if backend == "torch":
            self.marqo = factory(
                get_settings().model_manifest_path,
                **extra,
                device=cfg.get("query_device", "cpu"),
                precision=cfg.get("query_precision", "fp32"),
            )
        else:
            from .accelerated_runtime import AcceleratedMarqo

            self.marqo = AcceleratedMarqo(
                cfg["accelerator_manifest"], self.tokenizer_dir, backend, runtime["marqo_revision"]
            )
        if self.marqo.revision != runtime["marqo_revision"]:
            raise CoreError("ENCODER_MISMATCH", "Marqo revision differs from pinned runtime")
        self.revision = self.marqo.revision
        self.query_cache = VectorCache(cfg.get("query_cache_capacity", 128))
        self.native_query_cache = VectorCache(cfg.get("query_cache_capacity", 128))
        self.last_query = {}
        self.last_choice = {}
        self.tokenizer = AutoTokenizer.from_pretrained(self.tokenizer_dir, local_files_only=True)
        checkpoint = self.assets / "outfit.safetensors"
        if file_sha256(checkpoint) != runtime["query_checkpoint_sha256"]:
            raise CoreError("MODEL_HASH_MISMATCH", "Native query encoder hash mismatch")
        clip = CLIPConfig.from_dict(
            json.loads((self.assets / "fashion_clip/config.json").read_text())
        )
        self.query_model = CLIPTextModelWithProjection(clip.text_config).eval()
        prefix = "item_enc.text_enc.model."
        with safe_open(str(checkpoint), framework="pt", device="cpu") as weights:
            self.query_model.load_state_dict(
                {
                    k.removeprefix(prefix): weights.get_tensor(k)
                    for k in weights.keys()
                    if k.startswith(prefix)
                },
                strict=True,
            )
        self.clip_tokenizer = CLIPTokenizer.from_pretrained(
            self.assets / "fashion_clip", local_files_only=True
        )
        if file_sha256(self.assets / "text.safetensors") != source["checkpoint_sha256"]:
            raise CoreError("MODEL_HASH_MISMATCH", "Native outfit model hash mismatch")
        self.device = cfg.get("scorer_device", "cpu")
        scorer_backend = cfg.get("scorer_backend", "torch")
        if scorer_backend == "torch":
            self.scorer = NativeText()
            self.scorer.load_state_dict(
                load_file(str(self.assets / "text.safetensors")), strict=True
            )
            if self.device == "cuda" and not torch.cuda.is_available():
                raise CoreError("MODEL_DEVICE_UNAVAILABLE", "Scorer CUDA unavailable")
            self.scorer.to(self.device).eval()
        else:
            from .accelerated_runtime import AcceleratedScorer

            self.scorer = AcceleratedScorer(
                cfg["accelerator_manifest"], scorer_backend, source["checkpoint_sha256"]
            )
        self.model_revision = "sha256:" + source["checkpoint_sha256"]
        self.features = NativeFeatures(cfg, self.assets, runtime["query_checkpoint_sha256"])
        self.features._load()
        if cfg.get("warmup", True):
            from .contracts import Context, Weather
            from .embeddings import EncoderSpec

            dummy = Context(
                owner_id="warmup",
                session_id="warmup",
                knowledge_version="warmup",
                weather=Weather(temperature_c=2.0, thermal_context="cold"),
            )
            self.encode(dummy, EncoderSpec(revision=self.revision))
            with torch.inference_mode():
                self.query_model(**self.clip_tokenizer(["daily outfit"], return_tensors="pt"))
                if hasattr(self.scorer, "score_arrays"):
                    self.scorer.score_arrays(
                        np.zeros((1, 3, 512), dtype=np.float32),
                        np.zeros((1, 3, 512), dtype=np.float32),
                        np.zeros((1, 512), dtype=np.float32),
                    )
                else:
                    self.scorer(
                        torch.zeros(1, 3, 512, device=self.device),
                        torch.zeros(1, 3, 512, device=self.device),
                        torch.zeros(1, 512, device=self.device),
                    )
        self.query_cache.clear()
        self.native_query_cache.clear()
        self.last_query = {}
        self.startup_ms = (time.perf_counter() - t) * 1000

    def encode(self, context, encoder):
        started = time.perf_counter()
        if encoder.revision != self.revision:
            raise CoreError("ENCODER_MISMATCH", "Backend embedding revision differs from Marqo")
        roles = {
            "upper": "an upper garment",
            "lower": "trousers",
            "outer": "a jacket or coat",
            "shoes": "a pair of shoes",
            "accessory": "a belt watch or hat",
        }
        ordered = context.goal.required_roles + context.goal.optional_roles
        text = retrieval_text(context)
        prompts = [f"A product photo of {roles[r]} for {text}." for r in ordered]
        if any(len(self.tokenizer.encode(p)) > 64 for p in prompts):
            raise CoreError("QUERY_TOO_LONG", "Marqo query exceeds 64 tokens")
        cache_key = digest(
            {"prompts": prompts, "encoder": self.revision, "precision": self.marqo.precision}
        )
        vectors = self.query_cache.get(cache_key)
        hit = vectors is not None
        if not hit:
            vectors = self.marqo.text_runner(prompts, self.tokenizer_dir)
            self.query_cache.put(cache_key, vectors)
        self.last_query = {
            "cacheHit": hit,
            "totalMs": (time.perf_counter() - started) * 1000,
            **({} if hit else getattr(self.marqo, "last_timing", {})),
        }
        return Queries(
            dict(zip(ordered, vectors, strict=True)),
            encoder,
            context_fingerprint=digest(
                {
                    "goal": context.goal.model_dump(),
                    "weather": context.weather.model_dump(),
                    "unresolved_requests": context.unresolved_requests,
                }
            ),
        )

    def choose(self, candidates, context, catalog, policy, clothes, owner):
        import torch

        text = retrieval_text(context)
        if len(self.clip_tokenizer.encode(text)) > 77:
            raise CoreError("QUERY_TOO_LONG", "Native query exceeds 77 tokens")
        needed = sorted({i for c in candidates for i in c.item_ids})
        by_id = {x.itemId: x for x in clothes}
        t = time.perf_counter()
        bank, hits = {}, 0
        for i in needed:
            bank[i], hit = self.features.get(owner, by_id[i])
            hits += hit
        self.last_features = {
            "items": len(needed),
            "cache_hits": hits,
            "total_ms": (time.perf_counter() - t) * 1000,
        }
        query_started = time.perf_counter()
        q = self.native_query_cache.get(text)
        query_hit = q is not None
        if q is None:
            with torch.inference_mode():
                q = (
                    self.query_model(
                        **self.clip_tokenizer(
                            [text],
                            padding="max_length",
                            max_length=77,
                            truncation=False,
                            return_tensors="pt",
                        )
                    )
                    .text_embeds[0]
                    .numpy()
                )
            self.native_query_cache.put(text, q)
        self.last_choice = {
            "nativeQueryMs": (time.perf_counter() - query_started) * 1000,
            "nativeQueryCacheHit": query_hit,
        }
        score_started = time.perf_counter()

        def score(rows):
            groups = {}
            for index, candidate in enumerate(rows):
                groups.setdefault(len(candidate.item_ids), []).append(index)
            values = np.zeros(len(rows))
            with torch.inference_mode():
                for indices in groups.values():
                    images = np.array([[bank[i][0] for i in rows[n].item_ids] for n in indices])
                    sentence = np.array([[bank[i][1] for i in rows[n].item_ids] for n in indices])
                    query = np.repeat(q[None], len(indices), axis=0)
                    if hasattr(self.scorer, "score_arrays"):
                        values[indices] = self.scorer.score_arrays(images, sentence, query)
                    else:
                        values[indices] = (
                            self.scorer(
                                torch.tensor(images, device=self.device),
                                torch.tensor(sentence, device=self.device),
                                torch.tensor(query, device=self.device),
                            )
                            .cpu()
                            .numpy()
                        )
            return values

        selection = select_outfit(
            candidates,
            context,
            catalog,
            policy,
            score,
            self.model_revision,
            digest({"text": text, "query": q.tolist()}),
        )
        self.last_choice["nativeScoringAndValidationMs"] = (
            time.perf_counter() - score_started
        ) * 1000
        return selection


class ChatRuntime:
    def __init__(self, project, cfg, models=None, narrator=None):
        self.project, self.cfg = Path(project), cfg
        self.models = models or ResidentModels(project, cfg)
        self.harness = build_harness(self.project, query_provider=self.models)
        self.provider = narrator or QwenNarrator(
            cfg["narrator_config"], self.project / "scripts/narrator_worker.py"
        )
        self.narration = NarrationService(self.harness, self.provider, self.project / "prompts")

    def readiness(self):
        return {
            "decisionProvider": "text-conditioned-outfit",
            "scorerBackend": self.cfg.get("scorer_backend", "torch"),
            "narrator": self.provider.ready,
            "modelsResident": True,
            "queryRuntime": getattr(self.models.marqo, "details", {"loader": "legacy"})
            if hasattr(self.models, "marqo")
            else {},
            "backendConnected": False,
            "scope": "Real AI runtime ready; backend connection is verified separately",
        }

    def assert_session(self, owner, session):
        self.harness.store.snapshot(owner, session)

    def chat(self, body, key):
        t = time.perf_counter()
        self.models.last_query = {}
        self.models.last_choice = {}
        self.models.last_features = {}
        cat = body.catalog()
        catalog_ms = (time.perf_counter() - t) * 1000
        created = body.sessionId is None
        if created:
            context = self.harness.create_session(body.userId)
            session_id, before = context.session_id, None
        else:
            session_id = body.sessionId
            before = self.harness.store.snapshot(body.userId, session_id)
            if body.expectedRevision != before.context.revision:
                raise CoreError("STALE_REVISION", "Use revision from the latest response")
            if cat is not None and any(i not in cat.items for i in before.context.locked_ids):
                raise CoreError(
                    "LOCKED_ITEM_UNAVAILABLE", "A locked item is absent from the filtered list"
                )
            if before.context.weather != body.weather.core() and body.action in {
                "EXPLAIN_OUTFIT",
                "LOCK_ITEM",
                "UNLOCK_ITEM",
            }:
                raise CoreError(
                    "SESSION_CONTEXT_CHANGED", "Rebuild the outfit after changing weather"
                )
        try:
            if cat is None:
                if not created:
                    raise CoreError(
                        "SESSION_CONTEXT_CHANGED",
                        "Filtered wardrobe is empty; create a new request",
                    )
                return self._response(
                    body,
                    session_id,
                    0,
                    "NO_FEASIBLE_OUTFIT",
                    [],
                    None,
                    {"EMPTY_FILTERED_WARDROBE": 1},
                    t,
                )
            try:
                result = self.harness.handle(
                    TurnRequest(
                        owner_id=body.userId,
                        session_id=session_id,
                        request_id=key + ":turn",
                        expected_revision=0 if created else body.expectedRevision,
                        action=body.action,
                        user_text=body.message,
                        item_id=body.targetItemId,
                        weather=body.weather.core()
                        if body.action in {"CREATE_OUTFIT", "UPDATE_GOAL", "REPLACE_ITEM"}
                        else None,
                    ),
                    cat,
                )
            except CoreError as exc:
                if exc.code != "INTENT_CLARIFICATION_REQUIRED":
                    raise
                response = self._response(
                    body,
                    session_id,
                    0 if created else before.context.revision,
                    "NEEDS_CLARIFICATION",
                    [],
                    None,
                    {exc.code: exc.message},
                    t,
                )
                response["question"] = exc.message
                return response
            rag_ms = (time.perf_counter() - t) * 1000
            if result.status in {"NO_OUTFIT", "SEARCH_LIMIT_REACHED"}:
                revision = result.context.revision
                if before is not None and (
                    result.context.turn_excluded_ids or result.context.turn_required_accessories
                ):
                    with self.harness.store.lock:
                        self.harness.store._sessions[session_id] = before
                    revision = before.context.revision
                return self._response(
                    body,
                    session_id,
                    revision,
                    "NO_FEASIBLE_OUTFIT"
                    if result.status == "NO_OUTFIT"
                    else "SEARCH_LIMIT_REACHED",
                    [],
                    None,
                    result.reasons,
                    t,
                )
            if result.candidates:
                selected = self.models.choose(
                    result.candidates,
                    result.context,
                    cat,
                    self.harness.config,
                    body.clothes,
                    body.userId,
                )
                result = self.harness.handle(
                    TurnRequest(
                        owner_id=body.userId,
                        session_id=session_id,
                        request_id=key + ":select",
                        expected_revision=result.context.revision,
                        action="SELECT_CANDIDATE",
                        candidate_id=selected.candidate_id,
                    ),
                    cat,
                )
            narration_started = time.perf_counter()
            explanation = self.narration.explain(
                body.userId, session_id, result.context.revision, cat
            )
            narration_ms = (time.perf_counter() - narration_started) * 1000
            response = self._response(
                body,
                session_id,
                result.context.revision,
                "OUTFIT",
                result.context.current_ids,
                explanation,
                {},
                t,
            )
            response["lockedItemIds"] = result.context.locked_ids
            response["timingMilliseconds"]["ragWithQuery"] = rag_ms
            response["timingMilliseconds"].update(
                {
                    "catalog": catalog_ms,
                    "marqoQuery": self.models.last_query.get("totalMs", 0.0),
                    "marqoTokenization": self.models.last_query.get("tokenizationMs", 0.0),
                    "marqoInferenceAndTransfer": self.models.last_query.get(
                        "inferenceAndTransferMs", 0.0
                    ),
                    "ragCoreAndIntent": max(
                        0.0, rag_ms - catalog_ms - self.models.last_query.get("totalMs", 0.0)
                    ),
                    "nativeQuery": self.models.last_choice.get("nativeQueryMs", 0.0),
                    "nativeScoringAndValidation": self.models.last_choice.get(
                        "nativeScoringAndValidationMs", 0.0
                    ),
                    "narration": narration_ms,
                }
            )
            response["featurePreparation"] = {
                **getattr(self.models, "last_features", {}),
                "marqoQueryCacheHit": self.models.last_query.get("cacheHit", False),
                "nativeQueryCacheHit": self.models.last_choice.get("nativeQueryCacheHit", False),
            }
            return response
        except BaseException:
            # Failed requests are retryable; do not leave a half-committed outfit.
            with self.harness.store.lock:
                if before is None:
                    self.harness.store._sessions.pop(session_id, None)
                else:
                    self.harness.store._sessions[session_id] = before
            raise

    def _response(self, body, session_id, revision, outcome, ids, explanation, reasons, started):
        by_id = {i.itemId: i for i in body.clothes}
        with self.harness.store.lock:
            session = self.harness.store._get(body.userId, session_id)
            generated_title = explanation.conversation_title if explanation else None
            if session.conversation_title is None or (
                session.conversation_title_source == "fallback" and generated_title
            ):
                session.conversation_title = generated_title or {
                    "meeting": "Toplantı Kombini",
                    "dinner": "Akşam Yemeği Kombini",
                    "sport": "Sportif Kombin",
                    "relaxation": "Günlük Kombin",
                }.get(session.context.goal.occasion, "Kombin Önerisi")
                session.conversation_title_source = "model" if generated_title else "fallback"
            title, title_source = session.conversation_title, session.conversation_title_source
        return {
            "sessionId": session_id,
            "conversationTitle": title,
            "conversationTitleSource": title_source,
            "revision": revision,
            "status": outcome,
            "outfit": {
                "items": [
                    {
                        "itemId": i,
                        "category": by_id[i].category,
                        "images": {view: ref.model_dump() for view, ref in by_id[i].images.items()},
                    }
                    for i in ids
                ]
            },
            "explanation": explanation.explanation if explanation else None,
            "tips": explanation.tips if explanation else [],
            "narrationStatus": explanation.status if explanation else "NOT_RUN",
            "narrationMetrics": explanation.metrics if explanation else {},
            "narrationFallbackReason": explanation.fallback_reason if explanation else None,
            "lockedItemIds": [],
            "reasons": reasons,
            "question": "Ana kullanım amacını netleştirir misin?"
            if outcome == "NEEDS_CLARIFICATION"
            else None,
            "wardrobeRevision": body.wardrobeRevision,
            "replayed": False,
            "timingMilliseconds": {"total": (time.perf_counter() - started) * 1000},
        }

    def close(self):
        self.provider.close()
