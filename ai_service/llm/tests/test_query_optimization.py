"""Cache safety and query freshness: repeatability cannot reuse stale context evidence."""

import numpy as np
import pytest

from gardirop_ai_outfits.knowledge import _normalize_cached, _normalize_raw, normalize
from gardirop_ai_outfits.query_runtime import VectorCache


def test_vector_cache_is_bounded_lru_and_copy_safe():
    cache = VectorCache(2)
    a = np.array([1.0, 2.0])
    cache.put("a", a)
    a[:] = 0
    cache.put("b", [3.0, 4.0])
    copy = cache.get("a")
    copy[:] = 9
    assert cache.get("a").tolist() == [1.0, 2.0]
    cache.put("c", [5.0, 6.0])
    assert cache.get("b") is None
    cache.clear()
    assert cache.get("a") is None


def test_cache_disabled_and_invalid_capacity():
    cache = VectorCache(0)
    cache.put("x", [1])
    assert cache.get("x") is None
    for capacity in [-1, 1025, "128"]:
        with pytest.raises(ValueError):
            VectorCache(capacity)


def test_normalization_preserves_unicode_semantics_without_retaining_long_text():
    _normalize_cached.cache_clear()
    for text in ["Şık İŞ, ılık", "e\u0301cru", "BORDo / Blue", "", "ıİß"]:
        assert normalize(text) == _normalize_raw(text)
        assert normalize(text) == _normalize_raw(text)
    before = _normalize_cached.cache_info()
    normalize("kullanıcı " * 1000)
    assert _normalize_cached.cache_info() == before
    assert before.hits == 5


def test_resident_encode_cache_keeps_fingerprint_fresh_and_invalidates_changed_query():
    # HTTP model dependencies remain optional in the lightweight core environment.
    pytest.importorskip("fastapi")
    from gardirop_ai_outfits.contracts import Context
    from gardirop_ai_outfits.embeddings import EncoderSpec
    from gardirop_ai_outfits.service_runtime import ResidentModels

    class Tokenizer:
        def encode(self, prompt):
            return [1, 2]

    class Marqo:
        precision = "fp32"
        calls = 0

        def text_runner(self, prompts, directory):
            self.calls += 1
            return np.ones((len(prompts), 768), dtype=np.float32)

    model = ResidentModels.__new__(ResidentModels)
    model.marqo, model.tokenizer = Marqo(), Tokenizer()
    model.revision, model.tokenizer_dir = "pinned", None
    model.query_cache = VectorCache(2)
    context = Context(owner_id="one", session_id="one", knowledge_version="v1")
    encoder = EncoderSpec(revision="pinned")
    first = model.encode(context, encoder)
    second = model.encode(context, encoder)
    assert model.last_query["cacheHit"] and model.marqo.calls == 1
    assert first.context_fingerprint == second.context_fingerprint
    first.vectors["upper"][:] = 0
    assert np.linalg.norm(model.encode(context, encoder).vectors["upper"]) == pytest.approx(1)
    context.weather.temperature_c = -2
    context.goal.occasion = "dinner"
    changed = model.encode(context, encoder)
    assert changed.context_fingerprint != second.context_fingerprint
    assert model.marqo.calls == 2
    from gardirop_ai_outfits.errors import CoreError

    with pytest.raises(CoreError) as error:
        model.encode(context, EncoderSpec(revision="other"))
    assert error.value.code == "ENCODER_MISMATCH"
