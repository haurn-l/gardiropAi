"""Semantic context, independent views and shared Laya serialization regressions."""

import json

import pytest
from conftest import ROOT, call

from gardirop_ai_outfits.card_retrieval import context_query
from gardirop_ai_outfits.contracts import BudgetUsage, Context, Goal, GoalPatch, PreferenceProfile
from gardirop_ai_outfits.errors import CoreError
from gardirop_ai_outfits.experiments import ARMS, paired_views
from gardirop_ai_outfits.intent import TurkishIntentProvider
from gardirop_ai_outfits.laya_adapter import LayaBudgetMeter, LayaDecisionAdapter, training_row
from gardirop_ai_outfits.prompts import PromptCompiler, explanation_view
from gardirop_ai_outfits.query_provider import ContextQueryProvider


def payload(packet):
    return json.loads(packet.state.split("DATA_JSON_BEGIN\n", 1)[1].rsplit("\nDATA_JSON_END", 1)[0])


def test_natural_request_then_single_replacement_preserves_initial_requirements(kit):
    h, cat, _, _ = kit
    first = call(
        kit, user_text="Toplantım var; şık ama rahat olsun. Açık renkler kullan; siyah istemiyorum."
    )
    goal = first.context.goal
    assert goal.occasion == "meeting" and goal.comfort_priority is True
    assert goal.preferred_palette == ["light_neutrals"] and goal.excluded_colors == ["black"]
    assert first.context.intent_sources["excluded_colors"]["scope"] == "session"
    choice = next(c for c in first.candidates if len(c.item_ids) == 4)
    assert any(cat.items[i].accessory_type == "watch" for i in choice.item_ids)
    call(kit, "SELECT_CANDIDATE", candidate_id=choice.id)
    old_shoe = next(i for i in choice.item_ids if cat.items[i].role == "shoes")
    replacement = call(kit, "UPDATE_GOAL", user_text="Sadece ayakkabıyı değiştir.")
    assert replacement.context.goal == goal
    for candidate in replacement.candidates:
        assert old_shoe not in candidate.item_ids
        assert set(choice.item_ids) - {old_shoe} <= set(candidate.item_ids)
    assert h.store.snapshot("enes", first.context.session_id).context.initial_user_text.startswith(
        "Toplantım"
    )


@pytest.mark.parametrize(
    "text", ["Toplantı iptal, yürüyüşe çıkıyorum.", "Toplantım yok, yürüyüşe çıkıyorum."]
)
def test_explicit_occasion_change_replaces_old_goal_without_erasing_other_preferences(kit, text):
    call(kit, user_text="Toplantım var. Siyah istemiyorum.")
    updated = call(kit, "UPDATE_GOAL", user_text=text)
    assert updated.context.goal.occasion == "sport"
    assert updated.context.goal.activity_mode == "sport"
    assert updated.context.goal.excluded_colors == ["black"]
    assert updated.context.superseded_goals[-1]["occasion"] == "meeting"
    data = payload(updated.packet)
    assert data["context"]["goal"]["occasion"] == "sport"
    assert "initial_user_text" not in data["context"]
    assert "meeting" not in context_query(updated.context)


def test_color_release_does_not_cancel_the_occasion(kit):
    call(kit, user_text="Toplantım var. Siyah istemiyorum.")
    updated = call(kit, "UPDATE_GOAL", user_text="Siyah artık serbest.")
    assert updated.context.goal.occasion == "meeting"
    assert updated.context.goal.excluded_colors == []


def test_unknown_details_are_retained_even_in_a_recognized_clause(kit):
    first = call(kit, user_text="Toplantım var ve pamuklu kumaş istiyorum.")
    assert any("pamuklu" in note for note in first.context.unresolved_requests)
    second = call(kit, "UPDATE_GOAL", user_text="Sadece açık renkler kullan.")
    assert any("pamuklu" in note for note in second.context.unresolved_requests)
    assert not any(
        i["attributes"].get("personal_comfort") is True for i in payload(second.packet)["items"]
    )


def test_missing_intent_stays_unknown_and_comfort_is_a_goal_not_an_item_fact():
    c = Context(owner_id="a", session_id="a", knowledge_version="a")
    result = TurkishIntentProvider().parse("Farklı bir görünüm istiyorum.", c)
    assert not result.patch.model_fields_set
    assert result.unresolved
    comfortable = TurkishIntentProvider().parse("Rahat olsun.", c)
    assert comfortable.patch.comfort_priority is True
    assert comfortable.patch.activity_mode == "relaxed"


def test_user_profile_is_owner_scoped_and_session_override_does_not_mutate_it(kit):
    h, _, _, _ = kit
    profile = PreferenceProfile(
        owner_id="a", revision="1", preferences=GoalPatch(excluded_colors=["black"])
    )
    c = h.create_session("a", profile=profile)
    assert c.intent_sources["excluded_colors"]["scope"] == "user"
    assert h.create_session("b").goal.excluded_colors == []
    with pytest.raises(CoreError, match="another owner"):
        h.create_session("b", profile=profile)
    c.goal.excluded_colors.clear()
    assert profile.preferences.excluded_colors == ["black"]


@pytest.mark.parametrize("mode", ["sport", "relaxed", "polished"])
def test_card_query_uses_effective_mode_weather_and_preferences(mode):
    c = Context(
        owner_id="a",
        session_id="a",
        knowledge_version="a",
        goal=Goal(
            activity_mode=mode, preferred_palette=["light_neutrals"], excluded_colors=["black"]
        ),
    )
    c.weather.temperature_c = 12.0
    query = context_query(c)
    assert mode in query and "12.0" in query and "light_neutrals" in query and "black" in query


def test_context_query_provider_binds_vectors_to_active_goal(kit):
    h, cat, q, ctx = kit
    texts = []

    def encode(text):
        texts.append(text)
        return next(iter(q.vectors.values()))

    h.query_provider = ContextQueryProvider(encode, cat.encoder.revision)
    from gardirop_ai_outfits.contracts import TurnRequest

    first = h.handle(
        TurnRequest(
            owner_id="enes",
            session_id=ctx.session_id,
            request_id="query",
            expected_revision=0,
            action="CREATE_OUTFIT",
            user_text="Toplantım var.",
        ),
        cat,
    )
    assert first.candidates and texts and all("meeting" in t for t in texts)
    stale = h.query_provider.encode(first.context, cat.encoder)
    with pytest.raises(CoreError) as error:
        h.handle(
            TurnRequest(
                owner_id="enes",
                session_id=ctx.session_id,
                request_id="stale-query",
                expected_revision=first.context.revision,
                action="UPDATE_GOAL",
                goal_patch=GoalPatch(preferred_palette=["deep_tones"]),
            ),
            cat,
            stale,
        )
    assert error.value.code == "STALE_QUERY_CONTEXT"


def test_cardless_view_has_no_card_derived_findings_or_scores_and_same_candidates(kit):
    h, cat, _, _ = kit
    first = call(kit)
    cards = [c for c in h.knowledge.cards if c.id in first.context.active_card_ids]
    paired = paired_views(h.compiler, first.context, cat, first.candidates, cards, seed=19)
    yes, no = paired["cards"], paired["no_cards"]
    assert yes.candidate_ids == no.candidate_ids
    assert len(ARMS) == 4
    assert payload(yes)["guidance_cards"] and not payload(no)["guidance_cards"]
    for row in payload(no)["candidates"]:
        assert set(row) == {"id", "item_ids"}
    assert not no.sent_card_ids
    assert "graph_score" not in no.state and "observations" not in no.state
    assert "F01" not in no.state


def test_budget_compaction_keeps_full_cards_and_removes_dangling_references(kit):
    h, cat, _, _ = kit
    first = call(kit)
    cards = [c for c in h.knowledge.cards if c.id in first.context.active_card_ids]

    def meter(state, questions):
        data = json.loads(state.split("DATA_JSON_BEGIN\n")[1].rsplit("\nDATA_JSON_END", 1)[0])
        return BudgetUsage(
            count=len(data["guidance_cards"]) * 10,
            limit=20,
            tokenizer_id="fake",
            verified_for_model=False,
        )

    compiler = PromptCompiler(ROOT / "prompts", budget_meter=meter)
    result = paired_views(compiler, first.context, cat, first.candidates, cards)
    yes, no = result["cards"], result["no_cards"]
    assert yes.candidate_ids == no.candidate_ids
    data = payload(yes)
    sent = set(yes.sent_card_ids)
    originals = {c.id: c.model_dump() for c in cards}
    assert all(card == originals[card["id"]] for card in data["guidance_cards"])
    assert all(f["card_id"] in sent for c in data["candidates"] for f in c["findings"])
    assert "active_card_ids" not in data["context"]


class FakeAgent:
    def _to_internal(self, question):
        return question

    def _encode_state(self, state, ids, internal, **kwargs):
        return [
            {
                "ids": [1] * 100,
                "state_stats": {"truncated": False},
                "options": {"options_distinct": len(internal["selection"]["criteria"])},
            }
        ]

    def predict(self, state, questions, **kwargs):
        self.last_input = (state, questions)
        return {"answers": {"selection": {"choice": "C01"}}, "usage": {"truncated": False}}


def test_training_and_inference_use_identical_wire_input(kit):
    h, _, _, _ = kit
    agent = FakeAgent()
    meter = LayaBudgetMeter(agent, "test-checkpoint", "test-tokenizer")
    h.compiler = PromptCompiler(ROOT / "prompts", budget_meter=meter)
    packet = call(kit).packet
    row = training_row(packet, [packet.candidate_ids[0]])
    decision, _ = LayaDecisionAdapter(agent, meter).select(packet)
    assert agent.last_input == (row["state"], row["questions"])
    assert row["gold"]["selection"]["probabilities"]["C01"] == 1
    assert decision.candidate_id == packet.candidate_ids[0]
    packet.state += "tampered"
    with pytest.raises(CoreError):
        training_row(packet, [])


def test_truncated_sdk_encoding_never_counts_as_fitting(kit):
    class Truncated(FakeAgent):
        def _encode_state(self, *args, **kwargs):
            rows = super()._encode_state(*args, **kwargs)
            rows[0]["state_stats"]["truncated"] = True
            return rows

    meter = LayaBudgetMeter(Truncated(), "checkpoint", "tokenizer")
    h, _, _, _ = kit
    h.compiler = PromptCompiler(ROOT / "prompts", budget_meter=meter)
    with pytest.raises(CoreError) as error:
        call(kit)
    assert error.value.code == "CONTEXT_TOO_LARGE"


def test_explanation_can_only_use_committed_items_and_visible_evidence(kit):
    h, cat, _, _ = kit
    first = call(kit)
    selected = first.candidates[0]
    ready = call(kit, "SELECT_CANDIDATE", candidate_id=selected.id)
    view = explanation_view(ready.context, cat, selected, first.packet.sent_card_ids)
    assert set(view["allowed_item_ids"]) == set(selected.item_ids)
    assert all(e["card_id"] in first.packet.sent_card_ids for e in view["evidence"])
    bad = selected.model_copy(update={"item_ids": ["not-owned"]})
    with pytest.raises(CoreError):
        explanation_view(ready.context, cat, bad, [])


def test_cardless_selection_does_not_claim_unseen_styling_evidence(kit):
    h, _, _, _ = kit
    h.config.decision_cards = False
    first = call(kit)
    assert first.packet.sent_card_ids == []
    assert all(not c.applicable_card_ids for c in first.candidates)
    call(kit, "SELECT_CANDIDATE", candidate_id=first.candidates[0].id)
    explained = call(kit, "EXPLAIN_OUTFIT")
    assert explained.facts["explanation_context"]["evidence"] == []
    assert explained.facts["styling_evidence"] == []


def test_cancelling_formal_occasion_can_enable_relaxed_intent(kit):
    call(kit, user_text="Toplantım var.")
    updated = call(kit, "UPDATE_GOAL", user_text="Toplantı iptal. Rahat olsun.")
    assert updated.context.goal.occasion is None
    assert updated.context.goal.activity_mode == "relaxed"
    assert updated.context.goal.dress_code == "casual"


@pytest.mark.parametrize(
    "message,kind",
    [
        ("Sadece saati değiştir.", "watch"),
        ("Sadece kemeri değiştir.", "belt"),
        ("Sadece şapkayı değiştir.", "hat"),
    ],
)
def test_accessory_replacement_resolves_the_subtype(message, kind):
    context = Context(owner_id="a", session_id="a", knowledge_version="a")
    parsed = TurkishIntentProvider().parse(message, context)
    assert parsed.change_role == "accessory"
    assert parsed.change_accessory_type == kind


@pytest.mark.parametrize("part", ["candidate_ids", "candidate_order", "item_map"])
def test_candidate_mapping_tampering_is_rejected(kit, part):
    h, _, _, _ = kit
    agent = FakeAgent()
    meter = LayaBudgetMeter(agent, "checkpoint", "tokenizer")
    h.compiler = PromptCompiler(ROOT / "prompts", budget_meter=meter)
    packet = call(kit).packet
    if part == "item_map":
        packet.questions["selection"]["choices"][0]["item_ids"] = ["fake"]
    else:
        setattr(packet, part, list(reversed(getattr(packet, part))))
    with pytest.raises(CoreError):
        LayaDecisionAdapter(agent, meter).select(packet)


def test_multiple_occasion_ambiguity_fails_without_committing_guessed_intent(kit):
    h, _, _, ctx = kit
    with pytest.raises(CoreError) as error:
        call(kit, user_text="Toplantım var ve yürüyüşe çıkıyorum.")
    assert error.value.code == "INTENT_CLARIFICATION_REQUIRED"
    assert h.store.snapshot("enes", ctx.session_id).context.revision == 0
