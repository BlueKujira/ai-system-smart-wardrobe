from pathlib import Path
import pytest
from app.config import PROJECT_ROOT, Settings
from app.schemas import CNNRequest, InvalidInputError, ModelUnavailableError
from app.service import CNNService
from app.app import create_app
from fastapi.testclient import TestClient
from conftest import HEADERS, PAYLOAD

pytestmark = pytest.mark.integration

@pytest.fixture(scope="module")
def service():
    s = Settings()
    return CNNService(s.model_path, s.mappings_path, s.preprocessor_path)

def test_real_model(service):
    result = service.predict(CNNRequest(image_path=str(PROJECT_ROOT / "tests/test_image1.jpg")))
    assert result.model_version == "1.0.0"
    assert 0 <= result.confidence <= 1
    assert set(service.labels(result.attributes)) == set(result.attributes.model_dump())

def test_two_real_images(service):
    for name in ("test_image1.jpg", "test_image2.jpg"):
        result = service.predict(CNNRequest(image_path=str(PROJECT_ROOT / "tests" / name)))
        assert result.attributes.articleType <= 140

def test_missing_file(service):
    with pytest.raises(InvalidInputError):
        service.predict(CNNRequest(image_path="missing.jpg"))

def test_missing_model():
    with pytest.raises(ModelUnavailableError):
        CNNService(Path("absent.keras"), Path("absent.json"), Path("absent.joblib"))

def test_real_model_through_api(service):
    settings = Settings(predict_token="test-predict-only")
    with TestClient(create_app(settings, service_factory=lambda _: service)) as client:
        assert client.get("/ready").status_code == 200
        r = client.post("/api/v1/predict", json=PAYLOAD, headers=HEADERS)
        assert r.status_code == 200
        assert r.json()["source"] == "ml_model"
        assert r.json()["model_version"] == "1.0.0"
        assert r.json()["degraded"] is False
