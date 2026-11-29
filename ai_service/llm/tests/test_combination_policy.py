"""Behavioral regressions: invalid outfits must never reach a decision model."""

from pathlib import Path

import numpy as np
import pytest

from gardirop_ai_outfits.contracts import Context, Goal, GoalPatch, Item, RagConfig, TurnRequest
from gardirop_ai_outfits.demo import build_harness
from gardirop_ai_outfits.embeddings import Catalog, EncoderSpec, Queries
from gardirop_ai_outfits.errors import CoreError
from gardirop_ai_outfits.rag import validate_outfit

ROOT = Path(__file__).resolve().parents[1]


def fixture():
    rows = [
        ("u", "upper", "T-shirt"),
        ("pants", "lower", "Pantolon"),
        ("pants2", "lower", "Jean"),
        ("shorts", "lower", "Şort"),
        ("joggers", "lower", "Eşofman"),
        ("shoes", "shoes", "Spor ayakkabı"),
        ("blazer", "outer", "Blazer"),
        ("coat", "outer", "Kaban"),
        ("overcoat", "outer", "Palto"),
        ("leather", "outer", "Deri ceket"),
        ("sport", "outer", "Spor mont"),
        ("cardigan", "outer", "Hırka"),
    ]
    items = [
        Item(id=i, title=i, role=role, subtype=kind, metadata_source="TEST_EXPLICIT_FACTS")
        for i, role, kind in rows
    ]
    v = np.zeros(768, dtype=np.float32)
    v[0] = 1
    # All candidates have equal cosine relevance. Policy must settle eligibility.
    spec = EncoderSpec(revision="SYNTHETIC_POLICY_TEST")
    cat = Catalog(items, [i.id for i in items], np.stack([v] * len(items)), "test", spec)
    return cat, Queries({r: v for r in ["upper", "lower", "outer", "shoes"]}, spec)


def ctx(mode=None):
    return Context(
        owner_id="test",
        session_id="test",
        knowledge_version="test",
        goal=Goal(activity_mode=mode),
    )


@pytest.mark.parametrize(
    "subtype",
    [
        "Kot ceket",
        "Deri ceket",
        "Spor mont",
        "Palto",
        "Kaban",
        "Blazer",
        "Polar oduncu gömleği",
        "denim jacket",
        "Wool coat",
        "JACKET",
    ],
)
def test_shorts_rejected_with_each_jacket_family(subtype):
    cat, _ = fixture()
    rows = list(cat.items.values())
    rows.append(
        Item(id="outer", title="anything", role="outer", subtype=subtype, metadata_source="test")
    )
    v = np.zeros(768, dtype=np.float32)
    v[0] = 1
    cat = Catalog(rows, [i.id for i in rows], np.stack([v] * len(rows)), "test", cat.encoder)
    with pytest.raises(CoreError, match="SHORTS_WITH_JACKET_OR_COAT"):
        validate_outfit(
            ["u", "shorts", "shoes", "outer"],
            ctx("relaxed"),
            cat,
            RagConfig(
                enforce_styling_completion=False,
            ),
        )


@pytest.mark.parametrize("outer", ["blazer", "coat", "overcoat"])
def test_sport_context_cannot_override_sweatpants_tailored_outer_ban(outer):
    cat, _ = fixture()
    with pytest.raises(CoreError, match="SWEATPANTS_WITH_TAILORED_OUTER"):
        validate_outfit(
            ["u", "joggers", "shoes", outer],
            ctx("sport"),
            cat,
            RagConfig(
                enforce_styling_completion=False,
            ),
        )


def test_positive_cases_and_unknown_context():
    cat, _ = fixture()
    cfg = RagConfig(
        enforce_styling_completion=False,
    )
    validate_outfit(["u", "shorts", "shoes"], ctx(), cat, cfg)
    # The explicit jacket ban does not silently become a ban on every outer layer.
    validate_outfit(["u", "shorts", "shoes", "cardigan"], ctx(), cat, cfg)
    validate_outfit(["u", "pants", "shoes", "blazer"], ctx("polished"), cat, cfg)
    validate_outfit(["u", "joggers", "shoes", "sport"], ctx("sport"), cat, cfg)
    validate_outfit(["u", "joggers", "shoes"], ctx("relaxed"), cat, cfg)
    with pytest.raises(CoreError, match="RELAXED_SWEATPANTS_WITH_OUTER"):
        validate_outfit(["u", "joggers", "shoes", "sport"], ctx("relaxed"), cat, cfg)
    for mode in [None, "polished"]:
        with pytest.raises(CoreError):
            validate_outfit(["u", "joggers", "shoes"], ctx(mode), cat, cfg)


def run(search_mode, activity_mode, **kw):
    cat, queries = fixture()
    cfg = RagConfig(
        enforce_styling_completion=False,
        mode="baseline" if search_mode == "baseline" else "graph",
        exact_search_limit=0 if search_mode == "beam" else 100_000,
        top_per_role=8,
        max_role_pool=8,
        graph_neighbors=0,
        beam_width=128,
        candidate_limit=128,
    )
    h = build_harness(ROOT, config=cfg)
    c = h.create_session("test")
    first = h.handle(
        TurnRequest(
            owner_id="test",
            session_id=c.session_id,
            request_id="create",
            expected_revision=0,
            action="CREATE_OUTFIT",
            user_text="Do not infer typed intent from these words: sport!",
            goal_patch=GoalPatch(activity_mode=activity_mode, **kw),
        ),
        cat,
        queries,
    )
    return h, cat, queries, first


def oracle(ids, mode):
    """Independent fixture-ID oracle, not the production predicate."""
    ids = set(ids)
    outer = ids & {"blazer", "coat", "overcoat", "leather", "sport", "cardigan"}
    assert not ("shorts" in ids and outer - {"cardigan"})
    if "joggers" in ids:
        assert mode in {"sport", "relaxed"}
        assert not outer & {"blazer", "coat", "overcoat"}
        assert mode == "sport" or not outer


@pytest.mark.parametrize("search_mode", ["graph", "beam", "baseline"])
@pytest.mark.parametrize("activity_mode", [None, "polished", "sport", "relaxed"])
def test_all_search_paths_prune_before_selection(search_mode, activity_mode):
    _, _, _, first = run(search_mode, activity_mode)
    assert first.candidates
    for candidate in first.candidates:
        oracle(candidate.item_ids, activity_mode)
    if activity_mode in {"sport", "relaxed"}:
        assert any("joggers" in c.item_ids for c in first.candidates)
    assert any("shorts" in c.item_ids for c in first.candidates)
    assert "hard_user_preferences" in first.packet.state
    assert "EXPLICIT_USER_PREFERENCE_B02_FOLLOWUP" in first.packet.state


@pytest.mark.parametrize("search_mode", ["graph", "beam", "baseline"])
def test_impossible_required_roles_return_no_invalid_candidate(search_mode):
    _, _, _, first = run(
        search_mode,
        "relaxed",
        required_roles=["upper", "lower", "outer", "shoes"],
        optional_roles=[],
    )
    assert first.candidates
    assert all("joggers" not in c.item_ids for c in first.candidates)
    assert all("shorts" not in c.item_ids for c in first.candidates if "cardigan" not in c.item_ids)


@pytest.mark.parametrize("search_mode", ["graph", "beam", "baseline"])
def test_lower_replacement_preserves_blazer_without_adding_shorts_or_sweatpants(search_mode):
    h, cat, q, first = run(search_mode, "sport")
    choice = next(c for c in first.candidates if {"pants", "blazer"} <= set(c.item_ids))
    ready = h.handle(
        TurnRequest(
            owner_id="test",
            session_id=first.context.session_id,
            request_id="select",
            expected_revision=first.context.revision,
            action="SELECT_CANDIDATE",
            candidate_id=choice.id,
        ),
        cat,
    )
    replacement = h.handle(
        TurnRequest(
            owner_id="test",
            session_id=first.context.session_id,
            request_id="replace",
            expected_revision=ready.context.revision,
            action="REPLACE_ITEM",
            item_id="pants",
        ),
        cat,
        q,
    )
    assert replacement.candidates
    for candidate in replacement.candidates:
        assert "blazer" in candidate.item_ids and "pants2" in candidate.item_ids
        oracle(candidate.item_ids, "sport")


@pytest.mark.parametrize("search_mode", ["graph", "beam", "baseline"])
def test_contradicting_locks_fail_atomically(search_mode):
    h, cat, q, first = run(search_mode, "sport")
    choice = next(c for c in first.candidates if {"joggers", "sport"} <= set(c.item_ids))

    def turn(action, **kw):
        current = h.store.snapshot("test", first.context.session_id).context
        return h.handle(
            TurnRequest(
                owner_id="test",
                session_id=current.session_id,
                expected_revision=current.revision,
                request_id=f"{action}-{current.revision}",
                action=action,
                **kw,
            ),
            cat,
            q if action == "UPDATE_GOAL" else None,
        )

    turn("SELECT_CANDIDATE", candidate_id=choice.id)
    turn("LOCK_ITEM", item_id="joggers")
    locked = turn("LOCK_ITEM", item_id="sport")
    with pytest.raises(CoreError) as error:
        turn("UPDATE_GOAL", goal_patch=GoalPatch(activity_mode="relaxed"))
    assert error.value.code == "CONSTRAINT_CONFLICT"
    snapshot = h.store.snapshot("test", first.context.session_id)
    assert snapshot.context == locked.context


def test_activity_mode_patch_preserves_or_explicitly_clears_initial_intent():
    start = Goal(activity_mode="sport")
    assert GoalPatch(style_goals=["understated"]).apply(start).activity_mode == "sport"
    assert GoalPatch(activity_mode=None).apply(start).activity_mode is None


@pytest.mark.parametrize("mode", ["sport", "relaxed"])
@pytest.mark.parametrize(
    "dress_code", ["formal", "resmî", "classic smart casual", "preppy casual", "business casual"]
)
def test_explicit_dress_requirement_wins_over_comfort_or_sport(mode, dress_code):
    cat, _ = fixture()
    context = ctx(mode)
    context.goal.dress_code = dress_code
    with pytest.raises(CoreError):
        validate_outfit(
            ["u", "joggers", "shoes"],
            context,
            cat,
            RagConfig(
                enforce_styling_completion=False,
            ),
        )


@pytest.mark.parametrize("search_mode", ["graph", "beam", "baseline"])
def test_smart_dress_code_change_cannot_keep_old_relaxed_sweatpants(search_mode):
    h, cat, q, first = run(search_mode, "relaxed")
    updated = h.handle(
        TurnRequest(
            owner_id="test",
            session_id=first.context.session_id,
            request_id="office",
            expected_revision=first.context.revision,
            action="UPDATE_GOAL",
            goal_patch=GoalPatch(dress_code="classic smart casual"),
        ),
        cat,
        q,
    )
    assert updated.context.goal.activity_mode == "relaxed"
    assert updated.candidates
    assert all("joggers" not in c.item_ids for c in updated.candidates)


@pytest.mark.parametrize("search_mode", ["graph", "beam", "baseline"])
def test_no_valid_alternative_returns_empty_instead_of_relaxing_policy(search_mode):
    cat, q = fixture()
    h = build_harness(
        ROOT,
        config=RagConfig(
            enforce_styling_completion=False,
            mode="baseline" if search_mode == "baseline" else "graph",
            exact_search_limit=0 if search_mode == "beam" else 2048,
        ),
    )
    context = h.create_session("test")
    # Leave only shorts plus a required blazer: there is no feasible full outfit.
    excluded = [i for i in cat.items if i not in {"u", "shorts", "shoes", "blazer"}]
    result = h.handle(
        TurnRequest(
            owner_id="test",
            session_id=context.session_id,
            request_id="impossible",
            expected_revision=0,
            action="CREATE_OUTFIT",
            add_excluded_ids=excluded,
            goal_patch=GoalPatch(
                required_roles=["upper", "lower", "outer", "shoes"],
                optional_roles=[],
                activity_mode="relaxed",
            ),
        ),
        cat,
        q,
    )
    assert not result.candidates
    assert result.packet is None
    assert result.status in {"NO_OUTFIT", "SEARCH_LIMIT_REACHED"}
