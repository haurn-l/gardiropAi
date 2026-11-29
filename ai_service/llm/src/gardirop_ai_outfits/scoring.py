"""Separate retrieval, pair compatibility and whole-outfit heuristic signals."""

from collections import defaultdict

from .rules import evidence_scores


def score_outfit(ids, scores, items, findings, config):
    per_role = defaultdict(list)
    for key in ids:
        per_role[items[key].role].append(scores[key])
    # Multiple accessories have one role's influence, not multiple independent votes.
    relevance = sum(sum(v) / len(v) for v in per_role.values()) / max(1, len(per_role))
    evidence = evidence_scores(findings, config.use_whole_rules)
    total = (
        relevance
        if config.mode == "baseline"
        else (
            config.relevance_weight * relevance
            + config.graph_weight * evidence["pair"]
            + config.whole_weight * evidence["outfit"]
        )
    )
    return relevance, evidence, total
