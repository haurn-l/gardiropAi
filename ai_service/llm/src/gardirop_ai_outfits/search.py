"""Bounded weighted-graph outfit search with exact enumeration on small pools."""

from collections import Counter
from itertools import combinations, product
from math import prod

from .capacity import accessory_capacity, accessory_choices
from .combinations import violations
from .contracts import Candidate
from .diversity import diverse
from .embeddings import digest
from .errors import CoreError
from .graph import activity_anchors
from .knowledge import KnowledgeBase
from .rules import evidence_scores
from .scoring import score_outfit
from .styling_policy import requirements, reserve_pool


def search(
    context,
    catalog,
    queries,
    graph,
    engine,
    config,
    eligible,
    validate,
    prerequisites,
    expanded=False,
):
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
    rankings, scores, seeds = {}, {}, {}
    for role in allowed:
        role_ids = [i for i in good if items[i].role == role]
        fixed_role = sorted(i for i in fixed if items[i].role == role)
        if len(fixed_role) > (config.max_accessories if role == "accessory" else 1):
            raise CoreError("CONSTRAINT_CONFLICT", "Fixed role capacity exceeded")
        if len(fixed_role) > config.max_role_pool:
            raise CoreError("POOL_LIMIT", "Fixed items exceed role pool")
        if role in context.goal.required_roles and not role_ids:
            reasons[f"MISSING_ROLE:{role}"] += 1
            return [], dict(reasons), {"no_outfit_proven": True, "search_complete": True}
        if role_ids and role not in queries.vectors:
            raise CoreError("MISSING_QUERY", f"A versioned query vector is needed for {role}")
        ranked = catalog.scores(queries.vectors[role], queries.encoder) if role_ids else {}
        scores.update({i: ranked[i] for i in role_ids})
        rankings[role] = sorted(role_ids, key=lambda i: (-ranked[i], i))
        count = config.max_role_pool if expanded else config.top_per_role
        seeds[role] = list(
            dict.fromkeys(
                fixed_role + rankings[role][:count] + [i for i in rankings[role] if i in anchors]
            )
        )
    pair_cache = {}
    pair_limit_hit = False

    def pair_findings(a, b):
        nonlocal pair_limit_hit
        key = tuple(sorted((a, b)))
        if key not in pair_cache:
            if len(pair_cache) >= config.max_pair_evaluations:
                pair_limit_hit = True
                return []
            pair_cache[key] = engine.evaluate([items[a], items[b]], context, pair_only=True)
        return pair_cache[key]

    def pair_support(a, b):
        return evidence_scores(pair_findings(a, b))["pair"]

    pools = {}
    seed_ids = sorted({i for ids in seeds.values() for i in ids})
    extension_ids = set()
    for role in allowed:
        additions = []
        if config.mode == "graph" and config.graph_neighbors:
            for key in rankings[role]:
                if key in seeds[role]:
                    continue
                support = max(
                    (
                        pair_support(key, anchor)
                        for anchor in seed_ids
                        if items[anchor].role != role or role == "accessory"
                    ),
                    default=0,
                )
                if support > 0:
                    additions.append((support, key))
            additions.sort(key=lambda x: (-x[0], -scores[x[1]], x[1]))
        candidates = [key for _, key in additions[: config.graph_neighbors]]
        fixed_role = sorted(i for i in fixed if items[i].role == role)
        ordered = list(dict.fromkeys(fixed_role + seeds[role] + candidates))
        pools[role] = reserve_pool(
            role, rankings[role], fixed_role, good, context, config.max_role_pool
        )
        if role not in {"accessory", "outer"}:
            pools[role] = ordered[: config.max_role_pool]
        extension_ids.update(set(pools[role]) - set(seeds[role]))
    pool_truncated = any(set(pools[r]) != set(rankings[r]) for r in allowed)
    roles = [r for r in allowed if r != "accessory"] + (
        ["accessory"] if "accessory" in allowed else []
    )
    options = {}
    option_truncated = False
    for role in roles:
        role_fixed = sorted(i for i in fixed if items[i].role == role)
        if role == "accessory":
            free = [i for i in pools[role] if i not in role_fixed]
            options[role], accessory_truncated = accessory_choices(
                role_fixed,
                free,
                items,
                role in context.goal.required_roles,
                config,
                config.max_expansions,
            )
            option_truncated |= accessory_truncated
        else:
            options[role] = [role_fixed] if role_fixed else [[i] for i in pools[role]]
            if role in context.goal.optional_roles and not role_fixed:
                options[role] = [[]] + options[role]
        if context.preserved_ids or context.turn_excluded_ids:
            count = sum(items[i].role == role for i in context.current_ids if i in items)
            options[role] = [opt for opt in options[role] if len(opt) == count]
    total_space = prod(len(options[r]) for r in roles)
    evaluated = {}

    def assess(row):
        key = tuple(sorted(row))
        if key not in evaluated:
            findings = []
            if config.mode == "graph":
                findings = [f for a, b in combinations(key, 2) for f in pair_findings(a, b)]
                findings += engine.evaluate(
                    [items[i] for i in key], context, include_pairs=False, include_guidance=False
                )
            evaluated[key] = (findings, score_outfit(key, scores, items, findings, config))
        return evaluated[key]

    def score(row):
        return assess(row)[1][2]

    exact = total_space <= config.exact_search_limit and total_space <= config.max_expansions
    visited, budget_hit = 0, False

    def allowed_row(row, complete=False):
        selected_items = [items[i] for i in row]
        rejected = violations(selected_items, context)
        if config.enforce_styling_completion:
            rejected += requirements(selected_items, context, complete)
        reasons.update(rejected)
        return not rejected

    if exact:
        rows = [
            [key for option in choices for key in option]
            for choices in product(*(options[r] for r in roles))
        ]
        visited = len(rows)
        rows = [row for row in rows if allowed_row(row, complete=True)]
    else:
        rows = [[]]
        for role in roles:
            expanded_rows = []
            for row in rows:
                for option in options[role]:
                    if visited >= config.max_expansions:
                        budget_hit = True
                        break
                    visited += 1
                    new_row = row + option
                    if allowed_row(new_row, complete=role == roles[-1]):
                        expanded_rows.append(new_row)
                if budget_hit:
                    break
            if budget_hit:
                rows = []  # Never present a partial outfit as complete.
                break
            rows = diverse(expanded_rows, config.beam_width, score, items, config.use_diversity)
    valid = []
    for row in rows:
        if not prerequisites([items[i] for i in row]):
            reasons["FUNCTIONAL_OR_ROLE_CONSTRAINT"] += 1
            continue
        try:
            validate(row, context, items, config)
        except CoreError:
            reasons["FUNCTIONAL_OR_ROLE_CONSTRAINT"] += 1
            continue
        valid.append(row)
    if not valid and not expanded and pool_truncated and not budget_hit:
        candidates, retry_reasons, diag = search(
            context,
            catalog,
            queries,
            graph,
            engine,
            config,
            eligible,
            validate,
            prerequisites,
            True,
        )
        diag["adaptive_expansion"] = True
        return candidates, retry_reasons, diag
    selected = diverse(valid, config.candidate_limit, score, items, config.use_diversity)
    candidates = []
    for row in selected:
        ids = sorted(row)
        findings, (relevance, evidence, total) = assess(row)
        if config.mode == "graph":
            # Preserve all applicable approved guidance in the final evidence report.
            guidance = engine.evaluate(
                [items[i] for i in ids], context, include_pairs=False, include_guidance=True
            )
            findings = [f for f in findings if f.scope == "pair"] + guidance
        applicable = sorted(
            {
                card.id
                for card in engine.cards.values()
                if KnowledgeBase.applicable(card, context, {i: items[i] for i in ids})
            }
        )
        candidates.append(
            Candidate(
                id="candidate_"
                + digest(
                    {
                        "ids": ids,
                        "catalog": catalog.fingerprint,
                        "rules": engine.version,
                        "config": config.model_dump(),
                    }
                )[:24],
                item_ids=ids,
                retrieval_score=relevance,
                graph_score=evidence["pair"],
                whole_score=evidence["outfit"],
                ranking_score=total,
                evidence_coverage=(evidence["pair_known"] + evidence["outfit_known"])
                / max(1, evidence["pair_considered"] + evidence["outfit_considered"]),
                applicable_card_ids=applicable,
                findings=[f.model_dump() for f in findings],
            )
        )
    complete = exact and not pool_truncated and not option_truncated and not budget_hit
    diagnostics = {
        "mode": config.mode,
        "rulebook_version": engine.version,
        "score_semantics": "editorial_heuristic_not_learned_probability",
        "search_complete": complete,
        "exact_within_pool": exact,
        "pool_truncated": pool_truncated,
        "option_truncated": option_truncated,
        "expansion_limit_hit": budget_hit,
        "pair_limit_hit": pair_limit_hit,
        "compatibility_evaluation_complete": not pair_limit_hit,
        "pair_evaluations": len(pair_cache),
        "graph_added_ids": sorted(extension_ids),
        "expansions": visited,
        "pool_sizes": {r: len(v) for r, v in pools.items()},
        "valid_candidates_before_diversity": len(valid),
        "candidate_space": total_space,
        "no_outfit_proven": not candidates and complete,
        "card_retrieval": "LEXICAL_BM25; dense requires an explicit pinned provider",
        "adaptive_expansion": expanded,
    }
    if not candidates:
        reasons["NO_FEASIBLE_OUTFIT" if complete else "SEARCH_LIMIT_REACHED"] += 1
    return candidates, dict(reasons), diagnostics
