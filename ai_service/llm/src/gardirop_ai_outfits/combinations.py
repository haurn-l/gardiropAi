"""Explicit Enes B02 preferences; hard gates, never presented as book-derived facts."""

from .knowledge import label, normalize

POLICY_VERSION = "enes-styling-preferences-v2"
POLICY_SOURCE = "EXPLICIT_USER_PREFERENCE_B02_FOLLOWUP"
POLICY_DESCRIPTION = {
    "version": POLICY_VERSION,
    "source": POLICY_SOURCE,
    "scope": "application",
    "rules": {
        "SHORTS_WITH_JACKET_OR_COAT": "Şortla ceket, blazer, mont, palto veya kaban seçilmez.",
        "SWEATPANTS_WITH_TAILORED_OUTER": "Eşofmanla blazer, palto veya kaban seçilmez.",
        "SWEATPANTS_INTENT_REQUIRED": "Eşofman için açık sportif veya rahat kullanım niyeti gerekir.",
        "SWEATPANTS_DRESS_CODE_CONFLICT": "Resmî/özenli giyim gereksinimi eşofman seçimine izin vermez.",
        "RELAXED_SWEATPANTS_WITH_OUTER": "Sportif olmayan rahat kullanımda eşofman dış katmansız seçilir.",
        "TROUSERS_REQUIRE_BELT": "Kumaş pantolon veya jean seçildiğinde bir kemer bulunur; eşofman ve şort bu zorunluluğa dahil değildir.",
        "SMART_OUTFIT_REQUIRES_WATCH": "Şıklık vurgusu veya özenli kıyafet gereksiniminde bir saat bulunur.",
        "SMART_HAT_MUST_BE_KNOWN_FLAT_CAP": "Şık kullanımda şapka seçilecekse doğrulanmış kasket olur; baseball cap ve türü bilinmeyen şapka seçilmez.",
        "COLD_SMART_WARM_OUTER_REQUIRED": "Soğuk (upstream cold veya en fazla 10 °C) ve şık kullanımda bilinen kalın dış katman gerekir; sıcak havada kaban zorlanmaz.",
    },
    "unknown_intent": "Eşofman seçilmez; diğer alt giyim seçenekleri aranır.",
    "not_a_universal_fashion_rule": True,
}

SHORTS = {"sort", "sortlar", "short", "shorts", "bermuda", "bermudashorts"}
SWEATPANTS = {"esofman", "esofmanalti", "sweatpants", "jogger", "joggers", "trackpants"}
POLISHED_CODES = {
    "formal",
    "resmi",
    "business",
    "professional",
    "smart",
    "preppy",
    "classic",
    "klasik",
}
TAILORED_OUTER = {
    "blazer",
    "blazers",
    "palto",
    "kaban",
    "overcoat",
    "topcoat",
    "coat",
    "woolcoat",
    "trenchcoat",
    "trenckot",
}
JACKETS = TAILORED_OUTER | {
    "ceket",
    "jacket",
    "kotceket",
    "denimjacket",
    "dericeket",
    "leatherjacket",
    "mont",
    "spormont",
    "sportsjacket",
    "sportjacket",
    "puffer",
    "pufferjacket",
    "bomber",
    "bomberjacket",
    "windbreaker",
    "rainjacket",
    "yagmurluk",
    "fleecejacket",
    "polaroduncugomlegi",
    "polargomlek",
    "overshirt",
    "shacket",
}


def sweatpants(item):
    # Structured subtype only; never infer garment identity from an untrusted title.
    return item.role == "lower" and label(item.subtype) in SWEATPANTS


def item_reason(item, context):
    from .styling_policy import item_rejection

    reason = item_rejection(item, context)
    if reason:
        return reason
    if sweatpants(item):
        if set(normalize(context.goal.dress_code or "").split()) & POLISHED_CODES:
            return "SWEATPANTS_DRESS_CODE_CONFLICT"
        if context.goal.activity_mode not in {"sport", "relaxed"}:
            return "SWEATPANTS_INTENT_REQUIRED"
    return None


def violations(items, context):
    """Monotone on partial outfits: safe to apply before beam/exact ranking."""
    found = set()
    outers = [i for i in items if i.role == "outer"]
    if any(i.role == "lower" and label(i.subtype) in SHORTS for i in items) and any(
        label(i.subtype) in JACKETS for i in outers
    ):
        found.add("SHORTS_WITH_JACKET_OR_COAT")
    if any(sweatpants(i) for i in items):
        if any(label(i.subtype) in TAILORED_OUTER for i in outers):
            found.add("SWEATPANTS_WITH_TAILORED_OUTER")
        for item in items:
            reason = item_reason(item, context)
            if reason:
                found.add(reason)
        if context.goal.activity_mode == "relaxed" and outers:
            found.add("RELAXED_SWEATPANTS_WITH_OUTER")
    return sorted(found)
