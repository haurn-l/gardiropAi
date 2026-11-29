"""Validate a future provider's output independently of model execution."""

from .contracts import Contract, DecisionPacket
from .errors import CoreError


class DecisionOutput(Contract):
    candidate_id: str | None
    provider: str
    model_revision: str
    input_sha256: str | None = None
    # Provider-specific raw score scale is deliberately not guessed here.


def validate_decision(packet: DecisionPacket, output: DecisionOutput) -> str | None:
    from .prompts import input_digest, validate_packet_binding

    if not output.provider or not output.model_revision:
        raise CoreError("UNPINNED_DECISION_PROVIDER", "Provider and checkpoint revision required")
    if (
        packet.budget is None
        or not packet.budget.verified_for_model
        or packet.budget.model_revision != output.model_revision
        or packet.budget.count > packet.budget.limit
    ):
        raise CoreError(
            "UNVERIFIED_MODEL_CONTEXT", "Validate actual full provider input budget first"
        )
    if output.candidate_id is not None and output.candidate_id not in packet.candidate_ids:
        raise CoreError(
            "INVALID_MODEL_SELECTION", "Unknown candidate ID; do not repair by guessing"
        )
    if packet.input_sha256 != input_digest(packet.state, packet.questions) or (
        packet.budget.input_sha256 != packet.input_sha256
        or output.input_sha256 != packet.input_sha256
    ):
        raise CoreError("TAMPERED_CONTEXT", "Decision and token budget must match the exact input")
    validate_packet_binding(packet)
    return output.candidate_id  # None is explicit abstention, not the highest-ranked fallback.
