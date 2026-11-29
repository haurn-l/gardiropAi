from pathlib import Path

import pytest

from gardirop_ai_outfits.contracts import TurnRequest
from gardirop_ai_outfits.demo import build_harness, fixture

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def kit():
    catalog, queries = fixture()
    harness = build_harness(ROOT)
    context = harness.create_session("enes")
    return harness, catalog, queries, context


def call(kit, action="CREATE_OUTFIT", revision=None, request_id=None, **kwargs):
    harness, catalog, queries, context = kit
    snapshot = harness.store.snapshot(context.owner_id, context.session_id).context
    req = TurnRequest(
        owner_id=context.owner_id,
        session_id=context.session_id,
        expected_revision=snapshot.revision if revision is None else revision,
        request_id=request_id or f"request-{snapshot.revision}-{action}",
        action=action,
        **kwargs,
    )
    return harness.handle(
        req,
        catalog,
        queries if action in {"CREATE_OUTFIT", "UPDATE_GOAL", "REPLACE_ITEM"} else None,
    )


def selected(kit):
    first = call(kit)
    chosen = next(c for c in first.candidates if len(c.item_ids) == 3)
    return call(kit, "SELECT_CANDIDATE", candidate_id=chosen.id)
