"""Inject a pinned text encoder; rebuild queries from the effective context."""

from .card_retrieval import context_query
from .embeddings import Queries, digest


class ContextQueryProvider:
    def __init__(self, encode_text, encoder_revision):
        self.encode_text = encode_text
        self.revision = encoder_revision

    def encode(self, context, encoder):
        if encoder.revision != self.revision:
            from .errors import CoreError

            raise CoreError("ENCODER_MISMATCH", "Context query encoder differs from catalog")
        text = context_query(context)
        vectors = {
            role: self.encode_text(text + " ; garment role: " + role)
            for role in context.goal.required_roles + context.goal.optional_roles
        }
        return Queries(
            vectors,
            encoder,
            context_fingerprint=digest(
                {
                    "goal": context.goal.model_dump(),
                    "weather": context.weather.model_dump(),
                    "unresolved_requests": context.unresolved_requests,
                }
            ),
        )
