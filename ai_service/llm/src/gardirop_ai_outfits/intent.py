"""Conservative local Turkish intent grammar and auditable session-scoped updates.

No learned language understanding is claimed. Unsupported clauses remain explicit
unresolved data; an injected provider may implement the same typed contract.
"""

import re

from .contracts import GoalPatch, ParsedIntent
from .errors import CoreError
from .knowledge import SHIRTS, normalize

COLOR_ALIASES = {
    "siyah": "black",
    "black": "black",
    "beyaz": "white",
    "white": "white",
    "krem": "cream",
    "cream": "cream",
    "bej": "beige",
    "beige": "beige",
    "lacivert": "navy",
    "navy": "navy",
    "kahve": "brown",
    "kahverengi": "brown",
    "brown": "brown",
    "bordo": "burgundy",
    "burgundy": "burgundy",
    "zeytin": "olive",
    "olive": "olive",
    "yesil": "green",
    "green": "green",
    "mavi": "blue",
    "blue": "blue",
    "gri": "gray",
    "grey": "gray",
    "gray": "gray",
    "antrasit": "charcoal",
    "kirmizi": "red",
    "red": "red",
}


def canonical_color(value):
    key = normalize(value)
    return COLOR_ALIASES.get(key, key)


# Pair the target with its verb so a watch mentioned in a second command
# does not become a second replacement target.
REPLACE_VERB = (
    r"(?:degistir(?:ip|erek|elim|ir misin(?:iz)?|ebilir misin(?:iz)?)?"
    r"|yenile(?:yip|yerek|yelim|r misin(?:iz)?)?)"
)
SUGGEST_VERB = r"oner(?:elim|ir misin(?:iz)?|ebilir misin(?:iz)?)?"
JACKET_SUBTYPES = (
    "ceket",
    "kotceket",
    "dericeket",
    "jacket",
    "denimjacket",
    "leatherjacket",
    "blazer",
)
ADD_VERB = r"ekle(?:yelim|r misin|yebilir misin)?"
REPLACEMENT_TARGETS = (
    ("shoes", r"ayakkabi\w*", ()),
    ("lower", r"(?:pantolon\w*|pantalon\w*|alt parca\w*)", ()),
    ("upper", r"gomle\w*", SHIRTS),
    ("upper", r"(?:ust parca\w*|tisort\w*|kazak\w*)", ()),
    ("outer", r"(?:ceket\w*|blazer\w*)", JACKET_SUBTYPES),
    ("outer", r"(?:dis katman\w*|mont\w*|kaban\w*|palto\w*)", ()),
)
ACCESSORY_TARGETS = {"watch": r"saat\w*", "belt": r"kemer\w*", "hat": r"(?:sapka\w*|kasket\w*)"}


def edit_pattern(target, verb):
    return rf"\b{target} (?:lutfen )?{verb}\b"


def replacement_pattern(target):
    direct = edit_pattern(target, REPLACE_VERB)
    alternative = (
        rf"\b(?:{target} yerine )?(?:baska|farkli) (?:bir )?{target} "
        rf"(?:lutfen )?{SUGGEST_VERB}\b"
    )
    return rf"(?:{direct}|{alternative})"


class TurkishIntentProvider:
    revision = "tr-explicit-grammar-v4"

    def parse(self, message, context):
        text = normalize(message)
        data, evidence, recognized = {}, {}, False
        cancellation = r"\b\w+\s+(iptal|yok|olmayacak)\b"
        cancelled = bool(
            re.search(r"\b(iptal|plan degisti|bunun yerine)\b", text)
            or re.search(r"\b(toplanti\w*|ofis\w*|sunum\w*) (yok|olmayacak)\b", text)
        )
        # Test supported constructions, never broad substring mood/identity inference.
        events = [
            (
                r"\b(aksam yemegi|aksam yemegine|dinner)\b",
                "dinner",
                "classic smart casual",
                "polished",
            ),
            (
                r"\b(toplanti|toplantim|ofis|ofiste|sunum|sunumum|meeting|office)\b",
                "meeting",
                "classic smart casual",
                "polished",
            ),
            (
                r"\b(yuruyus|yuruyuse|kosu|kosuya|antrenman|antrenmana|spor yap|spor salon)\b",
                "sport",
                "sport",
                "sport",
            ),
            (
                r"\b(evde|dinlenmek|dinlenmeye|rahat bir gun)\b",
                "relaxation",
                "casual",
                "relaxed",
            ),
        ]
        matched_events = []
        for pattern, occasion, dress, mode in events:
            # An explicitly cancelled old occasion is not reactivated.
            remaining = re.sub(cancellation, "", text) if cancelled else text
            if re.search(pattern, remaining):
                matched_events.append(occasion)
                data.update(occasion=occasion, dress_code=dress, activity_mode=mode)
                recognized = True
        if not matched_events and re.search(r"\brahat bir kombin\b", text):
            data.update(occasion="relaxation", dress_code="casual", activity_mode="relaxed")
            recognized = True
        if cancelled and not data.get("occasion"):
            data.update(occasion=None, dress_code=None, activity_mode=None)
            recognized = True
        if re.search(r"\brahat\b|\bkonfor", text):
            data["comfort_priority"] = not bool(
                re.search(r"\brahat (olmasi )?(onemli degil|istemiyorum)\b", text)
            )
            recognized = True
            if (
                data["comfort_priority"]
                and data.get("activity_mode", context.goal.activity_mode) is None
                and not data.get("occasion")
            ):
                data.update(activity_mode="relaxed", dress_code="casual")
        if re.search(r"\b(acik|acik notr) (renk|renkler|ton|tonlar)", text):
            data["preferred_palette"] = ["light_neutrals"]
            recognized = True
        if re.search(r"\bkoyu (renk|renkler|ton|tonlar)", text):
            data["preferred_palette"] = ["deep_tones"]
            recognized = True
        styles = [
            key
            for pattern, key in [
                (r"\bsik\b|\belegan\b", "polished"),
                (r"\bminimal\b|\bsade\b", "minimal"),
                (r"\bold money\b", "old money"),
                (r"\bpreppy\b|\bprep\b", "preppy"),
            ]
            if re.search(pattern, text)
        ]
        if styles:
            data["style_goals"] = list(dict.fromkeys(context.goal.style_goals + styles))
            recognized = True
        exclusions = list(context.goal.excluded_colors)
        for color in COLOR_ALIASES:
            if re.search(
                r"\b"
                + color
                + r"(?:i|yi|u|yu)? (?:renk )?(istemiyorum|olmasin|kullanma|haric|yok)\b",
                text,
            ):
                value = COLOR_ALIASES[color]
                exclusions = list(dict.fromkeys([*exclusions, value]))
                data["excluded_colors"] = exclusions
                recognized = True
            if re.search(
                r"\b" + color + r"(?:i|yi)? (?:artik )?(kullanabilirsin|olabilir|serbest)\b", text
            ):
                exclusions = [c for c in exclusions if c != COLOR_ALIASES[color]]
                data["excluded_colors"] = exclusions
                recognized = True
        if re.search(r"\brenk (yasagi|kisitlamasi) (yok|kalksin)\b", text):
            data["excluded_colors"] = []
            recognized = True
        replacements = [
            (role, None, sorted(subtypes), pattern)
            for role, target, subtypes in REPLACEMENT_TARGETS
            if re.search(pattern := replacement_pattern(target), text)
        ]
        replacements += [
            ("accessory", kind, [], pattern)
            for kind, target in ACCESSORY_TARGETS.items()
            if re.search(pattern := replacement_pattern(target), text)
        ]
        change_role, change_accessory_type, change_subtypes, replace_pattern = (
            replacements[0] if len(replacements) == 1 else (None, None, [], None)
        )
        additions = {
            kind: pattern
            for kind, target in ACCESSORY_TARGETS.items()
            if re.search(pattern := edit_pattern(target, ADD_VERB), text)
        }
        recognized |= bool(replace_pattern or additions)
        # Keep unsupported residual detail even inside a partly understood clause.
        clauses = [x.strip() for x in re.split(r"[.;!?\n]+", message) if x.strip()]
        unresolved = []
        covered_patterns = [p for p, *_ in events] + [
            r"\brahat (olmasi )?(onemli degil|istemiyorum)\b",
            r"\brahat\b|\bkonfor\w*",
            r"\b(acik|acik notr|koyu) (renk\w*|ton\w*)",
            r"\brenk (yasagi|kisitlamasi) (yok|kalksin)\b",
            cancellation,
            r"\biptal\b|\bplan degisti\b|\bbunun yerine\b",
            r"\bminimal\b|\bsade\b|\bold money(?: tarzinda)?\b|\bpreppy\b|\bprep\b|\belegan\b",
        ]
        covered_patterns += [
            r"\b" + color + r"(?:i|yi|u|yu)? (?:renk )?(?:artik )?"
            r"(istemiyorum|olmasin|kullanma|haric|yok|kullanabilirsin|olabilir|serbest)\b"
            for color in COLOR_ALIASES
        ]
        if replace_pattern:
            covered_patterns += [replace_pattern, r"\bsadece\b"]
        if additions:
            covered_patterns += [*additions.values(), r"\bkombine\b"]
        stopwords = {
            "bugun",
            "var",
            "bir",
            "ve",
            "ama",
            "olsun",
            "istiyorum",
            "kullan",
            "lutfen",
            "cikiyorum",
            "gidecegim",
            "yapacagim",
            "yapmak",
            "icin",
            "ben",
            "de",
            "da",
            "giyinmek",
            "kombin",
            "kiyafet",
            "formal",
            "sik",
            "abartisiz",
            "dengeli",
        }
        for clause in clauses:
            residual = normalize(clause)
            for pattern in covered_patterns:
                residual = re.sub(pattern, " ", residual)
            residual = " ".join(w for w in residual.split() if w not in stopwords)
            if residual:
                unresolved.append(residual)
        if message and not recognized and not unresolved:
            unresolved = [message]
        evidence = {field: message for field in data}
        return ParsedIntent(
            patch=GoalPatch.model_validate(data),
            source=self.revision,
            evidence=evidence,
            change_role=change_role,
            change_accessory_type=change_accessory_type,
            change_subtypes=change_subtypes,
            add_accessories=list(additions),
            supersede_occasion=cancelled,
            unresolved=unresolved,
            clarification_required=len(set(matched_events)) > 1 and not cancelled,
        )


def apply_intent(context, parsed, explicit_patch, request_id):
    before = context.goal.model_dump()
    changes = parsed.patch.model_dump(exclude_unset=True)
    sources = {key: parsed.source for key in changes}
    if explicit_patch is not None:
        # Explicit typed input is authoritative; retain both origins in audit.
        changes.update(explicit_patch.model_dump(exclude_unset=True))
        sources.update({k: "EXPLICIT_TYPED_INPUT" for k in explicit_patch.model_fields_set})
    context.goal = GoalPatch.model_validate(changes).apply(context.goal)
    actual = {
        k: {"before": before[k], "after": getattr(context.goal, k)}
        for k in changes
        if before[k] != getattr(context.goal, k)
    }
    occasion_changed = before["occasion"] is not None and "occasion" in actual
    context.last_changes = {
        "request_id": request_id,
        "goal_fields": actual,
        "superseded_occasion": parsed.supersede_occasion or occasion_changed,
    }
    for field in changes:
        context.intent_sources[field] = {
            "scope": "session",
            "source": sources[field],
            "request_id": request_id,
            "evidence": parsed.evidence.get(field) if sources[field] == parsed.source else None,
        }
    if parsed.supersede_occasion or occasion_changed:
        context.superseded_goals = (
            context.superseded_goals
            + [
                {
                    "occasion": before["occasion"],
                    "dress_code": before["dress_code"],
                    "request_id": request_id,
                }
            ]
        )[-16:]
    notes = list(dict.fromkeys(context.unresolved_requests + parsed.unresolved))
    if len(notes) > 16 or sum(map(len, notes)) > 12_000:
        raise CoreError(
            "INTENT_CONTEXT_TOO_LARGE", "Resolve outstanding requests before continuing"
        )
    context.unresolved_requests = notes
