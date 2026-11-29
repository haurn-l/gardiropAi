import hashlib
import json
import runpy
from pathlib import Path

import pytest

LOADER = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/narrator_worker.py"))[
    "load_config"
]


def prepared(tmp_path):
    model = tmp_path / "model"
    model.mkdir()
    (model / "weights.bin").write_bytes(b"model proof fixture, not real model weights")
    sha = hashlib.sha256((model / "weights.bin").read_bytes()).hexdigest()
    manifest = dict(
        repo_id="Qwen/Qwen3.5-0.8B", revision="pinned-test", files={"weights.bin": {"sha256": sha}}
    )
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    config = dict(
        repo_id=manifest["repo_id"],
        revision=manifest["revision"],
        model_dir=str(model),
        manifest_path=str(tmp_path / "manifest.json"),
    )
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))
    return path, model


def test_verified_local_files_are_loadable_without_importing_model_runtime(tmp_path):
    config, model = prepared(tmp_path)
    assert LOADER(config)[1] == model


def test_tampered_model_file_is_rejected_before_neural_import(tmp_path):
    config, model = prepared(tmp_path)
    (model / "weights.bin").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="Model file changed"):
        LOADER(config)


def test_wrong_model_revision_is_rejected(tmp_path):
    config, _ = prepared(tmp_path)
    d = json.loads(config.read_text())
    d["revision"] = "different"
    config.write_text(json.dumps(d))
    with pytest.raises(ValueError, match="revision mismatch"):
        LOADER(config)
