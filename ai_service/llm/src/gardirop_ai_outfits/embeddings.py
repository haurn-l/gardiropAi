"""Native Marqo retrieval vectors; no model or network calls."""

import hashlib
import json
from dataclasses import dataclass

import numpy as np

from .contracts import Item, Role
from .errors import CoreError


def digest(value) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def unit(vector: np.ndarray, dimension: int = 768) -> np.ndarray:
    arr = np.asarray(vector, dtype=np.float32)
    if arr.shape != (dimension,) or not np.isfinite(arr).all():
        raise CoreError("INVALID_EMBEDDING", f"Expected a finite {dimension}D vector")
    norm = float(np.linalg.norm(arr))
    if norm <= 1e-8:
        raise CoreError("INVALID_EMBEDDING", "Zero vector")
    return arr / norm


def retrieval_from_pair(fused: np.ndarray) -> np.ndarray:
    arr = np.asarray(fused, dtype=np.float32)
    if arr.shape != (1536,) or not np.isfinite(arr).all():
        raise CoreError("INVALID_FUSION", "Expected finite concat(unit front, unit back)/sqrt(2)")
    front, back = np.split(arr, 2)
    if not all(np.isclose(np.linalg.norm(v), 1 / np.sqrt(2), atol=1e-4) for v in (front, back)):
        raise CoreError("INVALID_FUSION", "The two halves do not match the fusion contract")
    return unit(front + back)


@dataclass(frozen=True)
class EncoderSpec:
    revision: str
    model: str = "Marqo/marqo-fashionSigLIP"
    representation: str = "unit_mean768-v1"
    dimension: int = 768

    def __post_init__(self):
        if (
            not self.revision
            or self.dimension != 768
            or self.representation != "unit_mean768-v1"
            or self.model != "Marqo/marqo-fashionSigLIP"
        ):
            raise CoreError("ENCODER_CONTRACT", "Unsupported retrieval representation")


class Catalog:
    """Immutable snapshot: the explicit row-ID alignment is part of the fingerprint."""

    def __init__(
        self,
        items: list[Item],
        row_ids: list[str],
        vectors: np.ndarray,
        revision: str,
        encoder: EncoderSpec,
    ):
        ids = [i.id for i in items]
        if (
            not revision
            or not ids
            or len(set(ids)) != len(ids)
            or len(set(row_ids)) != len(row_ids)
            or set(row_ids) != set(ids)
        ):
            raise CoreError("CATALOG_ALIGNMENT", "Duplicate, missing or extra item IDs")
        arr = np.asarray(vectors, dtype=np.float32)
        if arr.shape != (len(ids), 768) or not np.isfinite(arr).all():
            raise CoreError("CATALOG_ALIGNMENT", "Expected aligned finite N x 768 vectors")
        if not np.allclose(np.linalg.norm(arr, axis=1), 1, atol=1e-4):
            raise CoreError("INVALID_EMBEDDING", "Catalog vectors must be unit vectors")
        self._items = {i.id: i.model_copy(deep=True) for i in items}
        self.row_ids = tuple(row_ids)
        self._row = {item_id: index for index, item_id in enumerate(row_ids)}
        self._vectors = arr.copy()
        self._vectors.setflags(write=False)
        self.revision, self.encoder = revision, encoder
        self.fingerprint = digest(
            {
                "revision": revision,
                "encoder": encoder.__dict__,
                "row_ids": row_ids,
                "items": [self._items[i].model_dump() for i in sorted(ids)],
                "vectors": hashlib.sha256(self._vectors.tobytes()).hexdigest(),
            }
        )

    @property
    def items(self) -> dict[str, Item]:
        return {k: v.model_copy(deep=True) for k, v in self._items.items()}

    def items_for(self, ids) -> dict[str, Item]:
        """Copy only requested rows; retain the same external mutation protection."""
        return {i: self._items[i].model_copy(deep=True) for i in ids if i in self._items}

    def scores(self, query: np.ndarray, encoder: EncoderSpec) -> dict[str, float]:
        if encoder != self.encoder:
            raise CoreError("ENCODER_MISMATCH", "Query and wardrobe encoder versions differ")
        scores = self._vectors @ unit(query)
        return dict(zip(self.row_ids, (float(x) for x in scores), strict=True))


@dataclass
class Queries:
    vectors: dict[Role, np.ndarray]
    encoder: EncoderSpec
    context_fingerprint: str | None = None

    def __post_init__(self):
        if not self.vectors or not set(self.vectors) <= {
            "upper",
            "lower",
            "outer",
            "shoes",
            "accessory",
        }:
            raise CoreError("QUERY_SCHEMA", "Supply vectors for supported roles")
        self.vectors = {role: unit(value).copy() for role, value in self.vectors.items()}

    def fingerprint(self) -> str:
        return digest(
            {
                "encoder": self.encoder.__dict__,
                "context_fingerprint": self.context_fingerprint,
                "vectors": {
                    k: hashlib.sha256(unit(v).tobytes()).hexdigest()
                    for k, v in sorted(self.vectors.items())
                },
            }
        )
