"""Safe, explicit precomputed-vector loading; never pickle or encoder inference."""

import json
from pathlib import Path

import numpy as np

from .contracts import Item
from .embeddings import Catalog, EncoderSpec, Queries
from .errors import CoreError


def load_catalog(metadata_path: Path, vectors_path: Path) -> Catalog:
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    # Producer must supply actual encoder revision, row alignment and known metadata.
    with np.load(vectors_path, allow_pickle=False) as archive:
        if set(archive.files) != {"vectors"}:
            raise CoreError("VECTOR_FILE_SCHEMA", "Expected exactly one vectors array")
        vectors = archive["vectors"]
    return Catalog(
        [Item.model_validate(i) for i in metadata["items"]],
        metadata["row_ids"],
        vectors,
        metadata["revision"],
        EncoderSpec(**metadata["encoder"]),
    )


def load_queries(metadata_path: Path, vectors_path: Path) -> Queries:
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    roles = metadata["roles"]
    if (
        not roles
        or len(set(roles)) != len(roles)
        or any(r not in {"upper", "lower", "outer", "shoes", "accessory"} for r in roles)
    ):
        raise CoreError("QUERY_SCHEMA", "Unique supported query roles are required")
    with np.load(vectors_path, allow_pickle=False) as archive:
        if set(archive.files) != {"vectors"}:
            raise CoreError("VECTOR_FILE_SCHEMA", "Expected exactly one vectors array")
        vectors = archive["vectors"]
    if vectors.shape != (len(roles), 768):
        raise CoreError("QUERY_SCHEMA", "Expected aligned role queries N x 768")
    result = Queries(
        dict(zip(roles, vectors.copy(), strict=True)), EncoderSpec(**metadata["encoder"])
    )
    result.fingerprint()  # Validate every vector before returning any data.
    return result
