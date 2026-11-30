"""Source-bound editorial plan. Qwen rewrites this plan, never reasons over the wardrobe."""

from .knowledge import label

COLORS_TR = {
    "cream": "krem",
    "ivory": "krem",
    "offwhite": "ekru",
    "white": "beyaz",
    "navy": "lacivert",
    "blue": "mavi",
    "brown": "kahverengi",
    "cognac": "konyak",
    "beige": "bej",
    "black": "siyah",
    "green": "yeşil",
    "olive": "zeytin yeşili",
    "burgundy": "bordo",
    "gray": "gri",
    "grey": "gri",
    "charcoal": "antrasit",
    "silver": "gümüş renkli",
    "red": "kırmızı",
}
SUBTYPES_TR = {
    "tshirt": "tişört",
    "tee": "tişört",
    "polo": "polo yaka tişört",
    "sweater": "kazak",
    "kazak": "kazak",
    "shirt": "gömlek",
    "gomlek": "gömlek",
    "pantolon": "pantolon",
    "trousers": "pantolon",
    "jean": "jean",
    "jeans": "jean",
    "shorts": "şort",
    "sort": "şort",
    "sweatpants": "eşofman",
    "esofman": "eşofman",
    "blazer": "blazer",
    "ceket": "ceket",
    "jacket": "ceket",
    "palto": "palto",
    "kaban": "kaban",
    "overcoat": "palto",
    "bot": "bot",
    "cizme": "çizme",
    "sneaker": "spor ayakkabı",
    "sneakers": "spor ayakkabı",
    "loafer": "loafer",
    "hirka": "hırka",
    "kemer": "kemer",
    "saat": "saat",
    "sapka": "şapka",
}


def display_name(item):
    color = " ve ".join(COLORS_TR[label(c)] for c in item.colors[:2] if label(c) in COLORS_TR)
    subtype = SUBTYPES_TR.get(
        label(item.subtype),
        {
            "upper": "üst parça",
            "lower": "alt parça",
            "outer": "dış katman",
            "shoes": "ayakkabı",
            "accessory": "aksesuar",
        }[item.role],
    )
    if item.attributes.headwear_style == "flat_cap":
        subtype = "kasket"
    if item.accessory_type == "watch":
        subtype = "kadranlı saat" if "kadran" in item.title.casefold() else "saat"
    if item.accessory_type == "belt" and item.attributes.material == "leather":
        subtype = "deri kemer"
    if label(item.subtype) in {"kazak", "sweater"} and item.attributes.surface_texture == "knitted":
        subtype = "örgü kazak"
    if label(item.subtype) == "bot" and "chelsea" in item.title.casefold():
        subtype = "Chelsea bot"
    return " ".join(v for v in [color, subtype] if v)


def editorial_plan(items, context, cards):
    """Applied paraphrases of approved cards, scoped to explicit item facts and the goal."""
    by_role = {i.role: i for i in items if i.role != "accessory"}
    accessories = {i.accessory_type: i for i in items if i.role == "accessory"}
    sources = {c.id for c in cards}
    rows = []

    def add(text, ids, card_ids=(), *, replacement=False):
        rows.append(
            dict(
                text=text,
                item_ids=ids,
                card_ids=[i for i in card_ids if i in sources],
                interpretation="EDITORIAL_PARAPHRASE_NOT_MEASURED_AESTHETIC_PROOF",
                replacement=replacement,
            )
        )

    occasion = {
        "meeting": "toplantın",
        "dinner": "akşam yemeği",
        "sport": "sportif planın",
        "relaxation": "günlük planın",
    }.get(context.goal.occasion, "bugünkü planın")
    upper, lower = by_role.get("upper"), by_role.get("lower")
    replacement_role = context.last_changes.get("replacement_role")
    edited_base = by_role.get(replacement_role) if replacement_role in {"upper", "lower"} else None
    if edited_base:
        changed_part = "üst parçayı" if edited_base.role == "upper" else "alt parçayı"
        add(
            f"{edited_base.title} ile {changed_part} yeniledim.",
            [edited_base.id],
            ["F01", "F07"],
            replacement=True,
        )
    elif upper and lower:
        ending = (
            " fazla resmîye kaçmadan şık bir seçim."
            if context.goal.occasion in {"meeting", "dinner"} and "F05" in sources
            else " birlikte sade bir başlangıç oluşturuyor."
        )
        add(
            display_name(upper).capitalize()
            + " ile "
            + display_name(lower)
            + ", "
            + occasion
            + " için"
            + ending,
            [upper.id, lower.id],
            ["F01", "F05", "F07"],
        )
    elif upper or lower:
        item = upper or lower
        add(display_name(item).capitalize() + " kombinin başlangıç parçası.", [item.id], ["F01"])
    outer = by_role.get("outer")
    if outer:
        if replacement_role == "outer":
            add(outer.title + " ile dış katmanı yeniledim.", [outer.id], ["F05"], replacement=True)
        elif (
            label(outer.subtype) == "blazer"
            and upper
            and label(upper.subtype) in {"tshirt", "tee"}
            and "F05" in sources
        ):
            add(
                display_name(outer).capitalize()
                + " görünümü toparlarken tişört, kombinin fazla resmî durmasını önlüyor.",
                [outer.id, upper.id],
                ["F05"],
            )
        elif (
            outer.attributes.thermal_weight == "heavy" and context.weather.thermal_context == "cold"
        ):
            add(
                display_name(outer).capitalize() + " bu ikiliye klasik bir kış havası katıyor.",
                [outer.id],
                ["F05"],
            )
        else:
            add(
                display_name(outer).capitalize() + " de bu parçaların üzerine geliyor.",
                [outer.id],
                ["F05"],
            )
    shoes, belt = by_role.get("shoes"), accessories.get("belt")
    if shoes and belt:
        warm = "brown" in shoes.colors and bool({"brown", "cognac"} & set(belt.colors))
        ending = " arasında hoş bir renk bağı var." if warm else " de kombine eşlik ediyor."
        add(
            display_name(shoes).capitalize() + " ile " + display_name(belt) + ending,
            [shoes.id, belt.id],
            ["F07", "F35"],
        )
    elif shoes:
        add(display_name(shoes).capitalize() + " de kombine eşlik ediyor.", [shoes.id], ["F05"])
    watch, hat = accessories.get("watch"), accessories.get("hat")
    finishing = [i for i in [watch, hat] if i]
    if finishing:
        add(
            " ve ".join(display_name(i) for i in finishing).capitalize()
            + " de görünümü tamamlıyor.",
            [i.id for i in finishing],
            ["F07"],
        )
    return rows
