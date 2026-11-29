"""Numerical equivalence and fail-closed artifact checks, without a GPU requirement."""

import importlib.util
import json
from pathlib import Path

import pytest

from gardirop_ai_outfits.accelerated_runtime import NumpyBackend, verified_manifest
from gardirop_ai_outfits.errors import CoreError


def test_unverified_accelerators_are_rejected_before_runtime_import(tmp_path):
    p = tmp_path / "manifest.json"
    p.write_text(json.dumps({"format": "outfit-accelerators-v1", "status": "EXPORTED_NOT_TESTED"}))
    with pytest.raises(CoreError) as exc:
        verified_manifest(p)
    assert exc.value.code == "ACCELERATOR_UNVERIFIED"


def test_modified_onnx_is_rejected_before_runtime_import(tmp_path):
    artifact = tmp_path / "model.onnx"
    artifact.write_bytes(b"changed")
    p = tmp_path / "manifest.json"
    p.write_text(
        json.dumps(
            {
                "format": "outfit-accelerators-v1",
                "status": "ONNX_CPU_PARITY_PASSED",
                "models": {"marqo": {"onnx": str(artifact), "sha256": "0" * 64}},
            }
        )
    )
    with pytest.raises(CoreError) as exc:
        NumpyBackend(p, "marqo", "onnx_cpu")
    assert exc.value.code == "ACCELERATOR_HASH_MISMATCH"


def test_unknown_backend_cannot_fall_back_to_cpu():
    with pytest.raises(ValueError, match="Unknown accelerator"):
        NumpyBackend("not-read", "marqo", "auto")


def test_export_attention_matches_real_native_inference_for_variable_lengths():
    # Keep the model-independent core process free of neural imports.
    import subprocess
    import sys
    import textwrap

    if importlib.util.find_spec("torch") is None:
        pytest.skip("Numerical adapter check requires the model interpreter")
    root = Path(__file__).resolve().parents[1]
    code = textwrap.dedent("""
        import sys
        from pathlib import Path
        root=Path(sys.argv[1]);sys.path[:0]=[str(root/'src'),str(root/'scripts')]
        import numpy as np
        import torch
        from gardirop_ai_outfits.native_text_model import NativeText
        from onnx_native_model import ExportableNative
        torch.set_num_threads(4)
        torch.manual_seed(14)
        model=NativeText().eval();export=ExportableNative(model).eval()
        for batch,items in [(1,1),(1,3),(4,5),(8,7)]:
            args=[torch.randn(batch,items,512),torch.randn(batch,items,512),torch.randn(batch,512)]
            with torch.inference_mode():
                expected=model(*args).numpy();actual=export(*args).numpy()
            assert np.allclose(expected,actual,atol=1e-6,rtol=1e-5)
    """)
    subprocess.run([sys.executable, "-c", code, str(root)], check=True, timeout=60)
