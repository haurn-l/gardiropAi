"""Optional local-only E5 adapter. No neural library is imported by the core."""

import hashlib
import json
import re
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Protocol

import numpy as np

from .card_retrieval import DenseScores, cosine_rows
from .embeddings import digest
from .errors import CoreError


class IntentProvider(Protocol):
    """Future adapter must return explicit typed intent; it cannot invent item facts."""

    def parse(self, message, context): ...


class LocalE5Provider:
    def __init__(self, directory: Path, cards):
        self.directory = directory.resolve()
        self.manifest = json.loads((self.directory / "manifest.json").read_text())
        if (
            self.manifest.get("model_id") != "intfloat/multilingual-e5-small"
            or not re.fullmatch(r"[0-9a-f]{40}", self.manifest.get("revision", ""))
            or self.manifest.get("card_fingerprint")
            != digest({c.id: c.approved_content_sha256 for c in cards})
        ):
            raise CoreError("STALE_CARD_VECTORS", "Pinned model and approved card hashes required")
        required_files = {"chunks.npz", "chunks.json", "model/config.json"}
        if not required_files <= self.manifest.get("files", {}).keys() or not any(
            name.startswith("model/") and name.endswith(".safetensors")
            for name in self.manifest["files"]
        ):
            raise CoreError("INVALID_CARD_CACHE", "Incomplete verified model/vector manifest")
        if set(self.manifest.get("chunk_card_ids", [])) != {c.id for c in cards}:
            raise CoreError("INVALID_CARD_CACHE", "Chunk IDs do not cover the approved forty cards")
        for relative, expected in self.manifest["files"].items():
            path = self.directory / relative
            if path.is_symlink() or not path.resolve().is_relative_to(self.directory):
                raise CoreError("INVALID_CARD_CACHE", "Cache path escapes provider directory")
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise CoreError("INVALID_CARD_CACHE", "Provider file checksum mismatch")
        with np.load(self.directory / "chunks.npz", allow_pickle=False) as data:
            if data.files != ["vectors"]:
                raise CoreError("INVALID_CARD_CACHE", "Unexpected vector archive")
            self.rows = data["vectors"].copy()
        if self.rows.shape != (len(self.manifest["chunk_card_ids"]), 384):
            raise CoreError("INVALID_CARD_CACHE", "Expected aligned E5 chunk rows")
        cosine_rows(self.rows, np.ones(384, dtype=np.float32))
        self.rows.setflags(write=False)
        self.fingerprint = digest(self.manifest)
        self._model = self._tokenizer = None
        self._queries = OrderedDict()
        self._lock = threading.RLock()

    def _encode_query(self, query):
        # Called outside SessionStore's lock. Serialize this provider's model/cache only.
        if self._model is None:
            import torch
            from transformers import AutoModel, AutoTokenizer

            self._torch = torch
            model_dir = self.directory / "model"
            self._tokenizer = AutoTokenizer.from_pretrained(
                model_dir, local_files_only=True, trust_remote_code=False
            )
            self._model = (
                AutoModel.from_pretrained(
                    model_dir,
                    local_files_only=True,
                    trust_remote_code=False,
                    use_safetensors=True,
                )
                .eval()
                .to("cpu")
            )
        tokens = self._tokenizer("query: " + query, return_tensors="pt", truncation=False)
        if tokens["input_ids"].shape[1] > 512:
            raise CoreError(
                "CARD_QUERY_TOO_LONG", "E5 query exceeds 512 tokens; no silent truncation"
            )
        with self._torch.inference_mode():
            hidden = self._model(**tokens).last_hidden_state
            mask = tokens["attention_mask"][..., None]
            pooled = (hidden * mask).sum(1) / mask.sum(1)
        return pooled[0].float().cpu().numpy()

    def score(self, cards, query):
        with self._lock:
            key = digest(query)
            if key not in self._queries:
                self._queries[key] = self._encode_query(query)
                while len(self._queries) > 32:
                    self._queries.popitem(last=False)
            scores = cosine_rows(self.rows, self._queries[key])
            by_card = {}
            for card_id, value in zip(self.manifest["chunk_card_ids"], scores, strict=True):
                by_card[card_id] = max(float(value), by_card.get(card_id, -1.0))
            wanted = {c.id for c in cards}
            if not wanted <= by_card.keys():
                raise CoreError("STALE_CARD_VECTORS", "Requested cards missing from chunk cache")
            return DenseScores(
                scores={k: by_card[k] for k in wanted},
                card_fingerprint=digest({c.id: c.approved_content_sha256 for c in cards}),
                query_fingerprint=key,
                encoder_id=self.manifest["model_id"],
                revision=self.manifest["revision"],
            )
