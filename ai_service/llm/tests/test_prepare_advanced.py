"""Preparation must not create a self-referential environment after Q4 activation."""

import runpy
from pathlib import Path

import pytest


def test_original_conversion_runtime_cannot_be_destination(monkeypatch, tmp_path):
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    validate = runpy.run_path(str(scripts / "prepare_advanced_backends.py"))[
        "validate_conversion_environment"
    ]
    destination = tmp_path / "llama/env"
    with pytest.raises(ValueError, match="original HF"):
        validate({"runtime_python": str(destination / "bin/python")}, destination)
    with pytest.raises(ValueError, match="original HF"):
        validate(
            {"runtime_python": str(tmp_path / "hf/env/bin/python"), "backend": "llama_cpp"},
            destination,
        )
    validate({"runtime_python": str(tmp_path / "hf/env/bin/python")}, destination)
