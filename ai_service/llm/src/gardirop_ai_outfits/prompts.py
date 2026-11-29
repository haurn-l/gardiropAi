"""One compact, reproducible decision view, shared by training and inference."""

import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from jinja2 import Environment, StrictUndefined

from .combinations import POLICY_DESCRIPTION
from .contracts import BudgetUsage, Context, DecisionPacket
from .embeddings import digest
from .errors import CoreError

BudgetMeter = Callable[[str, dict], BudgetUsage]
SERIALIZATION_REVISION = "laya-choice-context04-v1"


def wire_questions(questions):
    choices = questions["selection"]["choices"]
    return {
        "selection": {
            "type": "choice",
            "instructions": "Etkin hedef, zorunlu kısıtlar ve mevcut bilgilerle en iyi TEK kombini seç. "
            "Stil kartları verilmişse koşul ve istisnalarıyla kullan. "
            "Hiçbir aday uygun değilse UYGUN_YOK seç; eksik özellikleri uydurma.",
            "criteria": {
                f"C{index:02}": f"Kombin C{index:02}; ayrıntılar candidates alanında."
                for index, _ in enumerate(choices, 1)
            }
            | {"UYGUN_YOK": "Hiçbir aday etkin zorunlu isteklere uygun değil."},
        }
    }


def input_digest(state, questions):
    return digest(
        {
            "state": state,
            "questions": wire_questions(questions),
            "candidate_map": questions["selection"]["choices"],
            "serialization_revision": SERIALIZATION_REVISION,
        }
    )


def validate_packet_binding(packet):
    expected = [c["id"] for c in packet.questions["selection"]["choices"]]
    if (
        packet.candidate_ids != expected
        or packet.candidate_order != expected
        or (packet.input_sha256 != input_digest(packet.state, packet.questions))
    ):
        raise CoreError("TAMPERED_CONTEXT", "Candidate mapping and exact model input must match")


def active_context(context):
    return {
        "revision": context.revision,
        "goal": context.goal.model_dump(exclude_none=True),
        "weather": context.weather.model_dump(exclude_none=True),
        "locked_ids": context.locked_ids,
        "preserved_ids": context.preserved_ids,
        "excluded_ids": sorted(set(context.excluded_ids + context.turn_excluded_ids)),
        "current_ids": context.current_ids,
        "unresolved_requests": context.unresolved_requests,
        "last_changes": {
            "set_fields": {
                k: v["after"] for k, v in context.last_changes.get("goal_fields", {}).items()
            },
            "superseded_occasion": context.last_changes.get("superseded_occasion", False),
        },
    }


def compact_item(item):
    return {
        "id": item.id,
        "role": item.role,
        "title": item.title,
        "subtype": item.subtype,
        "colors": item.colors,
        "accessory_type": item.accessory_type,
        "attributes": item.attributes.model_dump(exclude_none=True),
        "formality": item.formality,
        "temperature_range": [item.temperature_min, item.temperature_max],
    }


def compact_evidence(candidate, sent_ids):
    return [
        {
            k: f[k]
            for k in ["card_id", "scope", "dimension", "item_ids", "status", "reason", "missing"]
        }
        for f in candidate.findings
        if f["card_id"] in sent_ids and f["status"] != "advisory"
    ]


class PromptCompiler:
    def __init__(
        self,
        folder: Path,
        budget_meter: BudgetMeter | None = None,
        max_transport_chars: int = 100_000,
    ):
        self.template = Environment(undefined=StrictUndefined, autoescape=False).from_string(
            (folder / "decision.jinja").read_text(encoding="utf-8")
        )
        self.budget_meter, self.max_transport_chars = budget_meter, max_transport_chars

    def compile(
        self,
        context,
        catalog,
        candidates,
        cards,
        user_text,
        include_cards=True,
        freeze_candidates=False,
    ):
        included_cards = list(cards) if include_cards else []
        included_candidates = list(candidates)
        items = catalog.items
        trace = []
        while True:
            sent_ids = {c.id for c in included_cards}
            ids = sorted({i for c in included_candidates for i in c.item_ids})
            public_candidates = []
            for index, candidate in enumerate(included_candidates, 1):
                row = {"id": f"C{index:02}", "item_ids": candidate.item_ids}
                if include_cards:
                    row["applicable_card_ids"] = [
                        k for k in candidate.applicable_card_ids if k in sent_ids
                    ]
                    row["findings"] = compact_evidence(candidate, sent_ids)
                public_candidates.append(row)
            payload = {
                "schema_version": "outfit-decision-v3",
                "context": active_context(context),
                "hard_user_preferences": POLICY_DESCRIPTION,
                "latest_user_text": user_text,
                "items": [compact_item(items[i]) for i in ids],
                "candidates": public_candidates,
                "guidance_cards": [c.model_dump() for c in included_cards],
                "score_semantics": "Candidate order is not a measured quality probability; no scores supplied.",
            }
            state = self.template.render(
                payload_json=json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
            )
            questions = {
                "selection": {
                    "kind": "choice",
                    "choices": [{"id": c.id, "item_ids": c.item_ids} for c in included_candidates],
                    "allow_abstention": True,
                }
            }
            usage = self.budget_meter(state, questions) if self.budget_meter else None
            if usage is not None and not isinstance(usage, BudgetUsage):
                raise CoreError("INVALID_BUDGET_METER", "Return BudgetUsage for the full input")
            too_big = len(state) + len(json.dumps(questions)) > self.max_transport_chars or (
                usage is not None and usage.count > usage.limit
            )
            if not too_big:
                break
            if len(included_cards) > 2 and (freeze_candidates or len(included_candidates) <= 6):
                groups = Counter(c.group for c in included_cards)

                def card_cost(card, groups=groups):
                    links = sum(card.id in c.applicable_card_ids for c in included_candidates)
                    unique = 1 if groups[card.group] == 1 else 0
                    return (unique, links, card.priority, -len(json.dumps(card.model_dump())))

                removed = min(included_cards, key=card_cost)
                included_cards.remove(removed)
                trace.append({"removed_card": removed.id, "reason": "coverage_and_budget"})
            elif len(included_candidates) > 1 and not freeze_candidates:

                def redundancy(index):
                    current = set(included_candidates[index].item_ids)
                    return max(
                        len(current & set(c.item_ids)) / len(current | set(c.item_ids))
                        for j, c in enumerate(included_candidates)
                        if j != index
                    ), index

                index = max(range(len(included_candidates)), key=redundancy)
                removed = included_candidates.pop(index)
                trace.append({"removed_candidate": removed.id, "reason": "redundancy_and_budget"})
            elif len(included_cards) > 1:
                removed = included_cards.pop()
                trace.append({"removed_card": removed.id, "reason": "last_whole_card_budget_step"})
            else:
                raise CoreError(
                    "CONTEXT_TOO_LARGE",
                    "Active goals, fixed candidates and complete guidance cannot fit",
                )
        sent = [c.id for c in included_cards]
        fingerprint = input_digest(state, questions)
        if usage and usage.verified_for_model and usage.input_sha256 != fingerprint:
            raise CoreError(
                "UNBOUND_MODEL_BUDGET", "Token attestation is not bound to this exact input"
            )
        warnings = ["NO_DECISION_MODEL_EXECUTED"]
        if usage is None or not usage.verified_for_model:
            warnings.extend(["MODEL_TOKEN_BUDGET_UNVERIFIED", "LAYA_ADAPTER_PENDING"])
        if len(included_candidates) != len(candidates):
            warnings.append("CANDIDATES_REDUCED_TO_PRESERVE_STYLING_CONTEXT")
        return DecisionPacket(
            state=state,
            questions=questions,
            candidate_ids=[c.id for c in included_candidates],
            sent_card_ids=sent,
            omitted_card_ids=[c.id for c in cards if c.id not in sent],
            budget=usage,
            warnings=warnings,
            input_sha256=fingerprint,
            view="cards" if include_cards else "no_cards",
            candidate_order=[c.id for c in included_candidates],
            packing_trace=trace,
        )


def explanation_view(context: Context, catalog, candidate, sent_card_ids):
    if set(candidate.item_ids) != set(context.current_ids):
        raise CoreError("STALE_EXPLANATION", "Explain only the committed outfit")
    return {
        "context": active_context(context),
        "items": [compact_item(catalog.items[i]) for i in context.current_ids],
        "evidence": compact_evidence(candidate, set(sent_card_ids)),
        "allowed_item_ids": context.current_ids,
        "unverified_properties": "Absent facts are unknown; do not claim card causality from availability.",
    }
