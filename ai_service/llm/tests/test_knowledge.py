import json
import shutil

import pytest
from conftest import ROOT

from gardirop_ai_outfits.contracts import Goal, Weather
from gardirop_ai_outfits.errors import CoreError
from gardirop_ai_outfits.knowledge import KnowledgeBase


def test_all_notes_have_explicit_disposition():
    notes = json.loads((ROOT / "knowledge/research_archive.json").read_text())
    assert len(notes) == 43
    assert len({n["id"] for n in notes}) == 43
    assert all(
        n["core01_disposition"]
        in {"PROTOTYPE_ACTIVE_CONDITIONAL_GUIDANCE", "ARCHIVED_NOT_EXECUTED"}
        for n in notes
    )
    assert all(n["status"] == "CANDIDATE_NOT_DEPLOYED" for n in notes)
    assert all(n["core02_disposition"] == "ARCHIVED_REPLACED_BY_APPROVED_F01_F40" for n in notes)


def test_weather_color_season_not_conflated(kit):
    harness, cat, _, ctx = kit
    # Warm-sounding fashion text is not thermal context.
    ctx.goal = Goal(style_goals=["warm autumn palette"])
    cards = harness.knowledge.select(ctx, cat.items, 40)
    assert "F30" not in {c.id for c in cards}
    ctx.weather = Weather(thermal_context="hot")
    assert "F30" in {c.id for c in harness.knowledge.select(ctx, cat.items, 40)}


def test_no_pattern_guidance_without_scale_and_classic_context(kit):
    harness, cat, _, ctx = kit
    items = cat.items
    for item in list(items.values())[:2]:
        item.attributes.pattern_family = "stripe"
    assert "F15" not in {c.id for c in harness.knowledge.select(ctx, items, 40)}
    for item in list(items.values())[:2]:
        item.attributes.pattern_scale = "small"
    assert "F15" not in {c.id for c in harness.knowledge.select(ctx, items, 40)}
    ctx.goal.dress_code = "classic"
    assert "F15" in {c.id for c in harness.knowledge.select(ctx, items, 40)}


@pytest.mark.parametrize("mutation", ["page", "effect", "condition", "source", "exception"])
def test_invalid_card_fails_closed(tmp_path, mutation):
    folder = tmp_path / "knowledge"
    shutil.copytree(ROOT / "knowledge", folder)
    path = folder / "cards.json"
    data = json.loads(path.read_text())
    card = data["cards"][0]
    if mutation == "page":
        card["evidence"][0]["pdf_pages"] = [99999]
    elif mutation == "source":
        card["evidence"][0]["source_id"] = "missing"
    elif mutation == "exception":
        card["exceptions"] = ""
    else:
        card[mutation] = "execute_arbitrary_code"
    path.write_text(json.dumps(data))
    with pytest.raises(CoreError):
        KnowledgeBase(folder)


def test_knowledge_fingerprint_changes_with_content(tmp_path):
    folder = tmp_path / "knowledge"
    shutil.copytree(ROOT / "knowledge", folder)
    original = KnowledgeBase(folder).version
    path = folder / "cards.json"
    data = json.loads(path.read_text())
    data["cards"][0]["priority"] += 1  # Retrieval policy can change; approved prose is immutable.
    path.write_text(json.dumps(data))
    assert KnowledgeBase(folder).version != original
