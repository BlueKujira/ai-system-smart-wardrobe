import requests
from pydantic import ValidationError
from response_validation import ApiResponse
 
class ApiClientError(Exception):
    def __init__(self, code, message, retry_after=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retry_after = retry_after
 
def request_prediction(api_url, token, payload):

    if not token:
        raise ApiClientError("config", "Не настроены учетные данные клиента")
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

    messages = {
        401: "Учетные данные не приняты",
        403: "Нет разрешения на получение оценки",
        422: "Сервер отклонил входные данные",
        429: "Лимит обращений исчерпан",
        503: "Сервис сейчас не может сформировать оценку"
    }
    if code != 200:
        retry = response.headers.get("Retry-After") if code == 429 else None
        message = messages.get(code,
            "Ошибка сервера" if code >= 500 else "Неожиданный ответ сервиса")
        raise ApiClientError(str(code), message, retry_after=retry)
    
    try:
        result = ApiResponse.model_validate(response.json())
    except (ValueError, ValidationError, TypeError) as exc:
        raise ApiClientError("contract", "Ответ не соответствует контракту") from exc
    return result

