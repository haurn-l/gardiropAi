"""HTTP ownership/replay/filter/rollback gates; explicit model stubs, not quality evidence."""

import copy
import json
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

pytest.importorskip("fastapi", reason="Run make check-http with MODEL_PYTHON for HTTP tests")
from fastapi.testclient import TestClient  # noqa: E402

from gardirop_ai_outfits.demo import fixture
from gardirop_ai_outfits.embeddings import Queries
from gardirop_ai_outfits.errors import CoreError
from gardirop_ai_outfits.http_api import create_app
from gardirop_ai_outfits.http_contracts import ChatRequest
from gardirop_ai_outfits.native_features import NativeFeatures
from gardirop_ai_outfits.service_runtime import ChatRuntime
from gardirop_ai_outfits.text_outfit import select_outfit

KEY = "private-test-key-" * 3
HEADERS = {"Authorization": "Bearer " + KEY, "Idempotency-Key": "first"}
ROOT = Path(__file__).resolve().parents[1]
GOOD = (
    "Bugünkü görünümünde sade bir çizgi yakalıyoruz. Parçaların birlikte oluşturduğu "
    "denge, gereksiz ayrıntılara ihtiyaç duymadan özenli bir karakter veriyor. "
    "Renklerin birbiriyle kurduğu bağlantı görünümü toparlıyor. "
    "Bu birliktelik günlük planına uyarlanabilecek sakin bir taban sunuyor. "
    "Son dokunuşta parçaları birbirini gölgelemeyecek şekilde kullanabilirsin."
)


class Models:
    revision = "SYNTHETIC_NO_ENCODER_EXECUTED"

    def __init__(self):
        _, self.queries = fixture()
        self.fail = False
        self.seen = []

    def encode(self, context, encoder):
        return Queries(self.queries.vectors, encoder)

    def choose(self, candidates, context, catalog, policy, clothes, owner):
        self.seen.append(set(catalog.items))
        if self.fail:
            raise CoreError("INJECTED_FAILURE", "Deliberate rollback test")
        return select_outfit(
            candidates,
            context,
            catalog,
            policy,
            lambda rows: np.arange(len(rows)),
            "TEST_STUB",
            "TEST_QUERY",
        )


class Narrator:
    ready = {"device": "TEST_STUB"}
    model_revision = "TEST_STUB"
    neural_inference = False

    def generate(self, messages):
        return {
            "text": json.dumps({"aciklama": GOOD, "tavsiye_id": "FINAL_CHECK"}),
            "truncated": False,
            "metrics": {"total_ms": 1},
        }

    def close(self):
        pass


@pytest.fixture
def payload():
    cat, _ = fixture()
    rows = []
    for index, item in enumerate(cat.items.values()):
        rows.append(
            {
                "itemId": item.id,
                "category": item.role,
                "title": item.title,
                "colors": item.colors,
                "accessoryType": item.accessory_type,
                "embedding": cat._vectors[index].tolist(),
                "embeddingRevision": cat.encoder.revision,
                "embeddingRepresentation": "unit_mean768-v1",
                "images": {
                    "FRONT": {"url": "http://127.0.0.1:8080/images/" + item.id, "sha256": "a" * 64}
                },
            }
        )
    return {
        "userId": "enes",
        "message": "Evde rahat bir gün.",
        "weather": {
            "temperatureC": 18.0,
            "condition": "CLOUDY",
            "observedAt": "2026-11-29T09:00:00+03:00",
        },
        "wardrobeRevision": "v1",
        "clothes": rows,
    }


@pytest.fixture
def api():
    models = Models()
    runtime = ChatRuntime(ROOT, {}, models=models, narrator=Narrator())
    with TestClient(create_app(lambda: runtime, KEY)) as client:
        yield client, runtime, models


def test_authentication_and_readiness(api):
    c, _, _ = api
    assert c.get("/health/live").status_code == 200
    assert c.get("/health/ready").status_code == 401
    assert c.get("/health/ready", headers=HEADERS).status_code == 200
    assert c.get("/openapi.json").status_code == 401


def test_exact_replay_does_not_rerun_and_conflicting_key_is_rejected(api, payload):
    c, _, models = api
    r = c.post("/v1/chat", json=payload, headers=HEADERS)
    assert r.status_code == 200, r.text
    first = r.json()
    assert first["status"] == "OUTFIT" and first["explanation"]
    assert first["tips"] == []
    replay = c.post("/v1/chat", json=payload, headers=HEADERS)
    assert replay.json()["replayed"] and replay.json()["outfit"] == first["outfit"]
    assert len(models.seen) == 1
    payload["message"] += " Başka."
    assert c.post("/v1/chat", json=payload, headers=HEADERS).status_code == 409


def test_only_supplied_filtered_items_can_be_selected(api, payload):
    c, _, models = api
    payload["clothes"] = [i for i in payload["clothes"] if not i["itemId"].endswith("_2")]
    r = c.post("/v1/chat", json=payload, headers=HEADERS)
    assert r.status_code == 200, r.text
    ids = {i["itemId"] for i in payload["clothes"]}
    assert models.seen == [ids]
    assert {i["itemId"] for i in r.json()["outfit"]["items"]} <= ids
    assert all(i["images"]["FRONT"]["url"] for i in r.json()["outfit"]["items"])


def test_lock_wrong_owner_stale_revision_and_filtered_removal(api, payload):
    c, _, _ = api
    first = c.post("/v1/chat", json=payload, headers=HEADERS).json()
    target = first["outfit"]["items"][0]["itemId"]
    continuation = dict(
        payload,
        sessionId=first["sessionId"],
        expectedRevision=first["revision"],
        action="LOCK_ITEM",
        targetItemId=target,
        message="",
    )
    h = {**HEADERS, "Idempotency-Key": "lock"}
    wrong = dict(continuation, userId="someone-else")
    assert c.post("/v1/chat", json=wrong, headers=h).status_code == 404
    r = c.post("/v1/chat", json=continuation, headers=h)
    assert r.status_code == 200, r.text
    assert target in r.json()["lockedItemIds"]
    assert (
        c.post("/v1/chat", json=continuation, headers={**h, "Idempotency-Key": "stale"}).status_code
        == 409
    )
    new = dict(
        continuation,
        expectedRevision=r.json()["revision"],
        action="UPDATE_GOAL",
        targetItemId=None,
        message="Başka rahat bir kombin.",
    )
    new["clothes"] = [i for i in new["clothes"] if i["itemId"] != target]
    removed = c.post("/v1/chat", json=new, headers={**h, "Idempotency-Key": "remove"})
    assert removed.status_code == 409 and removed.json()["code"] == "LOCKED_ITEM_UNAVAILABLE"


def test_failed_model_request_rolls_back_new_session(api, payload):
    c, runtime, models = api
    models.fail = True
    assert c.post("/v1/chat", json=payload, headers=HEADERS).status_code == 500
    assert not runtime.harness.store._sessions
    models.fail = False
    assert c.post("/v1/chat", json=payload, headers=HEADERS).status_code == 200


def test_empty_filtered_wardrobe_is_a_domain_result(api, payload):
    payload["clothes"] = []
    r = api[0].post("/v1/chat", json=payload, headers=HEADERS)
    assert r.status_code == 200 and r.json()["status"] == "NO_FEASIBLE_OUTFIT"


@pytest.mark.parametrize(
    "change", ["duplicate", "nan", "dimension", "revision", "target", "timezone"]
)
def test_invalid_input_is_rejected(api, payload, change):
    if change == "duplicate":
        payload["clothes"].append(copy.deepcopy(payload["clothes"][0]))
    elif change == "nan":
        # Validate Python form, since standards-compliant HTTP JSON cannot contain NaN.
        payload["clothes"][0]["embedding"][0] = float("nan")
        with pytest.raises((ValidationError, CoreError)):
            ChatRequest.model_validate(payload)
        return
    elif change == "dimension":
        payload["clothes"][0]["embedding"] = [1.0] * 800
    elif change == "revision":
        payload["clothes"][0]["embeddingRevision"] = "other"
    elif change == "timezone":
        payload["weather"]["observedAt"] = "2026-11-29T09:00:00"
    else:
        payload["targetItemId"] = "unexpected"
    assert api[0].post("/v1/chat", json=payload, headers=HEADERS).status_code == 422


def test_fused_embedding_contract(payload):
    item = payload["clothes"][0]
    v = np.asarray(item["embedding"])
    item["embedding"] = (np.concatenate([v, v]) / np.sqrt(2)).tolist()
    item["embeddingRepresentation"] = "unit_pair1536-v1"
    row = ChatRequest.model_validate(payload)
    assert np.allclose(row.clothes[0].vector(), v)


def test_unapproved_image_origin_is_never_fetched():
    from gardirop_ai_outfits.http_contracts import ImageRef

    features = object.__new__(NativeFeatures)
    features.cfg = {"allowed_image_origins": ["http://127.0.0.1:8080"]}
    with pytest.raises(CoreError) as exc:
        features._fetch(ImageRef(url="http://example.com/image"))
    assert exc.value.code == "IMAGE_NOT_ALLOWED"


def test_single_replacement_preserves_other_pieces(api, payload):
    c, _, _ = api
    first = c.post("/v1/chat", json=payload, headers=HEADERS).json()
    old = {i["itemId"] for i in first["outfit"]["items"]}
    target = next(i["itemId"] for i in first["outfit"]["items"] if i["category"] == "shoes")
    new = dict(
        payload,
        sessionId=first["sessionId"],
        expectedRevision=first["revision"],
        action="REPLACE_ITEM",
        targetItemId=target,
        message="Sadece ayakkabıyı değiştir.",
    )
    r = c.post("/v1/chat", json=new, headers={**HEADERS, "Idempotency-Key": "replace"})
    assert r.status_code == 200, r.text
    actual = {i["itemId"] for i in r.json()["outfit"]["items"]}
    assert old - {target} <= actual and target not in actual


def test_failed_continuation_restores_previous_selection(api, payload):
    c, runtime, models = api
    first = c.post("/v1/chat", json=payload, headers=HEADERS).json()
    before = runtime.harness.store.snapshot("enes", first["sessionId"])
    new = dict(
        payload,
        sessionId=first["sessionId"],
        expectedRevision=first["revision"],
        action="UPDATE_GOAL",
        message="Evde rahat bir kombin.",
    )
    models.fail = True
    r = c.post("/v1/chat", json=new, headers={**HEADERS, "Idempotency-Key": "fail"})
    assert r.status_code == 500
    after = runtime.harness.store.snapshot("enes", first["sessionId"])
    assert after.context == before.context and after.generation == before.generation


def test_response_contract_is_documented(api):
    r = api[0].get("/openapi.json", headers=HEADERS)
    schema = r.json()
    assert schema["paths"]["/v1/chat"]["post"]["responses"]["200"]["content"]["application/json"][
        "schema"
    ]["$ref"].endswith("ChatResponse")


def test_back_photo_reference_is_preserved(api, payload):
    for item in payload["clothes"]:
        item["images"]["BACK"] = dict(
            item["images"]["FRONT"], url=item["images"]["FRONT"]["url"] + "-back"
        )
    r = api[0].post("/v1/chat", json=payload, headers=HEADERS)
    assert r.status_code == 200
    assert all("BACK" in i["images"] for i in r.json()["outfit"]["items"])


def test_model_title_is_stable_after_followup_and_in_idempotent_replay(payload):
    class TitleNarrator(Narrator):
        output_format = "turkish_narration_json_v2"
        calls = 0

        def generate(self, messages):
            self.calls += 1
            title = "Şık Toplantı Kombini" if self.calls == 1 else "Başka Akşam Kombini"
            return {"text": json.dumps({"baslik": title, "aciklama": GOOD}), "metrics": {}}

    narrator = TitleNarrator()
    runtime = ChatRuntime(ROOT, {}, models=Models(), narrator=narrator)
    with TestClient(create_app(lambda: runtime, KEY)) as c:
        first = c.post("/v1/chat", json=payload, headers=HEADERS).json()
        assert first["conversationTitle"] == "Şık Toplantı Kombini"
        assert first["conversationTitleSource"] == "model" and narrator.calls == 1
        assert (
            c.post("/v1/chat", json=payload, headers=HEADERS).json()["conversationTitle"]
            == first["conversationTitle"]
        )
        follow = dict(
            payload,
            sessionId=first["sessionId"],
            expectedRevision=first["revision"],
            action="LOCK_ITEM",
            targetItemId=first["outfit"]["items"][0]["itemId"],
        )
        reply = c.post("/v1/chat", json=follow, headers={**HEADERS, "Idempotency-Key": "follow"})
        assert reply.status_code == 200, reply.text
        assert narrator.calls == 2
        assert reply.json()["conversationTitle"] == first["conversationTitle"]
