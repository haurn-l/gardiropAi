from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from conftest import call, selected
from pydantic import ValidationError

from gardirop_ai_outfits.contracts import GoalPatch, RagConfig, TurnRequest, Weather
from gardirop_ai_outfits.embeddings import Catalog, Queries
from gardirop_ai_outfits.errors import CoreError
from gardirop_ai_outfits.sessions import SessionStore


def test_end_to_end_context_lock_replace_explain_close(kit):
    harness, cat, _, ctx = kit
    first = call(
        kit,
        user_text="Toplantım var; şık ama rahat olsun.",
        goal_patch=GoalPatch(
            occasion="meeting", style_goals=["smart", "comfortable"], activities=["meeting"]
        ),
        weather=Weather(temperature_c=28.0, thermal_context="hot"),
    )
    assert first.status == "CANDIDATES_READY" and not first.neural_inference
    assert first.packet and "MODEL_TOKEN_BUDGET_UNVERIFIED" in first.packet.warnings
    assert any(len(c.item_ids) == 4 for c in first.candidates)
    assert all(
        any(cat.items[i].accessory_type == "watch" for i in c.item_ids) for c in first.candidates
    )
    assert any(
        sum(cat.items[i].role == "accessory" for i in c.item_ids) == 1 for c in first.candidates
    )
    chosen = next(c for c in first.candidates if len(c.item_ids) == 4)
    ready = call(kit, "SELECT_CANDIDATE", candidate_id=chosen.id)
    upper = next(i for i in ready.context.current_ids if cat.items[i].role == "upper")
    lower = next(i for i in ready.context.current_ids if cat.items[i].role == "lower")
    call(kit, "LOCK_ITEM", item_id=upper)
    result = call(kit, "REPLACE_ITEM", item_id=lower, user_text="Sadece alt parçayı değiştir.")
    assert result.status == "CANDIDATES_READY"
    for candidate in result.candidates:
        assert upper in candidate.item_ids and lower not in candidate.item_ids
        assert set(ready.context.current_ids) - {lower} <= set(candidate.item_ids)
        assert len(candidate.item_ids) == 4
    assert result.context.goal.occasion == "meeting"
    assert result.context.goal.style_goals == ["smart", "comfortable"]
    assert result.context.initial_user_text == first.context.initial_user_text
    result = call(kit, "SELECT_CANDIDATE", candidate_id=result.candidates[0].id)
    explained = call(kit, "EXPLAIN_OUTFIT")
    assert all(
        i["attributes"]["personal_comfort"] is None for i in explained.facts["current_items"]
    )
    assert explained.context.revision == result.context.revision
    graph = harness.store.snapshot(ctx.owner_id, ctx.session_id).graph
    assert any(d["relation"] == "locked" for _, _, d in graph.edges(data=True))
    closed = call(kit, "CLOSE_SESSION")
    assert closed.status == "CLOSED"
    assert harness.store.snapshot(ctx.owner_id, ctx.session_id).graph.number_of_nodes() == 0
    with pytest.raises(CoreError, match="new session"):
        call(kit, "UPDATE_GOAL")


def test_idempotency_before_revision_check_and_conflict(kit):
    first = call(kit, revision=0, request_id="same")
    replay = call(kit, revision=0, request_id="same")
    assert replay.replayed and replay.context == first.context
    with pytest.raises(CoreError, match="different input"):
        call(kit, revision=0, request_id="same", user_text="different")


def test_atomic_conflict_does_not_mutate_session(kit):
    ready = selected(kit)
    upper = next(i for i in ready.context.current_ids if i.startswith("upper"))
    call(kit, "LOCK_ITEM", item_id=upper)
    harness, _, _, ctx = kit
    before = harness.store.snapshot(ctx.owner_id, ctx.session_id)
    with pytest.raises(CoreError, match="locked"):
        call(kit, "UPDATE_GOAL", add_excluded_ids=[upper])
    after = harness.store.snapshot(ctx.owner_id, ctx.session_id)
    assert after.context == before.context
    assert after.events == before.events
    assert len(after.receipts) == len(before.receipts)


def test_owner_isolation(kit):
    harness, catalog, queries, ctx = kit
    with pytest.raises(CoreError) as error:
        harness.handle(
            TurnRequest(
                owner_id="other",
                session_id=ctx.session_id,
                request_id="1",
                expected_revision=0,
                action="CREATE_OUTFIT",
            ),
            catalog,
            queries,
        )
    assert error.value.code == "SESSION_NOT_FOUND"
    with pytest.raises(CoreError):
        harness.store.snapshot("other", ctx.session_id)


def test_concurrent_writes_only_one_revision_wins(kit):
    def create(number):
        try:
            return call(kit, revision=0, request_id=str(number)).status
        except CoreError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(create, [1, 2]))
    assert sorted(results) == ["CANDIDATES_READY", "STALE_REVISION"]


def test_session_ttl_capacity_and_snapshot_isolation():
    now = [10.0]
    store = SessionStore(capacity=1, ttl_seconds=5, clock=lambda: now[0])
    ctx = store.create("enes", "knowledge")
    with pytest.raises(CoreError) as exc:
        store.create("other", "knowledge")
    assert exc.value.code == "SESSION_CAPACITY"
    snapshot = store.snapshot("enes", ctx.session_id)
    snapshot.context.locked_ids.append("external")
    assert store.snapshot("enes", ctx.session_id).context.locked_ids == []
    now[0] = 16
    with pytest.raises(CoreError) as exc:
        store.snapshot("enes", ctx.session_id)
    assert exc.value.code == "SESSION_EXPIRED"
    assert store.create("enes", "knowledge").revision == 0


def test_catalog_change_blocks_old_candidate(kit):
    result = call(kit)
    harness, cat, _, ctx = kit
    items = list(cat.items.values())
    items[0].title += " edited without version bump"
    changed = Catalog(items, list(cat.row_ids), cat._vectors, cat.revision, cat.encoder)
    req = TurnRequest(
        owner_id="enes",
        session_id=ctx.session_id,
        request_id="select",
        expected_revision=result.context.revision,
        action="SELECT_CANDIDATE",
        candidate_id=result.candidates[0].id,
    )
    with pytest.raises(CoreError) as error:
        harness.handle(req, changed)
    assert error.value.code == "STALE_CATALOG"


def test_followup_can_expand_beyond_previous_topk(kit):
    harness, catalog, queries, ctx = kit
    harness.config = RagConfig(top_per_role=1, max_role_pool=2)
    first = call(kit)
    first_ids = {i for c in first.candidates for i in c.item_ids}
    assert "upper_2" not in first_ids
    followup = call(kit, "UPDATE_GOAL", goal_patch=GoalPatch(activities=["meeting"]))
    assert "upper_2" in {i for c in followup.candidates for i in c.item_ids}
    assert ("activity", "meeting") in harness.store.snapshot("enes", ctx.session_id).graph
    assert catalog.fingerprint == followup.context.catalog_fingerprint
    assert queries.encoder == catalog.encoder


def test_low_cosine_locked_item_survives_topk(kit):
    harness, cat, queries, ctx = kit
    previous_query = queries.vectors["upper"].copy()
    queries.vectors["upper"] = cat._vectors[cat._row["upper_2"]].copy()
    first = call(kit)
    chosen = next(c for c in first.candidates if "upper_2" in c.item_ids)
    call(kit, "SELECT_CANDIDATE", candidate_id=chosen.id)
    call(kit, "LOCK_ITEM", item_id="upper_2")
    queries.vectors["upper"] = previous_query
    harness.config = RagConfig(top_per_role=1, max_role_pool=2)
    result = call(kit, "UPDATE_GOAL")
    assert all("upper_2" in c.item_ids for c in result.candidates)
    assert queries.encoder == cat.encoder


def test_no_required_role_returns_no_outfit(kit):
    _, cat, _, _ = kit
    result = call(kit, add_excluded_ids=[i for i in cat.items if i.startswith("shoes")])
    assert result.status == "NO_OUTFIT" and not result.candidates and result.packet is None
    assert result.reasons["MISSING_ROLE:shoes"] == 1


def test_temperature_filter_only_uses_known_bounds(kit):
    harness, cat, queries, ctx = kit
    items = list(cat.items.values())
    items[0].temperature_max = 15.0
    changed = Catalog(items, list(cat.row_ids), cat._vectors, cat.revision, cat.encoder)
    kit = harness, changed, queries, ctx
    result = call(kit, weather=Weather(temperature_c=30.0))
    assert all(items[0].id not in c.item_ids for c in result.candidates)
    assert result.reasons["ABOVE_ITEM_TEMPERATURE_MAX"] == 1
    assert any("upper_1" in c.item_ids for c in result.candidates)


def test_missing_query_is_atomic_and_explicit(kit):
    harness, cat, queries, ctx = kit
    incomplete = Queries({"upper": np.ones(768)}, queries.encoder)
    req = TurnRequest(
        owner_id="enes",
        session_id=ctx.session_id,
        expected_revision=0,
        request_id="missing",
        action="CREATE_OUTFIT",
    )
    with pytest.raises(CoreError) as exc:
        harness.handle(req, cat, incomplete)
    assert exc.value.code == "MISSING_QUERY"
    assert harness.store.snapshot("enes", ctx.session_id).context.revision == 0


def test_response_cannot_mutate_pending_candidates(kit):
    result = call(kit)
    candidate_id = result.candidates[0].id
    result.candidates[0].item_ids.append("injected")
    ready = call(kit, "SELECT_CANDIDATE", candidate_id=candidate_id)
    assert "injected" not in ready.context.current_ids


@pytest.mark.parametrize(
    "patch", [{"required_roles": []}, {"required_roles": None}, {"optional_roles": ["upper"]}]
)
def test_invalid_goal_does_not_advance_revision(kit, patch):
    with pytest.raises((CoreError, ValidationError)):
        call(kit, goal_patch=GoalPatch(**patch))
    harness, _, _, ctx = kit
    assert harness.store.snapshot("enes", ctx.session_id).context.revision == 0


def test_graph_and_receipts_are_bounded(kit):
    harness, _, _, ctx = kit
    harness.store.receipt_limit = 3
    call(kit)
    for i in range(10):
        result = call(kit, "UPDATE_GOAL", request_id=f"turn-{i}")
    snapshot = harness.store.snapshot("enes", ctx.session_id)
    assert len(snapshot.receipts) == 3
    assert snapshot.graph.number_of_nodes() < 60
    assert len(snapshot.events) == 11
    assert result.context.revision == 11
