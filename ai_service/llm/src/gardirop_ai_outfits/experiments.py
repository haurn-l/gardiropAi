"""Matched 2x2 decision experiment. RAG remains knowledge-driven in every arm."""

import random

from .embeddings import digest
from .errors import CoreError

ARMS = {
    "A_BASE_NO_CARDS": {"checkpoint": "base", "cards": False},
    "B_BASE_CARDS": {"checkpoint": "base", "cards": True},
    "C_TUNED_NO_CARDS": {"checkpoint": "tuned", "cards": False},
    "D_TUNED_CARDS": {"checkpoint": "tuned", "cards": True},
}


def paired_views(compiler, context, catalog, candidates, cards, seed=0, limit=4):
    if not candidates:
        raise CoreError("NO_EXPERIMENT_CANDIDATES", "Do not invent candidate outfits")
    # Select composition representatives before shuffling; preserve a single shared shortlist.
    chosen, signatures = [], set()
    items = catalog.items
    for candidate in candidates:
        signature = (
            any(items[i].role == "outer" for i in candidate.item_ids),
            sum(items[i].role == "accessory" for i in candidate.item_ids),
        )
        if signature not in signatures and len(chosen) < limit:
            signatures.add(signature)
            chosen.append(candidate)
    chosen += [c for c in candidates if c.id not in {x.id for x in chosen}][: limit - len(chosen)]
    random.Random(seed).shuffle(chosen)
    with_cards = compiler.compile(
        context,
        catalog,
        chosen,
        cards,
        context.latest_user_text,
        include_cards=True,
        freeze_candidates=True,
    )
    without_cards = compiler.compile(
        context,
        catalog,
        chosen,
        cards,
        context.latest_user_text,
        include_cards=False,
        freeze_candidates=True,
    )
    assert with_cards.candidate_ids == without_cards.candidate_ids
    return {
        "cards": with_cards,
        "no_cards": without_cards,
        "candidate_pool_sha256": digest([{"id": c.id, "items": c.item_ids} for c in chosen]),
        "seed": seed,
        "rag_cards_enabled_in_all_arms": True,
        "factor_semantics": "Decision-context cards; not removal of knowledge from RAG.",
    }


def experiment_plan():
    return {
        "schema": "outfit-matched-2x2-v1",
        "arms": ARMS,
        "frozen_between_arms": [
            "wardrobe",
            "weather",
            "active_goal",
            "hard_constraints",
            "candidate_ids",
            "candidate_order",
        ],
        "training": {
            "card_views": "balanced_cards_and_no_cards_from_same_train_scenario",
            "group_before_augmentation": True,
            "test_used_for_training": False,
        },
        "evaluation": [
            "blind_human_visual",
            "weather_fit",
            "request_fit",
            "constraint_violations",
            "candidate_order_sensitivity",
            "wall_time",
            "peak_memory",
            "abstention",
        ],
        "weights_trained": False,
        "neural_inference_executed": False,
        "tuned_checkpoint": None,
    }
