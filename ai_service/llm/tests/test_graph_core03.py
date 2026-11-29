"""Independent behavioral checks for the new knowledge-driven graph search."""

import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from threading import Barrier

import numpy as np
import pytest
from conftest import ROOT, call

from gardirop_ai_outfits.card_retrieval import CardRetriever, DenseScores, context_query
from gardirop_ai_outfits.contracts import Attributes, GoalPatch, Item, RagConfig, TurnRequest
from gardirop_ai_outfits.demo import build_harness
from gardirop_ai_outfits.embeddings import Catalog, EncoderSpec, Queries, digest
from gardirop_ai_outfits.errors import CoreError
from gardirop_ai_outfits.knowledge import KnowledgeBase
from gardirop_ai_outfits.rules import RuleEngine, evidence_scores
from gardirop_ai_outfits.scoring import score_outfit


def technical_catalog():
    # Colors are explicit test facts, not inferred from product names/photos.
    items = [
        Item(
            id="jacket",
            role="outer",
            title="Synthetic navy blazer",
            subtype="Blazer",
            colors=["Lacivert"],
            metadata_source="synthetic",
        ),
        Item(
            id="red",
            role="lower",
            title="Higher text relevance",
            subtype="Pantolon",
            colors=["Kırmızı"],
            metadata_source="synthetic",
        ),
        Item(
            id="gray",
            role="lower",
            title="Lower text relevance",
            subtype="Pantolon",
            colors=["Gri"],
            metadata_source="synthetic",
        ),
    ]
    q = np.zeros(768, dtype=np.float32)
    q[0] = 1
    rows = []
    for cosine in [0.9, 0.95, 0.9]:
        row = np.zeros(768, dtype=np.float32)
        row[:2] = [cosine, np.sqrt(1 - cosine**2)]
        rows.append(row)
    spec = EncoderSpec(revision="SYNTHETIC_GRAPH_CAUSAL_TEST")
    return Catalog(items, [i.id for i in items], np.stack(rows), "graph-test", spec), Queries(
        {"outer": q, "lower": q}, spec
    )


def run_graph(config, max_cards=8):
    cat, query = technical_catalog()
    harness = build_harness(
        ROOT,
        config=config.model_copy(
            update={"max_cards": max_cards, "enforce_styling_completion": False}
        ),
    )
    ctx = harness.create_session("tester")
    result = harness.handle(
        TurnRequest(
            owner_id="tester",
            session_id=ctx.session_id,
            request_id="create",
            expected_revision=0,
            action="CREATE_OUTFIT",
            goal_patch=GoalPatch(
                required_roles=["outer", "lower"], optional_roles=[], dress_code="classic"
            ),
        ),
        cat,
        query,
    )
    return harness, cat, query, ctx, result


def test_graph_recovers_complement_outside_vector_topk_and_changes_winner():
    cfg = RagConfig(top_per_role=1, max_role_pool=2, use_diversity=False)
    _, _, _, _, result = run_graph(cfg)
    assert "gray" in result.candidates[0].item_ids
    assert result.candidates[0].graph_score > 0
    assert "gray" in result.diagnostics["graph_added_ids"]
    assert any(
        f["card_id"] == "F11" and f["status"] == "support" for f in result.candidates[0].findings
    )
    _, _, _, _, baseline = run_graph(cfg.model_copy(update={"mode": "baseline"}))
    assert "red" in baseline.candidates[0].item_ids
    assert baseline.diagnostics["legacy_baseline"]


def test_graph_uses_all_rules_even_when_only_one_card_fits_context():
    _, _, _, _, result = run_graph(RagConfig(top_per_role=1, max_role_pool=2), max_cards=1)
    assert "gray" in result.candidates[0].item_ids
    assert result.facts["styling_rules_considered"] == 40
    assert len(result.packet.sent_card_ids) == 1
    assert result.packet.sent_card_ids == ["F11"]
    assert any(f["card_id"] == "F11" for f in result.candidates[0].findings)


def test_graph_edges_are_real_source_findings_and_nodes_have_query_scores():
    harness, _, _, ctx, result = run_graph(RagConfig())
    graph = harness.store.snapshot("tester", ctx.session_id).graph
    assert graph.nodes[("item", "gray")]["query_relevance"] == pytest.approx(0.9, abs=1e-6)
    relations = [d for _, _, d in graph.edges(data=True) if d["relation"] == "styling_evidence"]
    assert any(d["card_id"] == "F11" and d["contribution"] > 0 for d in relations)
    assert all(d["evidence"] and d["semantics"] != "probability" for d in relations)
    assert result.diagnostics["score_semantics"] == "editorial_heuristic_not_learned_probability"


@pytest.mark.parametrize(
    "rule_id,scale_a,scale_b,status",
    [
        ("F15", "small", "large", "support"),
        ("F15", "small", "small", "tension"),
        ("F15", None, "large", "unknown"),
        ("F18", "small", "small", "tension"),
    ],
)
def test_pattern_rules_have_both_positive_negative_and_unknown_cases(
    kit, rule_id, scale_a, scale_b, status
):
    harness, _, _, ctx = kit
    ctx.goal.dress_code = "classic"
    items = [
        Item(
            id="a",
            role="upper",
            title="a",
            metadata_source="test",
            attributes=Attributes(pattern_family="stripe", pattern_scale=scale_a),
        ),
        Item(
            id="b",
            role="outer",
            title="b",
            metadata_source="test",
            attributes=Attributes(pattern_family="çizgili", pattern_scale=scale_b),
        ),
    ]
    found = [f for f in harness.knowledge.rule_engine.evaluate(items, ctx) if f.card_id == rule_id]
    assert found and found[0].status == status
    if status == "unknown":
        assert found[0].contribution == 0 and found[0].missing


def test_creative_goal_preserves_classic_pattern_exception(kit):
    h, _, _, ctx = kit
    ctx.goal.dress_code = "classic"
    ctx.goal.style_goals = ["eklektik"]
    items = [
        Item(
            id=str(i),
            role=role,
            title="x",
            metadata_source="test",
            attributes=Attributes(pattern_family="stripe", pattern_scale="small"),
        )
        for i, role in enumerate(["upper", "outer"])
    ]
    assert not any(f.card_id == "F15" for f in h.knowledge.rule_engine.evaluate(items, ctx))


def test_missing_metadata_does_not_invent_bad_compatibility(kit):
    h, cat, _, ctx = kit
    findings = h.knowledge.rule_engine.evaluate(list(cat.items.values()), ctx)
    assert not any(f.status == "tension" for f in findings)
    assert all(f.contribution >= 0 for f in findings)


def test_whole_outfit_can_add_tension_not_visible_in_pairs(kit):
    h, _, _, ctx = kit
    ctx.weather.thermal_context = "hot"
    items = [
        Item(id="a", role="upper", title="x", metadata_source="test"),
        Item(
            id="b",
            role="outer",
            title="x",
            metadata_source="test",
            attributes=Attributes(thermal_weight="heavy"),
        ),
    ]
    engine = h.knowledge.rule_engine
    assert not any(f.status == "tension" for f in engine.evaluate(items, ctx, pair_only=True))
    whole = [f for f in engine.evaluate(items, ctx) if f.card_id == "F30"]
    assert whole[0].status == "tension"
    assert evidence_scores(whole)["outfit"] < 0
    assert evidence_scores(whole, use_whole=False)["outfit"] == 0


def test_same_card_binding_cannot_vote_twice(kit):
    _, cat, _, ctx, _ = run_graph(RagConfig())
    engine = KnowledgeBase(ROOT / "knowledge").rule_engine
    ctx.goal.dress_code = "classic"
    findings = engine.evaluate([cat.items["jacket"], cat.items["gray"]], ctx)
    assert evidence_scores(findings) == evidence_scores(findings + findings)


def test_small_exact_search_matches_independent_enumeration():
    cfg = RagConfig(top_per_role=3, max_role_pool=3, use_diversity=False)
    harness, cat, query, ctx, result = run_graph(cfg)
    assert result.diagnostics["search_complete"]
    scores = {}
    for role in ["outer", "lower"]:
        scores.update(
            {
                k: v
                for k, v in cat.scores(query.vectors[role], query.encoder).items()
                if cat.items[k].role == role
            }
        )
    ctx.goal.dress_code = "classic"
    expected = []
    for outer, lower in product(["jacket"], ["red", "gray"]):
        ids = [outer, lower]
        findings = harness.knowledge.rule_engine.evaluate([cat.items[i] for i in ids], ctx)
        expected.append((score_outfit(ids, scores, cat.items, findings, cfg)[2], sorted(ids)))
    assert result.candidates[0].item_ids == max(expected)[1]


def test_search_budget_is_distinct_from_proven_no_outfit(kit):
    h, _, _, _ = kit
    h.config = RagConfig(exact_search_limit=0, max_expansions=1)
    result = call(kit)
    assert result.status == "SEARCH_LIMIT_REACHED"
    assert not result.diagnostics["no_outfit_proven"]
    assert result.diagnostics["expansion_limit_hit"]


def test_all_forty_cards_have_source_bound_executable_or_advisory_disposition(kit):
    h, cat, _, ctx = kit
    engine = h.knowledge.rule_engine
    rows = engine.coverage(list(cat.items.values()), ctx)
    assert len(rows) == 40
    assert {r["card_id"] for r in rows} == {f"F{i:02d}" for i in range(1, 41)}
    assert all(r["sources"] and r["scoring_boundary"] for r in rows)
    assert any(r["fields_absent_everywhere"] for r in rows)
    assert next(r for r in rows if r["card_id"] == "F26")["scope"] == "action"


@pytest.mark.parametrize("mutation", ["evaluator", "hash", "duplicate"])
def test_untrusted_rulebook_fails_closed(tmp_path, kit, mutation):
    path = tmp_path / "rules.json"
    raw = json.loads((ROOT / "knowledge/rules.json").read_text())
    if mutation == "evaluator":
        raw["rules"][0]["evaluator"] = "__import__('os')"
    elif mutation == "hash":
        raw["rules"][0]["approved_content_sha256"] = "0" * 64
    else:
        raw["rules"][0] = raw["rules"][1]
    path.write_text(json.dumps(raw))
    with pytest.raises(CoreError):
        RuleEngine(kit[0].knowledge.cards, path)


def test_rule_policy_change_invalidates_knowledge_version(tmp_path):
    folder = tmp_path / "knowledge"
    shutil.copytree(ROOT / "knowledge", folder)
    before = KnowledgeBase(folder).version
    path = folder / "rules.json"
    raw = json.loads(path.read_text())
    raw["rules"][0]["weight"] = 0.5
    path.write_text(json.dumps(raw))
    assert KnowledgeBase(folder).version != before


def test_dense_score_integrity_and_rank_fusion(kit):
    cards = kit[0].knowledge.cards
    query = "formal meeting"
    dense = DenseScores(
        {c.id: 1.0 if c.id == "F35" else 0.0 for c in cards},
        digest({c.id: c.approved_content_sha256 for c in cards}),
        digest(query),
        "SYNTHETIC_TEXT_PROVIDER",
        "test",
    )
    ranked = CardRetriever().rank(cards, query, dense)
    assert len(ranked) == 40
    with pytest.raises(CoreError):
        CardRetriever().rank(cards, "different query", dense)


def test_structured_update_does_not_reintroduce_initial_text(kit):
    _, _, _, ctx = kit
    ctx.initial_user_text = "very formal business meeting"
    ctx.latest_user_text = "gündelik olsun"
    ctx.goal.style_goals = ["casual"]
    assert "very formal" not in context_query(ctx)


def test_provider_work_occurs_outside_global_session_lock(kit):
    h, _, _, _ = kit
    reached = Barrier(2)
    original = h.compiler.compile

    def compile(*args, **kwargs):
        reached.wait(timeout=10)
        return original(*args, **kwargs)

    h.compiler.compile = compile

    def create(number):
        try:
            return call(kit, revision=0, request_id=f"parallel-{number}").status
        except CoreError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(create, [1, 2]))
    assert sorted(results) == ["CANDIDATES_READY", "STALE_REVISION"]


def test_context_keeps_full_cards_when_candidate_volume_is_trimmed(kit):
    result = call(kit)
    payload = json.loads(
        result.packet.state.split("DATA_JSON_BEGIN\n")[1].rsplit("\nDATA_JSON_END", 1)[0]
    )
    assert payload["guidance_cards"]
    for card in payload["guidance_cards"]:
        assert len(card["styling_instructions"]) == 4
        assert len(card["editorial_outfit_examples"]) == 2
        assert card["exceptions"]


def test_changed_policy_cannot_commit_old_selection(kit):
    h, _, _, _ = kit
    first = call(kit)
    h.config = h.config.model_copy(update={"use_whole_rules": False})
    with pytest.raises(CoreError) as error:
        call(kit, "SELECT_CANDIDATE", candidate_id=first.candidates[0].id)
    assert error.value.code == "STALE_POLICY"


def test_explicit_goal_patch_without_message_clears_stale_search_text(kit):
    call(kit, user_text="Formal meeting", goal_patch=GoalPatch(dress_code="classic"))
    result = call(kit, "UPDATE_GOAL", goal_patch=GoalPatch(dress_code="casual"))
    assert result.context.initial_user_text == "Formal meeting"
    assert "Formal meeting" not in context_query(result.context)


def test_dense_adapter_reaches_harness_but_never_holds_session_lock(kit):
    h, _, _, _ = kit

    class FakeProvider:
        fingerprint = "TEST_ONLY_NOT_A_NEURAL_ENCODER"
        calls = 0

        def score(self, cards, query):
            assert not h.store.lock._is_owned()
            self.calls += 1
            return DenseScores(
                {c.id: 0.5 for c in cards},
                digest({c.id: c.approved_content_sha256 for c in cards}),
                digest(query),
                "fake",
                "test",
            )

    provider = FakeProvider()
    h.semantic_provider = provider
    result = call(kit)
    assert provider.calls == 2
    assert result.diagnostics["card_retrieval"] == "BM25_PLUS_DENSE_RRF"
