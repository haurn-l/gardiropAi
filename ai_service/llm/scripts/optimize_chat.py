"""Gated CUDA matrix. Preserve reports/configs; never replace a working service silently."""

import argparse
import json
import os
import signal
import statistics
import subprocess
import sys
import time
import zipfile
from contextlib import suppress
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(Path(path).read_text())


def save(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2))


def summary(report):
    rows = report["cases"]
    keys = list(rows[0]["result"]["timingMilliseconds"])
    return {
        "meanHttpMs": statistics.mean(r["httpMilliseconds"] for r in rows),
        "firstQueriesMeanMs": statistics.mean(
            r["httpMilliseconds"] for r in rows if r["repeat"] == 0
        ),
        "repeatedQueriesMeanMs": statistics.mean(
            r["httpMilliseconds"] for r in rows if r["repeat"] > 0
        ),
        "stageMeanMs": {
            k: statistics.mean(r["result"]["timingMilliseconds"][k] for r in rows) for k in keys
        },
        "quality": report["narrationQuality"],
        "sampledMemory": report["sampledMemory"],
        "scope": "Resident local HTTP, cached clothing features; repeats are new sessions with repeated queries, not novel prompts",
    }


def compare_http(reference, candidate):
    pairs = list(zip(reference["cases"], candidate["cases"], strict=True))

    # URLs differ because each run uses a separate fixture server. Identity + image hash is authoritative.
    def signature(row):
        return [
            (i["itemId"], i["category"], {v: r.get("sha256") for v, r in i["images"].items()})
            for i in row["result"]["outfit"]["items"]
        ]

    return {
        "sameOutfits": all(signature(a) == signature(b) for a, b in pairs),
        "sameExplanations": all(
            a["result"]["explanation"] == b["result"]["explanation"] for a, b in pairs
        ),
        "generatedAll": all(b["result"]["narrationStatus"] == "GENERATED" for _, b in pairs),
        "pairedRequests": len(pairs),
        "scope": "Fixed demo cases and source-bound guards; not general fashion/model accuracy",
    }


def main(repeats):
    out = PROJECT / "outputs/chat_optimization" / time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(USE_HUB_KERNELS="NO", TRITON_CACHE_DIR=str(PROJECT / ".runtime/triton_cache"))
    report = {
        "status": "RUNNING",
        "trainingRun": False,
        "backendConnected": False,
        "workingConfigChanged": False,
        "httpVariants": {},
        "kernelVariants": {},
        "errors": {},
    }
    share = set()

    def run(args, log):
        print("Stage:", log, "| full log:", out / log, flush=True)
        with (out / log).open("w") as stream:
            process = subprocess.Popen(
                [str(a) for a in args],
                cwd=PROJECT,
                stdout=stream,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            started = last_notice = time.monotonic()
            try:
                while process.poll() is None:
                    time.sleep(1)
                    if time.monotonic() - last_notice >= 30:
                        print(
                            log,
                            "still running:",
                            round(time.monotonic() - started),
                            "seconds",
                            flush=True,
                        )
                        last_notice = time.monotonic()
                    if time.monotonic() - started > 1800:
                        raise TimeoutError("Stage exceeded 30 minutes: " + log)
            except BaseException:
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    with suppress(ProcessLookupError):
                        os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
                raise
        if process.returncode:
            raise RuntimeError(f"Command failed ({process.returncode}); see {out / log}")

    try:
        gpu = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,driver_version,memory.total,memory.used",
                "--format=csv",
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        (out / "gpu.txt").write_text(gpu.stdout)
        share.add(out / "gpu.txt")
        print(gpu.stdout, flush=True)
        cfg = read(PROJECT / "configs/chat_service.local.json")
        runtime = read(cfg["runtime_config"])
        model_python = Path(runtime["clothing_project"]) / ".venv/bin/python"
        original = read(cfg["narrator_config"])
        narrator = dict(
            original,
            device="cuda",
            precision="fp16",
            loader="text_only",
            do_sample=False,
            warmup_runs=1,
            delta_kernels="reference",
        )
        query_passed = False
        try:
            run(
                [
                    model_python,
                    PROJECT / "scripts/compare_query_encoders.py",
                    "--device",
                    "cuda",
                    "--output",
                    out / "query_comparison.json",
                ],
                "query.log",
            )
            query_passed = True
        except Exception as exc:
            report["errors"]["query"] = str(exc)
        if (out / "query_comparison.json").exists():
            share.add(out / "query_comparison.json")
        variants = [
            ("legacy_query_cpu", "legacy", "cpu", "fp32", 0),
            ("text_query_cpu", "text_only", "cpu", "fp32", 128),
        ]
        if query_passed:
            variants.append(("text_query_cuda_fp16", "text_only", "cuda", "fp16", 128))
        baseline = None

        def http_run(name, settings, narrator_settings):
            path = out / (name + ".local.json")
            npath = out / (name + "_narrator.local.json")
            save(npath, dict(narrator_settings, log_path=str(out / (name + "_worker.log"))))
            save(path, dict(settings, narrator_config=str(npath)))
            print("HTTP comparison:", name, flush=True)
            run(
                [
                    model_python,
                    PROJECT / "scripts/smoke_chat.py",
                    "--config",
                    path,
                    "--repeats",
                    repeats,
                    "--output",
                    out / name,
                ],
                name + ".log",
            )
            data = read(out / name / "report.json")
            share.add(out / name / "report.json")
            return data, path

        for name, loader, device, precision, capacity in variants:
            settings = dict(
                cfg,
                query_loader=loader,
                query_device=device,
                query_precision=precision,
                query_cache_capacity=capacity,
            )
            data, path = http_run(name, settings, narrator)
            if baseline is None:
                baseline = data
            comparison = compare_http(baseline, data)
            report["httpVariants"][name] = {
                "summary": summary(data),
                "comparison": comparison,
                "config": str(path),
            }
            save(out / "report.json", report)
        fast_python = PROJECT / ".runtime/qwen35_fla06/env/bin/python"
        # Fixed-packet, no narration cache, kernel comparisons independent of RAG caches.
        for mode in ["reference", "fla", "fla_conv"]:
            try:
                python = Path(original["runtime_python"]) if mode == "reference" else fast_python
                if not python.is_file():
                    raise RuntimeError("Run make fast-narrator-prepare first")
                if mode != "reference":
                    proof = out / (mode + "_numerical.json")
                    run(
                        [
                            python,
                            PROJECT / "scripts/probe_delta_kernels.py",
                            "--mode",
                            mode,
                            "--output",
                            proof,
                        ],
                        mode + "_probe.log",
                    )
                    share.add(proof)
                run(
                    [
                        sys.executable,
                        PROJECT / "scripts/benchmark_chat.py",
                        "--device",
                        "cuda",
                        "--repeats",
                        repeats,
                        "--kernel-mode",
                        mode,
                        "--runtime-python",
                        python,
                        "--output",
                        out / ("qwen_" + mode),
                    ],
                    "qwen_" + mode + ".log",
                )
                path = out / ("qwen_" + mode) / "report.json"
                share.add(path)
                data = read(path)["variants"]["text_only"]
                reference = read(out / "qwen_reference/report.json")["variants"]["text_only"]
                pairs = list(zip(reference["rows"], data["rows"], strict=True))
                quality = all(row["valid"] for row in data["rows"])
                identical = all(a["rawText"] == b["rawText"] for a, b in pairs)
                proof = data["ready"]["delta_kernel_execution"]
                executed = mode == "reference" or all(
                    proof["completedCalls"].get(k, 0) > 0
                    for k, v in proof["implementations"].items()
                    if "fla_triton" in v
                )
                eligible = quality and identical and executed
                report["kernelVariants"][mode] = {
                    "summary": data["summary"],
                    "exactRawTextMatches": identical,
                    "validationPassed": quality,
                    "actualFastExecution": mode != "reference" and executed,
                    "selectedImplementationExecuted": executed,
                    "eligibleForHttpTrial": eligible,
                    "ready": data["ready"],
                }
            except Exception as exc:
                report["errors"][mode] = str(exc)
            save(out / "report.json", report)
        candidates = [
            (name, row)
            for name, row in report["httpVariants"].items()
            if all(
                row["comparison"][k] for k in ["sameOutfits", "sameExplanations", "generatedAll"]
            )
        ]
        best_name, best = min(candidates, key=lambda x: x[1]["summary"]["meanHttpMs"])
        accepted = [
            (mode, row)
            for mode, row in report["kernelVariants"].items()
            if row["eligibleForHttpTrial"]
        ]
        if accepted:
            mode, row = min(accepted, key=lambda x: x[1]["summary"]["meanMs"])
            if mode != "reference":
                settings = read(best["config"])
                settings.pop("narrator_config", None)
                candidate_narrator = dict(
                    narrator, runtime_python=str(fast_python), delta_kernels=mode
                )
                data, path = http_run("combined_fast", settings, candidate_narrator)
                comparison = compare_http(baseline, data)
                report["httpVariants"]["combined_fast"] = {
                    "summary": summary(data),
                    "comparison": comparison,
                    "config": str(path),
                }
                if (
                    all(comparison[k] for k in ["sameOutfits", "sameExplanations", "generatedAll"])
                    and summary(data)["meanHttpMs"] < best["summary"]["meanHttpMs"]
                ):
                    best_name = "combined_fast"
                    best = report["httpVariants"][best_name]
        report["recommendation"] = {
            "variant": best_name,
            "config": best["config"],
            "automaticallyApplied": False,
            "scope": "Provisional on two fixed cases; inspect report before serving",
        }
        report["status"] = (
            "COMPARISON_COMPLETE"
            if not report["errors"]
            else "COMPARISON_COMPLETE_WITH_REJECTED_EXPERIMENTS"
        )
    except BaseException as exc:
        report["status"] = "ACCEPTANCE_INCOMPLETE"
        report["errors"]["pipeline"] = str(exc)
        raise
    finally:
        save(out / "report.json", report)
        share.add(out / "report.json")
        with zipfile.ZipFile(
            out / "optimizasyon_sonuclari.zip", "w", zipfile.ZIP_DEFLATED
        ) as package:
            for path in sorted(share):
                package.write(path, str(path.relative_to(out)))
        print(
            "Result package (no keys/local configs):",
            out / "optimizasyon_sonuclari.zip",
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 2:
        parser.error("At least 2 repeats distinguish new and cached queries")
    main(args.repeats)
