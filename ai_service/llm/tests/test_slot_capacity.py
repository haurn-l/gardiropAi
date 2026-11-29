from itertools import combinations

import numpy as np
import pytest

from gardirop_ai_outfits.capacity import accessory_capacity, accessory_choices
from gardirop_ai_outfits.contracts import Context, Goal, Item, RagConfig, TurnRequest
from gardirop_ai_outfits.demo import build_harness
from gardirop_ai_outfits.embeddings import Catalog, EncoderSpec, Queries
from gardirop_ai_outfits.errors import CoreError
from gardirop_ai_outfits.legacy_rag import validate_outfit as legacy_validate
from gardirop_ai_outfits.rag import validate_outfit


def pieces():
    rows = [
        ("u", "upper", None),
        ("u2", "upper", None),
        ("l", "lower", None),
        ("s", "shoes", None),
        ("o", "outer", None),
        ("o2", "outer", None),
        ("b1", "accessory", "belt"),
        ("b2", "accessory", "belt"),
        ("w1", "accessory", "watch"),
        ("w2", "accessory", "watch"),
        ("h", "accessory", "hat"),
        ("x", "accessory", None),
        ("y", "accessory", None),
    ]
    return {
        i: Item(id=i, title=i, role=role, accessory_type=kind, metadata_source="TEST")
        for i, role, kind in rows
    }


def data():
    items = pieces()
    vector = np.zeros(768, dtype=np.float32)
    vector[0] = 1
    encoder = EncoderSpec(revision="SYNTHETIC_SLOT_CAPACITY_TEST")
    catalog = Catalog(
        list(items.values()), list(items), np.stack([vector] * len(items)), "test", encoder
    )
    context = Context(owner_id="test", session_id="test", knowledge_version="test", goal=Goal())
    return (
        items,
        catalog,
        context,
        Queries({r: vector for r in ["upper", "lower", "outer", "shoes", "accessory"]}, encoder),
    )


@pytest.mark.parametrize("validator", [validate_outfit, legacy_validate])
def test_one_belt_watch_hat_together_is_valid(validator):
    _, catalog, context, _ = data()
    validator(["u", "l", "s", "o", "b1", "w1", "h"], context, catalog, RagConfig())


@pytest.mark.parametrize("extra", [["b1", "b2"], ["w1", "w2"], ["x", "y"], ["u2"], ["o", "o2"]])
@pytest.mark.parametrize("validator", [validate_outfit, legacy_validate])
def test_repeated_slot_rejected_at_final_validation(extra, validator):
    _, catalog, context, _ = data()
    with pytest.raises(CoreError):
        validator(["u", "l", "s"] + extra, context, catalog, RagConfig())


def test_accessory_options_match_independent_brute_force():
    items = pieces()
    free = ["b1", "b2", "w1", "w2", "h"]
    options, truncated = accessory_choices([], free, items, False, RagConfig(), 1000)
    expected = {
        tuple(sorted(c))
        for count in range(4)
        for c in combinations(free, count)
        if len({items[i].accessory_type for i in c}) == len(c)
    }
    assert {tuple(sorted(c)) for c in options} == expected
    assert not truncated
    assert ["b1", "w1", "h"] in options


def test_fixed_belt_blocks_other_belt_and_reports_actual_truncation():
    items = pieces()
    options, truncated = accessory_choices(
        ["b1"], ["b2", "w1", "w2", "h"], items, False, RagConfig(), 100
    )
    assert len(options) == 6 and not truncated
    assert all("b2" not in row for row in options)
    short, truncated = accessory_choices(
        ["b1"], ["b2", "w1", "w2", "h"], items, False, RagConfig(), 2
    )
    assert len(short) == 2 and truncated


@pytest.mark.parametrize("mode", ["graph", "baseline"])
def test_search_and_fixed_trio_obey_slots(mode):
    from pathlib import Path

    _, catalog, _, queries = data()
    harness = build_harness(
        Path(__file__).resolve().parents[1],
        config=RagConfig(mode=mode, top_per_role=8, max_role_pool=16),
    )
    ctx = harness.create_session("test")
    first = harness.handle(
        TurnRequest(
            owner_id="test",
            session_id=ctx.session_id,
            request_id="create",
            expected_revision=0,
            action="CREATE_OUTFIT",
        ),
        catalog,
        queries,
    )
    assert first.candidates
    assert all(
        accessory_capacity([catalog.items[i] for i in c.item_ids], harness.config)
        for c in first.candidates
    )
    context = first.context.model_copy(update={"locked_ids": ["b1", "w1", "h"]})
    candidates, _, _ = __import__("gardirop_ai_outfits.rag", fromlist=["retrieve"]).retrieve(
        context,
        catalog,
        queries,
        harness.store.snapshot("test", ctx.session_id).graph,
        harness.knowledge.cards,
        harness.config,
    )
    assert candidates and all({"b1", "w1", "h"} <= set(c.item_ids) for c in candidates)
    context = context.model_copy(update={"locked_ids": ["b1", "b2"]})
    with pytest.raises(CoreError) as exc:
        __import__("gardirop_ai_outfits.rag", fromlist=["retrieve"]).retrieve(
            context,
            catalog,
            queries,
            harness.store.snapshot("test", ctx.session_id).graph,
            harness.knowledge.cards,
            harness.config,
        )
    assert exc.value.code == "CONSTRAINT_CONFLICT"
