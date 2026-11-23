import pytest
from fastapi.testclient import TestClient
from fastapi import HTTPException

from app.main import app, get_service, get_limiter
from app.limiter import MemoryRateLimiter
from app.schemas import CNNAttributes, CNNResult

class FakeService:
    def predict(self, req):
        return CNNResult(
            trace_id="test",
            source="ml_model",
            attributes=CNNAttributes(
                gender=4, masterCategory=1, subCategory=2,
                articleType=3, baseColour=4, season=2, usage=1, weather=2,
            ),
            confidence=0.83,
            model_version="test-only",
            needs_human_review=False,
        )

PAYLOAD = {"image_path": "tests/sample.jpg"}
HEADERS = {"Authorization": "Bearer local-test-only"}

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("APP_DEMO_TOKEN", "local-test-only")
    limiter = MemoryRateLimiter(limit=3)
    app.dependency_overrides[get_service] = lambda: FakeService()
    app.dependency_overrides[get_limiter] = lambda: limiter
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()

def test_predict_success(client):
    r = client.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS)
    assert r.status_code == 200, r.text
    data = r.json()
    assert "trace_id" in data
    assert data["source"] == "ml_model"
    assert data["confidence"] == 0.83
    assert data["metadata"] is not None
    assert data["metadata"]["degraded"] is False

def test_validation_error(client):
    r = client.post("/api/v1/predict", json={"image_path": ""}, headers=HEADERS)
    assert r.status_code == 422

def test_unauthorized(client):
    r = client.post("/api/v1/predict", json=PAYLOAD)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"

def test_wrong_token(client):
    r = client.post(
        "/api/v1/predict", json=PAYLOAD,
        headers={"Authorization": "Bearer wrong"},
    )
    assert r.status_code == 401

def test_forbidden(client):
    from app.security import Client, verify_token
    app.dependency_overrides[verify_token] = lambda: Client(
        client_id="blocked", can_predict=False
    )
    try:
        r = client.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS)
        assert r.status_code == 403
    finally:
        app.dependency_overrides.pop(verify_token, None)

def test_limit(client):
    for _ in range(3):
        assert client.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS).status_code == 200
    r = client.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS)
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) >= 1

def test_model_unavailable(client):
    def raise_503():
        raise HTTPException(503, "Модель недоступна")
    app.dependency_overrides[get_service] = raise_503
    try:
        r = client.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS)
        assert r.status_code == 503
    finally:
        app.dependency_overrides[get_service] = lambda: FakeService()

def test_fallback_activation(client):
    class CrashingService:
        def predict(self, req):
            raise RuntimeError("boom")
    app.dependency_overrides[get_service] = lambda: CrashingService()
    try:
        r = client.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS)
        assert r.status_code in (200, 503)
        if r.status_code == 200:
            assert r.json()["source"] == "fallback_rule"
            assert r.json()["metadata"]["degraded"] is True
    finally:
        app.dependency_overrides[get_service] = lambda: FakeService()