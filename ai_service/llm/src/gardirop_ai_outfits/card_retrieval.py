"""Small-corpus lexical/dense rank fusion, no vector database or implicit model load."""

import math
from collections import Counter
from dataclasses import dataclass

import numpy as np

from .embeddings import digest
from .errors import CoreError
from .knowledge import Card, normalize


def card_text(card: Card) -> str:
    return " ".join(
        [
            card.statement,
            card.applies_when,
            *card.retrieval_tags,
            *card.styling_instructions,
            card.exceptions,
        ]
    )


def context_query(context) -> str:
    # Historical initial text is retained for audit, not re-injected against an explicit update.
    goal = context.goal
    return " ".join(
        [
            goal.occasion or "",
            goal.dress_code or "",
            *goal.style_goals,
            *goal.activities,
            goal.activity_mode or "",
            "comfort priority" if goal.comfort_priority else "",
            *goal.preferred_palette,
            *["exclude color " + value for value in goal.excluded_colors],
            context.weather.thermal_context or "",
            str(context.weather.temperature_c) if context.weather.temperature_c is not None else "",
            context.weather.condition or "",
            *context.unresolved_requests,
        ]
    )


@dataclass(frozen=True)
class DenseScores:
    scores: dict[str, float]
    card_fingerprint: str
    query_fingerprint: str
    encoder_id: str
    revision: str

    def validate(self, cards, query):
        if (
            not self.encoder_id
            or not self.revision
            or self.card_fingerprint != digest({c.id: c.approved_content_sha256 for c in cards})
            or self.query_fingerprint != digest(query)
            or set(self.scores) != {c.id for c in cards}
            or not all(math.isfinite(x) and -1.001 <= x <= 1.001 for x in self.scores.values())
        ):
            raise CoreError(
                "STALE_CARD_VECTORS", "Dense scores must match exact cards/query/provider"
            )


class CardRetriever:
    def rank(self, cards: list[Card], query: str, dense: DenseScores | None = None):
        if not cards:
            return []
        documents = [Counter(normalize(card_text(c)).split()) for c in cards]
        terms = set(normalize(query).split())
        average = sum(sum(d.values()) for d in documents) / len(documents)
        df = Counter(t for d in documents for t in d)
        lexical = {}
        for card, doc in zip(cards, documents, strict=True):
            score = 0.0
            for term in terms:
                tf = doc[term]
                idf = math.log(1 + (len(documents) - df[term] + 0.5) / (df[term] + 0.5))
                score += (
                    idf
                    * tf
                    * 2.2
                    / (tf + 1.2 * (0.25 + 0.75 * sum(doc.values()) / max(average, 1)))
                )
            lexical[card.id] = score
        lists = [[c.id for c in sorted(cards, key=lambda c: (-lexical[c.id], -c.priority, c.id))]]
        if dense is not None:
            dense.validate(cards, query)
            lists.append(sorted(dense.scores, key=lambda key: (-dense.scores[key], key)))
        fused = Counter()
        for ranked in lists:
            for rank, key in enumerate(ranked, 1):
                fused[key] += 1 / (60 + rank)
        by_id = {c.id: c for c in cards}
        return [by_id[key] for key in sorted(fused, key=lambda k: (-fused[k], k))]


def cosine_rows(rows, query):
    rows, query = np.asarray(rows, dtype=np.float32), np.asarray(query, dtype=np.float32)
    if (
        rows.ndim != 2
        or query.shape != (rows.shape[1],)
        or not np.isfinite(rows).all()
        or not np.isfinite(query).all()
    ):
        raise CoreError("INVALID_CARD_VECTORS", "Aligned finite text vectors required")
    norms, qnorm = np.linalg.norm(rows, axis=1), np.linalg.norm(query)
    if np.any(norms < 1e-8) or qnorm < 1e-8:
        raise CoreError("INVALID_CARD_VECTORS", "Zero text vector")
    return (rows / norms[:, None]) @ (query / qnorm)
