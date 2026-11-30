from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

class CNNRequest(BaseModel):
    image_path: str = Field(min_length=1, max_length=500, description="Путь до файла") 

class CNNAttributes(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    gender: int = Field(ge=0, le=4)
    masterCategory: int = Field(ge=0, le=6)
    subCategory: int = Field(ge=0, le=44)
    articleType: int = Field(ge=0, le=140)
    baseColour: int = Field(ge=0, le=45)
    season: int = Field(ge=0, le=3)
    usage: int = Field(ge=0, le=7)
    weather: int = Field(ge=0, le=3)

class Metadata(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    model_version: str
    latency_ms: float = Field(ge=0)
    timestamp_utc: datetime
    source: str
    degraded: bool

class CNNResult(BaseModel):
    trace_id: str = Field(description="ID запроса")
    image_path: str = Field(description="Путь к изображению")
    source: str = Field(description="Источник ответа")
    attributes: CNNAttributes | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    model_version: str
    needs_human_review: bool
    metadata: Metadata | None = None

class WardrobeItemCreate(BaseModel):
    user_id: str = Field(min_length=1, max_length=36)
    image_path: str
    gender: int = Field(ge=0, le=4)
    masterCategory: int = Field(ge=0, le=6)
    subCategory: int = Field(ge=0, le=44)
    articleType: int = Field(ge=0, le=140)
    baseColour: int = Field(ge=0, le=45)
    season: int = Field(ge=0, le=3)
    usage: int = Field(ge=0, le=7)
    weather: int = Field(ge=0, le=3)

class WardrobeItemResponse(BaseModel):
    id: int
    message: str

class OutfitRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=36)
    query_attrs: dict[str, int] = Field(description="Атрибуты для поиска")

class OutfitServiceRequest(BaseModel):
    query_attrs: dict[str, int]
    wardrobe: list[dict]

class OutfitResult(BaseModel):
    items: list[dict]
    model_version: str
    needs_human_review: bool

class ComponentError(Exception):
    pass

class InvalidInputError(ComponentError):
    pass

class ModelUnavailableError(ComponentError):
    pass