"""Grounded narration of an already committed outfit; never chooses garments."""

import json
import re
import threading
import time
from collections import OrderedDict
from pathlib import Path

from pydantic import Field, ValidationError

from .contracts import Contract
from .embeddings import digest
from .errors import CoreError
from .knowledge import normalize
from .narration_plan import display_name, editorial_plan
from .rag import validate_outfit


class NarrationPacket(Contract):
    owner_id: str
    session_id: str
    revision: int
    catalog_fingerprint: str
    knowledge_version: str
    policy_fingerprint: str
    item_ids: list[str]
    data: dict
    input_sha256: str


class NarrationDraft(Contract):
    aciklama: str = Field(min_length=80, max_length=2000)
    tavsiye_id: str = Field(default="NONE", min_length=1, max_length=50)
    baslik: str | None = Field(default=None, min_length=3, max_length=80)


class NarrationResult(Contract):
    status: str
    session_id: str
    revision: int
    item_ids: list[str]
    explanation: str
    conversation_title: str | None = None
    tips: list[str]
    model_revision: str
    prompt_sha256: str
    input_sha256: str
    card_ids: list[str]
    neural_inference: bool
    fallback_reason: str | None = None
    replayed: bool = False
    metrics: dict = Field(default_factory=dict)


COLOR_WORDS = {
    "cream": ("krem",),
    "ivory": ("fildisi", "krem", "ekru"),
    "white": ("beyaz",),
    "offwhite": ("ekru", "krem", "kirik beyaz"),
    "navy": ("lacivert",),
    "blue": ("mavi",),
    "brown": ("kahverengi", "kahve", "konyak"),
    "cognac": ("konyak",),
    "beige": ("bej",),
    "black": ("siyah",),
    "green": ("yesil", "zeytin"),
    "olive": ("zeytin", "yesil"),
    "burgundy": ("bordo",),
    "gray": ("gri", "antrasit"),
    "grey": ("gri", "antrasit"),
    "charcoal": ("antrasit", "gri"),
    "silver": ("gumus",),
    "red": ("kirmizi",),
    "yellow": ("sari",),
}
MATERIAL_WORDS = {
    "wool": ("yun",),
    "woolblend": ("yun",),
    "cotton": ("pamuk",),
    "linen": ("keten",),
    "leather": ("deri",),
    "suede": ("suet",),
    "silk": ("ipek",),
    "cashmere": ("kasmir",),
    "polyester": ("polyester",),
    "tweed": ("tuvit",),
}
GARMENT_WORDS = {
    "shirt": ("gomlek",),
    "gomlek": ("gomlek",),
    "tshirt": ("tisort",),
    "kazak": ("kazak",),
    "sweater": ("kazak",),
    "hirka": ("hirka",),
    "pantolon": ("pantolon",),
    "jean": ("jean", "kot"),
    "sort": ("sort",),
    "esofman": ("esofman",),
    "palto": ("palto",),
    "kaban": ("kaban",),
    "blazer": ("blazer", "ceket"),
    "ceket": ("ceket",),
    "mont": ("mont",),
    "bot": ("bot",),
    "cizme": ("cizme",),
    "loafer": ("loafer",),
    "sneaker": ("spor ayakkabi",),
    "saat": ("saat",),
    "kemer": ("kemer",),
    "kasket": ("kasket",),
    "sapka": ("sapka",),
    "baseballcap": ("beyzbol", "baseball", "kep"),
}


def _stem(value):
    return normalize(value).replace(" ", "")


def tip_options(items, goal):
    # FINAL_CHECK remains an accepted legacy provider token, without visible advice.
    # New paragraph workers use NONE; HTTP retains tips=[] for compatibility.
    return {"NONE": "", "FINAL_CHECK": ""}


def build_narration_packet(session, catalog, knowledge, config):
    context = session.context
    if context.status == "CLOSED" or not context.current_ids or session.selected is None:
        raise CoreError("NO_COMMITTED_OUTFIT", "Commit an outfit before narration")
    if set(session.selected.item_ids) != set(context.current_ids):
        raise CoreError("STALE_EXPLANATION", "Selection and committed items differ")
    if context.catalog_fingerprint != catalog.fingerprint:
        raise CoreError("STALE_CATALOG", "Wardrobe changed before narration")
    if context.knowledge_version != knowledge.version:
        raise CoreError("STALE_KNOWLEDGE", "Knowledge changed before narration")
    validate_outfit(context.current_ids, context, catalog, config)
    items = [catalog.items[key] for key in context.current_ids]
    cards = knowledge.select(
        context,
        catalog.items,
        2,
        outfit_ids=[context.current_ids],
        evidence_card_ids=session.selected.applicable_card_ids,
    )
    palette_card = next((c for c in knowledge.cards if c.id == "F07"), None)
    if (
        palette_card is not None
        and palette_card.id not in {c.id for c in cards}
        and knowledge.applicable(palette_card, context, {i.id: i for i in items})
    ):
        cards.append(palette_card)
    # New card retrieval is grounded in the final outfit, independent of selector packing.
    data = {
        "active_request_text": context.latest_user_text,
        "goal": context.goal.model_dump(exclude_none=True),
        "weather": context.weather.model_dump(exclude_none=True),
        "items": [
            dict(
                id=i.id,
                title=i.title,
                display_name=display_name(i),
                role=i.role,
                subtype=i.subtype,
                colors=i.colors,
                accessory_type=i.accessory_type,
                attributes=i.attributes.model_dump(exclude_none=True),
            )
            for i in items
        ],
        "locked_ids": context.locked_ids,
        "unresolved_requests": context.unresolved_requests,
        "requested_accessories": context.last_changes.get("requested_accessories", []),
        "styling_cards": [
            dict(
                id=c.id,
                statement=c.statement,
                instructions=c.styling_instructions,
                exceptions=c.exceptions,
            )
            for c in cards
        ],
        "tip_options": tip_options(items, context.goal),
        "editorial_plan": editorial_plan(items, context, cards),
        "model_context_policy": "SOURCE_BOUND_TURKISH_PLAN_V1_FULL_CARDS_RETAINED_FOR_AUDIT",
        "limits": "Missing facts are unknown. Styling guidance is editorial, not proof of model causality.",
    }
    identity = dict(
        owner_id=context.owner_id,
        session_id=context.session_id,
        revision=context.revision,
        catalog_fingerprint=catalog.fingerprint,
        knowledge_version=knowledge.version,
        policy_fingerprint=context.policy_fingerprint or "",
        item_ids=list(context.current_ids),
        data=data,
    )
    return NarrationPacket(**identity, input_sha256=digest(identity))


def narration_messages(packet, prompt_dir):
    folder = Path(prompt_dir)
    system = (folder / "narrator_system.txt").read_text(encoding="utf-8")
    # Full card prose stays in the packet/RAG; only applied, selected-outfit guidance is sent.
    plan = " ".join(row["text"] for row in packet.data["editorial_plan"])
    messages = [{"role": "system", "content": system}, {"role": "user", "content": plan}]
    return messages, digest(
        {"system": system, "serialization": "turkish_editorial_plan_v2_natural_no_tips"}
    )


def _mentioned(text, term):
    # Turkish suffixes are allowed after a complete base word; substring collisions are avoided.
    return bool(re.search(r"(?<!\w)" + re.escape(term) + r"\w*", text))


def validate_narration(raw, packet):
    try:
        draft = NarrationDraft.model_validate_json(raw)
    except (ValueError, ValidationError) as exc:
        raise CoreError(
            "NARRATION_INVALID_JSON", "Expected a narration object with the supported fields"
        ) from exc
    if draft.baslik is not None:
        if not 2 <= len(draft.baslik.split()) <= 7 or any(
            x in draft.baslik for x in ["\n", "\r", "http", "<", ">", "```"]
        ):
            raise CoreError("NARRATION_INVALID_TITLE", "Expected a short, plain conversation title")
    text = normalize(draft.aciklama)
    if not 35 <= len(draft.aciklama.split()) <= 115:
        raise CoreError("NARRATION_LENGTH", "Expected a concise Turkish explanation")
    if draft.tavsiye_id not in packet.data["tip_options"]:
        raise CoreError(
            "NARRATION_INVALID_TIP", "Advice must refer to an available grounded option"
        )
    banned = [
        "<think",
        "</think",
        "```",
        "http://",
        "https://",
        "system prompt",
        "kesinlikle usume",
        "asla usume",
        "su gecirmez",
        "gun boyu rahat",
        "herkes sana",
        "kusursuz vucut",
        "zayif goster",
        "satinal",
        "satin al",
        "eski kalp",
        "eski para",
        "hem hem",
        "koyak",
    ]
    if any(term in text or term in draft.aciklama.casefold() for term in banned):
        raise CoreError("NARRATION_UNSUPPORTED_CLAIM", "Unsupported guarantee or control text")
    if any(
        phrase in text
        for phrase in [
            "hazirladik",
            "dengeli bir taban",
            "gorunumun karakteri",
            "yeni bilgi",
            "baslik",
            "paragraf",
            "json",
            "kelimelik",
            "ek yorum",
        ]
    ):
        raise CoreError(
            "NARRATION_LANGUAGE", "Keep the source meaning without canned promotional phrases"
        )
    if "saat parcalarinin" in text:
        raise CoreError(
            "NARRATION_LANGUAGE",
            "Use 'saat, diğer parçaların arasında' instead of 'saat parçalarının arasında'",
        )
    if re.search(r"[\u3400-\u9fff\u0400-\u04ff]", draft.aciklama):
        raise CoreError("NARRATION_LANGUAGE", "Expected Turkish, without mixed-script output")
    if packet.data["weather"].get("thermal_context") == "cold" and "sicak hava" in text:
        raise CoreError(
            "NARRATION_WEATHER_CONFLICT", "Cold context cannot be described as hot weather"
        )
    items = packet.data["items"]
    accessory_words = {"watch": ("saat",), "belt": ("kemer",), "hat": ("sapka", "kasket", "kep")}
    for kind in packet.data.get("requested_accessories", []):
        if not any(_mentioned(text, word) for word in accessory_words[kind]):
            raise CoreError("NARRATION_MISSING_ACCESSORY", "Mention the requested accessory")
    colors = {_stem(v) for i in items for v in i["colors"]}
    materials = {_stem(i["attributes"].get("material", "")) for i in items}
    # Titles are not visual truth. Explicit material metadata alone grants material claims.
    for values, mapping in [(colors, COLOR_WORDS), (materials, MATERIAL_WORDS)]:
        permitted = set()
        for value in values:
            permitted.update(mapping.get(value, (value,)))
        for aliases in mapping.values():
            for alias in aliases:
                if _mentioned(text, alias) and alias not in permitted:
                    raise CoreError(
                        "NARRATION_UNSUPPORTED_ATTRIBUTE", "Unverified color/material: " + alias
                    )
    allowed = set()
    for item in items:
        allowed.update(GARMENT_WORDS.get(_stem(item.get("subtype") or ""), ()))
        if item["role"] == "shoes":
            allowed.add("ayakkabi")
        allowed.update(
            {"belt": ("kemer",), "watch": ("saat",), "hat": ("sapka",)}.get(
                item["accessory_type"], ()
            )
        )
        if item["attributes"].get("headwear_style") == "flat_cap":
            allowed.add("kasket")
        if item["attributes"].get("headwear_style") == "baseball_cap":
            allowed.update(GARMENT_WORDS["baseballcap"])
    for aliases in GARMENT_WORDS.values():
        for alias in aliases:
            if _mentioned(text, alias) and alias not in allowed:
                raise CoreError(
                    "NARRATION_UNSELECTED_GARMENT", "Explanation introduced another garment"
                )
    # Check direct color/garment phrases (e.g. "lacivert kazak") against that item.
    # This is a lexical guard, not a complete semantic fact checker.
    for item in items:
        family = GARMENT_WORDS.get(_stem(item.get("subtype") or ""), ())
        permitted = {
            alias
            for color in item["colors"]
            for alias in COLOR_WORDS.get(_stem(color), (normalize(color),))
        }
        for garment in family:
            for aliases in COLOR_WORDS.values():
                for color in aliases:
                    pattern = (
                        r"(?<!\w)"
                        + re.escape(color)
                        + r"\s+(?:(?:orgu|deri|kumas|yaka|regular|fit)\s+){0,2}"
                        + re.escape(garment)
                        + r"\w*"
                    )
                    if color not in permitted and re.search(pattern, text):
                        # Multiple selected garments of the same subtype can have different colors.
                        peers = [
                            peer
                            for peer in items
                            if _stem(peer.get("subtype") or "") == _stem(item.get("subtype") or "")
                        ]
                        if not any(
                            color in COLOR_WORDS.get(_stem(c), (normalize(c),))
                            for peer in peers
                            for c in peer["colors"]
                        ):
                            raise CoreError(
                                "NARRATION_ATTRIBUTE_MISMATCH",
                                "Color assigned to the wrong garment",
                            )
    return draft


def repair_source_spelling(text, packet):
    """One observed spelling repair, only when both selected facts and source plan prove it.

    This does not make any unknown color/garment admissible. The unchanged full
    validator still runs after this edit; repairs are recorded in output metrics.
    """
    cognac_belt = any(
        i.get("role") == "accessory"
        and i.get("accessory_type") == "belt"
        and any(_stem(c) == "cognac" for c in i.get("colors", []))
        for i in packet.data["items"]
    )
    plan = " ".join(row["text"] for row in packet.data["editorial_plan"])
    if cognac_belt and re.search(r"(?<!\w)konyak(?!\w)", plan, re.IGNORECASE):
        corrected, count = re.subn(r"(?<!\w)koyak(?!\w)", "konyak", text, flags=re.IGNORECASE)
        if count:
            return corrected, [
                {
                    "from": "koyak",
                    "to": "konyak",
                    "count": count,
                    "basis": "SELECTED_COGNAC_BELT_AND_SOURCE_PLAN",
                }
            ]
    return text, []


def normalize_model_output(raw, packet):
    """Parse the single-call title/explanation output; retain legacy paragraph support."""
    if raw.lstrip().startswith("{"):
        try:
            payload = json.loads(raw)
            text = payload["aciklama"]
        except (ValueError, TypeError, KeyError) as exc:
            raise CoreError("NARRATION_INVALID_JSON", "Expected title/explanation JSON") from exc
        if not isinstance(text, str):
            raise CoreError("NARRATION_INVALID_JSON", "Explanation must be text")
    else:
        text = raw.strip()
        payload = {"aciklama": text, "tavsiye_id": "NONE"}
        heading = re.search(r"(?:^|\n)\s*Başlık\s*:\s*([^\n]+)\s*$", text, flags=re.IGNORECASE)
        if heading:
            payload["baslik"] = heading.group(1).strip()
            text = text[: heading.start()].strip()
    text, repairs = repair_source_spelling(text, packet)
    payload["aciklama"] = text.strip()
    return json.dumps(payload, ensure_ascii=False), repairs


def fallback_text(packet):
    # Honest, deterministic output when generation cannot be accepted; never mislabeled as Qwen.
    return " ".join(row["text"] for row in packet.data["editorial_plan"])


class NarrationService:
    """Bounded owner/revision-aware cache; inference runs outside the session lock."""

    def __init__(self, harness, provider, prompt_dir, capacity=64):
        if capacity < 1:
            raise ValueError("Positive cache capacity required")
        self.harness, self.provider, self.prompt_dir = harness, provider, Path(prompt_dir)
        self.capacity, self.cache, self.lock = capacity, OrderedDict(), threading.RLock()

    def explain(self, owner_id, session_id, revision, catalog):
        started = time.perf_counter()
        h = self.harness
        session = h.store.snapshot(owner_id, session_id)
        if session.context.revision != revision:
            raise CoreError("STALE_REVISION", "Refresh before narration")
        if session.context.policy_fingerprint != h.policy_fingerprint():
            raise CoreError("STALE_POLICY", "Rebuild the outfit after policy changes")
        packet = build_narration_packet(session, catalog, h.knowledge, h.config)
        messages, prompt_hash = narration_messages(packet, self.prompt_dir)
        key = digest([packet.input_sha256, prompt_hash, self.provider.model_revision])
        with self.lock:
            cached = self.cache.get(key)
            if cached:
                self.cache.move_to_end(key)
                return cached.model_copy(deep=True, update={"replayed": True})
        reason, draft, metrics = None, None, {}
        attempts = []
        for attempt in range(2):
            try:
                response = self.provider.generate(messages)
                metrics = response.get("metrics", {})
                attempts.append(metrics)
                if response.get("truncated"):
                    raise CoreError(
                        "NARRATION_TRUNCATED", "Model did not finish within output budget"
                    )
                raw = response["text"]
                output_format = getattr(self.provider, "output_format", None)
                if output_format in {
                    "turkish_paragraph_v1",
                    "turkish_narration_json_v2",
                    "turkish_narration_title_v3",
                }:
                    raw, repairs = normalize_model_output(raw, packet)
                    metrics["sourceBoundSpellingRepairs"] = repairs
                draft = validate_narration(raw, packet)
                if (
                    output_format in {"turkish_narration_json_v2", "turkish_narration_title_v3"}
                    and not draft.baslik
                ):
                    raise CoreError(
                        "NARRATION_TITLE_REQUIRED",
                        "Expected a conversation title in the same response",
                    )
                break
            except CoreError as exc:
                reason = exc.code
                if attempt == 0:
                    messages = messages + [
                        {
                            "role": "user",
                            "content": (
                                "Önceki deneme kabul edilmedi: "
                                + reason
                                + " ("
                                + exc.message
                                + "). Yalnız verilen "
                                "metindeki parça adlarına dayan. Beklenen yanıt biçimini koru; yeni özellik ekleme."
                            ),
                        }
                    ]
        current = h.store.snapshot(owner_id, session_id)
        if (
            current.generation != session.generation
            or h.policy_fingerprint() != packet.policy_fingerprint
        ):
            raise CoreError(
                "STALE_EXPLANATION", "Session changed while the explanation was generated"
            )
        explanation = draft.aciklama if draft else fallback_text(packet)
        if draft:
            replacement = next(
                (row for row in packet.data["editorial_plan"] if row.get("replacement")), None
            )
            if replacement:
                title = next(
                    item["title"]
                    for item in packet.data["items"]
                    if item["id"] == replacement["item_ids"][0]
                )
                if normalize(title) not in normalize(explanation):
                    explanation = f"{replacement['text']} {explanation}"

        result = NarrationResult(
            status="GENERATED" if draft else "FALLBACK",
            session_id=session_id,
            revision=revision,
            item_ids=packet.item_ids,
            explanation=explanation,
            conversation_title=draft.baslik if draft else None,
            tips=[],
            model_revision=self.provider.model_revision,
            prompt_sha256=prompt_hash,
            input_sha256=packet.input_sha256,
            card_ids=[card["id"] for card in packet.data["styling_cards"]],
            neural_inference=bool(getattr(self.provider, "neural_inference", False))
            and bool(attempts),
            fallback_reason=None if draft else reason,
            metrics=dict(
                metrics,
                attempts=attempts,
                attempts_count=len(attempts),
                service_total_ms=(time.perf_counter() - started) * 1000,
            ),
        )
        if result.status == "GENERATED":
            with self.lock:
                self.cache[key] = result.model_copy(deep=True)
                while len(self.cache) > self.capacity:
                    self.cache.popitem(last=False)
        return result
