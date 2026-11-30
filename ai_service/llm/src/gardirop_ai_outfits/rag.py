"""Exact cosine retrieval + graph expansion + bounded candidate construction."""

from collections import Counter

from .capacity import accessory_capacity, matches_edit_option
from .combinations import item_reason, violations
from .contracts import Context, Item, RagConfig
from .embeddings import Catalog
from .errors import CoreError
from .intent import canonical_color
from .knowledge import label
from .styling_policy import requirements


def eligible(item: Item, context: Context) -> str | None:
    if item.id in {*context.excluded_ids, *context.turn_excluded_ids}:
        return "EXCLUDED"
    allowed_subtypes = context.turn_replacement_subtypes.get(item.role)
    if allowed_subtypes and label(item.subtype) not in allowed_subtypes:
        return "REPLACEMENT_SUBTYPE_MISMATCH"
    excluded_colors = {canonical_color(c) for c in context.goal.excluded_colors}
    if excluded_colors:
        if not item.colors:
            return "COLOR_EXCLUSION_UNVERIFIABLE"
        if excluded_colors & {canonical_color(c) for c in item.colors}:
            return "EXCLUDED_COLOR"
    preference_reason = item_reason(item, context)
    if preference_reason:
        return preference_reason
    temperature = context.weather.temperature_c
    if temperature is not None:
        if item.temperature_min is not None and temperature < item.temperature_min:
            return "BELOW_ITEM_TEMPERATURE_MIN"
        if item.temperature_max is not None and temperature > item.temperature_max:
            return "ABOVE_ITEM_TEMPERATURE_MAX"
    return None


def functional_prerequisites(items: list[Item]) -> bool:
    for item in items:
        if item.accessory_type == "cufflinks" and not any(
            i.role == "upper" and i.attributes.cuff_type == "double" for i in items
        ):
            return False
        if item.accessory_type == "tie_clip" and not any(i.accessory_type == "tie" for i in items):
            return False
    return True


def validate_outfit(ids: list[str], context: Context, catalog: Catalog, config: RagConfig):
    rows = set(ids)
    if context.preserved_ids or context.turn_excluded_ids:
        rows.update(context.current_ids)
    return _validate_items(ids, context, catalog.items_for(rows), config)


def _validate_items(ids, context, items, config):
    """Read-only validation against a request-local copy; no candidate-by-candidate cloning."""
    if len(set(ids)) != len(ids) or any(i not in items for i in ids):
        raise CoreError("INVALID_CANDIDATE", "Missing/duplicate item")
    if not set(context.locked_ids + context.preserved_ids) <= set(ids):
        raise CoreError("CONSTRAINT_CONFLICT", "Fixed item lost")
    if (
        context.preserved_ids or context.turn_excluded_ids or context.turn_required_accessories
    ) and any(
        not matches_edit_option([i for i in ids if items[i].role == role], role, items, context)
        for role in context.goal.required_roles + context.goal.optional_roles
    ):
        raise CoreError("CONSTRAINT_CONFLICT", "Requested outfit edit was not satisfied")
    if any(eligible(items[i], context) for i in ids):
        raise CoreError("CONSTRAINT_CONFLICT", "Ineligible item")
    preference_reasons = violations([items[i] for i in ids], context)
    if preference_reasons:
        raise CoreError("CONSTRAINT_CONFLICT", "User policy: " + ", ".join(preference_reasons))
    missing = (
        requirements([items[i] for i in ids], context) if config.enforce_styling_completion else []
    )
    if missing:
        raise CoreError("CONSTRAINT_CONFLICT", "Required styling pieces: " + ", ".join(missing))
    roles = Counter(items[i].role for i in ids)
    allowed = set(context.goal.required_roles + context.goal.optional_roles)
    if (
        any(roles[r] == 0 for r in context.goal.required_roles)
        or any(r not in allowed for r in roles)
        or any(count > 1 for r, count in roles.items() if r != "accessory")
        or roles["accessory"] > config.max_accessories
        or not accessory_capacity([items[i] for i in ids], config)
        or not functional_prerequisites([items[i] for i in ids])
    ):
        raise CoreError("INVALID_CANDIDATE", "Role/accessory prerequisites not satisfied")


def retrieve(context, catalog, queries, graph, cards, config, engine=None):
    from pathlib import Path

    if config.mode == "baseline":
        from .legacy_rag import retrieve as legacy_retrieve

        selected = [c for c in cards if c.id in context.active_card_ids]
        candidates, reasons = legacy_retrieve(context, catalog, queries, graph, selected, config)
        for candidate in candidates:
            candidate.ranking_score = candidate.retrieval_score
        return (
            candidates,
            reasons,
            {
                "mode": "CORE02_COSINE_REFERENCE",
                "legacy_baseline": True,
                "search_complete": False,
                "no_outfit_proven": any(key.startswith("MISSING_ROLE:") for key in reasons),
                "score_semantics": "cosine_relevance_not_outfit_quality",
            },
        )
    from .rules import RuleEngine
    from .search import search

    if engine is None:
        engine = RuleEngine(cards, Path(__file__).resolve().parents[2] / "knowledge/rules.json")
    return search(
        context,
        catalog,
        queries,
        graph,
        engine,
        config,
        eligible,
        _validate_items,
        functional_prerequisites,
    )
