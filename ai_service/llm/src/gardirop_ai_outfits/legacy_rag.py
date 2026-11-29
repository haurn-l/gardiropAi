"""Exact cosine retrieval + graph expansion + bounded candidate construction."""

from collections import Counter

import networkx as nx

from .capacity import accessory_capacity, accessory_choices
from .combinations import violations
from .contracts import Candidate, Context, RagConfig
from .embeddings import Catalog, Queries, digest
from .errors import CoreError
from .graph import activity_anchors
from .knowledge import Card, KnowledgeBase
from .rag import eligible, functional_prerequisites, validate_outfit
from .styling_policy import requirements, reserve_pool


def retrieve(
    context: Context,
    catalog: Catalog,
    queries: Queries,
    graph: nx.MultiGraph,
    cards: list[Card],
    config: RagConfig,
) -> tuple[list[Candidate], dict[str, int]]:
    if queries.encoder != catalog.encoder:
        raise CoreError("ENCODER_MISMATCH", "Query and catalog revisions differ")
    items = catalog.items
    reasons = Counter()
    good = {}
    for item in items.values():
        reason = eligible(item, context)
        if reason:
            reasons[reason] += 1
        else:
            good[item.id] = item
    fixed = set(context.locked_ids + context.preserved_ids)
    if not accessory_capacity([items[i] for i in fixed if i in items], config):
        raise CoreError("CONSTRAINT_CONFLICT", "Fixed accessory subtype capacity exceeded")
    if not fixed <= good.keys():
        raise CoreError("CONSTRAINT_CONFLICT", "Locked/preserved item missing or ineligible")
    fixed_reasons = violations([items[i] for i in fixed], context)
    if fixed_reasons:
        raise CoreError(
            "CONSTRAINT_CONFLICT", "Fixed user-policy conflict: " + ", ".join(fixed_reasons)
        )
    allowed = context.goal.required_roles + context.goal.optional_roles
    if any(items[i].role not in allowed for i in fixed):
        raise CoreError("CONSTRAINT_CONFLICT", "Fixed role excluded by goal")
    anchors = activity_anchors(graph, context.goal.activities) & good.keys()
    pools, scores = {}, {}
    # Sparse role queries are fine only when no free choice requires them.
    for role in allowed:
        role_ids = [i for i in good if good[i].role == role]
        role_fixed = sorted(i for i in fixed if items[i].role == role)
        if role != "accessory" and len(role_fixed) > 1:
            raise CoreError("CONSTRAINT_CONFLICT", "More than one fixed item in a single slot")
        if role == "accessory" and len(role_fixed) > config.max_accessories:
            raise CoreError("CONSTRAINT_CONFLICT", "Accessory capacity exceeded")
        if role in context.goal.required_roles and not role_ids:
            reasons[f"MISSING_ROLE:{role}"] += 1
            return [], dict(reasons)
        if role_ids and role not in queries.vectors:
            raise CoreError("MISSING_QUERY", f"A versioned query vector is needed for {role}")
        ranked = catalog.scores(queries.vectors[role], queries.encoder) if role_ids else {}
        scores.update({i: ranked[i] for i in role_ids})
        ranked_ids = sorted(role_ids, key=lambda i: (-ranked[i], i))
        selected = (
            set(ranked_ids[: config.top_per_role]) | (set(role_ids) & anchors) | set(role_fixed)
        )
        # Fixed items cannot be silently dropped to fit a pool limit.
        if len(role_fixed) > config.max_role_pool:
            raise CoreError("POOL_LIMIT", "Fixed item pool exceeds configured bound")
        ordered = role_fixed + [i for i in ranked_ids if i in selected and i not in role_fixed]
        pools[role] = (
            reserve_pool(role, ranked_ids, role_fixed, good, context, config.max_role_pool)
            if role in {"accessory", "outer"}
            else ordered[: config.max_role_pool]
        )

    def score(ids):
        return sum(scores[i] for i in ids) / max(1, len(ids))

    def prune(rows, limit):
        unique = {tuple(sorted(row)): row for row in rows}
        ranked = sorted(unique.values(), key=lambda row: (-score(row), tuple(sorted(row))))
        # Preserve optional-layer and accessory-count diversity, without claiming aesthetic value.
        representatives = {}
        for row in ranked:
            signature = (
                any(items[i].role == "outer" for i in row),
                sum(items[i].role == "accessory" for i in row),
            )
            representatives.setdefault(signature, row)
        result = list(representatives.values())[:limit]
        keys = {tuple(sorted(row)) for row in result}
        result += [row for row in ranked if tuple(sorted(row)) not in keys][: limit - len(result)]
        return result

    beam = [[]]
    # Accessories last: cufflinks/tie clip prerequisites checked on complete outfits only.
    roles = [r for r in allowed if r != "accessory"]
    if "accessory" in allowed:
        roles.append("accessory")
    for role in roles:
        role_fixed = sorted(i for i in fixed if items[i].role == role)
        if role == "accessory":
            free = [i for i in pools[role] if i not in role_fixed]
            options, _ = accessory_choices(
                role_fixed,
                free,
                items,
                role in context.goal.required_roles,
                config,
                config.max_expansions,
            )
        else:
            options = [role_fixed] if role_fixed else [[i] for i in pools[role]]
            if role in context.goal.optional_roles and not role_fixed:
                options = [[]] + options
        # A replacement preserves the count/roles of the previous outfit, including absent optional slots.
        if context.preserved_ids or context.turn_excluded_ids:
            previous_count = sum(items[i].role == role for i in context.current_ids if i in items)
            options = [option for option in options if len(option) == previous_count]
        expanded = []
        for row in beam:
            for option in options:
                proposed = row + option
                selected_items = [items[i] for i in proposed]
                rejected = violations(selected_items, context)
                if config.enforce_styling_completion:
                    rejected += requirements(selected_items, context, complete=role == roles[-1])
                reasons.update(rejected)
                if not rejected:
                    expanded.append(proposed)
        if role == roles[-1]:
            expanded = [
                row for row in expanded if functional_prerequisites([items[i] for i in row])
            ]
        beam = prune(expanded, config.beam_width)
    valid = []
    for row in beam:
        try:
            validate_outfit(row, context, catalog, config)
        except CoreError:
            reasons["FUNCTIONAL_OR_ROLE_CONSTRAINT"] += 1
            continue
        valid.append(row)
    candidates = []
    for row in prune(valid, config.candidate_limit):
        ids = sorted(row)
        relevant = [
            card
            for card in cards
            if KnowledgeBase.applicable(card, context, {i: items[i] for i in ids})
        ]
        candidates.append(
            Candidate(
                id="candidate_" + digest({"ids": ids, "catalog": catalog.fingerprint})[:24],
                item_ids=ids,
                retrieval_score=score(ids),
                observations=KnowledgeBase.observations(relevant, [items[i] for i in ids]),
                applicable_card_ids=[card.id for card in relevant],
            )
        )
    if not candidates:
        reasons["NO_FEASIBLE_OUTFIT"] += 1
    return candidates, dict(reasons)
