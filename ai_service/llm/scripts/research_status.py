import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
gate = json.loads((root / "configs/research_gate.json").read_text(encoding="utf-8"))
assert gate["model_comparison_enabled"] is False
assert gate["wardrobe_revision_approved"] is True
print(json.dumps(gate, ensure_ascii=False, indent=2))
print(
    "Metin koşullu outfit seçildi; yeni model karşılaştırması ve eğitim kapalı. "
    "Stil tamamlama kuralları açık. Yerel AI HTTP servisi ve oturum başlıkları mevcut. Backend bağlantısı ayrı doğrulanır; başlık ilavesinin GPU süresi henüz ölçülmedi."
)
