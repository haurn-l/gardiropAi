"""Reproducible source-pinned CUDA llama binding and GGUF conversion; existing envs are read-only."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import urllib.request
from pathlib import Path

from narrator_worker import load_config

PROJECT = Path(__file__).resolve().parents[1]
SOURCE_SHA = "0570c9736b5e2a239b651da18687238eeba7fc2369dcdfd8cbb009dc1321e23f"


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(command, env=None):
    print("Preparing:", str(command[0]), flush=True)
    subprocess.run([str(x) for x in command], check=True, env=env, cwd=PROJECT)


def validate_conversion_environment(cfg, destination):
    source = Path(cfg["runtime_python"]).parent.parent.resolve()
    if (
        cfg.get("backend", "transformers") != "transformers"
        or source == Path(destination).resolve()
    ):
        raise ValueError(
            "Conversion requires the original HF runtime, not the destination llama environment"
        )


def main(with_accelerators=False):
    # Conversion must reuse the original HF environment, never the active GGUF worker itself.
    cfg, model = load_config(PROJECT / "configs/narrator.local.json")
    validate_conversion_environment(cfg, PROJECT / ".runtime/llama_cpp_q4/env")
    root = PROJECT / ".runtime/llama_cpp_q4"
    root.mkdir(parents=True, exist_ok=True)
    env = dict(
        os.environ,
        UV_CACHE_DIR=str(root / "uv_cache"),
        USE_TF="0",
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
    )
    archive = root / "llama_cpp_python-0.3.38.tar.gz"
    if not archive.exists() or sha(archive) != SOURCE_SHA:
        with urllib.request.urlopen(
            "https://pypi.org/pypi/llama-cpp-python/0.3.38/json", timeout=30
        ) as r:
            meta = json.load(r)
        item = next(x for x in meta["urls"] if x["filename"] == archive.name)
        if item["digests"]["sha256"] != SOURCE_SHA:
            raise ValueError("Source archive changed")
        with urllib.request.urlopen(item["url"], timeout=120) as r:
            archive.write_bytes(r.read())
        if sha(archive) != SOURCE_SHA:
            raise ValueError("Source SHA mismatch")
    src = root / "source/llama_cpp_python-0.3.38"
    if not src.exists():
        with tarfile.open(archive) as t:
            t.extractall(root / "source", filter="data")
    python = root / "env/bin/python"
    if not python.exists():
        run(["uv", "venv", "--python", cfg["runtime_python"], root / "env"], env)
    site = Path(
        subprocess.check_output(
            [str(python), "-c", "import sysconfig;print(sysconfig.get_paths()['purelib'])"],
            text=True,
        ).strip()
    )
    base_site = Path(
        subprocess.check_output(
            [
                cfg["runtime_python"],
                "-c",
                "import sysconfig;print(sysconfig.get_paths()['purelib'])",
            ],
            text=True,
        ).strip()
    )
    (site / "model_conversion.pth").write_text(
        "import site; site.addsitedir(" + repr(str(base_site)) + ")\n"
    )
    run(
        [
            "uv",
            "pip",
            "install",
            "--python",
            python,
            "cmake==3.31.6",
            "ninja==1.11.1.4",
            "scikit-build-core==0.11.6",
            "diskcache==5.6.3",
            "numpy==2.4.6",
            "jinja2==3.1.6",
            "typing-extensions==4.16.0",
            "sentencepiece==0.2.1",
        ],
        env,
    )
    check = subprocess.run(
        [
            str(python),
            "-c",
            "import llama_cpp; from pathlib import Path; assert llama_cpp.__version__=='0.3.38'; assert (Path(llama_cpp.__file__).parent/'lib/libggml-cuda.so').is_file()",
        ],
        capture_output=True,
    )
    build_env = dict(
        env,
        PATH=str(python.parent) + os.pathsep + os.environ["PATH"],
        CC=shutil.which("gcc-13") or "gcc",
        CXX=shutil.which("g++-13") or "g++",
        CUDACXX=shutil.which("nvcc") or "nvcc",
        CMAKE_BUILD_PARALLEL_LEVEL="4",
        CMAKE_ARGS="-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89 -DCMAKE_CUDA_HOST_COMPILER="
        + (shutil.which("g++-13") or "g++")
        + " -DLLAVA_BUILD=OFF -DLLAMA_BUILD_TOOLS=ON -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF",
    )
    if check.returncode:
        run(
            [
                "uv",
                "pip",
                "install",
                "--python",
                python,
                "--no-deps",
                "--no-build-isolation",
                "--config-setting=build-dir=" + str(root / "build"),
                src,
            ],
            build_env,
        )
    llama = src / "vendor/llama.cpp"
    cmake = python.parent / "cmake"
    quant = root / "quant_build/bin/llama-quantize"
    if not quant.exists():
        run(
            [
                cmake,
                "-S",
                llama,
                "-B",
                root / "quant_build",
                "-G",
                "Ninja",
                "-DGGML_CUDA=OFF",
                "-DLLAMA_BUILD_TOOLS=ON",
                "-DLLAMA_BUILD_TESTS=OFF",
                "-DLLAMA_BUILD_EXAMPLES=OFF",
                "-DLLAMA_BUILD_SERVER=OFF",
                "-DLLAMA_OPENSSL=OFF",
                "-DCMAKE_BUILD_TYPE=Release",
                "-DCMAKE_MAKE_PROGRAM=" + str(python.parent / "ninja"),
            ],
            env,
        )
        run([cmake, "--build", root / "quant_build", "--target", "llama-quantize", "-j", "2"], env)
    manifest_path = root / "gguf_manifest.json"
    reuse = False
    if manifest_path.exists():
        old = json.loads(manifest_path.read_text())
        reuse = (
            old.get("sourceRevision") == cfg["revision"]
            and old.get("sourceWeightSha256") == cfg["weight_sha256"]
            and all(
                Path(x["path"]).exists() and sha(x["path"]) == x["sha256"]
                for x in old["models"].values()
            )
        )
    f16 = root / "qwen35-0.8b-source-F16.gguf"
    q4 = root / "qwen35-0.8b-source-Q4_K_M.gguf"
    if not reuse:
        run(
            [
                python,
                llama / "convert_hf_to_gguf.py",
                model,
                "--no-mtp",
                "--outtype",
                "f16",
                "--outfile",
                f16,
            ],
            env,
        )
        run([quant, f16, q4, "Q4_K_M", "4"], env)
    proof = {
        "format": "qwen-source-gguf-v1",
        "sourceRepo": cfg["repo_id"],
        "sourceRevision": cfg["revision"],
        "sourceWeightSha256": cfg["weight_sha256"],
        "sourceArchiveSha256": SOURCE_SHA,
        "llamaCppPython": "0.3.38",
        "conversion": "Pinned official checkpoint, text only, no MTP; no model substitutions",
        "models": {
            k: {"path": str(p), "sha256": sha(p), "bytes": p.stat().st_size}
            for k, p in [("F16", f16), ("Q4_K_M", q4)]
        },
    }
    manifest_path.write_text(json.dumps(proof, indent=2))
    for name, path in [("F16", f16), ("Q4_K_M", q4)]:
        settings = dict(
            cfg,
            backend="llama_cpp",
            runtime_python=str(python),
            device="cuda",
            precision=name,
            quantization=name,
            gguf_path=str(path),
            gguf_sha256=proof["models"][name]["sha256"],
            gguf_manifest=str(manifest_path),
            warmup_runs=1,
            do_sample=False,
            flash_attn=True,
            log_path=str(PROJECT / "outputs/advanced_service" / (name + ".log")),
        )
        (PROJECT / "configs" / ("narrator_llama_" + name.lower() + ".local.json")).write_text(
            json.dumps(settings, indent=2)
        )
    if not with_accelerators:
        print("CUDA llama binding and verified F16/Q4 GGUF ready; active profile unchanged.")
        return
    runtime = json.loads(
        Path(cfg.get("runtime_config", PROJECT / "configs/outfit_demo.local.json")).read_text()
    )
    clothing = Path(runtime["clothing_project"])
    accelerator = PROJECT / ".runtime/onnx_trt14/env"
    if not (accelerator / "bin/python").exists():
        run(["uv", "venv", "--python", clothing / ".venv/bin/python", accelerator], env)
    accel_site = Path(
        subprocess.check_output(
            [
                str(accelerator / "bin/python"),
                "-c",
                "import sysconfig; print(sysconfig.get_paths()['purelib'])",
            ],
            text=True,
        ).strip()
    )
    bases = [
        clothing / (name + "/lib/python3.12/site-packages")
        for name in [".venv-trt", ".venv-onnx", ".venv"]
    ]
    if not all(x.is_dir() for x in bases):
        raise ValueError(
            "Existing verified vision ONNX/TensorRT environments are required for this accelerator overlay"
        )
    (accel_site / "verified_sources.pth").write_text(
        "import site; " + "; ".join("site.addsitedir(" + repr(str(x)) + ")" for x in bases) + "\n"
    )
    print(
        "CUDA binding + pinned GGUF F16/Q4_K_M ready. GPU acceptance pending; active config unchanged."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--with-accelerators",
        action="store_true",
        help="Also prepare the optional ONNX/TensorRT interpreter overlay",
    )
    args = parser.parse_args()
    main(args.with_accelerators)
