"""Two rehearsed real-model requests. No training, HTTP server or model comparison."""

import argparse
import gc
import json
import os
import sys
import time
from pathlib import Path

os.environ.update(
    HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", USE_TF="0", PYTHONDONTWRITEBYTECODE="1"
)
PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(config_path, narrator_config=None):
    import numpy as np
    import torch
    from safetensors import safe_open
    from transformers import AutoTokenizer, CLIPConfig, CLIPTextModelWithProjection, CLIPTokenizer

    from gardirop_ai_outfits.contracts import Item, TurnRequest, Weather
    from gardirop_ai_outfits.demo import build_harness
    from gardirop_ai_outfits.embeddings import Catalog, EncoderSpec, Queries, digest
    from gardirop_ai_outfits.presentation import retrieval_text
    from gardirop_ai_outfits.text_outfit import NativeTextOutfitScorer, file_sha256, select_outfit

    torch.set_num_threads(4)
    cfg = read(config_path)
    data = Path(cfg["data"])
    assets = Path(cfg["native_assets"])
    source = read(PROJECT / "configs/decision_model.json")
    assert source["provider"] == "text-conditioned-outfit"
    bank = np.load(data / "catalog.npz", allow_pickle=False)
    cat = Catalog(
        [Item.model_validate(i) for i in read(data / "catalog_metadata.json")],
        bank["row_ids"].tolist(),
        bank["vectors"],
        "presentation-wardrobe-v3",
        EncoderSpec(revision=cfg["marqo_revision"]),
    )
    proof = read(data / "manifest.json")
    assert all(file_sha256(data / p) == expected for p, expected in proof["files"].items())
    sys.path.insert(0, str(Path(cfg["clothing_project"]) / "src"))
    from gardirop_ai_clothing.config import get_settings
    from gardirop_ai_clothing.embeddings.marqo import load_marqo_encoder

    start = time.perf_counter()
    marqo = load_marqo_encoder(get_settings().model_manifest_path, device="cpu", precision="fp32")
    assert marqo.revision == cat.encoder.revision
    tokenizer = AutoTokenizer.from_pretrained(cfg["marqo_tokenizer"], local_files_only=True)
    roles = {
        "upper": "an upper garment",
        "lower": "trousers",
        "outer": "a jacket or coat",
        "shoes": "a pair of shoes",
        "accessory": "a belt watch or hat",
    }

    class QueryProvider:
        revision = marqo.revision

        def __init__(self, run_text):
            self.run_text = run_text

        def encode(self, context, encoder):
            if self.run_text is None:
                raise RuntimeError("Query encoder has been released; restart the demo process")
            text = retrieval_text(context)
            role_list = context.goal.required_roles + context.goal.optional_roles
            prompts = [f"A product photo of {roles[r]} for {text}." for r in role_list]
            if any(len(tokenizer.encode(p)) > 64 for p in prompts):
                raise ValueError("Marqo query exceeds 64 tokens; no silent truncation")
            vectors = self.run_text(prompts, Path(cfg["marqo_tokenizer"]))
            return Queries(
                dict(zip(role_list, vectors, strict=True)),
                encoder,
                context_fingerprint=digest(
                    {
                        "goal": context.goal.model_dump(),
                        "weather": context.weather.model_dump(),
                        "unresolved_requests": context.unresolved_requests,
                    }
                ),
            )

    harness = build_harness(PROJECT, query_provider=QueryProvider(marqo.text_runner))
    pending = []
    for case in cfg["cases"]:
        context = harness.create_session("presentation")
        t = time.perf_counter()
        result = harness.handle(
            TurnRequest(
                owner_id="presentation",
                session_id=context.session_id,
                request_id="create",
                expected_revision=0,
                action="CREATE_OUTFIT",
                user_text=case["prompt"],
                weather=Weather.model_validate(case["weather"]),
            ),
            cat,
        )
        if not result.candidates:
            raise RuntimeError(
                "No feasible outfit: " + json.dumps(result.reasons, ensure_ascii=False)
            )
        pending.append(
            (case, result, retrieval_text(result.context), (time.perf_counter() - t) * 1000)
        )
    # Keep the pinned provider identity through commit while releasing its model closure.
    harness.query_provider.run_text = None
    del marqo
    gc.collect()
    load_rag_ms = (time.perf_counter() - start) * 1000
    # The exact CLIP text encoder from the pinned comparison checkpoint; no outfit model is executed.
    query_checkpoint = assets / "outfit.safetensors"
    assert file_sha256(query_checkpoint) == cfg["query_checkpoint_sha256"]
    clip_config = CLIPConfig.from_dict(read(assets / "fashion_clip/config.json"))
    encoder = CLIPTextModelWithProjection(clip_config.text_config).eval()
    prefix = "item_enc.text_enc.model."
    with safe_open(str(query_checkpoint), framework="pt", device="cpu") as weights:
        encoder.load_state_dict(
            {
                key.removeprefix(prefix): weights.get_tensor(key)
                for key in weights.keys()
                if key.startswith(prefix)
            },
            strict=True,
        )
    clip_tokenizer = CLIPTokenizer.from_pretrained(assets / "fashion_clip", local_files_only=True)
    scorer = NativeTextOutfitScorer(
        assets / "text.safetensors",
        source["checkpoint_sha256"],
        data / "native_features.npz",
        proof["files"]["native_features.npz"],
    )
    outputs = []
    for case, result, text, rag_ms in pending:
        ids = clip_tokenizer.encode(text)
        if len(ids) > 77:
            raise ValueError("Native query exceeds 77 tokens; no silent truncation")
        t = time.perf_counter()
        with torch.inference_mode():
            query = (
                encoder(
                    **clip_tokenizer(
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
        query_ms = (time.perf_counter() - t) * 1000
        t = time.perf_counter()
        selection = select_outfit(
            result.candidates,
            result.context,
            cat,
            harness.config,
            lambda rows, query=query: scorer.score(rows, query),
            scorer.model_revision,
            digest(
                {"text": text, "encoder": cfg["query_checkpoint_sha256"], "vector": query.tolist()}
            ),
        )
        select_ms = (time.perf_counter() - t) * 1000
        chosen = harness.handle(
            TurnRequest(
                owner_id="presentation",
                session_id=result.context.session_id,
                request_id="select",
                expected_revision=result.context.revision,
                action="SELECT_CANDIDATE",
                candidate_id=selection.candidate_id,
            ),
            cat,
        )
        outputs.append(
            {
                "id": case["id"],
                "prompt": case["prompt"],
                "weather": case["weather"],
                "retrieval_query_en": text,
                "context": result.context.model_dump(),
                "candidates": [c.model_dump() for c in result.candidates],
                "selection": selection.model_dump(),
                "selected_items": [cat.items[i].model_dump() for i in selection.item_ids],
                "committed_revision": chosen.context.revision,
                "rag_with_query_ms": rag_ms,
                "native_query_ms": query_ms,
                "native_selection_ms": select_ms,
                "neural_inference": True,
            }
        )
        print(case["id"], case["prompt"], "=>", selection.item_ids, flush=True)
    narration_ready = None
    if narrator_config is not None:
        from gardirop_ai_outfits.narration import NarrationService
        from gardirop_ai_outfits.qwen_narrator import QwenNarrator

        print("Qwen açıklama modeli açılıyor...", flush=True)
        with QwenNarrator(narrator_config, PROJECT / "scripts/narrator_worker.py") as provider:
            narration_ready = provider.ready
            service = NarrationService(harness, provider, PROJECT / "prompts")
            for row in outputs:
                explanation = service.explain(
                    "presentation", row["context"]["session_id"], row["committed_revision"], cat
                )
                row["narration"] = explanation.model_dump()
                repeated = service.explain(
                    "presentation", row["context"]["session_id"], row["committed_revision"], cat
                )
                assert repeated.replayed and repeated.explanation == explanation.explanation
                row["narration_replay_verified"] = True
                print(row["id"], explanation.status, explanation.explanation, flush=True)
                print("Tavsiye:", explanation.tips, flush=True)
    destination = Path(cfg["output"])
    destination.mkdir(parents=True, exist_ok=True)
    report = {
        "status": "TWO_PRESENTATION_REQUESTS_PASSED",
        "provider": source["provider"],
        "production_policy": harness.config.model_dump(),
        "wardrobe_fingerprint": cat.fingerprint,
        "model_revision": scorer.model_revision,
        "cases": outputs,
        "startup_rag_including_first_two_requests_ms": load_rag_ms,
        "device": "cpu",
        "precision": "fp32",
        "paid_api_calls": 0,
        "training_run": False,
        "backend_connected": False,
        "narrator_ready": narration_ready,
        "limits": [
            "Rehearsed on the stated wardrobe and weather, not a general aesthetic guarantee",
            "Structured English retrieval text from conservative parsed intent; not a learned Turkish intent model",
            "Original native training encoder revisions unpublished; same pinned feature family as the comparison",
        ],
    }
    if narrator_config is not None:
        report["status"] = (
            "OUTFIT_AND_QWEN_NARRATION_PASSED"
            if all(row["narration"]["status"] == "GENERATED" for row in outputs)
            else "OUTFITS_READY_NARRATION_FALLBACK"
        )
    (destination / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("Rapor:", destination / "report.json", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--narrator-config", type=Path)
    args = parser.parse_args()
    main(args.config, args.narrator_config)
