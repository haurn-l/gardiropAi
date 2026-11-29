"""Source-bound styling rules. These are editorial heuristics, not learned probabilities."""

import json
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError

from .contracts import Context, Contract, Item
from .embeddings import digest
from .errors import CoreError
from .knowledge import (
    BLAZERS,
    TROUSERS,
    Card,
    KnowledgeBase,
    label,
    normalize,
    pattern_label,
)


class RuleSpec(Contract):
    card_id: str
    approved_content_sha256: str
    scope: Literal["pair", "outfit", "advisory", "action"]
    dimension: Literal["color", "pattern", "silhouette", "texture", "formality", "accessory"]
    evaluator: str
    required_metadata: list[str]
    interpretation: str = Field(min_length=20)
    scoring_boundary: str = Field(min_length=20)
    classic_only: bool = False
    weight: float = Field(default=1.0, gt=0, le=1, allow_inf_nan=False)


class Finding(Contract):
    card_id: str
    scope: str
    dimension: str
    item_ids: list[str]
    status: Literal["support", "tension", "unknown", "advisory"]
    contribution: float = Field(ge=-1, le=1, allow_inf_nan=False)
    reason: str
    known_facts: dict
    missing: list[str] = Field(default_factory=list)
    sources: list[dict]
    exceptions: str
    interpretation: str
    weight: float


COLORS = {
    "lacivert": "navy",
    "navy": "navy",
    "gri": "gray",
    "gray": "gray",
    "grey": "gray",
    "antrasit": "charcoal",
    "charcoal": "charcoal",
    "komurgrisi": "charcoal",
    "beyaz": "white",
    "white": "white",
    "kirikbeyaz": "ivory",
    "ivory": "ivory",
    "fildisi": "ivory",
    "offwhite": "ivory",
    "krem": "cream",
    "cream": "cream",
    "kahverengi": "brown",
    "brown": "brown",
    "konyak": "cognac",
    "cognac": "cognac",
    "siyah": "black",
    "black": "black",
    "bej": "beige",
    "beige": "beige",
    "mavi": "blue",
    "blue": "blue",
    "kirmizi": "red",
    "red": "red",
}


def colors(item: Item) -> set[str]:
    return {COLORS.get(label(c), label(c)) for c in item.colors}


def classic(context: Context) -> bool:
    text = normalize(" ".join([context.goal.dress_code or "", *context.goal.style_goals]))
    return bool({"classic", "classical", "klasik", "formal", "resmi"} & set(text.split()))


def creative(context: Context) -> bool:
    text = normalize(" ".join(context.goal.style_goals))
    return any(x in text for x in ("eclectic", "eklektik", "yaratici", "experimental"))


def target(items, left_role, right_role):
    left = next((i for i in items if i.role == left_role), None)
    right = next((i for i in items if i.role == right_role), None)
    return (left, right) if left and right and left.id != right.id else None


def verdict(value, reason, missing=()):
    return value, reason, list(missing)


def pair_value(name: str, items: list[Item], context: Context):
    a, b = items
    if name in {"stripe_scale", "check_scale", "dominant_scale", "tiny_patterns"}:
        fa, fb = (
            pattern_label(a.attributes.pattern_family),
            pattern_label(b.attributes.pattern_family),
        )
        if not fa or not fb or fa in {"solid", "duz", "plain"} or fb in {"solid", "duz", "plain"}:
            return None
        if name == "stripe_scale" and (fa, fb) != ("stripe", "stripe"):
            return None
        if name == "check_scale" and (fa, fb) != ("check", "check"):
            return None
        if name == "dominant_scale" and (
            fa == fb
            or a.attributes.pattern_prominence != "dominant"
            or b.attributes.pattern_prominence != "dominant"
        ):
            return None
        sa, sb = a.attributes.pattern_scale, b.attributes.pattern_scale
        if not sa or not sb:
            return verdict(None, "Known patterned pair; scale is missing", ["pattern_scale"])
        if name == "tiny_patterns":
            return (
                verdict(-1, "Two small patterns: compare a larger/solid alternative")
                if sa == sb == "small"
                else None
            )
        if name == "dominant_scale":
            if "small" in {sa, sb}:
                return None  # F18 owns this exception.
            return verdict(
                1 if sa == sb else -1, "Dominant different families: compare visual scale"
            )
        return verdict(1 if sa != sb else -1, "Classic same-family pattern scale distinction")
    if name == "navy_blazer":
        pair = target(items, "outer", "lower")
        if not pair:
            return None
        outer, lower = pair
        if (
            label(outer.subtype) not in BLAZERS
            or "navy" not in colors(outer)
            or label(lower.subtype) not in TROUSERS
        ):
            return None
        if not lower.colors:
            return verdict(None, "Trouser color unknown", ["lower.colors"])
        if colors(lower) & {"gray", "charcoal", "beige"}:
            return verdict(1, "Known navy blazer with the card's separate-trouser color option")
        return verdict(0, "Other trouser colors are not automatically incompatible")
    if name == "brown_classic":
        shoes = next((i for i in items if i.role == "shoes"), None)
        other = next((i for i in items if i.role in {"lower", "outer"}), None)
        if not shoes or not other or not colors(shoes) & {"brown", "cognac"}:
            return None
        if not other.colors:
            return verdict(None, "Companion color unknown", ["companion.colors"])
        return (
            verdict(1, "Classic brown footwear with navy/charcoal")
            if colors(other) & {"navy", "charcoal"}
            else None
        )
    if name == "leather_belt":
        belt = next(
            (
                i
                for i in items
                if i.role == "accessory" and label(i.accessory_type) in {"belt", "kemer"}
            ),
            None,
        )
        shoes = next((i for i in items if i.role == "shoes"), None)
        if not belt or not shoes:
            return None
        if label(belt.attributes.material) not in {"leather", "deri"}:
            return verdict(None, "Leather-belt premise is not established", ["belt.material"])
        if not belt.colors or not shoes.colors:
            return verdict(None, "Belt/footwear colors unknown", ["colors"])

        def family(cs):
            return {"brown" if c == "cognac" else c for c in cs}

        if family(colors(belt)) & family(colors(shoes)):
            return verdict(
                1, "Classic leather belt/footwear color family link; not an exact pigment claim"
            )
        return verdict(
            0, "Contrast is not a universal violation; bag colors are never penalized here"
        )
    if name == "tonal_texture":
        if not any(
            term in normalize(" ".join(context.goal.style_goals))
            for term in ("tonal", "tonsurton", "ton sur ton")
        ):
            return None
        if not a.colors or not b.colors or not colors(a) & colors(b):
            return None
        ta, tb = a.attributes.surface_texture, b.attributes.surface_texture
        if not ta or not tb:
            return verdict(
                None, "Tonal color link known; texture variation unverified", ["surface_texture"]
            )
        return (
            verdict(1, "Explicit tonal goal and distinct known textures")
            if label(ta) != label(tb)
            else verdict(0, "Same texture does not prove a poor tonal outfit")
        )
    if name == "classic_texture":
        ta, tb = a.attributes.surface_texture, b.attributes.surface_texture
        if not ta or not tb:
            return None
        return (
            verdict(1, "Known matching texture descriptor in a classic context")
            if label(ta) == label(tb)
            else verdict(0, "Different descriptors alone do not establish texture conflict")
        )
    if name == "hem_shoe":
        pair = target(items, "lower", "shoes")
        if not pair:
            return None
        lower, shoes = pair
        hem, weight = lower.attributes.hem_width, shoes.attributes.shoe_visual_weight
        if not hem or not weight:
            return verdict(
                None, "Hem/footwear visual weight unknown", ["hem_width", "shoe_visual_weight"]
            )
        if (hem, weight) in {("narrow", "light"), ("regular", "medium"), ("wide", "heavy")}:
            return verdict(
                1, "Editorial classic visual-weight correspondence; alternatives remain allowed"
            )
        return verdict(0, "Different visual weights may be intentional; no automatic penalty")
    return None


def outfit_value(name: str, items: list[Item], context: Context):
    if name == "cream_navy_cognac":
        palette = {c for item in items for c in colors(item)}
        return (
            verdict(1, "Card's cream/navy/cognac palette option is present")
            if palette & {"cream", "ivory"} and {"navy", "cognac"} <= palette
            else None
        )
    if name == "tie_lapel_collar":
        upper = next((i for i in items if i.role == "upper"), None)
        outer = next((i for i in items if i.role == "outer"), None)
        tie = next(
            (
                i
                for i in items
                if i.role == "accessory" and label(i.accessory_type) in {"tie", "kravat"}
            ),
            None,
        )
        if not (upper and outer and tie):
            return None
        values = [
            upper.attributes.collar_opening,
            outer.attributes.lapel_width,
            tie.attributes.tie_width,
        ]
        if any(v is None for v in values):
            return verdict(
                None,
                "Collar/lapel/tie width unknown",
                ["collar_opening", "lapel_width", "tie_width"],
            )
        return (
            verdict(1, "Consistent known collar/lapel/tie scale")
            if len(set(values)) == 1
            else verdict(
                0, "Unequal categories warrant inspection, not a universal incompatibility"
            )
        )
    if name == "hot_heavy_layer":
        if context.weather.thermal_context != "hot":
            return None
        outer = next((i for i in items if i.role == "outer"), None)
        if not outer:
            return verdict(0, "A warm-weather outfit need not include an outer layer")
        if outer.attributes.thermal_weight is None:
            return verdict(
                None,
                "Outer-layer weight is unknown; garment name is not thermal evidence",
                ["outer.thermal_weight"],
            )
        return (
            verdict(
                -1, "Explicitly heavy outer layer in hot context; inspect user/environment needs"
            )
            if outer.attributes.thermal_weight == "heavy"
            else verdict(0, "Light/medium is not a thermal-comfort guarantee")
        )
    if name == "sock_echo":
        lower = next((i for i in items if i.role == "lower"), None)
        upper = next((i for i in items if i.role == "upper"), None)
        socks = [
            i
            for i in items
            if i.role == "accessory" and label(i.accessory_type) in {"socks", "corap"}
        ]
        if not lower or not socks or not any(i.role == "shoes" for i in items):
            return None
        if not lower.colors or any(not s.colors for s in socks):
            return verdict(None, "Sock/trouser color unknown", ["socks.colors", "lower.colors"])
        if any(colors(s) & (colors(lower) | (colors(upper) if upper else set())) for s in socks):
            return verdict(1, "Sock color continues trouser or echoes upper color")
        return verdict(0, "A different sock color is not automatically wrong")
    if name == "three_patterns":
        patterned = [
            i
            for i in items
            if pattern_label(i.attributes.pattern_family) not in {"", "plain", "solid", "duz"}
        ]
        if len(patterned) < 3:
            return None
        if any(not i.attributes.pattern_scale for i in patterned):
            return verdict(None, "Whole-outfit pattern scale missing", ["pattern_scale"])
        return verdict(
            0,
            "Three-plus patterns require family/scale review under F20; no invented universal penalty",
        )
    return None


PAIR_EVALUATORS = {
    "stripe_scale",
    "check_scale",
    "dominant_scale",
    "tiny_patterns",
    "navy_blazer",
    "brown_classic",
    "leather_belt",
    "tonal_texture",
    "classic_texture",
    "hem_shoe",
}
OUTFIT_EVALUATORS = {
    "cream_navy_cognac",
    "tie_lapel_collar",
    "hot_heavy_layer",
    "sock_echo",
    "three_patterns",
}


class RuleEngine:
    def __init__(self, cards: list[Card], path: Path):
        self.cards = {c.id: c.model_copy(deep=True) for c in cards}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if raw["schema_version"] != 1:
                raise ValueError("Unsupported rule schema")
            self.rules = [RuleSpec.model_validate(r) for r in raw["rules"]]
            if len(self.rules) != 40 or {r.card_id for r in self.rules} != set(self.cards):
                raise ValueError("Exactly 40 unique card mappings are required")
            for r in self.rules:
                if r.approved_content_sha256 != self.cards[r.card_id].approved_content_sha256:
                    raise ValueError("Rule is bound to a different approved card")
                allowed = (
                    PAIR_EVALUATORS
                    if r.scope == "pair"
                    else OUTFIT_EVALUATORS
                    if r.scope == "outfit"
                    else {"guidance"}
                )
                if r.evaluator not in allowed:
                    raise ValueError("Evaluator is not in the executable allowlist")
        except (ValueError, KeyError, ValidationError) as exc:
            raise CoreError("INVALID_RULEBOOK", str(exc)) from exc
        self.version = digest(raw)

    def evaluate(
        self,
        items: list[Item],
        context: Context,
        pair_only=False,
        include_pairs=True,
        include_guidance=True,
    ) -> list[Finding]:
        findings = []
        for rule in self.rules:
            card = self.cards[rule.card_id]
            if rule.classic_only and (not classic(context) or creative(context)):
                continue
            if rule.scope in {"advisory", "action"}:
                if (
                    pair_only
                    or not include_guidance
                    or not KnowledgeBase.applicable(card, context, {i.id: i for i in items})
                ):
                    continue
                bindings = [
                    (
                        items,
                        verdict(0, "Full approved styling guidance; no automatic numeric judgment"),
                    )
                ]
            elif rule.scope == "pair":
                if not include_pairs:
                    continue
                bindings = [
                    (list(pair), pair_value(rule.evaluator, list(pair), context))
                    for pair in combinations(sorted(items, key=lambda x: x.id), 2)
                ]
            else:
                if pair_only:
                    continue
                bindings = [(items, outfit_value(rule.evaluator, items, context))]
            for bound, result in bindings:
                if result is None:
                    continue
                value, reason, missing = result
                advisory = rule.scope in {"advisory", "action"} or value == 0
                status = (
                    "unknown"
                    if value is None
                    else "advisory"
                    if advisory
                    else "support"
                    if value > 0
                    else "tension"
                )
                facts = {
                    i.id: {
                        "role": i.role,
                        "subtype": i.subtype,
                        "colors": i.colors,
                        "accessory_type": i.accessory_type,
                        "attributes": {
                            k: v
                            for k, v in i.attributes.model_dump().items()
                            if k in rule.required_metadata
                        },
                        "metadata_source": i.metadata_source,
                        "attribute_sources": i.attribute_sources,
                    }
                    for i in bound
                }
                findings.append(
                    Finding(
                        card_id=rule.card_id,
                        scope=rule.scope,
                        dimension=rule.dimension,
                        item_ids=sorted(i.id for i in bound),
                        status=status,
                        contribution=0.0 if value is None else float(value),
                        reason=reason,
                        known_facts=facts,
                        missing=missing,
                        sources=card.evidence,
                        exceptions=card.exceptions,
                        interpretation=rule.interpretation,
                        weight=rule.weight,
                    )
                )
        return findings

    def coverage(self, items: list[Item], context: Context) -> list[dict]:
        rows = []
        all_findings = self.evaluate(items, context)
        for rule in self.rules:
            findings = [f for f in all_findings if f.card_id == rule.card_id]

            def present(field):
                return any(
                    (
                        getattr(i, field, None)
                        if field
                        in {"colors", "subtype", "formality", "style_tags", "accessory_type"}
                        else getattr(i.attributes, field, None)
                    )
                    not in (None, [], "")
                    for i in items
                )

            rows.append(
                {
                    "card_id": rule.card_id,
                    "scope": rule.scope,
                    "evaluator": rule.evaluator,
                    "required_metadata": rule.required_metadata,
                    "applicable_or_reviewable": bool(findings),
                    "numeric_findings": sum(f.status in {"support", "tension"} for f in findings),
                    "unknown_findings": sum(f.status == "unknown" for f in findings),
                    "missing": sorted({s for f in findings for s in f.missing}),
                    "fields_absent_everywhere": [
                        f for f in rule.required_metadata if not present(f)
                    ],
                    "required_fields_not_scanned_as_facts": True,
                    "interpretation": rule.interpretation,
                    "scoring_boundary": rule.scoring_boundary,
                    "sources": self.cards[rule.card_id].evidence,
                }
            )
        return rows


def evidence_scores(findings: list[Finding], use_whole=True):
    """Bound each dimension; unknowns are reported and are not negative judgments."""
    result = {}
    for scope in ("pair", "outfit"):
        dimensions = defaultdict(list)
        considered = 0
        known = 0
        # Same card/binding cannot vote twice.
        unique = {(f.card_id, tuple(f.item_ids)): f for f in findings if f.scope == scope}
        for f in unique.values():
            considered += 1
            if f.status != "unknown":
                known += 1
            # Including unknown as zero moderates evidence, never imposes a negative score.
            dimensions[f.dimension].append(f.contribution * f.weight)
        per_dimension = [sum(v) / len(v) for v in dimensions.values()]
        result[scope] = sum(per_dimension) / len(per_dimension) if per_dimension else 0.0
        result[scope + "_coverage"] = known / considered if considered else 0.0
        result[scope + "_known"] = known
        result[scope + "_considered"] = considered
    if not use_whole:
        result["outfit"] = 0.0
    return result
