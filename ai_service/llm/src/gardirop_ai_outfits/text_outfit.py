"""Pinned native tensor scorer. It never substitutes a Laya language-token budget."""

import hashlib
from pathlib import Path

import numpy as np

from .contracts import Contract
from .embeddings import digest
from .errors import CoreError
from .rag import validate_outfit


class OutfitSelection(Contract):
    candidate_id: str
    item_ids: list[str]
    provider: str = "text-conditioned-outfit"
    model_revision: str
    input_sha256: str
    scores: dict[str, float]
    score_semantics: str = "uncalibrated_compatibility_not_human_preference_probability"


def select_outfit(candidates, context, catalog, config, score, model_revision, query_sha256):
    """Hard gates also run at the adapter boundary, independent of model scores."""
    if not candidates or len(candidates) > 128:
        raise CoreError("INVALID_CANDIDATES", "Expected 1..128 complete RAG candidates")
    if len({c.id for c in candidates}) != len(candidates) or not model_revision or not query_sha256:
        raise CoreError("INVALID_CANDIDATES", "Unique IDs and pinned input revisions required")
    for candidate in candidates:
        validate_outfit(candidate.item_ids, context, catalog, config)
    values = np.asarray(score(candidates), dtype=np.float64)
    if values.shape != (len(candidates),) or not np.isfinite(values).all():
        raise CoreError("INVALID_MODEL_SCORES", "One finite native score per candidate required")
    best = min(range(len(candidates)), key=lambda i: (-values[i], candidates[i].id))
    chosen = candidates[best]
    return OutfitSelection(
        candidate_id=chosen.id,
        item_ids=chosen.item_ids,
        model_revision=model_revision,
        input_sha256=digest(
            {
                "catalog": catalog.fingerprint,
                "context": context.model_dump(),
                "config": config.model_dump(),
                "model": model_revision,
                "query": query_sha256,
                "candidates": [{"id": c.id, "items": c.item_ids} for c in candidates],
            }
        ),
        scores={c.id: float(v) for c, v in zip(candidates, values, strict=True)},
    )


def file_sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while chunk := stream.read(8 * 1024**2):
            h.update(chunk)
    return h.hexdigest()


class NativeTextOutfitScorer:
    """Load once; reuse exact native 512D feature rows and a versioned query vector."""

    def __init__(self, checkpoint, expected_sha256, features, feature_sha256, device="cpu"):
        import torch
        from safetensors.torch import load_file

        from .native_text_model import NativeText

        if file_sha256(checkpoint) != expected_sha256 or file_sha256(features) != feature_sha256:
            raise CoreError("MODEL_HASH_MISMATCH", "Checkpoint or feature bank changed")
        if device not in {"cpu", "cuda"} or device == "cuda" and not torch.cuda.is_available():
            raise CoreError("MODEL_DEVICE_UNAVAILABLE", "Requested device unavailable")
        self.device, self.torch = device, torch
        self.model_revision = "sha256:" + expected_sha256
        self.feature_sha256 = feature_sha256
        with np.load(features, allow_pickle=False) as bank:
            ids = bank["ids"].tolist()
            self.features = {k: bank[k].copy() for k in ["image", "sentence"]}
        if len(ids) != len(set(ids)) or any(
            a.shape != (len(ids), 512) or not np.isfinite(a).all() for a in self.features.values()
        ):
            raise CoreError(
                "INVALID_NATIVE_FEATURES", "Unique rows and finite native 512D features required"
            )
        self.indices = {key: i for i, key in enumerate(ids)}
        self.model = NativeText()
        self.model.load_state_dict(load_file(str(checkpoint)), strict=True)
        self.model.to(device).eval()

    def score(self, candidates, query):
        query = np.asarray(query, dtype=np.float32)
        if query.shape != (512,) or not np.isfinite(query).all() or np.linalg.norm(query) < 1e-8:
            raise CoreError("INVALID_NATIVE_QUERY", "Finite nonzero native 512D query required")
        groups = {}
        for n, c in enumerate(candidates):
            if len(c.item_ids) > 16 or any(i not in self.indices for i in c.item_ids):
                raise CoreError(
                    "MISSING_NATIVE_FEATURE", "Every selected piece requires a native feature row"
                )
            groups.setdefault(len(c.item_ids), []).append(n)
        scores = np.zeros(len(candidates), dtype=np.float32)
        torch = self.torch
        with torch.inference_mode():
            for rows in groups.values():
                indices = np.asarray(
                    [[self.indices[i] for i in candidates[n].item_ids] for n in rows]
                )
                images = torch.tensor(self.features["image"][indices], device=self.device)
                text = torch.tensor(self.features["sentence"][indices], device=self.device)
                q = torch.tensor(query, device=self.device)[None].expand(len(rows), -1)
                scores[rows] = self.model(images, text, q).detach().cpu().numpy()
        return scores
