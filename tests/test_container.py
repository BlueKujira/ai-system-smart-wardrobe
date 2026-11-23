"""Optional live HTTP checks. Start a real API and opt in with LIVE_API_URL."""
import os
import pytest
import requests

pytestmark = pytest.mark.live
BASE_URL = os.getenv("LIVE_API_URL", "")

@pytest.fixture(scope="module")
def live_api():
    if not BASE_URL:
        pytest.skip("Set LIVE_API_URL and APP_DEMO_TOKEN to test an already-running server")
    return BASE_URL.rstrip("/"), {"Authorization": "Bearer " + os.environ["APP_DEMO_TOKEN"]}

def test_live_health(live_api):
    url, _ = live_api
    assert requests.get(url + "/health", timeout=10).status_code == 200
    assert requests.get(url + "/ready", timeout=30).status_code == 200

def test_live_real_prediction(live_api):
    url, headers = live_api
    r = requests.post(url + "/api/v1/predict",
        json={"item_id": "LIVE_001", "image_path": "tests/test_image1.jpg"},
        headers=headers, timeout=30)
    assert r.status_code == 200
    assert r.json()["source"] == "ml_model"
    assert r.json()["degraded"] is False
    assert r.json()["model_version"] == "1.0.0"
