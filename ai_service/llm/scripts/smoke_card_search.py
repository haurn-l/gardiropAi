"""Explicit real local E5 retrieval smoke; does not enable outfit/model comparisons."""

import argparse
import json
import uuid
from pathlib import Path

from gardirop_ai_outfits.card_retrieval import CardRetriever
from gardirop_ai_outfits.knowledge import KnowledgeBase
from gardirop_ai_outfits.providers import LocalE5Provider


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--encoder", required=True, type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    cards = KnowledgeBase(root / "knowledge").cards
    provider = LocalE5Provider(args.encoder, cards)
    results = []
    for query in [
        "Toplantıda abartmadan özenli ve rahat görünmek istiyorum",
        "Çizgili gömlek ve çizgili kravatın desen büyüklüğünü nasıl seçmeliyim",
        "Sıcakta ceket eklemeden kıyafeti ayakkabı ve aksesuarla tamamlamak istiyorum",
    ]:
        ranked = CardRetriever().rank(cards, query, provider.score(cards, query))
        results.append({"query": query, "topCards": [c.id for c in ranked[:5]]})
    report = {
        "status": "REAL_CARD_ENCODER_EXECUTED_REVIEW_REQUIRED",
        "neuralInference": True,
        "trainingRun": False,
        "modelComparisonRun": False,
        "model": provider.manifest["model_id"],
        "revision": provider.manifest["revision"],
        "device": "cpu",
        "results": results,
        "limits": "Three retrieval queries; human relevance and outfit quality not established.",
    }
    output = root / "outputs/card_search" / (uuid.uuid4().hex + ".json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("Kayıt:", output)


if __name__ == "__main__":
    main()
