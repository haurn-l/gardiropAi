"""Per-session graph of facts and constraints, without invented compatibility edges."""

import networkx as nx

from .contracts import Context, Item
from .knowledge import Card


def expand_graph(
    graph: nx.MultiGraph, context: Context, items: dict[str, Item], card_list: list[Card]
) -> nx.MultiGraph:
    result = graph.copy()
    previous_scores = {
        n: {k: v for k, v in d.items() if k in {"query_relevance", "query_context"}}
        for n, d in graph.nodes(data=True)
        if d.get("kind") == "item"
    }
    # Keep session graph, replace wardrobe facts on each snapshot. No unbounded turn history.
    result.remove_nodes_from(
        [
            n
            for n, d in result.nodes(data=True)
            if d.get("kind") in {"item", "role", "activity", "color", "card"}
        ]
    )
    session = ("session", context.session_id)
    result.add_node(
        session, kind="session", revision=context.revision, catalog=context.catalog_fingerprint
    )
    for item in items.values():
        node = ("item", item.id)
        result.add_node(node, kind="item")
        result.nodes[node].update(previous_scores.get(node, {}))
        role = ("role", item.role)
        result.add_node(role, kind="role")
        result.add_edge(node, role, relation="has_role", source=item.metadata_source)
        for kind, values in (("color", item.colors), ("activity", item.activities)):
            for value in values:
                target = (kind, value.casefold())
                result.add_node(target, kind=kind)
                result.add_edge(node, target, relation=f"has_{kind}", source=item.metadata_source)
        if item.id in context.locked_ids:
            result.add_edge(session, node, relation="locked", source="explicit_user")
        if item.id in context.current_ids:
            result.add_edge(session, node, relation="current", source="explicit_selection")
        if item.id in context.excluded_ids or item.id in context.turn_excluded_ids:
            result.add_edge(session, node, relation="excluded", source="explicit_user")
    for card in card_list:
        node = ("card", card.id)
        result.add_node(node, kind="card", effect=card.effect)
        result.add_edge(session, node, relation="applicable_guidance", evidence=card.evidence)
    return result


def activity_anchors(graph: nx.MultiGraph, activities: list[str]) -> set[str]:
    found = set()
    for activity in activities:
        node = ("activity", activity.casefold())
        if node in graph:
            found.update(n[1] for n in graph.neighbors(node) if n[0] == "item")
    return found


def decorate_graph(graph, context, catalog, queries, candidates):
    """Graph display reflects real heuristic findings; geometric layout is not a score."""
    items = catalog.items
    if queries is not None:
        for role, query in queries.vectors.items():
            for key, value in catalog.scores(query, queries.encoder).items():
                node = ("item", key)
                if items[key].role == role and node in graph:
                    graph.nodes[node]["query_relevance"] = value
                    graph.nodes[node]["query_context"] = {
                        "goal": context.goal.model_dump(),
                        "weather": context.weather.model_dump(),
                        "catalog": catalog.fingerprint,
                    }
    for candidate in candidates:
        for finding in candidate.findings:
            if finding["scope"] != "pair" or len(finding["item_ids"]) != 2:
                continue
            a, b = [("item", key) for key in finding["item_ids"]]
            if a in graph and b in graph:
                graph.add_edge(
                    a,
                    b,
                    key="styling:" + finding["card_id"],
                    relation="styling_evidence",
                    contribution=finding["contribution"],
                    status=finding["status"],
                    dimension=finding["dimension"],
                    card_id=finding["card_id"],
                    evidence=finding["sources"],
                    reason=finding["reason"],
                    missing=finding["missing"],
                    revision=context.revision,
                    semantics="editorial_heuristic_not_probability",
                )
    return graph
