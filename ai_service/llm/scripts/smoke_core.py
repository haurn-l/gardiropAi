"""Demonstrate the complete core lifecycle without models or a production wardrobe."""

import html
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

import networkx as nx

from gardirop_ai_outfits.contracts import GoalPatch, TurnRequest, Weather
from gardirop_ai_outfits.demo import build_harness, fixture
from gardirop_ai_outfits.errors import CoreError

root = Path(__file__).resolve().parents[1]
catalog, queries = fixture()
harness = build_harness(root)
session = harness.create_session("local-demo-owner")
events = []


def turn(action, **fields):
    context = harness.store.snapshot(session.owner_id, session.session_id).context
    request = TurnRequest(
        owner_id=context.owner_id,
        session_id=context.session_id,
        request_id=uuid.uuid4().hex,
        expected_revision=context.revision,
        action=action,
        **fields,
    )
    result = harness.handle(
        request,
        catalog,
        queries if action in {"CREATE_OUTFIT", "UPDATE_GOAL", "REPLACE_ITEM"} else None,
    )
    events.append(
        {"action": action, "request": request.model_dump(), "result": result.model_dump()}
    )
    return result


first = turn(
    "CREATE_OUTFIT",
    user_text="Bugün toplantım var; şık ama rahat bir kombin istiyorum.",
    goal_patch=GoalPatch(
        occasion="meeting", style_goals=["smart", "comfortable"], activities=["meeting"]
    ),
    weather=Weather(temperature_c=28.0, thermal_context="hot"),
)
assert first.status == "CANDIDATES_READY"
chosen = next(c for c in first.candidates if len(c.item_ids) == 4)
ready = turn("SELECT_CANDIDATE", candidate_id=chosen.id)
upper = next(i for i in ready.context.current_ids if catalog.items[i].role == "upper")
lower = next(i for i in ready.context.current_ids if catalog.items[i].role == "lower")
turn("LOCK_ITEM", item_id=upper)
replacement = turn("REPLACE_ITEM", item_id=lower, user_text="Alt parçayı değiştir, üst kalsın.")
assert all(upper in c.item_ids and lower not in c.item_ids for c in replacement.candidates)
assert replacement.context.goal.occasion == "meeting"
turn("SELECT_CANDIDATE", candidate_id=replacement.candidates[0].id)
facts = turn("EXPLAIN_OUTFIT")
snapshot = harness.store.snapshot(session.owner_id, session.session_id)
graph_data = nx.node_link_data(snapshot.graph)
try:
    turn("REPLACE_ITEM", item_id=upper)
except CoreError as exc:
    assert exc.code == "LOCKED_ITEM"
    rejected_locked_change = True
else:
    raise AssertionError("Locked piece replaced")
turn("CLOSE_SESSION")
run = (
    root
    / "outputs/core_smoke"
    / (datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ_") + uuid.uuid4().hex[:8])
)
run.mkdir(parents=True)
report = {
    "status": "CORE_LIFECYCLE_PASSED",
    "activeStylingCards": len(harness.knowledge.cards),
    "stylingCardsInFirstPacket": first.packet.sent_card_ids,
    "neuralInference": False,
    "trainingRun": False,
    "backendConnected": False,
    "modelComparisonRun": False,
    "inputOrigin": "SYNTHETIC_VECTORS_AND_ITEMS; not semantic or outfit quality evaluation",
    "checks": {
        "approvedStylingCardsLoaded": len(harness.knowledge.cards) == 40,
        "fullStylingTextInPacket": all(
            card["styling_instructions"] and card["editorial_outfit_examples"]
            for card in json.loads(
                first.packet.state.split("DATA_JSON_BEGIN\n", 1)[1].rsplit("\nDATA_JSON_END", 1)[0]
            )["guidance_cards"]
        ),
        "candidateGeneration": bool(first.candidates),
        "manualSelection": True,
        "lockedItemPreserved": True,
        "singleReplacement": True,
        "initialGoalPreserved": True,
        "unknownComfortPreserved": all(
            i["attributes"]["personal_comfort"] is None for i in facts.facts["current_items"]
        ),
        "lockedReplacementRejected": rejected_locked_change,
        "closedGraphReleased": not harness.store.snapshot(
            session.owner_id, session.session_id
        ).graph,
    },
    "limits": [
        "No aesthetic or semantic accuracy measurement",
        "No Laya/model executed",
        "Model token budget unverified; typed intent supplied explicitly",
        "In-memory single-process sessions; no HTTP/backend/DB service",
    ],
    "events": events,
}
(run / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
(run / "graph.json").write_text(
    json.dumps(graph_data, ensure_ascii=False, indent=2), encoding="utf-8"
)
(run / "decision_packet.json").write_text(first.packet.model_dump_json(indent=2), encoding="utf-8")
sections = "".join(
    "<details><summary>"
    + html.escape(e["action"])
    + "</summary><pre>"
    + html.escape(json.dumps(e, ensure_ascii=False, indent=2))
    + "</pre></details>"
    for e in events
)
page = (
    "<!doctype html><html lang='tr'><meta charset='utf-8'><title>RAG çekirdek testi</title>"
    "<style>body{font:16px system-ui;max-width:1050px;margin:40px auto;padding:20px}"
    "pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f2f4f7;padding:18px}"
    "summary{padding:12px;cursor:pointer}details{border:1px solid #ddd;margin:10px 0}</style>"
    "<h1>Context · RAG · Harness — çekirdek testi</h1>"
    "<p><b>CORE_LIFECYCLE_PASSED.</b> Sentetik teknik testtir. Kombin güzelliği, gerçek metin "
    "anlama veya Laya başarısı ölçülmedi. Seçimler açıkça manuel yapıldı.</p>"
    "<p>Yapılandırılmış istek → context → cosine + graph → kısıt denetimi → adaylar → "
    "karar paketi → manuel seçim → kilitle/değiştir → yeniden denetle.</p>" + sections + "</html>"
)
(run / "report.html").write_text(page, encoding="utf-8")
print(json.dumps({k: v for k, v in report.items() if k != "events"}, ensure_ascii=False, indent=2))
print("İnceleme raporu:", run / "report.html")
print("Karar paketi:", run / "decision_packet.json")
print("Graph:", run / "graph.json")
