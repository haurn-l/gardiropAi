"""Synthetic narration lifecycle only. Real Qwen verification is make demo-narration."""

import json
from pathlib import Path

from gardirop_ai_outfits.contracts import TurnRequest
from gardirop_ai_outfits.demo import build_harness, fixture
from gardirop_ai_outfits.narration import NarrationService

ROOT = Path(__file__).resolve().parents[1]


class ContractStub:
    model_revision = "CONTRACT_STUB_NOT_A_MODEL"
    neural_inference = False
    calls = 0

    def generate(self, messages):
        self.calls += 1
        return dict(
            text=json.dumps(
                dict(
                    aciklama=(
                        "Günlük görünümünde sade bir denge yakalıyoruz. Parçaların birlikte oluşturduğu "
                        "çizgi, gereksiz ayrıntılara ihtiyaç duymadan özenli bir karakter veriyor. "
                        "Renklerin birbiriyle kurduğu bağlantı görünümü toparlıyor. Bu birliktelik "
                        "planına uyarlanabilecek sakin bir taban sunuyor. Son dokunuşta parçaları "
                        "birbirini gölgelemeyecek şekilde kullanabilirsin."
                    ),
                    tavsiye_id="FINAL_CHECK",
                ),
                ensure_ascii=False,
            ),
            metrics={},
        )


def main():
    cat, queries = fixture()
    harness = build_harness(ROOT)
    context = harness.create_session("smoke")
    first = harness.handle(
        TurnRequest(
            owner_id="smoke",
            session_id=context.session_id,
            expected_revision=0,
            request_id="create",
            action="CREATE_OUTFIT",
        ),
        cat,
        queries,
    )
    chosen = first.candidates[0]
    ready = harness.handle(
        TurnRequest(
            owner_id="smoke",
            session_id=context.session_id,
            expected_revision=first.context.revision,
            request_id="select",
            action="SELECT_CANDIDATE",
            candidate_id=chosen.id,
        ),
        cat,
    )
    stub = ContractStub()
    service = NarrationService(harness, stub, ROOT / "prompts")
    result = service.explain("smoke", context.session_id, ready.context.revision, cat)
    repeated = service.explain("smoke", context.session_id, ready.context.revision, cat)
    assert result.status == "GENERATED" and repeated.replayed and stub.calls == 1
    assert result.item_ids == ready.context.current_ids
    assert harness.store.snapshot("smoke", context.session_id).context == ready.context
    print(
        json.dumps(
            dict(
                status="NARRATION_CONTRACT_LIFECYCLE_PASSED",
                neural_inference=False,
                training_run=False,
                backend_connected=False,
                repeated_call_reused=True,
                outfit_unchanged=True,
                scope="Synthetic stub only; not Qwen language-quality evaluation",
            ),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
