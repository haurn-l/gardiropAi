"""Synthetic contract fixture. Not a fashion wardrobe or semantic benchmark."""

import json
from pathlib import Path

import numpy as np

from .contracts import Attributes, Item, RagConfig
from .embeddings import Catalog, EncoderSpec, Queries, unit
from .harness import OutfitHarness
from .knowledge import KnowledgeBase
from .prompts import PromptCompiler


def fixture():
    rng = np.random.default_rng(27)
    roles = ["upper", "lower", "outer", "shoes", "accessory"]
    queries = {role: unit(rng.normal(size=768)) for role in roles}
    items, vectors = [], []
    for role in roles:
        for index in range(3):
            item = Item(
                id=f"{role}_{index}",
                role=role,
                title=f"Synthetic {role} {index}",
                colors=["navy" if index % 2 else "white"],
                activities=["meeting"] if index == 2 else [],
                accessory_type=["belt", "watch", "hat"][index] if role == "accessory" else None,
                metadata_source="SYNTHETIC_TECHNICAL_FIXTURE_NOT_VISUAL_TRUTH",
                attributes=Attributes(cuff_type="double" if role == "upper" else None),
            )
            items.append(item)
            vectors.append(unit(queries[role] + rng.normal(size=768) * 0.005 * (index + 1)))
    spec = EncoderSpec(revision="SYNTHETIC_NO_ENCODER_EXECUTED")
    return Catalog(items, [i.id for i in items], np.stack(vectors), "synthetic-v1", spec), Queries(
        queries, spec
    )


def build_harness(root: Path, **kwargs):
    if "config" not in kwargs:
        kwargs["config"] = RagConfig.model_validate(
            json.loads((root / "configs/rag_policy.json").read_text())
        )
    return OutfitHarness(
        KnowledgeBase(root / "knowledge"), PromptCompiler(root / "prompts"), **kwargs
    )
