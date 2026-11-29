"""Backend -> AI contract. Clothes are ALREADY weather-filtered by the backend."""

from datetime import datetime
from typing import Literal

import numpy as np
from pydantic import Field, field_validator, model_validator

from .contracts import Attributes, Contract, Item, Role, Weather
from .embeddings import Catalog, EncoderSpec, digest, retrieval_from_pair, unit


class HttpWeather(Contract):
    temperatureC: float = Field(allow_inf_nan=False, ge=-90, le=65)
    condition: str = Field(max_length=200)
    observedAt: str | None = None

    @field_validator("observedAt")
    @classmethod
    def valid_time(cls, value):
        if value is not None:
            if datetime.fromisoformat(value.replace("Z", "+00:00")).tzinfo is None:
                raise ValueError("observedAt needs a timezone")
        return value

    def core(self):
        t = self.temperatureC
        return Weather(
            temperature_c=t,
            condition=self.condition,
            thermal_context="cold" if t <= 10 else "hot" if t >= 25 else "mild",
        )


class ImageRef(Contract):
    url: str = Field(min_length=1, max_length=2048)
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class HttpClothing(Contract):
    itemId: str = Field(min_length=1, max_length=150)
    category: Role
    subCategory: str | None = Field(default=None, max_length=100)
    title: str = Field(default="", max_length=400)
    description: str = Field(default="", max_length=2000)
    colors: list[str] = Field(default_factory=list, max_length=12)
    accessoryType: Literal["watch", "belt", "hat", "other"] | None = None
    attributes: Attributes = Field(default_factory=Attributes)
    styleTags: list[str] = Field(default_factory=list, max_length=12)
    formality: Literal["casual", "smart", "formal"] | None = None
    embedding: list[float] = Field(min_length=768, max_length=1536)
    embeddingRevision: str = Field(min_length=1, max_length=100)
    embeddingRepresentation: Literal["unit_mean768-v1", "unit_pair1536-v1"]
    images: dict[Literal["FRONT", "BACK"], ImageRef]

    @model_validator(mode="after")
    def valid_item(self):
        if "FRONT" not in self.images:
            raise ValueError("FRONT image reference required")
        if self.category == "accessory" and self.accessoryType is None:
            raise ValueError("accessoryType is required for accessories")
        if self.category != "accessory" and self.accessoryType is not None:
            raise ValueError("accessoryType is only valid for accessories")
        try:
            self.vector()
        except Exception as exc:
            raise ValueError("Invalid embedding representation") from exc
        return self

    def vector(self):
        a = np.asarray(self.embedding, dtype=np.float32)
        if self.embeddingRepresentation == "unit_pair1536-v1":
            return retrieval_from_pair(a)
        v = unit(a)
        if not np.isclose(np.linalg.norm(a), 1, atol=1e-4):
            raise ValueError("768D retrieval embedding must be unit-normalized")
        return v

    def core(self):
        return Item(
            id=self.itemId,
            role=self.category,
            subtype=self.subCategory,
            title=self.title or self.subCategory or self.category,
            colors=self.colors,
            accessory_type=self.accessoryType,
            attributes=self.attributes,
            style_tags=self.styleTags,
            formality=self.formality,
            metadata_source="BACKEND_SUPPLIED_NOT_VISUAL_PROOF",
        )


class ChatRequest(Contract):
    userId: str = Field(min_length=1, max_length=150)
    sessionId: str | None = Field(default=None, min_length=1, max_length=150)
    expectedRevision: int | None = Field(default=None, ge=0)
    message: str = Field(default="", max_length=8000)
    action: Literal[
        "CREATE_OUTFIT", "UPDATE_GOAL", "REPLACE_ITEM", "LOCK_ITEM", "UNLOCK_ITEM", "EXPLAIN_OUTFIT"
    ] = "CREATE_OUTFIT"
    targetItemId: str | None = Field(default=None, min_length=1, max_length=150)
    weather: HttpWeather
    wardrobeRevision: str = Field(min_length=1, max_length=150)
    clothes: list[HttpClothing] = Field(max_length=300)

    @field_validator("clothes")
    @classmethod
    def unique(cls, values):
        if len({x.itemId for x in values}) != len(values):
            raise ValueError("Duplicate itemId")
        if len({x.embeddingRevision for x in values}) > 1:
            raise ValueError("Mixed embedding revisions")
        return values

    @model_validator(mode="after")
    def turn_fields(self):
        if self.action == "CREATE_OUTFIT":
            if self.sessionId is not None or self.expectedRevision not in (None, 0):
                raise ValueError("CREATE_OUTFIT starts a new session")
        elif self.sessionId is None or self.expectedRevision is None:
            raise ValueError("sessionId and expectedRevision required for a continuation")
        targets = {"REPLACE_ITEM", "LOCK_ITEM", "UNLOCK_ITEM"}
        if (self.action in targets) != (self.targetItemId is not None):
            raise ValueError("targetItemId is required only for piece actions")
        if self.action in {"CREATE_OUTFIT", "UPDATE_GOAL"} and not self.message.strip():
            raise ValueError("message required")
        return self

    def catalog(self):
        if not self.clothes:
            return None
        items = [x.core() for x in self.clothes]
        # Include image identity: changing a visual must invalidate native features/session.
        revision = (
            self.wardrobeRevision
            + ":"
            + digest(
                [
                    {
                        "id": x.itemId,
                        "description": x.description,
                        "images": {v: r.model_dump() for v, r in x.images.items()},
                    }
                    for x in self.clothes
                ]
            )
        )
        return Catalog(
            items,
            [i.id for i in items],
            np.stack([x.vector() for x in self.clothes]),
            revision,
            EncoderSpec(revision=self.clothes[0].embeddingRevision),
        )


class OutfitItemResponse(Contract):
    itemId: str
    category: Role
    images: dict[Literal["FRONT", "BACK"], ImageRef]


class OutfitResponse(Contract):
    items: list[OutfitItemResponse]


class ChatResponse(Contract):
    sessionId: str
    conversationTitle: str = Field(min_length=3, max_length=80)
    conversationTitleSource: Literal["model", "fallback"]
    revision: int
    status: Literal["OUTFIT", "NO_FEASIBLE_OUTFIT", "NEEDS_CLARIFICATION", "SEARCH_LIMIT_REACHED"]
    outfit: OutfitResponse
    explanation: str | None
    tips: list[str]
    narrationStatus: Literal["GENERATED", "FALLBACK", "NOT_RUN"]
    narrationMetrics: dict
    narrationFallbackReason: str | None = None
    lockedItemIds: list[str]
    reasons: dict
    question: str | None
    wardrobeRevision: str
    replayed: bool
    timingMilliseconds: dict[str, float]
    featurePreparation: dict = Field(default_factory=dict)
