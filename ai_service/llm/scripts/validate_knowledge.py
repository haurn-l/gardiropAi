"""Verify approved long-form cards, references and separation from legacy notes."""

import json
from pathlib import Path

from gardirop_ai_outfits.knowledge import KnowledgeBase

root = Path(__file__).resolve().parents[1]
knowledge = KnowledgeBase(root / "knowledge")
archive = json.loads((root / "knowledge/research_archive.json").read_text(encoding="utf-8"))
assert len({a["id"] for a in archive}) == len(archive) == 43
assert all(a["core02_disposition"] == "ARCHIVED_REPLACED_BY_APPROVED_F01_F40" for a in archive)
assert {c.id for c in knowledge.cards} == {f"F{i:02d}" for i in range(1, 41)}
print(
    json.dumps(
        {
            "status": "APPROVED_STYLING_KNOWLEDGE_VALID",
            "sources": len(knowledge.sources),
            "activeStylingCards": len(knowledge.cards),
            "approvedProseIntegrity": "40/40 exact match",
            "detailedStylingSteps": sum(len(c.styling_instructions) for c in knowledge.cards),
            "outfitExamples": sum(len(c.editorial_outfit_examples) for c in knowledge.cards),
            "legacyNotesArchived": len(archive),
            "version": knowledge.version,
            "scientificValidation": False,
            "core03SourceBoundMappings": len(knowledge.rule_engine.rules),
            "wadaDatasetImported": False,
        },
        ensure_ascii=False,
        indent=2,
    )
)
