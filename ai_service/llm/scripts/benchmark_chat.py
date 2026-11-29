"""Paired Qwen comparison. CPU is explicit; --device cuda never falls back silently."""

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))
os.environ.update(
    HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", USE_TF="0", PYTHONDONTWRITEBYTECODE="1"
)


def packets():
    import numpy as np

    from gardirop_ai_outfits.contracts import Candidate, Context, Item
    from gardirop_ai_outfits.demo import build_harness
    from gardirop_ai_outfits.embeddings import Catalog, EncoderSpec
    from gardirop_ai_outfits.narration import build_narration_packet, narration_messages
    from gardirop_ai_outfits.sessions import Session

    cfg = json.loads((PROJECT / "configs/outfit_demo.local.json").read_text())
    data = Path(cfg["data"])
    bank = np.load(data / "catalog.npz", allow_pickle=False)
    cat = Catalog(
        [Item.model_validate(i) for i in json.loads((data / "catalog_metadata.json").read_text())],
        bank["row_ids"].tolist(),
        bank["vectors"],
        "presentation-wardrobe-v3",
        EncoderSpec(revision=cfg["marqo_revision"]),
    )
    report = json.loads((PROJECT / "outputs/narration_demo/report.json").read_text())
    h = build_harness(PROJECT)
    rows = []
    for row in report["cases"]:
        context = Context.model_validate(row["context"])
        context.current_ids = row["selection"]["item_ids"]
        context.revision = row["committed_revision"]
        selected = Candidate.model_validate(
            next(c for c in row["candidates"] if c["id"] == row["selection"]["candidate_id"])
        )
        session = Session(context=context, expires_at=time.monotonic() + 3600, selected=selected)
        packet = build_narration_packet(session, cat, h.knowledge, h.config)
        messages, _ = narration_messages(packet, PROJECT / "prompts")
        rows.append((row["id"], messages, packet))
    return rows


def percentile(values, p):
    values = sorted(values)
    index = (len(values) - 1) * p
    a, b = int(index), min(int(index) + 1, len(values) - 1)
    return values[a] + (values[b] - values[a]) * (index - a)


def main(device, repeats, kernel_mode=None, runtime_python=None, output=None):
    from gardirop_ai_outfits.errors import CoreError
    from gardirop_ai_outfits.measurement import MemorySampler
    from gardirop_ai_outfits.narration import normalize_model_output, validate_narration
    from gardirop_ai_outfits.qwen_narrator import QwenNarrator

    rows = packets()
    out = (
        Path(output)
        if output
        else (
            PROJECT
            / "outputs/chat_benchmark"
            / (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "_" + device)
        )
    )
    out.mkdir(parents=True, exist_ok=True)
    original = json.loads((PROJECT / "configs/narrator.local.json").read_text())
    report = {
        "status": "RUNNING",
        "device": device,
        "repeats": repeats,
        "scope": "Paired resident Qwen calls, fixed approved outfits, greedy decode, no output cache. Not phone latency.",
        "trainingRun": False,
        "backendConnected": False,
        "variants": {},
    }
    for loader in ["text_only"] if kernel_mode else ["multimodal", "text_only"]:
        cfg = dict(
            original,
            device=device,
            precision="fp16" if device == "cuda" else "fp32",
            loader=loader,
            warmup_runs=1,
            do_sample=False,
            log_path=str(out / (loader + ".log")),
        )
        if kernel_mode:
            cfg["delta_kernels"] = kernel_mode
        if runtime_python:
            cfg["runtime_python"] = str(runtime_python)
        path = out / (loader + ".json")
        path.write_text(json.dumps(cfg, indent=2))
        variant = {"rows": []}
        with QwenNarrator(path, PROJECT / "scripts/narrator_worker.py") as model:
            variant["ready"] = model.ready
            # One full-length warmup, excluded from latency statistics.
            model.generate(rows[0][1])
            sampler = MemorySampler(model.ready["pid"])
            sampler.__enter__()
            for n in range(repeats):
                for case, messages, packet in rows:
                    response = model.generate(messages)
                    raw_text = response["text"]
                    normalized, edits = normalize_model_output(raw_text, packet)
                    response["text"] = json.loads(normalized)["aciklama"]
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
                            "repeat": n,
                            "valid": valid,
                            "validationError": error,
                            "rawText": raw_text,
                            "sourceBoundSpellingRepairs": edits,
                            "text": response["text"],
                            "metrics": response["metrics"],
                        }
                    )
                    print(
                        loader,
                        case,
                        round(response["metrics"]["total_ms"]),
                        "ms",
                        "valid=",
                        valid,
                        flush=True,
                    )
            sampler.__exit__()
            variant["memorySamples"] = sampler.summary()
        times = [r["metrics"]["total_ms"] for r in variant["rows"]]
        variant["summary"] = {
            "p50Ms": statistics.median(times),
            "p95Ms": percentile(times, 0.95),
            "meanMs": statistics.mean(times),
            "validOutputs": sum(r["valid"] for r in variant["rows"]),
            "count": len(times),
        }
        report["variants"][loader] = variant
        (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    if kernel_mode:
        report["status"] = "KERNEL_VARIANT_COMPLETE"
        report["kernelMode"] = kernel_mode
        (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
        print("Report:", out / "report.json")
        return report
    baseline, optimized = [report["variants"][k] for k in ["multimodal", "text_only"]]
    pairs = list(zip(baseline["rows"], optimized["rows"], strict=True))
    report["comparison"] = {
        "speedupMean": baseline["summary"]["meanMs"] / optimized["summary"]["meanMs"],
        "parameterMemoryReductionPercent": 100
        * (1 - optimized["ready"]["parameter_bytes"] / baseline["ready"]["parameter_bytes"]),
        "residentRssReductionPercent": 100
        * (1 - optimized["ready"]["rss_bytes"] / baseline["ready"]["rss_bytes"]),
        "exactTextMatches": sum(a["text"] == b["text"] for a, b in pairs),
        "pairedOutputs": len(pairs),
        "validationPassRateDifferencePoints": 100
        * (optimized["summary"]["validOutputs"] - baseline["summary"]["validOutputs"])
        / len(pairs),
        "qualityScope": "Exact text and lexical guards on fixed outfits only; not general model accuracy or human preference measurement",
    }
    report["status"] = "PAIRED_COMPARISON_COMPLETE"
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print("Report:", out / "report.json")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--device", choices=["cpu", "cuda"], required=True)
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--kernel-mode", choices=["reference", "fla", "fla_conv"])
    p.add_argument("--runtime-python", type=Path)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if args.repeats < 1:
        p.error("repeats must be positive")
    main(args.device, args.repeats, args.kernel_mode, args.runtime_python, args.output)
