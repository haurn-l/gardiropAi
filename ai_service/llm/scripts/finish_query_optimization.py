"""Finish only the failed CUDA query trial; do not rerun accepted FLA experiments."""

import argparse
import os
import signal
import subprocess
import time
import zipfile
from contextlib import suppress
from pathlib import Path

from optimize_chat import compare_http, read, save, summary

PROJECT = Path(__file__).resolve().parents[1]


def main(repeats):
    out = PROJECT / "outputs/query_gpu_acceptance" / time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out.mkdir(parents=True, exist_ok=False)
    report = {
        "status": "RUNNING",
        "workingConfigChanged": False,
        "variants": {},
        "scope": "Fresh controlled CPU-query vs CUDA-query HTTP comparison; narrator CUDA FP16 reference in both",
    }
    share = set()

    def run(command, log):
        print("Stage:", log, "| log:", out / log, flush=True)
        with (out / log).open("w") as stream:
            child = subprocess.Popen(
                [str(a) for a in command],
                cwd=PROJECT,
                stdout=stream,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            started = last_notice = time.monotonic()
            try:
                while child.poll() is None:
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
                        raise TimeoutError("Stage deadline exceeded")
            except BaseException:
                with suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    with suppress(ProcessLookupError):
                        os.killpg(child.pid, signal.SIGKILL)
                    child.wait()
                raise
        if child.returncode:
            raise RuntimeError(f"Stage failed ({child.returncode}): {out / log}")

    try:
        gpu = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,driver_version,memory.total,memory.used",
                "--format=csv",
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        (out / "gpu.txt").write_text(gpu.stdout)
        share.add(out / "gpu.txt")
        print(gpu.stdout, flush=True)
        cfg = read(PROJECT / "configs/chat_service.local.json")
        runtime = read(cfg["runtime_config"])
        python = Path(runtime["clothing_project"]) / ".venv/bin/python"
        narrator = dict(
            read(cfg["narrator_config"]),
            device="cuda",
            precision="fp16",
            loader="text_only",
            warmup_runs=1,
            do_sample=False,
            delta_kernels="reference",
        )
        run(
            [
                python,
                PROJECT / "scripts/compare_query_encoders.py",
                "--device",
                "cuda",
                "--output",
                out / "query_comparison.json",
            ],
            "query.log",
        )
        report["queryComparison"] = read(out / "query_comparison.json")
        baseline = None
        for name, device, precision in [
            ("cpu_query", "cpu", "fp32"),
            ("cuda_query", "cuda", "fp16"),
        ]:
            npath = out / (name + "_narrator.local.json")
            save(npath, dict(narrator, log_path=str(out / (name + "_worker.log"))))
            path = out / (name + ".local.json")
            save(
                path,
                dict(
                    cfg,
                    query_loader="text_only",
                    query_device=device,
                    query_precision=precision,
                    query_cache_capacity=128,
                    narrator_config=str(npath),
                ),
            )
            run(
                [
                    python,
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
            if baseline is None:
                baseline = data
            comparison = compare_http(baseline, data)
            report["variants"][name] = {
                "summary": summary(data),
                "comparison": comparison,
                "config": str(path),
            }
            save(out / "report.json", report)
        report["status"] = "QUERY_GPU_COMPARISON_COMPLETE"
        candidate = report["variants"]["cuda_query"]
        same = all(
            candidate["comparison"][k] for k in ["sameOutfits", "sameExplanations", "generatedAll"]
        )
        faster = (
            candidate["summary"]["firstQueriesMeanMs"]
            < report["variants"]["cpu_query"]["summary"]["firstQueriesMeanMs"]
        )
        report["decision"] = {
            "sameObservedOutputs": same,
            "fasterFirstQueries": faster,
            "automaticPromotion": False,
            "scope": "Review latency AND VRAM before serving",
        }
    except BaseException as exc:
        report["status"] = "QUERY_GPU_ACCEPTANCE_INCOMPLETE"
        report["error"] = str(exc)
        raise
    finally:
        save(out / "report.json", report)
        share.add(out / "report.json")
        for name in ["query_comparison.json", "query.log"]:
            if (out / name).is_file():
                share.add(out / name)
        with zipfile.ZipFile(out / "query_gpu_sonuclari.zip", "w", zipfile.ZIP_DEFLATED) as package:
            for path in sorted(share):
                package.write(path, str(path.relative_to(out)))
        print(
            "Result package (no keys/local configs):", out / "query_gpu_sonuclari.zip", flush=True
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 2:
        parser.error("At least 2 repeats distinguish first and cached queries")
    main(args.repeats)
