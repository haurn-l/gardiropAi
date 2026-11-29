"""Audit all forty source mappings against explicit metadata, without neural inference."""

import argparse
import html
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

from gardirop_ai_outfits.contracts import Context, Item
from gardirop_ai_outfits.demo import fixture
from gardirop_ai_outfits.knowledge import KnowledgeBase


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    knowledge = KnowledgeBase(root / "knowledge")
    if args.catalog:
        raw = json.loads(args.catalog.read_text())
        items = [Item.model_validate(row) for row in raw["items"]]
        origin = "EXPLICIT_CATALOG_METADATA; no visual verification"
    else:
        items = list(fixture()[0].items.values())
        origin = "SYNTHETIC_TECHNICAL_FIXTURE_NOT_A_REAL_WARDROBE"
    context = Context(owner_id="audit", session_id="audit", knowledge_version=knowledge.version)
    context.goal.dress_code = "classic"
    context.goal.occasion = "meeting"
    context.goal.style_goals = ["minimal", "tonal"]
    context.weather.thermal_context = "hot"
    rows = knowledge.rule_engine.coverage(items, context)
    run = (
        root
        / "outputs/rule_audit"
        / (datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ_") + uuid.uuid4().hex[:8])
    )
    run.mkdir(parents=True)
    report = {
        "status": "FORTY_APPROVED_CARDS_MAPPED",
        "inputOrigin": origin,
        "cards": len(rows),
        "sourceBoundRules": len(knowledge.rule_engine.rules),
        "pairMappings": sum(r["scope"] == "pair" for r in rows),
        "outfitMappings": sum(r["scope"] == "outfit" for r in rows),
        "guidanceOrActions": sum(r["scope"] in {"advisory", "action"} for r in rows),
        "metadataCoverageIsNotOutfitQuality": True,
        "conditionsAreAuditedOnASyntheticContext": True,
        "allRulesRunIndependentlyOfPromptCardLimit": True,
        "trainingRun": False,
        "neuralInference": False,
        "rows": rows,
    }
    (run / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    sections = []
    for row, card in zip(rows, knowledge.cards, strict=True):
        prose = "".join("<p>" + html.escape(p) + "</p>" for p in card.styling_instructions)
        examples = "".join(
            "<li>" + html.escape(p) + "</li>" for p in card.editorial_outfit_examples
        )
        sections.append(
            f"<details><summary>{card.id} · {html.escape(card.statement)} · {row['scope']}</summary>"
            f"{prose}<ul>{examples}</ul><p><b>İstisna:</b> {html.escape(card.exceptions)}</p>"
            "<pre>"
            + html.escape(json.dumps(row, ensure_ascii=False, indent=2))
            + "</pre></details>"
        )
    (run / "report.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>40 kart · graph eşlemesi</title>"
        "<style>body{max-width:1050px;margin:32px auto;padding:20px;font:16px system-ui}"
        "summary{padding:16px;cursor:pointer}details{border:1px solid #ccc;margin:12px 0;padding:10px}"
        "pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f4f5f7;padding:16px}</style>"
        "<h1>40 onaylı kart · graph ve context eşlemesi</h1>"
        "<p>Onaylı dört öneri paragrafı ve iki örnek her kartta tam olarak korunur. "
        "İstatistikler gerçek dolap kapsaması veya estetik doğruluk değildir.</p>"
        + "".join(sections),
        encoding="utf-8",
    )
    print(
        json.dumps({k: v for k, v in report.items() if k != "rows"}, ensure_ascii=False, indent=2)
    )
    print("Tam kartlar ve eşleme:", run / "report.html")


if __name__ == "__main__":
    main()
