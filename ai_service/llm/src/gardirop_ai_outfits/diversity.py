"""Exact greedy diversity selection with incremental maximum overlap updates."""


def diverse(rows, limit, score, items, enabled=True):
    unique = {tuple(sorted(row)): row for row in rows}
    # Preserve the old score evaluation order and every tie-break. Only repeated work is removed.
    scores = {key: score(row) for key, row in unique.items()}
    sets = {key: set(row) for key, row in unique.items()}
    ranked = sorted(unique, key=lambda key: (-scores[key], key))
    if not enabled:
        return [unique[key] for key in ranked[:limit]]
    signatures = {}
    for key in ranked:
        signature = (
            any(items[i].role == "outer" for i in key),
            sum(items[i].role == "accessory" for i in key),
        )
        signatures.setdefault(signature, key)
    chosen = list(signatures.values())[:limit]
    remaining = [key for key in ranked if key not in set(chosen)]

    def overlap(a, b):
        return len(sets[a] & sets[b]) / len(sets[a] | sets[b])

    maximum = {key: max((overlap(key, old) for old in chosen), default=0) for key in remaining}
    while remaining and len(chosen) < limit:
        best = min(remaining, key=lambda key: (-(scores[key] - 0.05 * maximum[key]), key))
        chosen.append(best)
        remaining.remove(best)
        for key in remaining:
            maximum[key] = max(maximum[key], overlap(key, best))
    return [unique[key] for key in sorted(chosen, key=lambda key: (-scores[key], key))]
