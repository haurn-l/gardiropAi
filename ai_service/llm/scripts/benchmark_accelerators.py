"""Measure actual ONNX/TensorRT kernels against pinned PyTorch numerical references."""

import argparse
import gc
import json
import os
import statistics
import sys
import time
from pathlib import Path

import numpy as np

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", USE_TF="0")


def main(backends, output):
    import torch
    from safetensors.torch import load_file

    from gardirop_ai_outfits.accelerated_runtime import AcceleratedMarqo, AcceleratedScorer
    from gardirop_ai_outfits.native_text_model import NativeText
    from gardirop_ai_outfits.query_runtime import MarqoText

    cfg = json.loads((PROJECT / "configs/outfit_demo.local.json").read_text())
    sys.path.insert(0, str(Path(cfg["clothing_project"]) / "src"))
    from gardirop_ai_clothing.config import get_settings

    torch.set_num_threads(4)
    original = MarqoText(get_settings().model_manifest_path, cfg["marqo_tokenizer"])
    prompts = [
        f"A product photo of {role} for a refined comfortable cold weather business meeting."
        for role in ["an upper garment", "trousers", "a coat", "shoes", "a belt watch or hat"]
    ]
    vectors = original.text_runner(prompts)
    scorer = NativeText().eval()
    scorer.load_state_dict(
        load_file(str(Path(cfg["native_assets"]) / "text.safetensors")), strict=True
    )
    source = json.loads((PROJECT / "configs/decision_model.json").read_text())["checkpoint_sha256"]
    bank = np.load(Path(cfg["data"]) / "native_features.npz", allow_pickle=False)
    rng = np.random.default_rng(14)
    cases = []
    for batch, items in [(1, 1), (1, 3), (16, 7), (128, 16)]:
        idx = np.arange(batch * items).reshape(batch, items) % len(bank["image"])
        args = [
            bank["image"][idx].copy(),
            bank["sentence"][idx].copy(),
            rng.normal(0, 0.1, (batch, 512)).astype(np.float32),
        ]
        with torch.inference_mode():
            expected = scorer(*[torch.from_numpy(x) for x in args]).numpy()
        cases.append((args, expected))
    manifest = PROJECT / ".runtime/accelerators_14/manifest.json"
    report = {
        "variants": {},
        "errors": {},
        "scope": "Pure query/scoring numerical and latency tests; not HTTP or fashion accuracy",
    }
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    for backend in backends:
        try:
            query = AcceleratedMarqo(
                manifest, cfg["marqo_tokenizer"], backend, cfg["marqo_revision"]
            )
            times = []
            for n in range(11):
                t = time.perf_counter()
                actual = query.text_runner(prompts)
                ms = (time.perf_counter() - t) * 1000
                if n:
                    times.append(ms)
            cosine = np.sum(actual * vectors, axis=1) / (
                np.linalg.norm(actual, axis=1) * np.linalg.norm(vectors, axis=1)
            )
            error = float(np.max(np.abs(actual - vectors)))
            passed = bool(cosine.min() >= 0.9999 and error < 0.002)
            row = {
                "marqo": {
                    "meanMs": statistics.mean(times),
                    "timesMs": times,
                    "minCosine": float(cosine.min()),
                    "maxAbsError": error,
                    "passed": passed,
                    "runtime": query.details,
                },
                "scorer": [],
            }
            native = AcceleratedScorer(manifest, backend, source)
            for args, expected in cases:
                times = []
                for n in range(6):
                    t = time.perf_counter()
                    actual = native.score_arrays(*args)
                    ms = (time.perf_counter() - t) * 1000
                    if n:
                        times.append(ms)
                error = float(np.max(np.abs(actual - expected)))
                gate = bool(
                    np.allclose(
                        actual, expected, atol=0.002 if backend == "tensorrt" else 1e-5, rtol=1e-3
                    )
                )
                row["scorer"].append(
                    {
                        "shapes": [list(x.shape) for x in args],
                        "meanMs": statistics.mean(times),
                        "maxAbsError": error,
                        "passed": gate,
                    }
                )
                passed &= gate
            row["passed"] = bool(passed)
            report["variants"][backend] = row
            print(backend, "passed=", passed, flush=True)
            del query, native
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception as exc:
            report["errors"][backend] = str(exc)
            print(backend, type(exc).__name__, str(exc), flush=True)
        output.write_text(json.dumps(report, indent=2))
    report["status"] = "ACCELERATOR_COMPARISON_COMPLETE"
    output.write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--backends", nargs="+", default=["onnx_cpu", "onnx_cuda", "tensorrt"])
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    main(a.backends, a.output)
