"""Application-level acceptance tests; score ordering cannot repair invalid outfits."""

from pathlib import Path

import numpy as np
import pytest

from gardirop_ai_outfits.contracts import (
    Attributes,
    Candidate,
    Context,
    Goal,
    Item,
    RagConfig,
    TurnRequest,
    Weather,
)
from gardirop_ai_outfits.demo import build_harness
from gardirop_ai_outfits.embeddings import Catalog, EncoderSpec, Queries
from gardirop_ai_outfits.errors import CoreError
from gardirop_ai_outfits.rag import validate_outfit
from gardirop_ai_outfits.text_outfit import select_outfit

ROOT = Path(__file__).resolve().parents[1]


def wardrobe(with_belt=True, with_watch=True):
    rows = [
        Item(id="u", role="upper", title="test upper", metadata_source="test"),
        Item(
            id="pants", role="lower", title="test pants", subtype="Pantolon", metadata_source="test"
        ),
        Item(id="jeans", role="lower", title="test jeans", subtype="Jean", metadata_source="test"),
        Item(
            id="shorts", role="lower", title="test shorts", subtype="Şort", metadata_source="test"
        ),
        Item(id="shoes", role="shoes", title="test shoes", metadata_source="test"),
        Item(
            id="blazer",
            role="outer",
            title="high cosine light outer",
            subtype="Blazer",
            attributes=Attributes(thermal_weight="light"),
            metadata_source="test",
        ),
        Item(
            id="coat",
            role="outer",
            title="low cosine heavy coat",
            subtype="Kaban",
            attributes=Attributes(thermal_weight="heavy"),
            metadata_source="test",
        ),
        Item(
            id="cap",
            role="accessory",
            title="cap",
            accessory_type="hat",
            attributes=Attributes(headwear_style="baseball_cap"),
            metadata_source="test",
        ),
        Item(
            id="flat",
            role="accessory",
            title="flat",
            accessory_type="hat",
            attributes=Attributes(headwear_style="flat_cap"),
            metadata_source="test",
        ),
        Item(
            id="unknown_hat",
            role="accessory",
            title="flat cap (untrusted title)",
            accessory_type="hat",
            metadata_source="test",
        ),
    ]
    if with_belt:
        rows += [
            Item(
                id="belt" + str(n),
                role="accessory",
                title="belt",
                accessory_type="belt",
                metadata_source="test",
            )
            for n in range(3)
        ]
    if with_watch:
        rows += [
            Item(
                id="watch",
                role="accessory",
                title="watch",
                accessory_type="watch",
                metadata_source="test",
            )
        ]
    q = np.zeros(768, dtype=np.float32)
    q[0] = 1
    vectors = []
    for i in rows:
        cosine = 0.01 if i.id in {"coat", "watch"} else 0.99
        v = np.zeros(768, dtype=np.float32)
        v[:2] = [cosine, np.sqrt(1 - cosine**2)]
        vectors.append(v)
    spec = EncoderSpec(revision="synthetic-app-policy-test")
    cat = Catalog(rows, [i.id for i in rows], np.stack(vectors), "test", spec)
    return cat, Queries({r: q for r in ["upper", "lower", "outer", "shoes", "accessory"]}, spec)


def context(smart=False, cold=False):
    return Context(
        owner_id="a",
        session_id="a",
        knowledge_version="a",
        goal=Goal(style_goals=["polished"] if smart else []),
        weather=Weather(temperature_c=6.0 if cold else 18.0),
    )


@pytest.mark.parametrize("lower", ["pants", "jeans"])
def test_trousers_and_jeans_need_belt_but_shorts_do_not(lower):
    cat, _ = wardrobe()
    c = context()
    with pytest.raises(CoreError, match="TROUSERS_REQUIRE_BELT"):
        validate_outfit(["u", lower, "shoes"], c, cat, RagConfig())
    validate_outfit(["u", lower, "shoes", "belt0"], c, cat, RagConfig())
    validate_outfit(["u", "shorts", "shoes"], c, cat, RagConfig())


def test_smart_watch_and_known_hat_rules():
    cat, _ = wardrobe()
    c = context(smart=True)
    with pytest.raises(CoreError, match="SMART_OUTFIT_REQUIRES_WATCH"):
        validate_outfit(["u", "pants", "shoes", "belt0"], c, cat, RagConfig())
    for hat in ["cap", "unknown_hat"]:
        with pytest.raises(CoreError):
            validate_outfit(["u", "pants", "shoes", "belt0", "watch", hat], c, cat, RagConfig())
    for extra in [[], ["flat"]]:
        validate_outfit(["u", "pants", "shoes", "belt0", "watch"] + extra, c, cat, RagConfig())
    validate_outfit(["u", "pants", "shoes", "belt0", "cap"], context(), cat, RagConfig())


@pytest.mark.parametrize("mode", ["beam", "exact", "baseline"])
def test_required_families_survive_retrieval_and_pruning(mode):
    cat, q = wardrobe()
    config = RagConfig(
        mode="baseline" if mode == "baseline" else "graph",
        top_per_role=1,
        max_role_pool=2,
        graph_neighbors=0,
        exact_search_limit=0 if mode == "beam" else 10000,
        decision_provider="text-conditioned-outfit",
    )
    h = build_harness(ROOT, config=config)
    c = h.create_session("test")
    result = h.handle(
        TurnRequest(
            owner_id="test",
            session_id=c.session_id,
            request_id="a",
            expected_revision=0,
            action="CREATE_OUTFIT",
            user_text="Toplantım var. Şık olsun.",
            weather=Weather(temperature_c=6.0, thermal_context="cold"),
        ),
        cat,
        q,
    )
    assert result.candidates
    for candidate in result.candidates:
        ids = set(candidate.item_ids)
        assert {"coat", "watch", "belt0"} <= ids
        assert not ids & {"cap", "unknown_hat", "blazer"}
    assert result.packet.candidate_ids == [c.id for c in result.candidates]


@pytest.mark.parametrize("belt,watch", [(False, True), (True, False)])
def test_missing_required_accessory_never_silently_relaxes(belt, watch):
    cat, q = wardrobe(belt, watch)
    h = build_harness(ROOT)
    c = h.create_session("test")
    result = h.handle(
        TurnRequest(
            owner_id="test",
            session_id=c.session_id,
            request_id="a",
            expected_revision=0,
            action="CREATE_OUTFIT",
            user_text="Toplantım var.",
            add_excluded_ids=["shorts"],
        ),
        cat,
        q,
    )
    assert not result.candidates and result.status == "NO_OUTFIT"


def test_scorer_cannot_select_invalid_outfit_and_ties_are_order_invariant():
    cat, _ = wardrobe()
    c = context(smart=True)
    cfg = RagConfig()
    a = Candidate(id="A", item_ids=["u", "pants", "shoes", "belt0", "watch"], retrieval_score=0.0)
    b = Candidate(id="B", item_ids=["u", "jeans", "shoes", "belt0", "watch"], retrieval_score=0.0)
    for candidates in [[a, b], [b, a]]:
        selected = select_outfit(
            candidates, c, cat, cfg, lambda rows: np.ones(len(rows)), "model-sha", "query-sha"
        )
        assert selected.candidate_id == "A"
    invalid = Candidate(id="bad", item_ids=["u", "pants", "shoes"], retrieval_score=0.0)
    with pytest.raises(CoreError):
        select_outfit(
            [invalid],
            c,
            cat,
            cfg,
            lambda _: pytest.fail("Invalid outfit reached scorer"),
            "model-sha",
            "query-sha",
        )
    with pytest.raises(CoreError, match="finite"):
        select_outfit([a], c, cat, cfg, lambda _: np.array([np.nan]), "model-sha", "query-sha")
