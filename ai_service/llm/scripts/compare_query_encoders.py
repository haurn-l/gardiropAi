"""Actual pinned Marqo vector parity, resident latency and parameter memory."""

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


def main(device, output):
    import torch

    from gardirop_ai_outfits.query_runtime import MarqoText

    cfg = json.loads((PROJECT / "configs/outfit_demo.local.json").read_text())
    sys.path.insert(0, str(Path(cfg["clothing_project"]) / "src"))
    from gardirop_ai_clothing.config import get_settings
    from gardirop_ai_clothing.embeddings.marqo import load_marqo_encoder

    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA required; no silent CPU fallback")
    torch.set_num_threads(4)
    roles = [
        "an upper garment",
        "trousers",
        "a jacket or coat",
        "a pair of shoes",
        "a belt watch or hat",
    ]
    prompts = [
        f"A product photo of {role} for {goal}."
        for goal in [
            "business meeting refined smart casual regular fit comfortable cold weather warm wool coat knitwear",
            "evening dinner refined smart casual regular fit understated old money mild weather balanced layers",
        ]
        for role in roles
    ]
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    report, vectors = (
        {"variants": {}, "scope": "10 query vectors, 5 timed batches; not outfit accuracy"},
        {},
    )
    variants = [("legacy_cpu", "legacy", "cpu", "fp32"), ("text_cpu", "text", "cpu", "fp32")]
    if device == "cuda":
        variants.append(("text_cuda_fp16", "text", "cuda", "fp16"))
    for name, loader, target, precision in variants:
        t = time.perf_counter()
        manifest = get_settings().model_manifest_path
        model = (
            load_marqo_encoder(manifest, device=target, precision=precision)
            if loader == "legacy"
            else MarqoText(manifest, cfg["marqo_tokenizer"], device=target, precision=precision)
        )
        startup = (time.perf_counter() - t) * 1000
        times = []
        for n in range(6):
            t = time.perf_counter()
            result = model.text_runner(prompts, Path(cfg["marqo_tokenizer"]))
            if n:
                times.append((time.perf_counter() - t) * 1000)
        vectors[name] = result.copy()
        report["variants"][name] = {
            "startupMs": startup,
            "timesMs": times,
            "meanMs": statistics.mean(times),
            "runtime": getattr(model, "details", getattr(model, "runtime_details", {})),
        }
        del model
        gc.collect()
        if target == "cuda":
            torch.cuda.empty_cache()
    reference = vectors["legacy_cpu"]
    comparisons = {}
    for name, vector in vectors.items():
        cosine = np.sum(reference * vector, axis=1) / (
            np.linalg.norm(reference, axis=1) * np.linalg.norm(vector, axis=1)
        )
        exact = bool(np.array_equal(reference, vector))
        error = float(np.max(np.abs(reference - vector)))
        passed = (
            exact
            if name != "text_cuda_fp16"
            else bool(float(cosine.min()) >= 0.9999 and error < 0.002)
        )
        comparisons[name] = dict(
            exact=exact, maxAbsError=error, minCosine=float(cosine.min()), passed=passed
        )
    report["comparisons"] = comparisons
    report["status"] = (
        "QUERY_GATES_PASSED"
        if all(x["passed"] for x in comparisons.values())
        else "QUERY_GATES_FAILED"
    )
    output.write_text(json.dumps(report, indent=2))
    print(report["status"], output, flush=True)
    if report["status"] != "QUERY_GATES_PASSED":
        raise RuntimeError("Query parity gate failed; do not promote candidate")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", choices=["cpu", "cuda"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args.device, args.output)
