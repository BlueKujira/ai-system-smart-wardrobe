"""Real HTTP verification, real model plus explicitly broken-model scenarios."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs/evidence"
OUT.mkdir(parents=True, exist_ok=True)
records = []
token, readonly = secrets.token_urlsafe(32), secrets.token_urlsafe(32)

def request(url, payload=None, credential=None):
    headers = {}
    if credential:
        headers["Authorization"] = "Bearer " + credential
    body = None if payload is None else json.dumps(payload).encode()
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers)
    try:
        response = urllib.request.urlopen(req, timeout=30)
    except urllib.error.HTTPError as exc:
        response = exc
    with response:
        return response.status, json.load(response), dict(response.headers)

def check(name, result, expected, validate=None, scenario="real_model"):
    status, body, headers = result
    assert status == expected, (name, status, body)
    if validate:
        validate(body, headers)
    records.append({"scenario": scenario, "check": name, "expected_status": expected,
                    "actual_status": status, "body": body})
    print(name + ": " + str(status), flush=True)

def serve(mode):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, APP_DEMO_TOKEN=token, APP_READONLY_TOKEN=readonly,
               RATE_LIMIT="5", RATE_WINDOW_SECONDS="1", FALLBACK_ENABLED="true" if mode == "fallback" else "false",
               PYTHONIOENCODING="utf-8", TF_CPP_MIN_LOG_LEVEL="2")
    for key in ("MODEL_PATH", "MAPPINGS_PATH", "PREPROCESSOR_PATH"):
        env.pop(key, None)
    if mode != "real":
        env["MODEL_PATH"] = str(ROOT / "deliberately-absent.keras")
    stdout = (OUT / (mode + "-server.jsonl")).open("w", encoding="utf-8")
    stderr = (OUT / (mode + "-server-stderr.txt")).open("w", encoding="utf-8")
    process = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                                "--port", str(port), "--workers", "1"], cwd=ROOT, env=env,
                                stdout=stdout, stderr=stderr)
    url = "http://127.0.0.1:" + str(port)
    try:
        for _ in range(180):
            if process.poll() is not None:
                raise RuntimeError("Server failed; inspect " + mode + "-server-stderr.txt")
            try:
                if request(url + "/health")[0] == 200:
                    break
            except (urllib.error.URLError, TimeoutError):
                time.sleep(0.5)
        else:
            raise RuntimeError("Server startup timed out")
        payload = {"item_id": "DEMO_001", "image_path": "tests/test_image1.jpg"}
        check(mode + ": health", request(url + "/health"), 200, scenario=mode)
        if mode != "real":
            check(mode + ": readiness", request(url + "/ready"), 503, scenario=mode)
            def fallback(body, _):
                assert body["source"] == "fallback_rule" and body["degraded"]
                assert body["confidence"] is None and body["attributes"] is None
                assert body["needs_human_review"]
            check(mode + ": predict", request(url + "/api/v1/predict", payload, token),
                  200 if mode == "fallback" else 503, fallback if mode == "fallback" else None, mode)
            return
        check("ready", request(url + "/ready"), 200)
        def real(body, headers):
            assert body["source"] == "ml_model" and not body["degraded"]
            assert body["model_version"] == "1.0.0"
            assert 0 <= body["confidence"] <= 1
            assert body["trace_id"] == next(v for k, v in headers.items() if k.lower() == "x-trace-id")
        check("actual model prediction", request(url + "/api/v1/predict", payload, token), 200, real)
        check("missing token", request(url + "/api/v1/predict", payload), 401)
        check("wrong token", request(url + "/api/v1/predict", payload, "intentionally-invalid"), 401)
        check("forbidden action", request(url + "/api/v1/predict", payload, readonly), 403)
        check("invalid schema", request(url + "/api/v1/predict", {"image_path": ""}, token), 422)
        check("missing image", request(url + "/api/v1/predict", {"image_path": "tests/absent.jpg"}, token), 422)
        # Wait out the short demonstration window, then fill it using invalid image requests.
        time.sleep(1.05)
        for _ in range(5):
            assert request(url + "/api/v1/predict", {"image_path": "tests/absent.jpg"}, token)[0] == 422
        check("quota exceeded", request(url + "/api/v1/predict", payload, token), 429)
        time.sleep(1.05)
        check("window expired", request(url + "/api/v1/predict", payload, token), 200, real)
        schema = request(url + "/openapi.json")[1]
        (OUT / "openapi.json").write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")
    finally:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        stdout.close()
        stderr.close()

if __name__ == "__main__":
    for mode in ("real", "unavailable", "fallback"):
        serve(mode)
    (OUT / "live-results.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Verified " + str(len(records)) + " live HTTP checks. Evidence: docs/evidence/live-results.json")
