from contextlib import asynccontextmanager
import math
import time
import uuid
from datetime import datetime, timezone
from fastapi import FastAPI, Depends, HTTPException, Security, BackgroundTasks
from app.schemas import CNNRequest, CNNResult, CNNAttributes, InvalidInputError, Metadata, OutfitRequest, OutfitResult, OutfitServiceRequest, WardrobeItemCreate, WardrobeItemResponse
from app.service import CNNService
from app.outfit_service import OutfitService 
from app.security import Client, require_predict
from app.limiter import MemoryRateLimiter
from app.logger import get_json_logger
from app.db import init_db, save_prediction_to_db, add_wardrobe_item, get_user_wardrobe, decode_attributes

logger = get_json_logger("wardrobe_api")
MODEL_VERSION = "v1.0.0"

MODEL_PATH = "app/model/fashion_model.keras"
MAPPINGS_PATH = "app/model/mappings.json"
PREPROCESSOR_PATH = "app/artifacts/preprocessor.joblib"
TRANSFORMER_PATH = "app/model/wardrobe_selector.pt"
USE_FALLBACK_ON_LOAD_ERROR = True  

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.service = None
    app.state.outfit_service = None 
    app.state.limiter = MemoryRateLimiter(limit=60)
    
    try:
        app.state.service = CNNService(model_path=MODEL_PATH, mappings_path=MAPPINGS_PATH, preprocessor_path=PREPROCESSOR_PATH)
        logger.info("Модель успешно загружена")
    except Exception as e:
        logger.error(f"Ошибка загрузки модели: {e}")
        app.state.service = None

    try:
        app.state.outfit_service = OutfitService(TRANSFORMER_PATH)
        logger.info("Трансформер успешно загружен")
    except Exception as e:
        logger.error(f"Ошибка загрузки трансформера: {e}")
        app.state.outfit_service = None

    await init_db()
    logger.info("База данных инициализирована")
    yield

def get_service():
    if app.state.service is None:
        raise HTTPException(503, "Модель недоступна")
    return app.state.service

def get_outfit_service():
    if getattr(app.state, "outfit_service", None) is None:
        raise HTTPException(503, "Модель сборки образов недоступна")
    return app.state.outfit_service

def get_limiter():
    return app.state.limiter

def admitted_client(
    client: Client = Security(require_predict),
    limiter=Depends(get_limiter),):
    limiter.check(client.client_id)
    return client

app = FastAPI(title="Умный гардероб", version=MODEL_VERSION, lifespan=lifespan)

@app.get("/health", tags=["Monitoring"])
def health():
    return {"status": "ok" if app.state.service is not None else "degraded", "model_version": MODEL_VERSION}

@app.get("/ready", tags=["Monitoring"])
def ready():
    if app.state.service is None:
        raise HTTPException(503, "Модель не готова")
    return {"status": "ready", "model_loaded": True}

@app.post(
    "/api/v1/predict",
    tags=["Inference"],
    response_model=CNNResult,
    responses={
        400: {"description": "Неверный вход"}, 401: {"description": "Нет доступа"},
        403: {"description": "Действие запрещено"}, 429: {"description": "Превышена квота"},
        503: {"description": "Модель недоступна"},
    },
)
def predict(
    req: CNNRequest,
    bg: BackgroundTasks, 
    client=Depends(admitted_client),
    service=Depends(get_service),
):
    start_time = time.perf_counter()
    trace_id = str(uuid.uuid4())
    source = "ml_model"
    confidence = None
    attrs = None
    needs_review = True

    try:
        result = service.predict(req)
        attrs = result.attributes.model_dump() if result.attributes else None
        confidence = result.confidence
        needs_review = result.needs_human_review
        if confidence is not None and (not math.isfinite(confidence) or not 0 <= confidence <= 1):
            raise ValueError("Некорректная уверенность модели")
    except HTTPException:
        raise
    except InvalidInputError as exc:
        raise HTTPException(400, {"message": str(exc), "trace_id": trace_id})
    except Exception as exc:
        logger.warning(f"Сработал fallback: {exc}")
        if not USE_FALLBACK_ON_LOAD_ERROR:
            raise HTTPException(503, {"message": "Оценка недоступна", "trace_id": trace_id})
        source = "fallback_rule"
        attrs = {"gender": 3, "masterCategory": 1, "subCategory": 38, "articleType": 132, "baseColour": 44, "season": 2, "usage": 0, "weather": 2}
        confidence = None
        needs_review = True

    latency = round((time.perf_counter() - start_time) * 1000, 2)

    db_payload = {
        "trace_id": trace_id,
        "image_path": req.image_path,
        "confidence": confidence if confidence is not None else 0.0,
        "source": source,
    }

    bg.add_task(save_prediction_to_db, db_payload)

    logger.info("inference", extra={"extra_data": {"trace_id": trace_id, "image_path": req.image_path, "source": source, "latency_ms": latency}})

    return CNNResult(
        trace_id=trace_id,
        image_path=req.image_path,
        source=source,
        attributes=CNNAttributes(**attrs) if attrs else None,
        confidence=confidence,
        model_version=MODEL_VERSION,
        needs_human_review=needs_review,
        metadata=Metadata(
            model_version=MODEL_VERSION,
            latency_ms=latency,
            timestamp_utc=datetime.now(timezone.utc),
            source=source,
            degraded=(source == "fallback_rule"),
        ),
    )

@app.post("/api/v1/wardrobe", tags=["Database"], response_model=WardrobeItemResponse)
async def save_wardrobe(req: WardrobeItemCreate, client=Depends(admitted_client)):
    trace_id = str(uuid.uuid4())
    try:
        item_id = await add_wardrobe_item(req.model_dump())
        return WardrobeItemResponse(id=item_id, message="Вещь добавлена в гардероб")
    except Exception as exc:
        logger.error(f"Ошибка сохранения вещи: {exc}")
        raise HTTPException(400, {"message": "Не удалось сохранить вещь", "trace_id": trace_id})

@app.post("/api/v1/outfit", tags=["Inference"], response_model=OutfitResult)
async def outfit(req: OutfitRequest, client=Depends(admitted_client), service=Depends(get_outfit_service)):
    trace_id = str(uuid.uuid4())
    try:
        wardrobe = await get_user_wardrobe(req.user_id)
        if not wardrobe:
            raise ValueError(f"У пользователя {req.user_id} пустой гардероб")
            
        internal_req = OutfitServiceRequest(query_attrs=req.query_attrs, wardrobe=wardrobe)
        result = service.select(internal_req)
        
        decoded_items = []
        attr_keys = ['gender', 'masterCategory', 'subCategory', 'articleType', 'baseColour', 'season', 'usage', 'weather']
        for item in result.items:
            decoded_item = item.copy()
            attr_subset = {k: item[k] for k in attr_keys if k in item}
            decoded_attrs = decode_attributes(attr_subset)
            decoded_item.update(decoded_attrs)
            decoded_items.append(decoded_item)
            
        result.items = decoded_items
        return result
    except ValueError as exc:
        raise HTTPException(400, {"message": str(exc), "trace_id": trace_id})
    except Exception:
        logger.exception("Ошибка сборки образа")
        raise HTTPException(503, {"message": "Сборка образа недоступна", "trace_id": trace_id})