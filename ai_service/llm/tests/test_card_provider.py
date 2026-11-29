"""Local cache integrity and aggregation tests. No real neural model is loaded."""

import hashlib
import json

import numpy as np
import pytest
from conftest import ROOT

from gardirop_ai_outfits.embeddings import digest
from gardirop_ai_outfits.errors import CoreError
from gardirop_ai_outfits.knowledge import KnowledgeBase
from gardirop_ai_outfits.providers import LocalE5Provider


def prepared_fixture(tmp_path):
    cards = KnowledgeBase(ROOT / "knowledge").cards
    folder = tmp_path / "synthetic-cache"
    (folder / "model").mkdir(parents=True)
    (folder / "model/config.json").write_text("{}")
    (folder / "model/model.safetensors").write_bytes(b"NOT_A_REAL_MODEL_TEST_ONLY")
    ids = [c.id for c in cards] + ["F01"]
    rows = np.zeros((len(ids), 384), dtype=np.float32)
    rows[:, 0] = 1
    rows[-1] = 0
    rows[-1, 1] = 1
    np.savez(folder / "chunks.npz", vectors=rows)
    (folder / "chunks.json").write_text("[]")
    manifest = {
        "model_id": "intfloat/multilingual-e5-small",
        "revision": "0" * 40,
        "card_fingerprint": digest({c.id: c.approved_content_sha256 for c in cards}),
        "chunk_card_ids": ids,
        "files": {
            p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*")
            if p.is_file()
        },
    }
    (folder / "manifest.json").write_text(json.dumps(manifest))
    return folder, cards


def test_chunks_use_max_not_sum_and_query_cache_is_bounded(tmp_path):
    folder, cards = prepared_fixture(tmp_path)
    provider = LocalE5Provider(folder, cards)
    provider._encode_query = lambda query: np.eye(1, 384, dtype=np.float32)[0]
    scores = provider.score(cards, "synthetic")
    assert scores.scores["F01"] == scores.scores["F02"] == 1
    for number in range(40):
        provider.score(cards, f"query{number}")
    assert len(provider._queries) == 32
    assert not provider.rows.flags.writeable


def test_cache_tampering_is_rejected_without_model_import(tmp_path):
    folder, cards = prepared_fixture(tmp_path)
    (folder / "chunks.npz").write_bytes(b"tampered")
    with pytest.raises(CoreError, match="checksum"):
        LocalE5Provider(folder, cards)


def test_provider_refuses_unknown_card_snapshot(tmp_path):
    folder, cards = prepared_fixture(tmp_path)
    cards[0].approved_content_sha256 = "changed"
    with pytest.raises(CoreError, match="hashes"):
        LocalE5Provider(folder, cards)
