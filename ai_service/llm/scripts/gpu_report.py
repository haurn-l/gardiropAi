"""User-run explicit CUDA acceptance; packages reports only, never service keys/configs."""

import argparse
import json
import subprocess
import sys
import time
import zipfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]


def main(repeats):
    output = PROJECT / "outputs/gpu_acceptance" / time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    output.mkdir(parents=True, exist_ok=True)
    try:
        gpu = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,driver_version,memory.total,memory.used",
                "--format=csv",
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        (output / "status.json").write_text(
            json.dumps({"status": "GPU_UNAVAILABLE", "error": str(exc)})
        )
        raise SystemExit(
            "GPU unavailable; no CPU fallback was used. Run nvidia-smi in the ASUS terminal."
        ) from exc
    (output / "gpu.txt").write_text(gpu.stdout)
    print(gpu.stdout, flush=True)
    command = [
        sys.executable,
        str(PROJECT / "scripts/benchmark_chat.py"),
        "--device",
        "cuda",
        "--repeats",
        str(repeats),
    ]
    subprocess.run(command, cwd=PROJECT, check=True)
    benchmark = max(
        (PROJECT / "outputs/chat_benchmark").glob("*_cuda/report.json"),
        key=lambda p: p.stat().st_mtime,
    )
    cfg = json.loads((PROJECT / "configs/chat_service.local.json").read_text())
    narrator = json.loads(Path(cfg["narrator_config"]).read_text())
    narrator.update(device="cuda", precision="fp16", loader="text_only")
    path = output / "narrator.local.json"
    path.write_text(json.dumps(narrator, indent=2))
    cfg["narrator_config"] = str(path)
    config_path = output / "chat.local.json"
    config_path.write_text(json.dumps(cfg, indent=2))
    runtime_cfg = json.loads(Path(cfg["runtime_config"]).read_text())
    vision_python = Path(runtime_cfg["clothing_project"]) / ".venv/bin/python"
    subprocess.run(
        [
            str(vision_python),
            str(PROJECT / "scripts/smoke_chat.py"),
            "--config",
            str(config_path),
            "--repeats",
            str(repeats),
        ],
        cwd=PROJECT,
        check=True,
    )
    report = PROJECT / "outputs/chat_http/report.json"
    data = json.loads(report.read_text())
    if data["ready"]["narrator"]["device"] != "cuda":
        raise RuntimeError("GPU acceptance cannot contain a CPU narrator")
    with zipfile.ZipFile(output / "gpu_sonuclari.zip", "w", zipfile.ZIP_DEFLATED) as package:
        package.write(output / "gpu.txt", "gpu.txt")
        package.write(benchmark, "qwen_comparison.json")
        package.write(report, "real_http.json")
        package.write(PROJECT / "outputs/chat_http/openapi.json", "openapi.json")
    print("Share this report package (no service key):", output / "gpu_sonuclari.zip")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--repeats", type=int, default=3)
    args = p.parse_args()
    if args.repeats < 1:
        p.error("repeats must be positive")
    main(args.repeats)
