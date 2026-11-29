"""Pinned FLA overlay; never pip-install into the working narrator or vision environment."""

import hashlib
import json
import os
import subprocess
import urllib.request
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
WHEEL_SHA = "b0708b70e0b119cd58a0a5146ea56cb175cef6ed969d8ac60267e3e077ce3ebd"


def main():
    cfg = json.loads((PROJECT / "configs/narrator_http.local.json").read_text())
    base_python = Path(cfg["runtime_python"])
    root = PROJECT / ".runtime/qwen35_fla06"
    root.mkdir(parents=True, exist_ok=True)
    os.environ["UV_CACHE_DIR"] = str(root / "uv_cache")
    wheel = root / "fla_core-0.6.0-py3-none-any.whl"
    if not wheel.exists() or hashlib.sha256(wheel.read_bytes()).hexdigest() != WHEEL_SHA:
        with urllib.request.urlopen("https://pypi.org/pypi/fla-core/0.6.0/json", timeout=30) as r:
            metadata = json.load(r)
        info = next(i for i in metadata["urls"] if i["filename"] == wheel.name)
        if info["digests"]["sha256"] != WHEEL_SHA:
            raise ValueError("Published FLA wheel changed")
        with urllib.request.urlopen(info["url"], timeout=60) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != WHEEL_SHA:
            raise ValueError("FLA download hash mismatch")
        wheel.write_bytes(data)
    env = root / "env"
    if not (env / "bin/python").exists():
        subprocess.run(["uv", "venv", "--python", str(base_python), str(env)], check=True)
    python = env / "bin/python"
    probe = subprocess.check_output(
        [
            str(base_python),
            "-c",
            "import json,sysconfig,torch; print(json.dumps({'site':sysconfig.get_paths()['purelib'], 'torch':torch.__version__}))",
        ],
        text=True,
    )
    base = json.loads(probe)
    site = Path(
        subprocess.check_output(
            [str(python), "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
            text=True,
        ).strip()
    )
    # addsitedir also processes the existing narrator's read-only Torch .pth.
    (site / "resident_models.pth").write_text(
        "import site; site.addsitedir(" + repr(base["site"]) + ")\n"
    )
    subprocess.run(
        ["uv", "pip", "install", "--python", str(python), "--no-deps", str(wheel)], check=True
    )
    subprocess.run(
        [
            str(python),
            "-c",
            "import torch,transformers,einops,triton; from importlib.metadata import version; "
            "assert transformers.__version__=='5.24.1'; assert version('fla-core')=='0.6.0'; "
            "from fla.ops.gated_delta_rule import chunk_gated_delta_rule; "
            "from fla.modules.causal_conv1d import causal_conv1d; print('Isolated FLA imports passed; GPU execution not yet verified')",
        ],
        check=True,
    )
    (root / "environment.json").write_text(
        json.dumps(
            {
                "flaCore": "0.6.0",
                "wheelSha256": WHEEL_SHA,
                "base": base,
                "runtimePython": str(python),
                "gpuExecutionVerified": False,
            },
            indent=2,
        )
    )
    print("Experimental interpreter:", python)
    print("Working service config was not changed. Next: make optimize-report")


if __name__ == "__main__":
    main()
