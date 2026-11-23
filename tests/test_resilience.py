import pytest
from pydantic import ValidationError
from app.schemas import CNNResult
from conftest import FakeService, HEADERS, PAYLOAD

def unavailable(_):
    raise RuntimeError("explicit-test-model-load-failure")

def test_missing_model_is_not_dead_process(client_factory):
    c = client_factory(service=unavailable)
    assert c.get("/health").json() == {"status": "ok"}
    assert c.get("/ready").status_code == 503
    r = c.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS)
    assert r.status_code == 503
    assert "confidence" not in r.json()

def test_explicit_fallback_without_fabrication(client_factory):
    c = client_factory(service=unavailable, fallback_enabled=True)
    r = c.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS)
    assert r.status_code == 200
    b = r.json()
    CNNResult.model_validate(b)
    assert b["source"] == "fallback_rule" and b["degraded"] is True
    assert b["confidence"] is None and b["attributes"] is None and b["attribute_labels"] is None
    assert b["needs_human_review"] is True and b["decision"] == "manual_check"
    assert c.get("/ready").status_code == 503
    b["confidence"] = 0.5
    with pytest.raises(ValidationError):
        CNNResult.model_validate(b)

@pytest.mark.parametrize("score", [float("nan"), float("inf"), -0.1, 1.1])
def test_invalid_model_output_is_503(client_factory, score):
    service = FakeService()
    service.confidence = score
    c = client_factory(service=lambda _: service)
    assert c.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS).status_code == 503

@pytest.mark.parametrize("score,review", [(0, True), (0.4999, True), (0.5, False), (1, False)])
def test_review_boundary(client_factory, score, review):
    service = FakeService()
    service.confidence = score
    c = client_factory(service=lambda _: service)
    b = c.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS).json()
    assert b["needs_human_review"] is review

def test_service_failure_fallback_policy(client_factory):
    class Broken(FakeService):
        def predict(self, req):
            raise RuntimeError("explicit-test-inference-failure")
    c = client_factory(service=lambda _: Broken(), fallback_enabled=True)
    r = c.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS)
    assert r.json()["confidence"] is None and r.json()["needs_human_review"] is True

def test_service_loaded_once(client_factory):
    calls = []
    def factory(_):
        calls.append(1)
        return FakeService()
    c = client_factory(service=factory)
    for _ in range(3):
        assert c.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS).status_code == 200
    assert calls == [1]
