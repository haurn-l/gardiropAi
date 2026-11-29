"""Pinned Laya serializer bridge. No weights, downloads or SDK import on core import."""

import copy

from .contracts import BudgetUsage
from .decision import DecisionOutput, validate_decision
from .errors import CoreError
from .prompts import SERIALIZATION_REVISION, input_digest, validate_packet_binding, wire_questions


class LayaBudgetMeter:
    def __init__(self, agent, model_revision, tokenizer_id, max_len=8192, head_max_len=1024):
        if not model_revision or not tokenizer_id:
            raise CoreError("UNPINNED_LAYA", "Pin checkpoint and tokenizer before measuring")
        self.agent, self.model_revision, self.tokenizer_id = agent, model_revision, tokenizer_id
        self.max_len, self.head_max_len = max_len, head_max_len

    def __call__(self, state, questions):
        wire = wire_questions(questions)
        internal = {k: self.agent._to_internal(q) for k, q in wire.items()}
        encoded = self.agent._encode_state(
            state, list(wire), internal, max_len=self.max_len, head_max_len=self.head_max_len
        )
        counts = []
        for row in encoded:
            if row["options"]["options_distinct"] != len(wire["selection"]["criteria"]):
                raise CoreError(
                    "COLLAPSED_LAYA_OPTIONS", "All options and abstention must remain distinct"
                )
            counts.append(
                self.max_len + 1 if row["state_stats"].get("truncated") else len(row["ids"])
            )
        return BudgetUsage(
            count=max(counts),
            limit=self.max_len,
            tokenizer_id=self.tokenizer_id,
            verified_for_model=True,
            model_revision=self.model_revision,
            input_sha256=input_digest(state, questions),
            serialization_revision=SERIALIZATION_REVISION,
        )


def training_row(packet, selected_candidate_ids):
    """Same state/questions as runtime; caller supplies audited human targets only."""
    validate_packet_binding(packet)
    if not packet.budget or not packet.budget.verified_for_model:
        raise CoreError(
            "UNVERIFIED_MODEL_CONTEXT", "Verify exact model input before training export"
        )
    if packet.input_sha256 != input_digest(packet.state, packet.questions):
        raise CoreError("TAMPERED_CONTEXT", "Recompile changed input")
    if (
        packet.budget.input_sha256 != packet.input_sha256
        or packet.budget.count > packet.budget.limit
    ):
        raise CoreError("UNVERIFIED_MODEL_CONTEXT", "Budget must attest the exact fitting input")
    targets = list(selected_candidate_ids)
    if len(targets) != len(set(targets)) or any(t not in packet.candidate_ids for t in targets):
        raise CoreError(
            "INVALID_HUMAN_TARGET", "Targets must be unique members of the displayed packet"
        )
    aliases = [f"C{packet.candidate_ids.index(i) + 1:02}" for i in targets] or ["UYGUN_YOK"]
    questions = wire_questions(packet.questions)
    probabilities = {
        key: 1 / len(aliases) if key in aliases else 0.0
        for key in questions["selection"]["criteria"]
    }
    return {
        "state": packet.state,
        "questions": questions,
        "gold": {"selection": {"probabilities": probabilities}},
    }


class LayaDecisionAdapter:
    def __init__(self, agent, meter):
        if agent is not meter.agent:
            raise CoreError("METER_AGENT_MISMATCH", "The measured agent must perform inference")
        self.agent, self.meter = agent, meter

    def select(self, packet):
        validate_packet_binding(packet)
        measured = self.meter(packet.state, packet.questions)
        if measured.input_sha256 != packet.input_sha256 or measured.count > measured.limit:
            raise CoreError("UNVERIFIED_MODEL_CONTEXT", "Recompile with the actual model meter")
        checked = packet.model_copy(deep=True, update={"budget": measured})
        result = self.agent.predict(
            packet.state,
            copy.deepcopy(wire_questions(packet.questions)),
            max_len=self.meter.max_len,
            head_max_len=self.meter.head_max_len,
        )
        if result.get("usage", {}).get("truncated"):
            raise CoreError("TRUNCATED_LAYA_INPUT", "Inference changed the attested context")
        choice = result["answers"]["selection"]["choice"]
        if choice == "UYGUN_YOK":
            candidate_id = None
        elif choice in [f"C{i:02}" for i in range(1, len(packet.candidate_ids) + 1)]:
            candidate_id = packet.candidate_ids[int(choice[1:]) - 1]
        else:
            raise CoreError("INVALID_MODEL_SELECTION", "Unknown Laya choice")
        output = DecisionOutput(
            candidate_id=candidate_id,
            provider="laya-classic",
            model_revision=self.meter.model_revision,
            input_sha256=packet.input_sha256,
        )
        validate_decision(checked, output)
        return output, result
