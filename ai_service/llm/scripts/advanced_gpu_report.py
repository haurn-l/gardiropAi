"""CUDA backend/quantization/ONNX/TensorRT trials; preserve working FP16 settings."""

import argparse
import html
import json
import os
import signal
import subprocess
import sys
import time
import zipfile
from contextlib import suppress
from pathlib import Path

from optimize_chat import compare_http, read, save, summary

PROJECT = Path(__file__).resolve().parents[1]


def main(repeats, focused=False):
    out = PROJECT / "outputs/advanced_gpu" / time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out.mkdir(parents=True, exist_ok=False)
    report = {
        "status": "RUNNING",
        "httpVariants": {},
        "errors": {},
        "workingConfigChanged": False,
        "focusedRetry": focused,
        "scope": "Standalone real AI models, loopback HTTP; no Spring/phone/co-running vision",
    }
    share = set()

    def run(command, log):
        print("Stage:", log, "| full log:", out / log, flush=True)
        with (out / log).open("w") as stream:
            child = subprocess.Popen(
                [str(a) for a in command],
                cwd=PROJECT,
                stdout=stream,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            started = last = time.monotonic()
            try:
                while child.poll() is None:
                    time.sleep(1)
                    if time.monotonic() - last >= 30:
                        print(
                            log,
                            "still running:",
                            round(time.monotonic() - started),
                            "seconds",
                            flush=True,
                        )
                        last = time.monotonic()
                    if time.monotonic() - started > 1800:
                        raise TimeoutError("Stage exceeded 30 minutes")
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
            raise RuntimeError(f"Stage failed ({child.returncode}); see {out / log}")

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
        used = int(gpu.stdout.strip().splitlines()[1].split(",")[-1].strip().split()[0])
        if used > 512:
            raise RuntimeError(
                "Standalone benchmark needs an idle GPU; stop AI/demo servers first. No user process was killed."
            )
        cfg = read(PROJECT / "configs/chat_service.local.json")
        native = PROJECT / ".runtime/onnx_trt14/env/bin/python"
        run(
            [
                sys.executable,
                PROJECT / "scripts/benchmark_narrator_backends.py",
                "--device",
                "cuda",
                "--repeats",
                repeats,
                "--output",
                out / "narrators",
            ],
            "narrators.log",
        )
        narration = read(out / "narrators/report.json")
        report["narratorComparison"] = narration
        share.add(out / "narrators/report.json")
        settings = {
            "transformers_fp16": Path(cfg["narrator_config"]),
            "llama_f16": PROJECT / "configs/narrator_llama_f16.local.json",
            "llama_q4_k_m": PROJECT / "configs/narrator_llama_q4_k_m.local.json",
        }
        baseline = None

        def http(name, narrator, query="torch", scorer="torch"):
            nonlocal baseline
            n = read(narrator)
            n.update(
                device="cuda",
                do_sample=False,
                warmup_runs=1,
                log_path=str(out / (name + "_worker.log")),
            )
            npath = out / (name + "_narrator.local.json")
            save(npath, n)
            c = dict(
                cfg,
                narrator_config=str(npath),
                query_backend=query,
                scorer_backend=scorer,
                accelerator_manifest=str(PROJECT / ".runtime/accelerators_14/manifest.json"),
            )
            path = out / (name + ".local.json")
            save(path, c)
            run(
                [
                    native,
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
            compare = compare_http(baseline, data)
            report["httpVariants"][name] = {
                "summary": summary(data),
                "comparison": compare,
                "config": str(path),
                "narrator": str(narrator),
                "queryBackend": query,
                "scorerBackend": scorer,
                "hardGatesPassed": compare["sameOutfits"] and compare["generatedAll"],
            }
            save(out / "report.json", report)

        http("transformers_fp16", settings["transformers_fp16"])
        for name in ["llama_f16", "llama_q4_k_m"]:
            try:
                if name not in narration["variants"]:
                    raise RuntimeError(narration["errors"].get(name, "Narrator comparison missing"))
                row = narration["variants"][name]
                if not all(x["valid"] for x in row["rows"]):
                    raise RuntimeError("Narration guards failed; inspect outputs, do not promote")
                http(name, settings[name])
            except Exception as exc:
                report["errors"][name] = str(exc)
        try:
            build = [native, PROJECT / "scripts/build_trt_accelerators.py"]
            if focused:
                build += ["--scorer-precision", "fp32"]
                # Retain the existing, numerically accepted Marqo FP16 engine.
                manifest = read(PROJECT / ".runtime/accelerators_14/manifest.json")
                from gardirop_ai_outfits.accelerated_runtime import sha

                marqo = manifest["models"]["marqo"].get("tensorrt", {})
                if marqo and sha(marqo["path"]) == marqo["sha256"]:
                    build += ["--models", "scorer"]
            run(build, "build_trt.log")
        except Exception as exc:
            report["errors"]["trtBuild"] = str(exc)
        run(
            [
                native,
                PROJECT / "scripts/benchmark_accelerators.py",
                "--output",
                out / "accelerators.json",
            ],
            "accelerators.log",
        )
        accelerators = read(out / "accelerators.json")
        report["accelerators"] = accelerators
        share.add(out / "accelerators.json")
        # Isolate each accelerator from quantization; retain native CPU scorer where useful.
        variants = [
            ("onnx_cpu_scorer", "torch", "onnx_cpu"),
            ("onnx_cpu", "onnx_cpu", "onnx_cpu"),
            ("onnx_cuda", "onnx_cuda", "onnx_cpu"),
            ("tensorrt", "tensorrt", "tensorrt"),
        ]
        for name, query, scorer in variants:
            if focused and name != "tensorrt":
                continue
            try:
                for backend in {query, scorer} - {"torch"}:
                    if not accelerators["variants"].get(backend, {}).get("passed"):
                        raise RuntimeError("Numerical accelerator gate not passed")
                http(name, settings["transformers_fp16"], query, scorer)
            except Exception as exc:
                report["errors"][name] = str(exc)
        llms = [
            (name, row)
            for name, row in report["httpVariants"].items()
            if name in settings and row["hardGatesPassed"]
        ]
        engines = [
            (name, row)
            for name, row in report["httpVariants"].items()
            if row["narrator"] == str(settings["transformers_fp16"]) and row["hardGatesPassed"]
        ]
        best_llm = min(llms, key=lambda x: x[1]["summary"]["meanHttpMs"])
        best_engine = min(engines, key=lambda x: x[1]["summary"]["meanHttpMs"])
        if best_llm[0] != "transformers_fp16" and best_engine[0] != "transformers_fp16":
            try:
                http(
                    "combined_fast",
                    settings[best_llm[0]],
                    best_engine[1]["queryBackend"],
                    best_engine[1]["scorerBackend"],
                )
            except Exception as exc:
                report["errors"]["combined_fast"] = str(exc)
        accepted = [
            (name, row) for name, row in report["httpVariants"].items() if row["hardGatesPassed"]
        ]
        winner = min(accepted, key=lambda x: x[1]["summary"]["meanHttpMs"])
        report["recommendation"] = {
            "variant": winner[0],
            "config": winner[1]["config"],
            "automaticallyApplied": False,
            "humanExplanationReviewRequired": winner[0] != "transformers_fp16",
            "scope": "Lexical guards and fixed outfits only; inspect GGUF language quality in the HTML before serving",
        }
        report["status"] = (
            "ADVANCED_COMPARISON_COMPLETE"
            if not report["errors"]
            else "ADVANCED_COMPARISON_COMPLETE_WITH_REJECTED_OPTIONS"
        )
    except BaseException as exc:
        report["status"] = "ADVANCED_ACCEPTANCE_INCOMPLETE"
        report["errors"]["pipeline"] = str(exc)
        raise
    finally:
        save(out / "report.json", report)
        share.add(out / "report.json")
        blocks = []
        for name, variant in report.get("narratorComparison", {}).get("variants", {}).items():
            blocks.append(
                "<h2>"
                + html.escape(name)
                + "</h2><pre>"
                + html.escape(json.dumps(variant["summary"], ensure_ascii=False, indent=2))
                + "</pre>"
            )
            for row in variant["rows"]:
                if row["repeat"] == 0:
                    blocks.append(
                        "<h3>"
                        + html.escape(row["case"])
                        + (" · passed" if row["valid"] else " · REJECTED")
                        + "</h3><p>"
                        + html.escape(row["text"])
                        + "</p>"
                    )
        page = (
            '<!doctype html><meta charset="utf-8"><title>Qwen backend comparison</title><style>body{max-width:1000px;margin:40px auto;font:17px/1.6 system-ui;padding:24px}pre{white-space:pre-wrap}</style><h1>Qwen F16 / Q4_K_M ve hız deneyi</h1>'
            + "".join(blocks)
            + "<h2>HTTP / bellek / kabul</h2><pre>"
            + html.escape(json.dumps(report, ensure_ascii=False, indent=2))
            + "</pre>"
        )
        (out / "report.html").write_text(page)
        share.add(out / "report.html")
        manifest = PROJECT / ".runtime/accelerators_14/manifest.json"
        if manifest.is_file():
            share.add(manifest)
        with zipfile.ZipFile(
            out / "advanced_gpu_sonuclari.zip", "w", zipfile.ZIP_DEFLATED
        ) as package:
            for path in sorted(share):
                arc = (
                    str(path.relative_to(out))
                    if path.is_relative_to(out)
                    else "accelerator_manifest.json"
                )
                package.write(path, arc)
        print("Review:", out / "report.html", flush=True)
        print(
            "Share package (no service keys/local configs):",
            out / "advanced_gpu_sonuclari.zip",
            flush=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument(
        "--focused",
        action="store_true",
        help="Fresh baseline and llama trials; retry TRT with FP32 scorer; omit ONNX HTTP repeats",
    )
    a = p.parse_args()
    if a.repeats < 2:
        p.error("At least two repeats distinguish fresh/cached queries")
    main(a.repeats, focused=a.focused)
