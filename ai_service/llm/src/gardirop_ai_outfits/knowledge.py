"""Approved full-length styling cards, explicit conditions and provenance checks."""

import hashlib
import json
import re
import unicodedata
from functools import lru_cache
from itertools import combinations
from pathlib import Path

from pydantic import Field, ValidationError, model_validator

from .contracts import Context, Contract, Item, Role
from .embeddings import digest
from .errors import CoreError


def normalize(text: str) -> str:
    # Small immutable labels repeat across every candidate; do not retain user paragraphs.
    return _normalize_cached(text) if len(text) <= 512 else _normalize_raw(text)


@lru_cache(maxsize=4096)
def _normalize_cached(text: str) -> str:
    return _normalize_raw(text)


def _normalize_raw(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold().replace("ı", "i"))
    return " ".join(
        "".join(c if c.isalnum() else " " for c in text if not unicodedata.combining(c)).split()
    )


def label(text: str | None) -> str:
    return normalize(text or "").replace(" ", "")


SHIRTS = {"shirt", "shirts", "gomlek"}
JEANS = {"jean", "jeans", "kot", "denim"}
TEES = {"tshirt", "tshirts", "tee", "tisort"}
TROUSERS = {"pantolon", "pants", "trousers"} | JEANS
SKIRTS = {"skirt", "skirts", "etek"}
BLAZERS = {"blazer", "blazers"}
STRIPES = {"stripe", "stripes", "striped", "cizgi", "cizgili"}
CHECKS = {"check", "checked", "checks", "plaid", "ekose", "kareli", "gingham"}
FEATURES = {
    "shirt",
    "jean",
    "tee",
    "trouser",
    "skirt",
    "blazer",
    "dress",
    "colors2",
    "navy_outer",
    "navy_or_gray",
    "cream_navy",
    "white_item",
    "muted_color",
    "pattern1",
    "pattern2",
    "pattern3",
    "stripe2",
    "check2",
    "different_dominant2",
    "small_pattern2",
    "patterned_shirt",
    "volume2",
    "outer_length",
    "tie_lapel_collar",
    "hem_shoe",
    "collar",
    "texture",
    "finish",
    "brown_shoes",
    "suede_shoes",
    "belt",
    "bag",
    "socks",
    "accessory",
    "accessory2",
    "pocket_square",
}


def pattern_label(value: str | None) -> str:
    value = label(value)
    return "stripe" if value in STRIPES else "check" if value in CHECKS else value


def item_features(items: dict[str, Item]) -> set[str]:
    """Facts from explicit metadata only. Never infer attributes from the title or photo."""
    values = list(items.values())
    features = set()
    for name, role, allowed in [
        ("shirt", "upper", SHIRTS),
        ("jean", "lower", JEANS),
        ("tee", "upper", TEES),
        ("trouser", "lower", TROUSERS),
        ("skirt", "lower", SKIRTS),
        ("blazer", "outer", BLAZERS),
        ("dress", "upper", {"dress", "dresses", "elbise"}),
    ]:
        if any(i.role == role and label(i.subtype) in allowed for i in values):
            features.add(name)
    colored = [i for i in values if i.colors]
    if len(colored) >= 2:
        features.add("colors2")
    all_colors = {label(c) for i in values for c in i.colors}
    if any(
        i.role == "outer" and any(label(c) in {"navy", "lacivert"} for c in i.colors)
        for i in values
    ):
        features.add("navy_outer")
    if any(
        i.role in {"lower", "outer"}
        and any(
            label(c) in {"navy", "lacivert", "gray", "grey", "gri", "charcoal", "antrasit"}
            for c in i.colors
        )
        for i in values
    ):
        features.add("navy_or_gray")
    if all_colors & {"cream", "krem", "ivory", "fildisi"} and all_colors & {"navy", "lacivert"}:
        features.add("cream_navy")
    if all_colors & {"white", "beyaz", "cream", "krem", "ivory", "fildisi", "offwhite"}:
        features.add("white_item")
    if all_colors & {"olive", "zeytin", "sage", "adacayi", "burgundy", "bordo"}:
        features.add("muted_color")  # A search cue, not a claim that every such hue is neutral.
    patterns = [i for i in values if i.attributes.pattern_family and i.attributes.pattern_scale]
    if patterns:
        features.add("pattern1")
    if len(patterns) >= 2:
        features.add("pattern2")
    if len(patterns) >= 3:
        features.add("pattern3")
    if sum(label(i.attributes.pattern_family) in STRIPES for i in patterns) >= 2:
        features.add("stripe2")
    if sum(label(i.attributes.pattern_family) in CHECKS for i in patterns) >= 2:
        features.add("check2")
    if sum(i.attributes.pattern_scale == "small" for i in patterns) >= 2:
        features.add("small_pattern2")
    if any(
        pattern_label(a.attributes.pattern_family) != pattern_label(b.attributes.pattern_family)
        and a.attributes.pattern_prominence == b.attributes.pattern_prominence == "dominant"
        and a.attributes.pattern_scale != "small"
        and b.attributes.pattern_scale != "small"
        for a, b in combinations(patterns, 2)
    ):
        features.add("different_dominant2")
    if any(
        label(i.subtype) in SHIRTS and i.attributes.pattern_family and i.attributes.pattern_scale
        for i in values
    ):
        features.add("patterned_shirt")
    if any(i.role == "upper" and i.attributes.garment_volume for i in values) and any(
        i.role == "lower" and i.attributes.garment_volume for i in values
    ):
        features.add("volume2")
    if any(i.role == "outer" and i.attributes.length_category is not None for i in values):
        features.add("outer_length")
    if (
        any(
            i.role == "accessory"
            and label(i.accessory_type) in {"tie", "kravat"}
            and i.attributes.tie_width
            for i in values
        )
        and any(i.role == "outer" and i.attributes.lapel_width for i in values)
        and any(i.role == "upper" and i.attributes.collar_opening for i in values)
    ):
        features.add("tie_lapel_collar")
    if any(
        i.role == "lower" and i.attributes.hem_width and i.attributes.hem_length for i in values
    ) and any(i.role == "shoes" and i.attributes.shoe_visual_weight for i in values):
        features.add("hem_shoe")
    if any(i.role == "upper" and i.attributes.collar_type for i in values):
        features.add("collar")
    if any(i.attributes.surface_texture for i in values):
        features.add("texture")
    if any(i.attributes.surface_finish for i in values):
        features.add("finish")
    if any(
        i.role == "shoes"
        and any(label(c) in {"brown", "kahverengi", "cognac", "konyak"} for c in i.colors)
        for i in values
    ):
        features.add("brown_shoes")
    if any(i.role == "shoes" and label(i.attributes.material) in {"suede", "suet"} for i in values):
        features.add("suede_shoes")
    accessory_types = {label(i.accessory_type) for i in values if i.role == "accessory"}
    for name, aliases in {
        "belt": {"belt", "kemer"},
        "bag": {"bag", "canta"},
        "socks": {"socks", "corap"},
        "pocket_square": {"pocketsquare", "cepmendili"},
    }.items():
        if accessory_types & aliases:
            features.add(name)
    if any(i.role == "accessory" for i in values):
        features.add("accessory")
    if sum(i.role == "accessory" and bool(i.accessory_type) for i in values) >= 2:
        features.add("accessory2")
    return features


class Applicability(Contract):
    roles_all: list[Role] = Field(default_factory=list)
    features_all: list[str] = Field(default_factory=list)
    features_any: list[str] = Field(default_factory=list)
    requires_goal: bool = False
    classic_only: bool = False
    thermal_context: str | None = None
    style_any: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def safe_symbols(self):
        if not set(self.features_all + self.features_any) <= FEATURES:
            raise ValueError("Unsupported feature condition")
        if self.thermal_context not in {None, "hot", "cold", "mild"}:
            raise ValueError("Unsupported thermal context")
        return self


class Card(Contract):
    id: str
    statement: str = Field(min_length=1)
    group: str
    applies_when: str
    source_basis_paraphrase: str
    styling_instructions: list[str] = Field(min_length=4, max_length=4)
    candidate_comparison: str
    editorial_outfit_examples: list[str] = Field(min_length=2, max_length=2)
    exceptions: str = Field(min_length=1)
    editorial_interpretation_boundary: str
    retrieval_tags: list[str]
    evidence: list[dict]
    condition: Applicability
    effect: str
    priority: int
    keywords: list[str]
    status: str
    approved_content_sha256: str

    def approved_projection(self):
        data = self.model_dump()
        result = {key: data[key] for key in REVIEW_FIELDS if key not in {"title", "references"}}
        result.update(title=self.statement, references=self.evidence)
        return result


REVIEW_FIELDS = [
    "id",
    "group",
    "title",
    "applies_when",
    "source_basis_paraphrase",
    "references",
    "styling_instructions",
    "candidate_comparison",
    "editorial_outfit_examples",
    "exceptions",
    "editorial_interpretation_boundary",
    "retrieval_tags",
]
EFFECTS = {"styling_guidance", "color_guidance", "pattern_observation", "accessory_guidance"}


class KnowledgeBase:
    def __init__(self, folder: Path):
        sources = json.loads((folder / "sources.json").read_text(encoding="utf-8"))
        data = json.loads((folder / "cards.json").read_text(encoding="utf-8"))
        approval = json.loads((folder / "approval.json").read_text(encoding="utf-8"))
        approved_bytes = (folder / "approved_review.json").read_bytes()
        if approval.get("approved_by_user") is not True or hashlib.sha256(
            approved_bytes
        ).hexdigest() != approval.get("review_file_sha256"):
            raise CoreError("INVALID_KNOWLEDGE", "Approved review integrity failed")
        approved = json.loads(approved_bytes)["cards"]
        originals = {c["id"]: {k: c[k] for k in REVIEW_FIELDS} for c in approved}
        self.sources = {s["id"]: s for s in sources}
        if any(
            not re.fullmatch(r"[0-9a-f]{64}", s.get("sha256", ""))
            or type(s.get("pages")) is not int
            or s["pages"] < 1
            for s in sources
        ):
            raise CoreError("INVALID_KNOWLEDGE", "Invalid source checksum/page count")
        try:
            self._cards = [Card.model_validate(c) for c in data["cards"]]
        except ValidationError as exc:
            raise CoreError("INVALID_KNOWLEDGE", "Invalid card structure") from exc
        ids = {c.id for c in self._cards}
        if (
            len(self.sources) != len(sources)
            or len(ids) != len(self._cards)
            or ids != set(originals)
            or len(originals) != 40
        ):
            raise CoreError("INVALID_KNOWLEDGE", "Duplicate/missing approved source or card")
        for card in self._cards:
            if (
                card.effect not in EFFECTS
                or card.status != "USER_APPROVED_CORE"
                or card.approved_projection() != originals[card.id]
                or card.approved_content_sha256 != digest(originals[card.id])
            ):
                raise CoreError("INVALID_KNOWLEDGE", f"Approved card changed: {card.id}")
            if not card.evidence:
                raise CoreError("INVALID_KNOWLEDGE", "Missing provenance")
            for ref in card.evidence:
                source = self.sources.get(ref["source_id"])
                pages = ref.get("pdf_pages", [])
                if (
                    not source
                    or not pages
                    or any(type(p) is not int or not 1 <= p <= source["pages"] for p in pages)
                ):
                    raise CoreError("INVALID_KNOWLEDGE", "Invalid source/page")
        self.version = digest({"sources": sources, "cards": data, "approval": approval})
        from .rules import RuleEngine

        self.rule_engine = RuleEngine(self.cards, folder / "rules.json")
        self.version = digest({"knowledge": self.version, "rules": self.rule_engine.version})

    @property
    def cards(self):
        return [c.model_copy(deep=True) for c in self._cards]

    @staticmethod
    def applicable(card: Card, context: Context, items: dict[str, Item]) -> bool:
        rule = card.condition
        roles = {i.role for i in items.values()}
        features = item_features(items)
        if not set(rule.roles_all) <= roles or not set(rule.features_all) <= features:
            return False
        if rule.features_any and not set(rule.features_any) & features:
            return False
        if rule.requires_goal and not (
            context.goal.occasion or context.goal.dress_code or context.goal.style_goals
        ):
            return False
        style_text = normalize(" ".join(context.goal.style_goals))
        if rule.style_any and not any(normalize(term) in style_text for term in rule.style_any):
            return False
        classic = normalize(" ".join([context.goal.dress_code or "", *context.goal.style_goals]))
        if rule.classic_only and not {"classic", "classical", "klasik", "formal", "resmi"} & set(
            classic.split()
        ):
            return False
        return (
            rule.thermal_context is None or context.weather.thermal_context == rule.thermal_context
        )

    def select(
        self,
        context: Context,
        items: dict[str, Item],
        limit: int,
        outfit_ids: list[list[str]] | None = None,
        dense_provider=None,
        evidence_card_ids: list[str] | None = None,
    ) -> list[Card]:
        from .card_retrieval import CardRetriever, context_query

        sets = (
            [{i: items[i] for i in ids} for ids in outfit_ids]
            if outfit_ids is not None
            else [items]
        )
        applicable = [
            c for c in self.cards if any(self.applicable(c, context, subset) for subset in sets)
        ]
        query = context_query(context)
        dense = dense_provider.score(applicable, query) if dense_provider and applicable else None
        ranked = CardRetriever().rank(applicable, query, dense)
        # Prefer topical breadth in the context budget; this is not an aesthetic quota.
        by_id = {c.id: c for c in applicable}
        ranked_ids = {card.id: index for index, card in enumerate(ranked)}
        evidence_keys = sorted(
            set(evidence_card_ids or []) & by_id.keys(),
            key=lambda k: (ranked_ids[k], -by_id[k].priority, k),
        )
        chosen = [by_id[k] for k in evidence_keys][: max(1, limit // 2)]
        counts = {}
        for card in chosen:
            counts[card.group] = counts.get(card.group, 0) + 1
        for card in ranked:
            if (
                card.id not in {c.id for c in chosen}
                and counts.get(card.group, 0) < 2
                and len(chosen) < limit
            ):
                chosen.append(card)
                counts[card.group] = counts.get(card.group, 0) + 1
        chosen_ids = {card.id for card in chosen}
        chosen.extend(card for card in ranked if card.id not in chosen_ids)
        return chosen[:limit]

    @staticmethod
    def observations(cards: list[Card], items: list[Item]) -> list[str]:
        result = []
        patterns = [i for i in items if i.attributes.pattern_family and i.attributes.pattern_scale]
        for card in cards:
            if card.effect != "pattern_observation":
                continue
            for a, b in combinations(patterns, 2):
                family_a, family_b = (
                    label(a.attributes.pattern_family),
                    label(b.attributes.pattern_family),
                )
                same = pattern_label(family_a) == pattern_label(family_b)
                both_small = a.attributes.pattern_scale == b.attributes.pattern_scale == "small"
                matches = (
                    (card.id == "F15" and family_a in STRIPES and family_b in STRIPES)
                    or (card.id == "F16" and family_a in CHECKS and family_b in CHECKS)
                    or (
                        card.id == "F17"
                        and not same
                        and not both_small
                        and a.attributes.pattern_prominence
                        == b.attributes.pattern_prominence
                        == "dominant"
                        and "small" not in {a.attributes.pattern_scale, b.attributes.pattern_scale}
                    )
                    or (card.id == "F18" and both_small)
                )
                if matches:
                    result.append(
                        f"{card.id}:{a.id}:{b.id}:"
                        f"{a.attributes.pattern_scale}/{b.attributes.pattern_scale};"
                        "conditional_guidance_not_quality_score"
                    )
            if card.id == "F20" and len(patterns) >= 3:
                result.append(
                    "F20:three_or_more_known_patterns;review_family_and_scale_not_quality_score"
                )
        return result
