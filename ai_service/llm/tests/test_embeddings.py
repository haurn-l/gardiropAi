import json

import numpy as np
import pytest

from gardirop_ai_outfits.demo import fixture
from gardirop_ai_outfits.embeddings import Catalog, EncoderSpec, retrieval_from_pair, unit
from gardirop_ai_outfits.errors import CoreError
from gardirop_ai_outfits.io import load_catalog, load_queries


@pytest.mark.parametrize(
    "bad", [np.zeros(768), np.ones(767), np.full(768, np.nan), np.full(768, np.inf)]
)
def test_invalid_query_rejected(bad):
    with pytest.raises(CoreError, match="Zero|finite"):
        unit(bad)


def test_pair_retrieval_preserves_permanent_1536():
    rng = np.random.default_rng(5)
    front, back = unit(rng.normal(size=768)), unit(rng.normal(size=768))
    fused = np.concatenate([front, back]) / np.sqrt(2)
    original = fused.copy()
    np.testing.assert_allclose(retrieval_from_pair(fused), unit(front + back), atol=1e-7)
    np.testing.assert_array_equal(fused, original)


@pytest.mark.parametrize("bad", [np.ones(1536), np.zeros(1536), np.ones(768)])
def test_bad_fusion_rejected(bad):
    with pytest.raises(CoreError, match="fusion|halves|finite|concat"):
        retrieval_from_pair(bad)


def test_row_alignment_roundtrip_and_catalog_immutability(tmp_path):
    cat, query = fixture()
    # Deliberately permute row order. Scores must still follow explicit IDs.
    ids = list(reversed(cat.row_ids))
    vectors = np.stack([cat._vectors[cat._row[i]] for i in ids])
    metadata = {
        "items": [i.model_dump() for i in cat.items.values()],
        "row_ids": ids,
        "revision": cat.revision,
        "encoder": cat.encoder.__dict__,
    }
    path, vecpath = tmp_path / "catalog.json", tmp_path / "catalog.npz"
    path.write_text(json.dumps(metadata))
    np.savez(vecpath, vectors=vectors)
    loaded = load_catalog(path, vecpath)
    assert loaded.scores(query.vectors["upper"], query.encoder) == pytest.approx(
        cat.scores(query.vectors["upper"], query.encoder), abs=2e-7
    )
    exposed = loaded.items
    exposed[ids[0]].title = "mutated outside"
    assert loaded.items[ids[0]].title != "mutated outside"
    vectors[:] = 0
    assert loaded.scores(query.vectors["upper"], query.encoder)["upper_0"] > 0.9


def test_duplicate_or_extra_ids_rejected():
    cat, _ = fixture()
    with pytest.raises(CoreError, match="IDs"):
        Catalog(
            list(cat.items.values()),
            [cat.row_ids[0]] * len(cat.row_ids),
            cat._vectors,
            cat.revision,
            cat.encoder,
        )


def test_encoder_mismatch_rejected():
    cat, queries = fixture()
    with pytest.raises(CoreError, match="versions differ"):
        cat.scores(queries.vectors["upper"], EncoderSpec(revision="other-weights"))


def test_query_loader_and_pickle_rejection(tmp_path):
    _, queries = fixture()
    path, arrpath = tmp_path / "queries.json", tmp_path / "queries.npz"
    roles = list(queries.vectors)
    path.write_text(json.dumps({"encoder": queries.encoder.__dict__, "roles": roles}))
    np.savez(arrpath, vectors=np.stack([queries.vectors[r] for r in roles]))
    assert load_queries(path, arrpath).fingerprint() == queries.fingerprint()
    np.savez(arrpath, vectors=np.array([object()], dtype=object))
    with pytest.raises(ValueError, match="Object arrays"):
        load_queries(path, arrpath)
