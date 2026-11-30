"""Enes' explicit presentation preferences, separate from book-derived evidence."""

from .knowledge import label, normalize

POLISHED = {
    "formal",
    "resmi",
    "business",
    "professional",
    "smart",
    "preppy",
    "classic",
    "klasik",
    "polished",
    "sik",
    "elegan",
}
TROUSERS = {
    "pantolon",
    "pantolonlar",
    "trouser",
    "trousers",
    "pants",
    "jean",
    "jeans",
    "kot",
    "kotpantolon",
    "chinos",
    "chino",
}
COATS = {"kaban", "palto", "coat", "overcoat", "topcoat", "woolcoat"}


def polished(context):
    terms = set(normalize(context.goal.dress_code or "").split())
    terms.update(word for style in context.goal.style_goals for word in normalize(style).split())
    return context.goal.activity_mode == "polished" or bool(terms & POLISHED)


def cold_polished(context):
    temperature = context.weather.temperature_c
    return polished(context) and (
        context.weather.thermal_context == "cold" or temperature is not None and temperature <= 10
    )


def belt_needed(items):
    return any(i.role == "lower" and label(i.subtype) in TROUSERS for i in items)


def item_rejection(item, context):
    if (
        polished(context)
        and item.accessory_type == "hat"
        and item.attributes.headwear_style != "flat_cap"
    ):
        return "SMART_HAT_MUST_BE_KNOWN_FLAT_CAP"
    return None


def requirements(items, context, complete=True):
    """Missing required pieces are checked only on complete outfits, never prefixes."""
    found = []
    if cold_polished(context):
        outers = [i for i in items if i.role == "outer"]
        if (outers or complete) and not any(i.attributes.thermal_weight == "heavy" for i in outers):
            found.append("COLD_SMART_WARM_OUTER_REQUIRED")
    if complete:
        types = {i.accessory_type for i in items if i.role == "accessory"}
        if belt_needed(items) and "belt" not in types:
            found.append("TROUSERS_REQUIRE_BELT")
        if polished(context) and "watch" not in types:
            found.append("SMART_OUTFIT_REQUIRES_WATCH")
    return found


def reserve_pool(role, ranked, fixed, items, context, maximum):
    """Reserve mandatory accessory families before global cosine truncation."""
    reserved = list(fixed)
    families = []
    if role == "accessory":
        families.extend(
            lambda i, kind=kind: i.accessory_type == kind
            for kind in context.turn_required_accessories
        )
        if any(i.role == "lower" and label(i.subtype) in TROUSERS for i in items.values()):
            families.append(lambda i: i.accessory_type == "belt")
        if polished(context):
            families.append(lambda i: i.accessory_type == "watch")
    if role == "outer" and cold_polished(context):
        families += [
            lambda i: label(i.subtype) in COATS and i.attributes.thermal_weight == "heavy",
            lambda i: i.attributes.thermal_weight == "heavy",
        ]
    for predicate in families:
        if not any(predicate(items[i]) for i in reserved):
            choice = next((i for i in ranked if predicate(items[i])), None)
            if choice:
                reserved.append(choice)
    return list(dict.fromkeys(reserved + ranked))[:maximum]
