"""Compare optimized greedy search to the previous algorithm, including ties and duplicates."""

import random
from types import SimpleNamespace

from gardirop_ai_outfits.diversity import diverse


def reference(rows, limit, score, items, enabled=True):
    unique = {tuple(sorted(row)): row for row in rows}
    ranked = sorted(unique.values(), key=lambda row: (-score(row), tuple(sorted(row))))
    if not enabled:
        return ranked[:limit]
    signatures = {}
    for row in ranked:
        signature = (
            any(items[i].role == "outer" for i in row),
            sum(items[i].role == "accessory" for i in row),
        )
        signatures.setdefault(signature, row)
    chosen = list(signatures.values())[:limit]
    remaining = [r for r in ranked if tuple(sorted(r)) not in {tuple(sorted(x)) for x in chosen}]
    while remaining and len(chosen) < limit:

        def adjusted(row):
            overlap = max(
                (len(set(row) & set(old)) / len(set(row) | set(old)) for old in chosen), default=0
            )
            return score(row) - 0.05 * overlap

        best = min(remaining, key=lambda row: (-adjusted(row), tuple(sorted(row))))
        chosen.append(best)
        remaining.remove(best)
    return sorted(chosen, key=lambda row: (-score(row), tuple(sorted(row))))


def test_greedy_diversity_matches_reference_across_generated_pools():
    rng = random.Random(29)
    items = {
        str(i): SimpleNamespace(role=["upper", "lower", "outer", "accessory"][i % 4])
        for i in range(16)
    }
    for n in range(160):
        rows = [rng.sample(list(items), rng.randint(1, 8)) for _ in range(rng.randint(0, 100))]
        weights = {key: rng.choice([0.0, 0.2, 0.21, 0.5]) for key in items}

        def score(row, weights=weights):
            return sum(weights[i] for i in sorted(row)) / len(row)

        limit = rng.randint(0, 32)
        enabled = n % 3 != 0
        assert diverse(rows, limit, score, items, enabled) == reference(
            rows, limit, score, items, enabled
        )


def test_catalog_subset_is_copy_safe():
    from gardirop_ai_outfits.demo import fixture

    catalog, _ = fixture()
    key = catalog.row_ids[0]
    copy = catalog.items_for([key, "missing"])
    assert set(copy) == {key}
    original = catalog.items[key].title
    copy[key].title = "modified"
    assert catalog.items_for([key])[key].title == original
