"""REST interface for the existing clothing classifier, not an outfit recommender."""
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4
from fastapi import Depends, FastAPI, HTTPException, Request, Security
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.responses import RedirectResponse
from app.config import Settings
from app.limiter import MemoryRateLimiter
from app.logger import get_json_logger
from app.schemas import CNNRequest, CNNResult, InvalidInputError, ModelPrediction
from app.security import Client, require_predict
from app.uploads import ImageUpload, ImageReceipt, save_image
from app.outfits import OutfitRequest, OutfitResponse, assemble

logger = get_json_logger("wardrobe_api")

def load_service(settings):
    from app.service import CNNService
    return CNNService(settings.model_path, settings.mappings_path, settings.preprocessor_path)

def admitted_client(request: Request, client: Client = Security(require_predict)):
    request.app.state.limiter.check(client.client_id)
    return client

def resolve_image_path(raw_path, root):
    if Path(raw_path).is_absolute() or "\\" in raw_path or ":" in raw_path:
        raise InvalidInputError("Нужен относительный путь с / внутри tests/ или uploads/")
    resolved = (root / raw_path).resolve()
    if not any(resolved.is_relative_to((root / directory).resolve()) for directory in ("tests", "uploads")):
        raise InvalidInputError("Путь должен находиться внутри tests/ или uploads/")
    return resolved

def create_app(settings=None, service_factory=load_service):
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(application):
        application.state.service = None
        application.state.limiter = MemoryRateLimiter(settings.limit, settings.window_seconds)
        try:
            application.state.service = service_factory(settings)
            logger.info("model_loaded")
        except Exception as exc:
            logger.error("model_load_failed", extra={"extra_data": {"error_type": type(exc).__name__}})
        yield

    application = FastAPI(
        title="Умный гардероб — API распознавания одежды и подбора образов", version="1.2.0", lifespan=lifespan,
        description="ЛР № 7–8. Confidence не является калиброванной вероятностью. "
                    "Погода выводится правилом из сезона; подбор образа — отдельная функция.")
    application.state.settings = settings

    @application.get("/", include_in_schema=False)
    def index():
        return RedirectResponse("/docs")

    @application.post("/api/v1/images", response_model=ImageReceipt, tags=["Изображения"])
    def upload(payload: ImageUpload, request: Request, client: Client = Depends(admitted_client)):
        try:
            return save_image(payload, settings.project_root)
        except InvalidInputError as exc:
            raise HTTPException(422, str(exc)) from exc

    @application.post("/api/v1/outfits", response_model=OutfitResponse, tags=["Образы"])
    def outfit(payload: OutfitRequest, request: Request, client: Client = Depends(admitted_client)):
        return assemble(payload, request.state.trace_id)

    @application.middleware("http")
    async def trace_and_size_limit(request, call_next):
        trace_id = str(uuid4())
        request.state.trace_id = trace_id
        started = perf_counter()
        if request.method in ("POST", "PUT", "PATCH"):
            body = bytearray()
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body) > settings.max_body_bytes:
                    response = JSONResponse(status_code=413, content={"detail": "Тело запроса превышает 2 МБ", "trace_id": trace_id})
                    break
            else:
                request._body = bytes(body)
                response = await call_next(request)
        else:
            response = await call_next(request)
        response.headers["X-Trace-ID"] = trace_id
        logger.info("http_request", extra={"extra_data": {
            "trace_id": trace_id, "status": response.status_code,
            "latency_ms": round((perf_counter() - started) * 1000, 3)}})
        return response

    @application.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        return JSONResponse(status_code=422, content={"trace_id": request.state.trace_id,
            "detail": [{"loc": list(error["loc"]), "type": error["type"], "msg": error["msg"]}
                       for error in exc.errors()]})

    @application.exception_handler(HTTPException)
    async def http_error(request, exc):
        return JSONResponse(status_code=exc.status_code, content={
            "detail": exc.detail, "trace_id": request.state.trace_id}, headers=exc.headers)

    @application.get("/health", tags=["Состояние"])
    def health():
        return {"status": "ok"}

    @application.get("/ready", tags=["Состояние"], responses={503: {"description": "Модель недоступна"}})
    def ready(request: Request):
        service = request.app.state.service
        if service is None:
            raise HTTPException(503, "Модель недоступна")
        return {"status": "ready", "model_loaded": True, "model_version": service.version}

    @application.post("/predict", response_model=CNNResult, include_in_schema=False)
    @application.post("/api/v1/predict", response_model=CNNResult, tags=["Распознавание"],
        responses={401: {"description": "Неверный или отсутствующий токен"},
                   403: {"description": "Нет права распознавания"},
                   413: {"description": "Тело запроса превышает 2 МБ"},
                   422: {"description": "Некорректный запрос или изображение"},
                   429: {"description": "Квота исчерпана, см. Retry-After"},
                   503: {"description": "Расчет недоступен"}})
    def predict(req: CNNRequest, request: Request, client: Client = Depends(admitted_client)):
        from app.preprocessing import validate_image_file
        start = perf_counter()
        try:
            image = resolve_image_path(req.image_path, settings.project_root)
            validate_image_file(image)
        except InvalidInputError as exc:
            raise HTTPException(422, str(exc)) from exc
        service = request.app.state.service
        common = dict(trace_id=request.state.trace_id, item_id=req.item_id,
                      timestamp_utc=datetime.now(timezone.utc), threshold_used=settings.review_threshold)
        try:
            if service is None:
                raise RuntimeError("model_unavailable")
            prediction = ModelPrediction.model_validate(service.predict(req.model_copy(update={"image_path": str(image)})))
            review = prediction.confidence < settings.review_threshold
            result = CNNResult(**common, source="ml_model", degraded=False,
                attributes=prediction.attributes, attribute_labels=service.labels(prediction.attributes),
                confidence=prediction.confidence, model_version=prediction.model_version,
                needs_human_review=review, decision="manual_check" if review else "classified",
                latency_ms=(perf_counter() - start) * 1000)
        except InvalidInputError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:
            logger.warning("inference_unavailable", extra={"extra_data": {
                "trace_id": request.state.trace_id, "error_type": type(exc).__name__}})
            if not settings.fallback_enabled:
                raise HTTPException(503, "Распознавание недоступно") from exc
            result = CNNResult(**common, source="fallback_rule", degraded=True,
                attributes=None, attribute_labels=None, confidence=None,
                model_version="unavailable" if service is None else service.version,
                needs_human_review=True, decision="manual_check",
                latency_ms=(perf_counter() - start) * 1000)
        logger.info("inference", extra={"extra_data": {
            "trace_id": str(result.trace_id), "source": result.source,
            "degraded": result.degraded, "model_version": result.model_version,
            "confidence": result.confidence, "latency_ms": result.latency_ms}})
        return result

    return application

app = create_app()
