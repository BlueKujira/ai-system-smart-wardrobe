import secrets
from dataclasses import dataclass
from fastapi import HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer = HTTPBearer(auto_error=False)

@dataclass(frozen=True)
class Client:
    client_id: str
    can_predict: bool

def verify_token(request: Request, credentials: HTTPAuthorizationCredentials | None = Security(bearer)):
    settings = request.app.state.settings
    if not settings.predict_token:
        raise HTTPException(503, "Учетные данные сервиса не настроены")
    token = credentials.credentials if credentials else ""
    if token and secrets.compare_digest(token.encode(), settings.predict_token.encode()):
        return Client("demo_predict", True)
    if token and settings.readonly_token and secrets.compare_digest(token.encode(), settings.readonly_token.encode()):
        return Client("demo_readonly", False)
    raise HTTPException(401, "Недействительные учетные данные",
                        headers={"WWW-Authenticate": "Bearer"})

def require_predict(client: Client = Security(verify_token)):
    if not client.can_predict:
        raise HTTPException(403, "Действие запрещено")
    return client
