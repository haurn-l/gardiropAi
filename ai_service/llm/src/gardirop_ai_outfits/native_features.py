"""Content-addressed native features for arbitrary backend clothes; never ID-only lookup."""

import hashlib
import io
import json
import os
import warnings
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np

from .embeddings import digest
from .errors import CoreError
from .text_outfit import file_sha256


class NativeFeatures:
    def __init__(self, cfg, assets, expected_checkpoint):
        self.cfg, self.assets = cfg, Path(assets)
        self.device = cfg.get("feature_device", "cpu")
        self.checkpoint = self.assets / "outfit.safetensors"
        if file_sha256(self.checkpoint) != expected_checkpoint:
            raise CoreError("MODEL_HASH_MISMATCH", "Native encoder checkpoint changed")
        registry = json.loads((self.assets.parent / "registry.json").read_text())
        for name, expected in registry["asset_sha256"].items():
            if file_sha256(self.assets / name) != expected:
                raise CoreError("MODEL_HASH_MISMATCH", "Native artifact changed: " + name)
        # Hash every encoder artifact; a new encoder can never reuse old features.
        self.version = digest(
            {
                str(p.relative_to(self.assets)): file_sha256(p)
                for folder in ["sentence", "fashion_clip"]
                for p in sorted((self.assets / folder).rglob("*"))
                if p.is_file()
            }
            | {
                "outfit": expected_checkpoint,
                "algorithm": "native-original-mean-dense-tanh-description-v2",
            }
        )
        self.cache = Path(cfg["feature_cache"])
        self.cache.mkdir(parents=True, exist_ok=True)
        self.image_model = self.sentence = self.dense = self.processor = self.tokenizer = None
        self.last = {}

    def _fetch(self, ref):
        import httpx

        u = urlsplit(ref.url)
        origin = f"{u.scheme}://{u.netloc}"
        if (
            origin not in self.cfg["allowed_image_origins"]
            or u.username
            or u.password
            or u.fragment
        ):
            raise CoreError("IMAGE_NOT_ALLOWED", "Image origin is not configured")
        limit = self.cfg.get("max_image_bytes", 12 * 1024**2)
        try:
            with httpx.stream(
                "GET",
                ref.url,
                timeout=self.cfg.get("image_timeout_seconds", 10),
                follow_redirects=False,
                trust_env=False,
            ) as response:
                response.raise_for_status()
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > limit:
                        raise CoreError("IMAGE_INVALID", "Image exceeds byte limit")
        except httpx.HTTPError as exc:
            raise CoreError("IMAGE_FETCH_FAILED", "Cannot read backend image") from exc
        if ref.sha256 and hashlib.sha256(data).hexdigest() != ref.sha256:
            raise CoreError("IMAGE_HASH_MISMATCH", "Image content differs from descriptor")
        return bytes(data)

    def _load(self):
        import torch
        from safetensors import safe_open
        from safetensors.torch import load_file
        from transformers import (
            AutoModel,
            AutoTokenizer,
            CLIPConfig,
            CLIPImageProcessor,
            CLIPVisionModelWithProjection,
        )

        if self.device == "cuda" and not torch.cuda.is_available():
            raise CoreError("MODEL_DEVICE_UNAVAILABLE", "Feature CUDA unavailable")
        clip = CLIPConfig.from_dict(
            json.loads((self.assets / "fashion_clip/config.json").read_text())
        )
        self.image_model = CLIPVisionModelWithProjection(clip.vision_config)
        prefix = "item_enc.image_enc.model."
        with safe_open(str(self.checkpoint), framework="pt", device="cpu") as weights:
            state = {
                k.removeprefix(prefix): weights.get_tensor(k)
                for k in weights.keys()
                if k.startswith(prefix)
            }
        self.image_model.load_state_dict(state, strict=True)
        self.image_model.to(self.device).eval()
        self.processor = CLIPImageProcessor.from_pretrained(
            self.assets / "fashion_clip", local_files_only=True
        )
        self.sentence, info = AutoModel.from_pretrained(
            self.assets / "sentence", local_files_only=True, output_loading_info=True
        )
        if any(
            info.get(k)
            for k in ["missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs"]
        ):
            raise CoreError("MODEL_HASH_MISMATCH", "Incomplete sentence encoder")
        self.sentence.to(self.device).eval()
        self.tokenizer = AutoTokenizer.from_pretrained(
            self.assets / "sentence", local_files_only=True
        )
        modules = json.loads((self.assets / "sentence/modules.json").read_text())
        pool = json.loads((self.assets / "sentence/1_Pooling/config.json").read_text())
        dense_cfg = json.loads((self.assets / "sentence/2_Dense/config.json").read_text())
        if (
            [m["type"].rsplit(".", 1)[-1] for m in modules] != ["Transformer", "Pooling", "Dense"]
            or not pool["pooling_mode_mean_tokens"]
            or pool["pooling_mode_cls_token"]
            or pool["pooling_mode_max_tokens"]
            or dense_cfg["activation_function"] != "torch.nn.modules.activation.Tanh"
        ):
            raise CoreError("MODEL_HASH_MISMATCH", "Unsupported sentence feature recipe")
        self.dense = torch.nn.Linear(
            dense_cfg["in_features"], dense_cfg["out_features"], bias=dense_cfg["bias"]
        )
        self.dense.load_state_dict(
            {
                k.removeprefix("linear."): v
                for k, v in load_file(
                    str(self.assets / "sentence/2_Dense/model.safetensors")
                ).items()
            },
            strict=True,
        )
        self.dense.to(self.device).eval()
        self.max_length = json.loads(
            (self.assets / "sentence/sentence_bert_config.json").read_text()
        )["max_seq_length"]

    def get(self, owner, item):
        from PIL import Image

        ref = item.images["FRONT"]
        data = None
        image_hash = ref.sha256
        if image_hash is None:
            data = self._fetch(ref)
            image_hash = hashlib.sha256(data).hexdigest()
        key = digest(
            {
                "owner": owner,
                "encoder": self.version,
                "image": image_hash,
                "text": item.description or item.core().title,
                "device_precision": "fp32",
            }
        )
        path = self.cache / (key + ".npz")
        if path.exists() and path.with_suffix(".sha256").exists():
            if file_sha256(path) != path.with_suffix(".sha256").read_text():
                raise CoreError("FEATURE_CACHE_CORRUPT", "Feature cache checksum mismatch")
            with np.load(path, allow_pickle=False) as bank:
                arrays = [bank[k].copy() for k in ["image", "sentence"]]
            if any(a.shape != (512,) or not np.isfinite(a).all() for a in arrays):
                raise CoreError("FEATURE_CACHE_CORRUPT", "Invalid native feature shape")
            return arrays, True
        if data is None:
            data = self._fetch(ref)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(data)) as im:
                    if im.width * im.height > 25_000_000:
                        raise ValueError("Image pixel limit")
                    image = im.convert("RGB")
        except Exception as exc:
            raise CoreError("IMAGE_INVALID", "Cannot decode a bounded RGB image") from exc
        if self.image_model is None:
            self._load()
        import torch

        title = item.description or item.core().title
        if len(self.tokenizer.encode(title)) > self.max_length:
            raise CoreError("ITEM_TEXT_TOO_LONG", "Native sentence input exceeds its token budget")
        with torch.inference_mode():
            inp = {
                k: v.to(self.device)
                for k, v in self.processor(images=image, return_tensors="pt").items()
            }
            visual = self.image_model(**inp).image_embeds[0].float().cpu().numpy()
            inp = {
                k: v.to(self.device)
                for k, v in self.tokenizer(
                    [title], padding=True, truncation=False, return_tensors="pt"
                ).items()
            }
            hidden = self.sentence(**inp).last_hidden_state
            mask = inp["attention_mask"].unsqueeze(-1).expand_as(hidden).float()
            pooled = (hidden * mask).sum(1) / mask.sum(1).clamp(min=1e-9)
            sentence = torch.tanh(self.dense(pooled))[0].float().cpu().numpy()
        tmp = path.with_suffix(".tmp.npz")
        np.savez_compressed(tmp, image=visual, sentence=sentence)
        os.replace(tmp, path)
        path.with_suffix(".sha256").write_text(file_sha256(path))
        return [visual, sentence], False
