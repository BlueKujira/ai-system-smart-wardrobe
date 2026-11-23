from datetime import datetime
from uuid import UUID
import pytest
from app.schemas import CNNResult
from conftest import PAYLOAD, HEADERS

def test_success_and_unique_trace(client):
    a = client.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS)
    b = client.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS)
    assert a.status_code == b.status_code == 200
    body = a.json()
    CNNResult.model_validate(body)
    assert body["source"] == "ml_model" and body["model_version"] == "test-only"
    assert body["item_id"] == PAYLOAD["item_id"]
    assert body["degraded"] is False and body["confidence"] == 0.87
    assert body["decision"] == "classified"
    assert body["trace_id"] == a.headers["X-Trace-ID"]
    assert body["trace_id"] != b.json()["trace_id"]
    UUID(body["trace_id"])
    assert datetime.fromisoformat(body["timestamp_utc"].replace("Z", "+00:00")).utcoffset() is not None
    assert body["latency_ms"] >= 0

@pytest.mark.parametrize("header", [None, "Bearer wrong", "Basic wrong", "Bearer"])
def test_401(client, header):
    r = client.post("/api/v1/predict", json=PAYLOAD,
                    headers={} if header is None else {"Authorization": header})
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"] == "Bearer"
    assert r.json()["trace_id"] == r.headers["X-Trace-ID"]

def test_403(client):
    r = client.post("/api/v1/predict", json=PAYLOAD,
                    headers={"Authorization": "Bearer test-readonly-only"})
    assert r.status_code == 403

@pytest.mark.parametrize("payload", [
    {}, {"image_path": ""}, {"image_path": " "}, {"image_path": "a" * 501},
    {"image_path": 42}, {**PAYLOAD, "item_id": ""}, {**PAYLOAD, "item_id": "bad/id"},
    {**PAYLOAD, "item_id": "A" * 65}, {**PAYLOAD, "unexpected": 1},
    {**PAYLOAD, "image_path": "tests/bad\x00.jpg"},
])
def test_invalid_schema(client, payload):
    assert client.post("/api/v1/predict", json=payload, headers=HEADERS).status_code == 422

@pytest.mark.parametrize("path", [
    "tests/missing.jpg", "../README.md", "app/model/fashion_model.keras",
    "/etc/passwd", "C:/private.jpg", "tests/../../private.jpg", "tests\\image.jpg",
])
def test_invalid_or_unsafe_image(client, path):
    r = client.post("/api/v1/predict", json={**PAYLOAD, "image_path": path}, headers=HEADERS)
    assert r.status_code == 422

def test_damaged_image(client_factory, tmp_path):
    folder = tmp_path / "uploads"
    folder.mkdir()
    (folder / "bad.jpg").write_bytes(b"not an image")
    client = client_factory(project_root=tmp_path)
    assert client.post("/api/v1/predict", json={"image_path": "uploads/bad.jpg"},
                       headers=HEADERS).status_code == 422

def test_openapi_and_alias(client):
    schema = client.get("/openapi.json").json()
    assert schema["components"]["securitySchemes"]["HTTPBearer"]["scheme"] == "bearer"
    operation = schema["paths"]["/api/v1/predict"]["post"]
    assert operation["security"] == [{"HTTPBearer": []}]
    assert {"200", "401", "403", "413", "422", "429", "503"} <= set(operation["responses"])
    assert client.get("/docs").status_code == 200
    assert client.post("/predict", json=PAYLOAD, headers=HEADERS).status_code == 200

def test_limit(client_factory):
    client = client_factory(limit=2)
    for _ in range(2):
        assert client.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS).status_code == 200
    r = client.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS)
    assert r.status_code == 429 and 1 <= int(r.headers["Retry-After"]) <= 60

def test_body_limit(client):
    r = client.post("/api/v1/predict", content=b"x" * (2 * 1024 * 1024 + 1),
                    headers={**HEADERS, "Content-Type": "application/json"})
    assert r.status_code == 413

def test_missing_token_configuration(client_factory):
    client = client_factory(predict_token="")
    assert client.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS).status_code == 503

def test_no_secrets_in_logs(client, capsys):
    # Logger StreamHandler is bound at import; capture its output explicitly.
    import io, logging, json
    from app.app import logger
    stream = io.StringIO()
    from app.logger import JSONFormatter
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JSONFormatter())
    logger.addHandler(handler)
    try:
        r = client.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS)
        log = stream.getvalue()
        lines = [json.loads(line) for line in log.splitlines()]
        assert any(line.get("trace_id") == r.json()["trace_id"] and line.get("source") == "ml_model" for line in lines)
        assert "test-predict-only" not in log and "image_path" not in log
    finally:
        logger.removeHandler(handler)
