"""Prepare the pinned Qwen model in a separate environment; never upgrade vision packages."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024**2), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(url, path, large=False):
    subprocess.run(
        [
            "curl",
            "--fail",
            "--location",
            "--silent",
            "--show-error",
            "--connect-timeout",
            "12",
            "--max-time",
            "1800" if large else "90",
            "--retry",
            "2",
            "--retry-delay",
            "2",
            "--output",
            str(path),
            url,
        ],
        check=True,
    )


def main(project, torch_python, offline=False):
    project, torch_python = Path(project).resolve(), Path(os.path.abspath(torch_python))
    settings = json.loads((project / "configs/narrator.json").read_text())
    runtime = project / ".runtime/qwen35"
    model = runtime / "model"
    model.mkdir(parents=True, exist_ok=True)
    proof_path = runtime / "model_manifest.json"
    repo, revision = settings["repo_id"], settings["revision"]
    if (
        repo != "Qwen/Qwen3.5-0.8B"
        or len(revision) != 40
        or any(c not in "0123456789abcdef" for c in revision)
    ):
        raise ValueError("Only the pinned official repository is supported")
    if offline:
        proof = json.loads(proof_path.read_text())
        if proof["repo_id"] != repo or proof["revision"] != revision:
            raise ValueError("Pinned manifest mismatch")
        for name, info in proof["files"].items():
            if Path(name).name != name or sha256(model / name) != info["sha256"]:
                raise ValueError("Model file verification failed")
    else:
        metadata = runtime / "hub_metadata.json"
        fetch(f"https://huggingface.co/api/models/{repo}/revision/{revision}?blobs=true", metadata)
        info = json.loads(metadata.read_text())
        if info["sha"] != revision:
            raise ValueError("Hub revision mismatch")
        files = {}
        for item in info["siblings"]:
            name = item["rfilename"]
            if not (
                name.endswith((".json", ".jinja", ".safetensors"))
                or name in {"LICENSE", "merges.txt"}
            ):
                continue
            if name == "video_preprocessor_config.json":
                continue
            if Path(name).name != name:
                raise ValueError("Unexpected repository path")
            target = model / name
            expected = (item.get("lfs") or {}).get("sha256")
            cached = target.exists() and expected and sha256(target) == expected
            if not cached:
                part = target.with_name(name + ".part")
                print("İndiriliyor:", name, flush=True)
                fetch(
                    f"https://huggingface.co/{repo}/resolve/{revision}/{name}",
                    part,
                    name.endswith(".safetensors"),
                )
                actual = sha256(part)
                if expected and actual != expected:
                    raise ValueError("Published SHA256 mismatch: " + name)
                if item.get("size") and part.stat().st_size != item["size"]:
                    raise ValueError("File length mismatch: " + name)
                if item.get("blobId") and not expected:
                    data = part.read_bytes()
                    git_hash = hashlib.sha1(
                        b"blob " + str(len(data)).encode() + b"\0" + data
                    ).hexdigest()
                    if git_hash != item["blobId"]:
                        raise ValueError("Git blob mismatch: " + name)
                part.replace(target)
            files[name] = {
                "sha256": sha256(target),
                "published_lfs_sha256": expected,
                "bytes": target.stat().st_size,
            }
        proof_path.write_text(
            json.dumps(
                dict(repo_id=repo, revision=revision, files=files, trust_remote_code=False),
                indent=2,
            )
            + "\n"
        )
    # The new environment reuses the existing Torch installation read-only via .pth.
    # Transformers and its changed dependencies are installed only in this new environment.
    code = "import json,sys,torch;print(json.dumps({'python':sys.executable,'site':str(__import__('pathlib').Path(torch.__file__).parent.parent),'torch':torch.__version__}))"
    base = json.loads(subprocess.check_output([str(torch_python), "-c", code], text=True))
    env_dir = runtime / "env"
    env = dict(os.environ, UV_CACHE_DIR=str(runtime / "uv_cache"), UV_PYTHON_DOWNLOADS="never")
    if not (env_dir / "bin/python").exists():
        if offline:
            raise ValueError("Offline verification requires a previously prepared environment")
        subprocess.run(
            ["uv", "venv", "--python", base["python"], str(env_dir)], check=True, env=env
        )
    python = env_dir / "bin/python"
    site = Path(
        subprocess.check_output(
            [str(python), "-c", 'import sysconfig;print(sysconfig.get_path("purelib"))'], text=True
        ).strip()
    )
    (site / "vision_torch_runtime.pth").write_text(base["site"] + "\n")
    if not offline:
        subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "--python",
                str(python),
                "--requirements",
                str(project / "configs/narrator_runtime.lock"),
            ],
            check=True,
            env=env,
        )
    weight = json.loads(proof_path.read_text())["files"][
        "model.safetensors-00001-of-00001.safetensors"
    ]
    if weight["sha256"] != settings["weight_sha256"]:
        raise ValueError("Pinned model weight SHA256 mismatch")
    version = subprocess.check_output(
        [str(python), "-c", "import transformers;print(transformers.__version__)"], text=True
    ).strip()
    if version != settings["transformers_version"]:
        raise ValueError("Unexpected narrator Transformers version")
    local = dict(
        settings,
        runtime_python=str(python),
        model_dir=str(model),
        manifest_path=str(proof_path),
        log_path=str(project / "outputs/narrator/worker.log"),
    )
    destination = project / "configs/narrator.local.json"
    destination.write_text(json.dumps(local, ensure_ascii=False, indent=2) + "\n")
    demo_path = project / "configs/narration_demo.local.json"
    base_demo = project / "configs/outfit_demo.local.json"
    if not demo_path.exists() and base_demo.exists():
        demo = json.loads(base_demo.read_text())
        demo["output"] = str(project / "outputs/narration_demo")
        demo["cases"][0]["weather"] = dict(
            temperature_c=2.0,
            thermal_context="cold",
            condition="Sivas; 2 Aralık; bulutlu; kar ihtimali %20; en yüksek 2°C, en düşük -2°C.",
        )
        demo_path.write_text(json.dumps(demo, ensure_ascii=False, indent=2) + "\n")
    (runtime / "runtime_provenance.json").write_text(
        json.dumps(
            dict(
                shared_torch=base,
                narrator_transformers=version,
                vision_environment_modified=False,
            ),
            indent=2,
        )
        + "\n"
    )
    print("Qwen hazırlandı ve dosyalar doğrulandı:", destination)
    print("GPU/bellek ve hız optimizasyonu uygulanmadı. Sonraki komut: make demo-narration")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--torch-python", type=Path)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    try:
        main(
            args.project,
            args.torch_python or args.project.parent / "clothing_pipeline/.venv/bin/python",
            args.offline,
        )
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print("Hazırlık tamamlanamadı:", str(exc), file=sys.stderr)
        raise SystemExit(1) from exc
