import requests
from pydantic import ValidationError
from response_validation import ApiResponse, OutfitApiResponse
 
class ApiClientError(Exception):
    def __init__(self, code, message, retry_after=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retry_after = retry_after
 
def request_prediction(api_url, token, payload):
    if not token:
        raise ApiClientError("config", "Нет токена")
    try:
        response = requests.post(
            f"{api_url.rstrip('/')}/api/v1/predict",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
            timeout=(3, 10)
        )
    except requests.Timeout as exc:
        raise ApiClientError("timeout", "Оценка не получена вовремя") from exc
    except requests.ConnectionError as exc:
        raise ApiClientError("connection", "Сервис недоступен") from exc
    except requests.RequestException as exc:
        raise ApiClientError("network", "Ошибка сетевого обмена") from exc
 
    code = response.status_code
    messages = {400: "Изображение не найдено или не удалось его прочитать. Проверьте путь к файлу на сервере API.", 401: "Учетные данные не приняты", 403: "Нет разрешения на получение оценки", 422: "Сервер отклонил входные данные", 429: "Лимит обращений исчерпан", 503: "Сервис сейчас не может сформировать оценку"}
    if code != 200:
        retry = response.headers.get("Retry-After") if code == 429 else None
        message = messages.get(code, "Ошибка сервера" if code >= 500 else "Неожиданный ответ сервиса")
        raise ApiClientError(str(code), message, retry_after=retry)
    try:
        result = ApiResponse.model_validate(response.json())
    except (ValueError, ValidationError, TypeError) as exc:
        raise ApiClientError("contract", "Ответ не соответствует контракту") from exc
    if result.image_path != payload["image_path"]:
        raise ApiClientError("contract", "Ответ относится к другому изображению")
    return result

def save_wardrobe(api_url, token, payload):
    if not token:
        raise ApiClientError("config", "Нет токена")
    response = requests.post(f"{api_url.rstrip('/')}/api/v1/wardrobe", json=payload, headers={"Authorization": f"Bearer {token}"}, timeout=(3, 10))
    if response.status_code != 200:
        raise ApiClientError(str(response.status_code), "Ошибка сохранения в гардероб")
    return response.json()

def request_outfit(api_url, token, payload):
    if not token:
        raise ApiClientError("config", "Нет токена")
    try:
        response = requests.post(
            f"{api_url.rstrip('/')}/api/v1/outfit",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
            timeout=(3, 15)
        )
    except requests.Timeout as exc:
        raise ApiClientError("timeout", "Сборка образа не получена вовремя") from exc
    except requests.ConnectionError as exc:
        raise ApiClientError("connection", "Сервис недоступен") from exc
    except requests.RequestException as exc:
        raise ApiClientError("network", "Ошибка сетевого обмена") from exc

    code = response.status_code
    messages = {401: "Учетные данные не приняты", 400: "Сервер отклонил данные (пустой гардероб)", 429: "Лимит обращений исчерпан", 503: "Сервис сборки образов недоступен"}
    if code != 200:
        retry = response.headers.get("Retry-After") if code == 429 else None
        message = messages.get(code, "Ошибка сервера")
        raise ApiClientError(str(code), message, retry_after=retry)

    try:
        return OutfitApiResponse.model_validate(response.json())
    except (ValueError, ValidationError, TypeError) as exc:
        raise ApiClientError("contract", "Ответ не соответствует контракту") from exc