"""Paired narration backend/quantization study on unchanged source-grounded prompts."""

import argparse
import json
import os
import statistics
import sys
from pathlib import Path

from benchmark_chat import packets, percentile

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", USE_TF="0")


def main(device, repeats, backends, output):
    from gardirop_ai_outfits.errors import CoreError
    from gardirop_ai_outfits.measurement import MemorySampler
    from gardirop_ai_outfits.narration import normalize_model_output, validate_narration
    from gardirop_ai_outfits.qwen_narrator import QwenNarrator

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    rows = packets()
    report = {
        "status": "RUNNING",
        "variants": {},
        "errors": {},
        "scope": "Identical pinned HF prompts, no model response or prefix cache. Quantization may change text; no general accuracy claim.",
    }
    paths = {
        "transformers_fp16": PROJECT / "configs/narrator_http.local.json",
        "llama_f16": PROJECT / "configs/narrator_llama_f16.local.json",
        "llama_q4_k_m": PROJECT / "configs/narrator_llama_q4_k_m.local.json",
    }
    for backend in backends:
        try:
            cfg = json.loads(paths[backend].read_text())
            cfg.update(
                device=device,
                do_sample=False,
                warmup_runs=1,
                log_path=str(output / (backend + ".log")),
            )
            if backend == "transformers_fp16":
                cfg.update(
                    backend="transformers",
                    precision="fp16" if device == "cuda" else "fp32",
                    delta_kernels="reference",
                )
            path = output / (backend + ".local.json")
            path.write_text(json.dumps(cfg, indent=2))
            variant = {"rows": []}
            with QwenNarrator(path, PROJECT / "scripts/narrator_worker.py") as model:
                variant["ready"] = model.ready
                model.generate(rows[0][1])
                with MemorySampler(model.ready["pid"]) as sampler:
                    for repeat in range(repeats):
                        for case, messages, packet in rows:
                            result = model.generate(messages)
                            normalized, edits = normalize_model_output(result["text"], packet)
                            text = json.loads(normalized)["aciklama"]
                            try:
                                validate_narration(
                                    normalized,
                                    packet,
                                )
                                valid, error = True, None
                            except CoreError as exc:
                                valid, error = False, exc.code
                            variant["rows"].append(
                                {
                                    "case": case,
                                    "repeat": repeat,
                                    "valid": valid and not result["truncated"],
                                    "validationError": error,
                                    "truncated": result["truncated"],
                                    "rawText": result["text"],
                                    "text": text,
                                    "sourceBoundSpellingRepairs": edits,
                                    "metrics": result["metrics"],
                                }
                            )
                            print(
                                backend,
                                case,
                                round(result["metrics"]["total_ms"]),
                                "ms",
                                "valid=",
                                valid,
                                flush=True,
                            )
                variant["sampledMemory"] = sampler.summary()
            times = [x["metrics"]["total_ms"] for x in variant["rows"]]
            variant["summary"] = {
                "meanMs": statistics.mean(times),
                "p50Ms": statistics.median(times),
                "p95Ms": percentile(times, 0.95),
                "validOutputs": sum(x["valid"] for x in variant["rows"]),
                "count": len(times),
            }
            report["variants"][backend] = variant
        except Exception as exc:
            report["errors"][backend] = str(exc)
            print(backend, type(exc).__name__, str(exc), flush=True)
        (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    reference = report["variants"].get("transformers_fp16")
    for row in report["variants"].values():
        if reference:
            pairs = list(zip(reference["rows"], row["rows"], strict=True))
            row["comparison"] = {
                "sameRawTexts": sum(a["rawText"] == b["rawText"] for a, b in pairs),
                "sameInputTokenCounts": all(
                    a["metrics"]["input_tokens"] == b["metrics"]["input_tokens"] for a, b in pairs
                ),
                "pairedOutputs": len(pairs),
                "speedup": reference["summary"]["meanMs"] / row["summary"]["meanMs"],
            }
    report["status"] = "NARRATOR_BACKEND_COMPARISON_COMPLETE"
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print("Report:", output / "report.json", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--device", choices=["cpu", "cuda"], required=True)
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument(
        "--backends",
        nargs="+",
        choices=["transformers_fp16", "llama_f16", "llama_q4_k_m"],
        default=["transformers_fp16", "llama_f16", "llama_q4_k_m"],
    )
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    if a.repeats < 1:
        p.error("Positive repeats required")
    main(a.device, a.repeats, a.backends, a.output)
