"""Validation can reuse the search's private snapshot without mutating it or changing constraints."""

import copy
from itertools import combinations

from gardirop_ai_outfits.demo import build_harness, fixture
from gardirop_ai_outfits.errors import CoreError
from gardirop_ai_outfits.rag import _validate_items, validate_outfit


def test_private_snapshot_validation_matches_public_validation_and_does_not_mutate():
    from pathlib import Path

    cat, _ = fixture()
    h = build_harness(Path(__file__).resolve().parents[1])
    ctx = h.create_session("validation")
    items = cat.items
    before = copy.deepcopy(items)
    rows = [list(ids) for ids in combinations(cat.row_ids, 3)]
    rows += [[cat.row_ids[0], cat.row_ids[0]], ["missing"], []]
    for row in rows:
        outcomes = []
        for operation in [
            lambda row=row: validate_outfit(row, ctx, cat, h.config),
            lambda row=row: _validate_items(row, ctx, items, h.config),
        ]:
            try:
                operation()
                outcomes.append("VALID")
            except CoreError as exc:
                outcomes.append(exc.code)
        assert outcomes[0] == outcomes[1]
    assert items == before
    items[cat.row_ids[0]].colors.append("red")
    assert cat.items == before  # Search snapshot remains isolated from the catalog.


def test_candidate_search_matches_previous_defensive_copy_path(monkeypatch):
    from pathlib import Path

    from gardirop_ai_outfits import rag
    from gardirop_ai_outfits.contracts import TurnRequest

    root = Path(__file__).resolve().parents[1]
    catalog, queries = fixture()

    def retrieve():
        h = build_harness(root)
        ctx = h.create_session("parity")
        result = h.handle(
            TurnRequest(
                owner_id="parity",
                session_id=ctx.session_id,
                expected_revision=0,
                request_id="first",
                action="CREATE_OUTFIT",
            ),
            catalog,
            queries,
        )
        return [c.model_dump(exclude={"id"}) for c in result.candidates]

    optimized = retrieve()
    original = rag._validate_items

    def copied(ids, context, items, config):
        return original(
            ids, context, {i: items[i].model_copy(deep=True) for i in ids if i in items}, config
        )

    monkeypatch.setattr(rag, "_validate_items", copied)
    assert retrieve() == optimized
