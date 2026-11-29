import json
import shutil

import pytest
from conftest import ROOT, call

from gardirop_ai_outfits.contracts import GoalPatch, Item
from gardirop_ai_outfits.embeddings import Catalog
from gardirop_ai_outfits.errors import CoreError
from gardirop_ai_outfits.knowledge import KnowledgeBase, item_features


def test_all_approved_prose_examples_and_references_retained_exactly(kit):
    harness, _, _, _ = kit
    reviewed = json.loads((ROOT / "knowledge/approved_review.json").read_text())
    originals = {c["id"]: c for c in reviewed["cards"]}
    assert len(harness.knowledge.cards) == 40
    for card in harness.knowledge.cards:
        assert card.styling_instructions == originals[card.id]["styling_instructions"]
        assert card.editorial_outfit_examples == originals[card.id]["editorial_outfit_examples"]
        assert card.evidence == originals[card.id]["references"]
        assert card.source_basis_paraphrase == originals[card.id]["source_basis_paraphrase"]
        assert (
            card.editorial_interpretation_boundary
            == originals[card.id]["editorial_interpretation_boundary"]
        )
        assert len(" ".join(card.styling_instructions).split()) > 100


def test_full_approved_card_is_in_actual_decision_packet(kit):
    result = call(kit, goal_patch=GoalPatch(occasion="meeting"), user_text="Şık ama rahat toplantı")
    payload = json.loads(
        result.packet.state.split("DATA_JSON_BEGIN\n", 1)[1].rsplit("\nDATA_JSON_END", 1)[0]
    )
    selected = {c["id"]: c for c in payload["guidance_cards"]}
    originals = {c.id: c for c in kit[0].knowledge.cards}
    assert "F01" in selected
    assert set(selected) == set(result.packet.sent_card_ids)
    for key, card in selected.items():
        assert card["styling_instructions"] == originals[key].styling_instructions
        assert card["editorial_outfit_examples"] == originals[key].editorial_outfit_examples
        assert card["exceptions"] == originals[key].exceptions
    assert not any(key.startswith("K") for key in selected)


@pytest.mark.parametrize(
    "field",
    [
        "statement",
        "styling_instructions",
        "editorial_outfit_examples",
        "source_basis_paraphrase",
        "editorial_interpretation_boundary",
    ],
)
def test_approved_content_edit_is_rejected(tmp_path, field):
    folder = tmp_path / "knowledge"
    shutil.copytree(ROOT / "knowledge", folder)
    path = folder / "cards.json"
    data = json.loads(path.read_text())
    if isinstance(data["cards"][0][field], list):
        data["cards"][0][field][0] += " unauthorized edit"
    else:
        data["cards"][0][field] += " unauthorized edit"
    path.write_text(json.dumps(data))
    with pytest.raises(CoreError, match="Approved card changed"):
        KnowledgeBase(folder)


def test_review_snapshot_tampering_is_rejected(tmp_path):
    folder = tmp_path / "knowledge"
    shutil.copytree(ROOT / "knowledge", folder)
    (folder / "approved_review.json").write_text("{}")
    with pytest.raises(CoreError, match="integrity"):
        KnowledgeBase(folder)


def test_unknown_condition_symbol_is_not_executed(tmp_path):
    folder = tmp_path / "knowledge"
    shutil.copytree(ROOT / "knowledge", folder)
    path = folder / "cards.json"
    data = json.loads(path.read_text())
    data["cards"][0]["condition"]["features_all"] = ["__import__('os').system('unsafe')"]
    path.write_text(json.dumps(data))
    with pytest.raises(CoreError, match="structure"):
        KnowledgeBase(folder)


@pytest.mark.parametrize(
    "card_id",
    [
        "F02",
        "F11",
        "F15",
        "F22",
        "F23",
        "F24",
        "F25",
        "F28",
        "F29",
        "F31",
        "F32",
        "F36",
        "F37",
        "F38",
        "F40",
    ],
)
def test_missing_metadata_does_not_become_a_styling_fact(kit, card_id):
    harness, catalog, _, context = kit
    context.goal.dress_code = "classic"
    # Titles deliberately contain tempting words. They must not become trusted facts.
    items = catalog.items
    for item in items.values():
        item.title = "blazer jeans shirt suede tie striped hem wide collar skirt dress socks"
        item.accessory_type = None
    card = next(c for c in harness.knowledge.cards if c.id == card_id)
    assert not harness.knowledge.applicable(card, context, items)


def test_two_alternative_shirts_do_not_imply_two_patterns_in_one_outfit(kit):
    harness, catalog, queries, context = kit
    items = catalog.items
    items["upper_0"].attributes.pattern_family = "stripe"
    items["upper_0"].attributes.pattern_scale = "small"
    items["upper_1"].attributes.pattern_family = "stripe"
    items["upper_1"].attributes.pattern_scale = "large"
    changed = Catalog(
        list(items.values()),
        list(catalog.row_ids),
        catalog._vectors,
        catalog.revision,
        catalog.encoder,
    )
    result = call((harness, changed, queries, context), goal_patch=GoalPatch(dress_code="classic"))
    assert "stripe2" in item_features(items)
    assert "F15" not in result.context.active_card_ids
    assert all("F15" not in c.applicable_card_ids for c in result.candidates)


def test_small_pattern_exception_excludes_dominant_pattern_rule(kit):
    harness, catalog, _, context = kit
    context.goal.dress_code = "classic"
    items = catalog.items
    for name, family in [("upper_0", "stripe"), ("lower_0", "check")]:
        items[name].attributes.pattern_family = family
        items[name].attributes.pattern_scale = "small"
        items[name].attributes.pattern_prominence = "dominant"
    by_id = {c.id: c for c in harness.knowledge.cards}
    assert harness.knowledge.applicable(by_id["F18"], context, items)
    assert not harness.knowledge.applicable(by_id["F17"], context, items)


def test_check_aliases_do_not_become_two_different_pattern_families(kit):
    harness, catalog, _, context = kit
    context.goal.dress_code = "classic"
    items = catalog.items
    for name, family, scale in [("upper_0", "check", "medium"), ("lower_0", "ekose", "large")]:
        items[name].attributes.pattern_family = family
        items[name].attributes.pattern_scale = scale
        items[name].attributes.pattern_prominence = "dominant"
    assert "check2" in item_features(items)
    assert "different_dominant2" not in item_features(items)
    cards = [c for c in harness.knowledge.cards if c.id == "F16"]
    assert harness.knowledge.observations(cards, list(items.values()))[0].startswith("F16:")


def test_every_card_has_a_reachable_condition_using_explicit_metadata(kit):
    harness, catalog, _, context = kit
    context.goal.occasion = "meeting"
    context.goal.dress_code = "classic"
    context.goal.style_goals = ["minimal"]
    context.weather.thermal_context = "hot"
    items = catalog.items
    items["upper_0"].subtype = "Gömlek"
    items["upper_0"].colors = ["Krem"]
    items["upper_0"].attributes.collar_type = "button-down"
    items["upper_0"].attributes.collar_opening = "medium"
    items["upper_0"].attributes.garment_volume = "regular"
    items["upper_0"].attributes.surface_texture = "known textured weave (synthetic fixture)"
    items["upper_0"].attributes.surface_finish = "matte"
    items["upper_1"].subtype = "T-shirt"
    items["lower_0"].subtype = "Jean"
    items["lower_0"].colors = ["Bordo"]
    items["lower_0"].attributes.garment_volume = "wide"
    items["lower_0"].attributes.hem_width = "wide"
    items["lower_0"].attributes.hem_length = "regular"
    items["lower_1"].subtype = "Etek"
    items["outer_0"].subtype = "Blazer"
    items["outer_0"].colors = ["Lacivert"]
    items["outer_0"].attributes.lapel_width = "medium"
    items["outer_0"].attributes.length_category = "regular"
    items["accessory_0"].accessory_type = "tie"
    items["accessory_0"].attributes.tie_width = "medium"
    items["shoes_0"].colors = ["Kahverengi"]
    items["shoes_0"].attributes.material = "suede"
    items["shoes_0"].attributes.shoe_visual_weight = "medium"
    for name, family, scale in [
        ("upper_0", "stripe", "small"),
        ("upper_1", "stripe", "large"),
        ("lower_0", "check", "large"),
        ("lower_1", "plaid", "small"),
    ]:
        items[name].attributes.pattern_family = family
        items[name].attributes.pattern_scale = scale
        items[name].attributes.pattern_prominence = "dominant"
    for kind in ["belt", "bag", "socks", "pocket_square"]:
        items[kind] = Item(
            id=kind,
            title="Synthetic " + kind,
            role="accessory",
            accessory_type=kind,
            metadata_source="explicit synthetic test metadata",
        )
    items["dress"] = Item(
        id="dress",
        title="Synthetic dress",
        role="upper",
        subtype="Elbise",
        metadata_source="explicit synthetic test metadata",
    )
    assert {c.id for c in harness.knowledge.select(context, items, 40)} == {
        f"F{i:02d}" for i in range(1, 41)
    }


def test_packet_marks_only_cards_applicable_to_each_complete_candidate(kit):
    harness, catalog, _, _ = kit
    result = call(kit)
    by_id = {c.id: c for c in harness.knowledge.cards}
    for candidate in result.candidates:
        subset = {i: catalog.items[i] for i in candidate.item_ids}
        assert all(
            harness.knowledge.applicable(by_id[key], result.context, subset)
            for key in candidate.applicable_card_ids
        )


def test_specific_style_family_requires_an_explicit_structured_style_goal(kit):
    first = call(kit, goal_patch=GoalPatch(occasion="meeting"))
    assert "F06" not in first.context.active_card_ids
    followup = call(kit, "UPDATE_GOAL", goal_patch=GoalPatch(style_goals=["minimal"]))
    assert "F06" in followup.context.active_card_ids


def test_color_cards_do_not_crowd_out_other_relevant_topics(kit):
    result = call(kit)
    assert "F34" in result.packet.sent_card_ids  # Shoes are present in every complete candidate.
    assert "F26" in result.packet.sent_card_ids
    assert len(result.packet.sent_card_ids) <= kit[0].config.max_cards
