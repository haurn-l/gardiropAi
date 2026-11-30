"""One garment per role; one accessory per subtype, enforced before ranking."""

from collections import Counter
from itertools import combinations, islice, product


def accessory_key(item):
    # Missing subtype is one unknown slot, never permission to repeat accessories.
    return item.accessory_type or "__unspecified__"


def accessory_capacity(items, config):
    selected = [item for item in items if item.role == "accessory"]
    counts = Counter(accessory_key(item) for item in selected)
    return len(selected) <= config.max_accessories and all(
        count <= config.accessory_type_limit for count in counts.values()
    )


def matches_edit_option(option, role, items, context):
    required = set(context.turn_required_accessories) if role == "accessory" else set()
    if required and not required <= {accessory_key(items[i]) for i in option}:
        return False
    if not (context.preserved_ids or context.turn_excluded_ids):
        return True
    previous = [items[i] for i in context.current_ids if i in items and items[i].role == role]
    extra = required - {accessory_key(i) for i in previous}
    return len(option) == len(previous) + len(extra)


def accessory_choices(fixed, free, items, required, config, limit):
    """Enumerate valid subtype-distinct options and count truncation exactly."""
    fixed_types = {accessory_key(items[i]) for i in fixed}
    groups = {}
    for item_id in free:
        key = accessory_key(items[item_id])
        if key not in fixed_types:
            groups.setdefault(key, []).append(item_id)
    minimum = max(0, 1 - len(fixed)) if required else 0
    maximum = min(len(groups), config.max_accessories - len(fixed))
    if maximum < minimum:
        return [], False
    # Coefficients of product(1 + group_size*x), bounded by the slot capacity.
    counts = [1] + [0] * maximum
    for group in groups.values():
        for count in range(maximum, 0, -1):
            counts[count] += counts[count - 1] * len(group)
    expected = sum(counts[minimum : maximum + 1])

    def choices():
        for count in range(minimum, maximum + 1):
            for selected_types in combinations(groups, count):
                for ids in product(*(groups[key] for key in selected_types)):
                    yield list(fixed) + list(ids)

    result = list(islice(choices(), limit))
    return result, expected > len(result)
