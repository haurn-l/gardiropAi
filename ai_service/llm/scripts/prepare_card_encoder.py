"""Explicit opt-in model download/preparation. CPU only; approved prose stays unchanged."""

import argparse
import hashlib
import json
import os
import re
import shutil
import uuid
from pathlib import Path

import numpy as np

from gardirop_ai_outfits.embeddings import digest
from gardirop_ai_outfits.knowledge import KnowledgeBase


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", help="Optional exact upstream model commit")
    args = parser.parse_args()
    import torch

    root = Path(__file__).resolve().parents[1]
    os.environ.setdefault("HF_HOME", str(root / "outputs/hf_cache"))
    os.environ.setdefault("HF_MODULES_CACHE", str(root / "outputs/hf_modules"))
    from huggingface_hub import model_info, snapshot_download
    from transformers import AutoModel, AutoTokenizer

    root = Path(__file__).resolve().parents[1]
    folder = root / "outputs/card_encoder"
    folder.mkdir(parents=True, exist_ok=True)
    model_id = "intfloat/multilingual-e5-small"
    revision = args.revision or model_info(model_id).sha
    if not re.fullmatch(r"[0-9a-f]{40}", revision or ""):
        raise SystemExit("Exact 40-character model revision required")
    target = folder / revision
    if target.exists():
        from gardirop_ai_outfits.providers import LocalE5Provider

        LocalE5Provider(target, KnowledgeBase(root / "knowledge").cards)
        print("Verified existing provider:", target)
        return
    stage = folder / (".prepare-" + uuid.uuid4().hex)
    stage.mkdir()
    try:
        snapshot_download(
            model_id,
            revision=revision,
            local_dir=stage / "model",
            allow_patterns=["*.json", "*.safetensors", "tokenizer.*", "*.model"],
        )
        tokenizer = AutoTokenizer.from_pretrained(
            stage / "model", local_files_only=True, trust_remote_code=False
        )
        model = (
            AutoModel.from_pretrained(
                stage / "model",
                local_files_only=True,
                trust_remote_code=False,
                use_safetensors=True,
            )
            .eval()
            .to("cpu")
        )
        cards = KnowledgeBase(root / "knowledge").cards
        texts, ids = [], []
        prefix_tokens = len(tokenizer.encode("passage: ", add_special_tokens=False))
        # Each paragraph is indexed, including exceptions and provenance boundaries.
        # Long paragraphs split into explicit tokenizer windows, never silently truncate.
        for card in cards:
            for paragraph in [
                card.statement,
                card.applies_when,
                *card.styling_instructions,
                card.candidate_comparison,
                *card.editorial_outfit_examples,
                card.exceptions,
                card.editorial_interpretation_boundary,
            ]:
                tokens = tokenizer.encode(paragraph, add_special_tokens=False)
                size = 512 - prefix_tokens - tokenizer.num_special_tokens_to_add(pair=False) - 8
                for start in range(0, len(tokens), size):
                    text = "passage: " + tokenizer.decode(
                        tokens[start : start + size], skip_special_tokens=True
                    )
                    if len(tokenizer.encode(text)) > 512:
                        raise RuntimeError(
                            "Tokenizer re-encoding exceeds limit; preparation aborted"
                        )
                    texts.append(text)
                    ids.append(card.id)
        rows = []
        for start in range(0, len(texts), 8):
            batch = tokenizer(
                texts[start : start + 8], padding=True, truncation=False, return_tensors="pt"
            )
            with torch.inference_mode():
                hidden = model(**batch).last_hidden_state
                mask = batch["attention_mask"][..., None]
                pooled = (hidden * mask).sum(1) / mask.sum(1)
                rows.extend(pooled.float().numpy())
        vectors = np.stack(rows).astype(np.float32)
        vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
        np.savez_compressed(stage / "chunks.npz", vectors=vectors)
        (stage / "chunks.json").write_text(
            json.dumps(list(zip(ids, texts, strict=True)), ensure_ascii=False, indent=2)
        )
        files = {
            p.relative_to(stage).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in stage.rglob("*")
            if p.is_file() and ".cache" not in p.parts
        }
        manifest = {
            "model_id": model_id,
            "revision": revision,
            "dimension": 384,
            "card_fingerprint": digest({c.id: c.approved_content_sha256 for c in cards}),
            "chunk_card_ids": ids,
            "chunk_aggregation": "maximum_per_card_not_sum",
            "files": files,
            "device": "cpu",
            "fashion_quality_validated": False,
        }
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2))
        from gardirop_ai_outfits.providers import LocalE5Provider

        LocalE5Provider(stage, cards)
        os.replace(stage, target)
        print("Pinned local card encoder prepared:", target)
        print("Next: make smoke-card-search CARD_ENCODER=" + str(target))
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise


if __name__ == "__main__":
    main()
