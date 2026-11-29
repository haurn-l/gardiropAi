"""Causal graph mechanism demo, deliberately synthetic; not an aesthetic benchmark."""

import html
import json
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import networkx as nx
import numpy as np

from gardirop_ai_outfits.contracts import GoalPatch, Item, RagConfig, TurnRequest
from gardirop_ai_outfits.demo import build_harness
from gardirop_ai_outfits.embeddings import Catalog, EncoderSpec, Queries


def main():
    root = Path(__file__).resolve().parents[1]
    items = [
        Item(
            id="navy_blazer",
            role="outer",
            title="Sentetik lacivert blazer",
            subtype="Blazer",
            colors=["Lacivert"],
            metadata_source="SYNTHETIC_TEST",
        ),
        Item(
            id="red_trouser",
            role="lower",
            title="Metne daha yakın sentetik kırmızı alt",
            subtype="Pantolon",
            colors=["Kırmızı"],
            metadata_source="SYNTHETIC_TEST",
        ),
        Item(
            id="gray_trouser",
            role="lower",
            title="Metne biraz uzak sentetik gri alt",
            subtype="Pantolon",
            colors=["Gri"],
            metadata_source="SYNTHETIC_TEST",
        ),
    ]
    vectors = np.zeros((3, 768), dtype=np.float32)
    for row, value in zip(vectors, [0.9, 0.95, 0.9], strict=True):
        row[:2] = [value, np.sqrt(1 - value * value)]
    q = np.zeros(768, dtype=np.float32)
    q[0] = 1
    spec = EncoderSpec(revision="SYNTHETIC_NO_MARQO_EXECUTED")
    cat = Catalog(items, [i.id for i in items], vectors, "technical-causal-demo", spec)
    queries = Queries({"outer": q, "lower": q}, spec)
    cases = []
    graph_result = None
    for mode, whole in [("baseline", False), ("graph", False), ("graph", True)]:
        config = RagConfig(
            mode=mode, use_whole_rules=whole, top_per_role=1, max_role_pool=2, use_diversity=False
        )
        harness = build_harness(root, config=config)
        context = harness.create_session("local-demo")
        start = time.perf_counter()
        result = harness.handle(
            TurnRequest(
                owner_id="local-demo",
                session_id=context.session_id,
                expected_revision=0,
                request_id="create",
                action="CREATE_OUTFIT",
                user_text="Klasik görünüm için ayrı pantolonlu blazer seç.",
                goal_patch=GoalPatch(
                    dress_code="classic", required_roles=["outer", "lower"], optional_roles=[]
                ),
            ),
            cat,
            queries,
        )
        cases.append(
            {
                "mode": mode,
                "wholeRules": whole,
                "elapsedMs": (time.perf_counter() - start) * 1000,
                "winner": result.candidates[0].item_ids,
                "result": result.model_dump(),
            }
        )
        if mode == "graph":
            graph_result = nx.node_link_data(
                harness.store.snapshot("local-demo", context.session_id).graph
            )
    assert "red_trouser" in cases[0]["winner"]
    assert "gray_trouser" in cases[1]["winner"]
    graph_candidate = cases[1]["result"]["candidates"][0]
    assert any(
        f["card_id"] == "F11" and f["status"] == "support" for f in graph_candidate["findings"]
    )
    run = (
        root
        / "outputs/graph_smoke"
        / (datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ_") + uuid.uuid4().hex[:8])
    )
    run.mkdir(parents=True)
    report = {
        "status": "GRAPH_CAUSAL_MECHANISM_PASSED",
        "inputOrigin": "SYNTHETIC_PURPOSE_BUILT; not an outfit-quality benchmark",
        "trainingRun": False,
        "neuralInference": False,
        "modelComparisonRun": False,
        "backendConnected": False,
        "checks": {
            "vectorOnlyWinnerIsRed": True,
            "graphFindsGrayOutsideTopOne": True,
            "sourceCardF11ActuallyAffectsRanking": True,
            "approvedFullCardsInContext": bool(cases[1]["result"]["packet"]["sent_card_ids"]),
        },
        "limits": [
            "No human aesthetic evaluation or real Marqo text encoding.",
            "Whole-outfit rules are covered by unit tests; this case isolates F11.",
            "Heuristic coefficients are engineering defaults, not learned compatibility.",
        ],
        "cases": cases,
    }
    (run / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    (run / "graph.json").write_text(json.dumps(graph_result, ensure_ascii=False, indent=2))
    (run / "decision_packet.json").write_text(
        json.dumps(cases[1]["result"]["packet"], ensure_ascii=False, indent=2)
    )
    sections = "".join(
        "<details open><summary>"
        + html.escape(c["mode"] + " / whole=" + str(c["wholeRules"]))
        + "</summary><p>Seçilen: "
        + html.escape(", ".join(c["winner"]))
        + "</p><pre>"
        + html.escape(json.dumps(c["result"], ensure_ascii=False, indent=2))
        + "</pre></details>"
        for c in cases
    )
    positions = {"navy_blazer": (180, 170), "gray_trouser": (600, 80), "red_trouser": (600, 270)}
    svg = ["<svg viewBox='0 0 800 350' role='img' aria-label='Kaynaklı kıyafet ilişkileri'>"]
    for edge in graph_result["edges"]:
        if edge.get("relation") != "styling_evidence":
            continue
        source, dest = edge["source"][1], edge["target"][1]
        x1, y1 = positions[source]
        x2, y2 = positions[dest]
        value = edge["contribution"]
        color = "#167a4a" if value > 0 else "#b73535" if value < 0 else "#87909b"
        svg.append(
            f"<line x1='{x1}' y1='{y1}' x2='{x2}' y2='{y2}' stroke='{color}' stroke-width='3'/>"
            f"<text x='{(x1 + x2) / 2}' y='{(y1 + y2) / 2 - 10}' fill='{color}'>{edge['card_id']}: {value:+.1f}</text>"
        )
    for item in items:
        x, y = positions[item.id]
        svg.append(
            f"<circle cx='{x}' cy='{y}' r='14' fill='#244c7c'/>"
            f"<text x='{x}' y='{y + 35}' text-anchor='middle'>{html.escape(item.id)}</text>"
        )
    svg.append(
        "</svg><p>Çizim konumları şematiktir; hesaplanan ilişki çizgi etiketiyle gösterilir.</p>"
    )
    (run / "report.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>Graph etki deneyi</title>"
        "<style>body{max-width:1100px;margin:30px auto;padding:20px;font:16px system-ui}"
        "pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f5f6f8;padding:16px}"
        "summary{padding:12px;cursor:pointer}</style><h1>Bilgi kartı seçimi değiştiriyor mu?</h1>"
        "<p>Bu amaç için oluşturulmuş sentetik teknik deneydir. Daha güzel kombin "
        "ürettiğimizin veya genel moda doğruluğunun kanıtı değildir.</p>" + "".join(svg) + sections
    )
    print(
        json.dumps({k: v for k, v in report.items() if k != "cases"}, ensure_ascii=False, indent=2)
    )
    print("İnceleme:", run / "report.html")


if __name__ == "__main__":
    main()
