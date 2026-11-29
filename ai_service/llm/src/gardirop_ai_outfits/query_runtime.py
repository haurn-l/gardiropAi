"""Pinned text-only Marqo and bounded, copy-safe embedding reuse. No image tower."""

import hmac
import json
import time
from collections import OrderedDict
from importlib.metadata import version
from pathlib import Path

import numpy as np

from .errors import CoreError


class VectorCache:
    def __init__(self, capacity=128):
        if not isinstance(capacity, int) or not 0 <= capacity <= 1024:
            raise ValueError("Query cache capacity must be between 0 and 1024")
        self.capacity, self.rows = capacity, OrderedDict()

    def get(self, key):
        if key not in self.rows:
            return None
        self.rows.move_to_end(key)
        return self.rows[key].copy()

    def put(self, key, value):
        if not self.capacity:
            return
        row = np.array(value, dtype=np.float32, copy=True)
        row.setflags(write=False)
        self.rows[key] = row
        self.rows.move_to_end(key)
        while len(self.rows) > self.capacity:
            self.rows.popitem(last=False)

    def clear(self):
        self.rows.clear()


def prepare_text_precision(model, device, precision):
    """Match the pinned full Marqo factory's timm precision policy, including FP32 norms."""
    from open_clip.factory import _set_model_device_and_precision

    _set_model_device_and_precision(model, device=device, precision=precision, is_timm_model=True)
    return model


class MarqoText:
    def __init__(self, manifest, tokenizer_directory, device="cpu", precision="fp32"):
        import torch
        from gardirop_ai_clothing.embeddings.marqo import (
            model_runtime_details,
            resolve_device,
            resolve_precision,
        )
        from gardirop_ai_clothing.labeling.parent_artifacts import file_sha256
        from gardirop_ai_clothing.model_manifest import verified_model_files
        from gardirop_ai_clothing.model_specs import MARQO_CONFIG_SHA256, MARQO_REVISION
        from open_clip.model import _build_text_tower
        from open_clip.tokenizer import HFTokenizer
        from safetensors import safe_open
        from torch.nn import functional

        if version("open_clip_torch") != "3.3.0":
            raise CoreError("ENCODER_MISMATCH", "Text-only adapter requires OpenCLIP 3.3.0")
        files = verified_model_files(Path(manifest), "marqo_fashionsiglip")
        if not hmac.compare_digest(
            file_sha256(files["open_clip_config.json"]), MARQO_CONFIG_SHA256
        ):
            raise CoreError("MODEL_HASH_MISMATCH", "Marqo configuration mismatch")
        config = json.loads(files["open_clip_config.json"].read_text())["model_cfg"]
        if config["embed_dim"] != 768 or config["text_cfg"]["context_length"] != 64:
            raise CoreError("ENCODER_MISMATCH", "Unexpected Marqo text configuration")
        self.device = resolve_device(device, torch)
        self.precision = resolve_precision(precision, self.device)
        cast_dtype = torch.float16 if self.precision == "fp16" else None
        model = _build_text_tower(
            config["embed_dim"],
            config["text_cfg"],
            quick_gelu=config.get("quick_gelu", False),
            cast_dtype=cast_dtype,
        )
        with safe_open(str(files["open_clip_model.safetensors"]), framework="pt") as weights:
            model.load_state_dict(
                {
                    k.removeprefix("text."): weights.get_tensor(k)
                    for k in weights.keys()
                    if k.startswith("text.")
                },
                strict=True,
            )
        self.model = (
            prepare_text_precision(model, self.device, self.precision).eval().requires_grad_(False)
        )
        self.tokenizer = HFTokenizer(
            str(tokenizer_directory),
            context_length=64,
            clean="canonicalize",
            local_files_only=True,
        )
        self.revision = MARQO_REVISION
        self.details = dict(
            model_runtime_details(model, self.precision),
            loader="text_only",
            device=self.device,
            tokenizerResident=True,
        )
        self.last_timing = {}
        self._normalize = functional.normalize

    def text_runner(self, prompts, tokenizer_directory=None):
        import torch

        t = time.perf_counter()
        # Check exactly the canonicalized text used by OpenCLIP, before any padding/truncation.
        cleaned = [self.tokenizer.clean_fn(p) for p in prompts]
        if any(
            len(x) > 64 for x in self.tokenizer.tokenizer(cleaned, truncation=False)["input_ids"]
        ):
            raise CoreError("QUERY_TOO_LONG", "Marqo query exceeds 64 tokens")
        tokens = self.tokenizer(prompts).to(self.device)
        if self.device == "cuda":
            torch.cuda.synchronize()
        token_ms = (time.perf_counter() - t) * 1000
        t = time.perf_counter()
        with (
            torch.inference_mode(),
            torch.autocast(device_type=self.device, enabled=False),
        ):
            vectors = self._normalize(self.model(tokens), dim=-1).cpu().float().numpy()
        self.last_timing = {
            "tokenizationMs": token_ms,
            "inferenceAndTransferMs": (time.perf_counter() - t) * 1000,
        }
        if vectors.shape != (len(prompts), 768) or not np.isfinite(vectors).all():
            raise CoreError("ENCODER_MISMATCH", "Invalid Marqo query output")
        return vectors
