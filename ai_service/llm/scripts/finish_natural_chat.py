"""One short Q4 language/HTTP check plus a sequential photo -> chat coexistence check."""

import argparse
import html
import json
import os
import signal
import socket
import subprocess
import time
import zipfile
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from optimize_chat import compare_http, read, save, summary

PROJECT = Path(__file__).resolve().parents[1]
VISION = PROJECT.parent / "clothing_pipeline"
TRT_RUN = VISION / "outputs/tensorrt_compare/20261125T080958Z_3b592c8e"


def stop(process):
    if process is not None and process.poll() is None:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()


def run(command, cwd, log, env=None):
    print("Stage:", log.name, flush=True)
    with log.open("w") as stream:
        child = subprocess.Popen(
            [str(v) for v in command],
            cwd=cwd,
            env=env,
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
                        log.name,
                        "still running:",
                        round(time.monotonic() - started),
                        "s",
                        flush=True,
                    )
                    last = time.monotonic()
                if time.monotonic() - started > 300:
                    raise TimeoutError("Stage exceeded five minutes: " + str(log))
            if child.returncode:
                raise RuntimeError("Stage failed; inspect " + str(log))
        finally:
            stop(child)


def vision_probe(url, output):
    directory = VISION / "outputs/http_smoke"
    before = set(directory.iterdir()) if directory.exists() else set()
    inputs = VISION / "outputs/step07_completion/inputs/generated"
    env = dict(os.environ, PYTHONPATH=str(VISION / "src"))
    run(
        [
            VISION / ".venv/bin/python",
            VISION / "scripts/smoke_http.py",
            "--url",
            url,
            "--front",
            inputs / "tshirt_front.png",
            "--back",
            inputs / "tshirt_back.png",
            "--category",
            "UST_GIYIM",
        ],
        VISION,
        output / "photo.log",
        env,
    )
    new = sorted(set(directory.iterdir()) - before)
    if len(new) != 1:
        raise RuntimeError("Photo probe report could not be identified unambiguously")
    result = read(new[0] / "report.json")
    if result["status"] != "PASSED":
        raise RuntimeError("Photo probe did not pass")
    save(output / "photo.json", result)
    return dict(
        status="PASSED",
        timingSeconds=result["timingSeconds"],
        scope="Photo processed with both AI services resident; chat requested afterwards, no overlapping user inference",
    )


def worker(config, repeats, output, vision_url):
    from smoke_chat import main

    main(
        config,
        repeats,
        output,
        before_requests=(lambda: vision_probe(vision_url, output)) if vision_url else None,
    )


def main(repeats, skip_coexistence=False):
    out = PROJECT / "outputs/natural_chat" / time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out.mkdir(parents=True)
    report = dict(
        status="RUNNING",
        variants={},
        errors={},
        activeConfigChanged=False,
        scope="Local AI HTTP only; cached wardrobe features, generated photo fixture, no backend or APK",
    )
    vision_process = None
    try:
        gpu = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.used", "--format=csv"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        (out / "gpu.txt").write_text(gpu.stdout)
        if int(gpu.stdout.strip().splitlines()[1].split(",")[-1].strip().split()[0]) > 512:
            raise RuntimeError(
                "Stop existing AI/demo servers before this standalone test; no user process was stopped"
            )
        cfg = read(PROJECT / "configs/chat_service.local.json")
        narrator = read(PROJECT / "configs/narrator_llama_q4_k_m.local.json")
        narrator.update(device="cuda", warmup_runs=1, log_path=str(out / "q4_worker.log"))
        save(out / "narrator.local.json", narrator)
        cfg.update(
            narrator_config=str(out / "narrator.local.json"),
            query_backend="torch",
            scorer_backend="torch",
        )
        save(out / "service.local.json", cfg)
        native = PROJECT / ".runtime/onnx_trt14/env/bin/python"
        if not native.is_file():
            native = VISION / ".venv/bin/python"

        def check(name, url=None):
            folder = out / name
            folder.mkdir()
            command = [
                native,
                Path(__file__),
                "--worker",
                "--config",
                out / "service.local.json",
                "--output",
                folder,
                "--repeats",
                repeats,
            ]
            if url:
                command += ["--vision-url", url]
            run(command, PROJECT, out / (name + ".log"))
            data = read(folder / "report.json")
            report["variants"][name] = summary(data)
            if data["narrationQuality"]["fallbackOutputs"]:
                raise RuntimeError("Narration fallback observed; inspect outputs before adoption")
            return data

        baseline = check("standalone")
        previous = PROJECT / "outputs/advanced_gpu/20261129T162616Z/llama_q4_k_m/report.json"
        if previous.exists():
            old = read(previous)
            reference = {
                c["case"]: [i["itemId"] for i in c["result"]["outfit"]["items"]]
                for c in old["cases"]
            }
            same = all(
                [i["itemId"] for i in c["result"]["outfit"]["items"]] == reference[c["case"]]
                for c in baseline["cases"]
            )
            report["sameOutfitsAsPreviousQ4"] = same
            if not same:
                raise RuntimeError("Selection parity failed")
        if not skip_coexistence:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            url = f"http://127.0.0.1:{port}"
            env = dict(
                os.environ,
                PYTHONPATH=str(VISION / "src"),
                PYTHONDONTWRITEBYTECODE="1",
                HF_HUB_OFFLINE="1",
                TRANSFORMERS_OFFLINE="1",
                GARDROPAI_HOST="127.0.0.1",
                GARDROPAI_PORT=str(port),
            )
            with (out / "vision_server.log").open("w") as log:
                vision_process = subprocess.Popen(
                    [
                        str(VISION / ".venv-trt/bin/python"),
                        str(VISION / "scripts/run_tensorrt_api.py"),
                        "--trt-run",
                        str(TRT_RUN),
                        "--release-warmup-cache",
                    ],
                    cwd=VISION,
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
                opener = build_opener(ProxyHandler({}))
                start = time.monotonic()
                while True:
                    if vision_process.poll() is not None or time.monotonic() - start > 120:
                        raise RuntimeError("Vision preparation failed; inspect vision_server.log")
                    try:
                        with opener.open(url + "/health/ready", timeout=3) as response:
                            ready = json.load(response)
                        if ready["status"] == "READY":
                            report["visionReady"] = ready
                            break
                    except (OSError, URLError):
                        pass
                    time.sleep(0.5)
                together = check("with_vision", url)
                report["coexistenceComparison"] = compare_http(baseline, together)
                if not report["coexistenceComparison"]["sameOutfits"]:
                    raise RuntimeError("Coexistence selection parity failed")
        report["status"] = "NATURAL_CHAT_CHECKS_PASSED"
    except BaseException as exc:
        report["status"] = "NATURAL_CHAT_INCOMPLETE"
        report["errors"]["run"] = str(exc)
        raise
    finally:
        stop(vision_process)
        save(out / "report.json", report)
        blocks = []
        for name in report["variants"]:
            for c in read(out / name / "report.json")["cases"]:
                if c["repeat"] == 0:
                    blocks.append(
                        "<h2>"
                        + html.escape(name + " / " + c["case"])
                        + "</h2><p>"
                        + html.escape(c["result"]["explanation"])
                        + "</p>"
                    )
        (out / "report.html").write_text(
            '<!doctype html><meta charset="utf-8"><style>body{max-width:950px;margin:40px auto;font:17px/1.6 system-ui}pre{white-space:pre-wrap}</style><h1>Doğal anlatım ve kısa birlikte çalışma testi</h1>'
            + "".join(blocks)
            + "<pre>"
            + html.escape(json.dumps(report, ensure_ascii=False, indent=2))
            + "</pre>"
        )
        with zipfile.ZipFile(out / "dogal_anlatim_sonuclari.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for path in out.rglob("*"):
                if (
                    path.is_file()
                    and not path.name.endswith(".local.json")
                    and path.suffix in {".json", ".html", ".txt"}
                    and not path.name.endswith("_request.json")
                ):
                    z.write(path, path.relative_to(out))
        print("Result package:", out / "dogal_anlatim_sonuclari.zip", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--skip-coexistence", action="store_true")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--vision-url")
    args = parser.parse_args()
    if args.repeats < 2:
        parser.error("At least two repeats required")
    if args.worker:
        worker(args.config, args.repeats, args.output, args.vision_url)
    else:
        main(args.repeats, args.skip_coexistence)
