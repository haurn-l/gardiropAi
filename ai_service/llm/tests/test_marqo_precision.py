"""Reproduce the Linear projection FP16 regression without requiring a CUDA device."""

import copy

import pytest


def test_marqo_linear_projection_fp16_forward_and_fp32_norms():
    torch = pytest.importorskip("torch")
    pytest.importorskip("open_clip")
    from open_clip.model import _build_text_tower
    from open_clip.transformer import LayerNormFp32

    from gardirop_ai_outfits.query_runtime import prepare_text_precision

    torch.manual_seed(12)
    model = _build_text_tower(
        16,
        dict(
            context_length=8,
            vocab_size=64,
            width=32,
            heads=4,
            layers=1,
            proj_bias=True,
            pool_type="last",
            no_causal_mask=True,
        ),
        cast_dtype=torch.float16,
    ).eval()
    assert isinstance(model.text_projection, torch.nn.Linear)
    tokens = torch.tensor([[1, 2, 3, 0, 0, 0, 0, 0], [4, 5, 6, 7, 0, 0, 0, 0]])
    with torch.inference_mode():
        expected = model(tokens).float()
        converted = prepare_text_precision(copy.deepcopy(model), "cpu", "fp16")
        actual = converted(tokens).float()
    assert converted.text_projection.weight.dtype == torch.float16
    assert converted.token_embedding.weight.dtype == torch.float16
    norms = [n for n in converted.modules() if isinstance(n, LayerNormFp32)]
    assert norms and all(n.weight.dtype == torch.float32 for n in norms)
    assert actual.shape == expected.shape == (2, 16)
    assert torch.isfinite(actual).all()
    assert torch.nn.functional.cosine_similarity(actual, expected).min() > 0.9999
