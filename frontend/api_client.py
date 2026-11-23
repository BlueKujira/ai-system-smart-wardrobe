import base64
from urllib.parse import urlsplit
import requests
from frontend.response_validation import ApiResponse, OutfitResponse, UploadResponse

TIMEOUT = (3, 20)

class ApiClientError(Exception):
    def __init__(self, code, message, retry_after=None):
        super().__init__(message)
        self.code, self.message, self.retry_after = code, message, retry_after

def _post(api_url, token, route, payload, timeout=TIMEOUT):
    parsed = urlsplit(api_url)
    if not token or parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.username:
        raise ApiClientError("config", "Не настроено подключение к сервису. Запустите приложение через start8.ps1.")
    try:
        response = requests.post(api_url.rstrip("/") + route, json=payload,
            headers={"Authorization": "Bearer " + token}, timeout=timeout, allow_redirects=False)
    except requests.Timeout as exc:
        raise ApiClientError("timeout", "Сервис не ответил вовремя. Результат не получен.") from exc
    except requests.ConnectionError as exc:
        raise ApiClientError("connection", "Не удалось связаться с сервером.") from exc
    except requests.RequestException as exc:
        raise ApiClientError("network", "Ошибка связи с сервером.") from exc
    messages = {401:"Сервер не принял учётные данные.",403:"Нет разрешения на это действие.",
        413:"Изображение слишком большое для передачи.",422:"Сервер отклонил данные или изображение.",
        429:"Лимит обращений исчерпан.",503:"Сервис сейчас не может выполнить расчёт."}
    if response.status_code != 200:
        retry = response.headers.get("Retry-After") if response.status_code == 429 else None
        if retry:
            retry = "".join(c for c in str(retry)[:120] if c.isprintable())
        raise ApiClientError(str(response.status_code), messages.get(response.status_code,
            "Ошибка сервера." if response.status_code >= 500 else "Неожиданный ответ сервиса."), retry)
    try:
        return response.json()
    except (ValueError, TypeError) as exc:
        raise ApiClientError("contract", "Сервер прислал некорректный JSON.") from exc

def request_prediction(api_url, token, payload):
    data = _post(api_url, token, "/api/v1/predict", payload)
    try:
        result = ApiResponse.model_validate(data)
        if result.item_id != payload["item_id"]:
            raise ValueError("Wrong item")
        return result
    except (ValueError, TypeError, KeyError) as exc:
        raise ApiClientError("contract", "Ответ распознавания не соответствует запросу или контракту.") from exc

def upload_image(api_url, token, data):
    body = _post(api_url, token, "/api/v1/images", {"image_base64":base64.b64encode(data).decode("ascii")})
    try:
        return UploadResponse.model_validate(body)
    except (ValueError, TypeError) as exc:
        raise ApiClientError("contract", "Ответ загрузки изображения нарушает контракт.") from exc

def request_outfit(api_url, token, payload):
    body = _post(api_url, token, "/api/v1/outfits", payload)
    try:
        result = OutfitResponse.model_validate(body)
        allowed = {i["item_id"] for i in payload["items"] if i.get("available",True)}
        excluded = set(payload.get("exclude_item_ids",[]))
        if not set(result.item_ids) <= allowed - excluded:
            raise ValueError("Unknown or excluded item")
        return result
    except (ValueError, TypeError, KeyError) as exc:
        raise ApiClientError("contract", "Ответ подбора образа нарушает контракт.") from exc

def check_ready(api_url):
    try:
        response = requests.get(api_url.rstrip("/") + "/ready", timeout=(1,2), allow_redirects=False)
        return response.status_code == 200 and response.json().get("model_loaded") is True
    except (requests.RequestException, ValueError, AttributeError):
        return False
