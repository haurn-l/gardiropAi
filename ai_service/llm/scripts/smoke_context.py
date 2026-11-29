"""Small synthetic context lifecycle; no encoder, weights or training."""

import json
from pathlib import Path

from gardirop_ai_outfits.contracts import TurnRequest
from gardirop_ai_outfits.demo import build_harness, fixture
from gardirop_ai_outfits.experiments import experiment_plan, paired_views

root = Path(__file__).resolve().parents[1]
catalog, queries = fixture()
harness = build_harness(root)
context = harness.create_session("smoke-context")


def turn(action, **kwargs):
    current = harness.store.snapshot("smoke-context", context.session_id).context
    return harness.handle(
        TurnRequest(
            owner_id=current.owner_id,
            session_id=current.session_id,
            expected_revision=current.revision,
            request_id=f"{action}-{current.revision}",
            action=action,
            **kwargs,
        ),
        catalog,
        queries,
    )


first = turn(
    "CREATE_OUTFIT", user_text="Toplantım var; rahat olsun. Açık renkler kullan; siyah istemiyorum."
)
choice = next(c for c in first.candidates if len(c.item_ids) == 4)
turn("SELECT_CANDIDATE", candidate_id=choice.id)
replacement = turn("UPDATE_GOAL", user_text="Sadece ayakkabıyı değiştir.")
assert replacement.context.goal == first.context.goal
assert replacement.candidates
changed = turn("UPDATE_GOAL", user_text="Toplantı iptal; yürüyüşe çıkıyorum.")
assert changed.context.goal.activity_mode == "sport"
assert changed.context.goal.excluded_colors == ["black"]
cards = [c for c in harness.knowledge.cards if c.id in changed.context.active_card_ids]
views = paired_views(harness.compiler, changed.context, catalog, changed.candidates, cards)
assert views["cards"].candidate_ids == views["no_cards"].candidate_ids
assert not views["no_cards"].sent_card_ids
print(
    json.dumps(
        {
            "status": "CONTEXT04_LIFECYCLE_PASSED",
            "shared_rag_policy": harness.config.combination_policy,
            "checks": {
                "initial_requirements_preserved": True,
                "single_replacement": True,
                "superseded_occasion": True,
                "same_candidates_across_views": True,
                "cardless_view_without_cards": True,
            },
            "experiment_arms": list(experiment_plan()["arms"]),
            "neural_inference": False,
            "training_started": False,
            "real_model_token_budget": "Run the pinned-tokenizer audit before actual model use.",
        },
        ensure_ascii=False,
        indent=2,
    )
)
