import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import api_client
from response_validation import ApiResponse


@pytest.fixture
def body():
    return {
        "trace_id": "c0b43113-d380-4e98-9146-77574ae6bfc1",
        "source": "ml_model",
        "attributes": {
            "gender": 1, "masterCategory": 2, "subCategory": 3,
            "articleType": 4, "baseColour": 5, "season": 1,
            "usage": 2, "weather": 3,
        },
        "model_version": "v1",
        "needs_human_review": False,
        "confidence": 0.85,
        "metadata": {
            "model_version": "v1", "latency_ms": 12.5,
            "timestamp_utc": "2026-01-01T12:00:00Z",
            "source": "ml_model", "degraded": False,
        },
    }


@pytest.fixture
def post(monkeypatch, body):
    response = Mock(status_code=200, headers={})
    response.json.return_value = body
    mocked = Mock(return_value=response)
    monkeypatch.setattr(api_client.requests, "post", mocked)
    return mocked


@pytest.mark.parametrize("url", ["https://example.test", "https://example.test/",
                                 "https://example.test///"])
def test_success_sends_expected_request_and_returns_validated_model(post, body, url):
    payload = {"image": "sample.jpg", "context": {"weather": 2}}

    result = api_client.request_prediction(url, "secret-token", payload)

    post.assert_called_once_with(
        "https://example.test/api/v1/predict",
        json=payload,
        headers={"Authorization": "Bearer secret-token"},
        timeout=(3, 10),
    )
    post.return_value.json.assert_called_once_with()
    assert isinstance(result, ApiResponse)
    assert str(result.trace_id) == body["trace_id"]
    assert result.confidence == 0.85
    assert result.attributes.articleType == 4
    assert result.metadata.latency_ms == 12.5


@pytest.mark.parametrize("token", [None, ""])
def test_missing_token_fails_before_network_access(post, token):
    with pytest.raises(api_client.ApiClientError) as caught:
        api_client.request_prediction("https://example.test", token, {})

    assert caught.value.code == "config"
    assert caught.value.message == "Не настроены учетные данные клиента"
    assert caught.value.retry_after is None
    post.assert_not_called()


@pytest.mark.parametrize("error_type,code,message", [
    (requests.Timeout, "timeout", "Оценка не получена вовремя"),
    (requests.ConnectTimeout, "timeout", "Оценка не получена вовремя"),
    (requests.ReadTimeout, "timeout", "Оценка не получена вовремя"),
    (requests.ConnectionError, "connection", "Сервис недоступен"),
    (requests.RequestException, "network", "Ошибка сетевого обмена"),
    (requests.TooManyRedirects, "network", "Ошибка сетевого обмена"),
])
def test_transport_errors_are_translated_and_chained(post, error_type, code, message):
    original = error_type("transport failure")
    post.side_effect = original

    with pytest.raises(api_client.ApiClientError) as caught:
        api_client.request_prediction("https://example.test", "token", {})

    assert caught.value.code == code
    assert caught.value.message == message
    assert str(caught.value) == message
    assert caught.value.retry_after is None
    assert caught.value.__cause__ is original
    post.assert_called_once()


@pytest.mark.parametrize("status,message", [
    (401, "Учетные данные не приняты"),
    (403, "Нет разрешения на получение оценки"),
    (422, "Сервер отклонил входные данные"),
    (429, "Лимит обращений исчерпан"),
    (503, "Сервис сейчас не может сформировать оценку"),
    (500, "Ошибка сервера"),
    (502, "Ошибка сервера"),
    (504, "Ошибка сервера"),
    (201, "Неожиданный ответ сервиса"),
    (204, "Неожиданный ответ сервиса"),
    (302, "Неожиданный ответ сервиса"),
    (400, "Изображение не найдено или не удалось его прочитать. Проверьте путь к файлу на сервере API."),
    (404, "Неожиданный ответ сервиса"),
])
def test_non_200_status_is_rejected_without_parsing_json(post, status, message):
    post.return_value.status_code = status
    post.return_value.headers = {"Retry-After": "60"}

    with pytest.raises(api_client.ApiClientError) as caught:
        api_client.request_prediction("https://example.test", "token", {})

    assert caught.value.code == str(status)
    assert caught.value.message == message
    assert caught.value.retry_after == ("60" if status == 429 else None)
    post.return_value.json.assert_not_called()


@pytest.mark.parametrize("retry_after", [None, "0", "120",
                                        "Wed, 21 Oct 2026 07:28:00 GMT"])
def test_rate_limit_preserves_retry_after_header(post, retry_after):
    post.return_value.status_code = 429
    post.return_value.headers = (
        {} if retry_after is None else {"Retry-After": retry_after}
    )

    with pytest.raises(api_client.ApiClientError) as caught:
        api_client.request_prediction("https://example.test", "token", {})

    assert caught.value.code == "429"
    assert caught.value.retry_after == retry_after


@pytest.mark.parametrize("error_type", [ValueError, TypeError])
def test_json_decoding_errors_are_wrapped(post, error_type):
    original = error_type("bad JSON")
    post.return_value.json.side_effect = original

    with pytest.raises(api_client.ApiClientError) as caught:
        api_client.request_prediction("https://example.test", "token", {})

    assert caught.value.code == "contract"
    assert caught.value.message == "Ответ не соответствует контракту"
    assert caught.value.__cause__ is original


@pytest.mark.parametrize("invalid_body", [None, [], "unexpected", {},
                                          {"trace_id": "not-a-uuid"}])
def test_invalid_response_shape_is_reported_as_contract_error(post, invalid_body):
    post.return_value.json.return_value = invalid_body

    with pytest.raises(api_client.ApiClientError) as caught:
        api_client.request_prediction("https://example.test", "token", {})

    assert caught.value.code == "contract"
    assert caught.value.message == "Ответ не соответствует контракту"
    assert caught.value.retry_after is None
    assert caught.value.__cause__ is not None


def test_inconsistent_response_is_reported_as_contract_error(post, body):
    body["metadata"]["degraded"] = True

    with pytest.raises(api_client.ApiClientError) as caught:
        api_client.request_prediction("https://example.test", "token", {})

    assert caught.value.code == "contract"
    assert caught.value.__cause__ is not None


def test_fallback_response_is_returned_as_validated_model(post, body):
    body.update(source="fallback_rule", attributes=None,
                needs_human_review=True, confidence=None)
    body["metadata"].update(source="fallback_rule", degraded=True)

    result = api_client.request_prediction("https://example.test", "token", {})

    assert isinstance(result, ApiResponse)
    assert result.metadata.source == "fallback_rule"
    assert result.metadata.degraded is True
    assert result.needs_human_review is True
    assert result.confidence is None
    assert result.attributes is None


def test_api_client_error_exposes_exception_contract():
    error = api_client.ApiClientError("429", "try later", retry_after="30")

    assert isinstance(error, Exception)
    assert error.code == "429"
    assert error.message == "try later"
    assert error.retry_after == "30"
    assert str(error) == "try later"