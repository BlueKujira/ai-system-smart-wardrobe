from dataclasses import replace
import pytest
from fastapi.testclient import TestClient
from app.app import create_app
from app.config import Settings
from app.schemas import CNNAttributes, ModelPrediction

PAYLOAD = {"item_id": "ITEM_001", "image_path": "tests/test_image1.jpg"}
HEADERS = {"Authorization": "Bearer test-predict-only"}
ATTRS = dict(gender=3, masterCategory=1, subCategory=38, articleType=132,
             baseColour=44, season=2, usage=0, weather=2)

class FakeService:
    """Explicit test double. Never selected by the application in production."""
    version = "test-only"
    confidence = 0.87
    def predict(self, req):
        return ModelPrediction(attributes=CNNAttributes(**ATTRS), confidence=self.confidence,
            model_version=self.version, needs_human_review=self.confidence < 0.5)
    def labels(self, attrs):
        return {name: str(value) for name, value in attrs.model_dump().items()}

@pytest.fixture
def client_factory():
    contexts = []
    def make(service=None, **overrides):
        settings = replace(Settings(predict_token="test-predict-only",
                                    readonly_token="test-readonly-only"), **overrides)
        factory = service if callable(service) else lambda _: FakeService()
        app = create_app(settings, service_factory=factory)
        context = TestClient(app)
        client = context.__enter__()
        contexts.append(context)
        return client
    yield make
    for context in reversed(contexts):
        context.__exit__(None, None, None)

@pytest.fixture
def client(client_factory):
    return client_factory()
