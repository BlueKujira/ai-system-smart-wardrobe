from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator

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
    model_version: str = Field(min_length=1)
    latency_ms: float = Field(ge=0)
    timestamp_utc: datetime
    source: Literal["ml_model", "fallback_rule"]
    degraded: bool

class ApiResponse(BaseModel):
    trace_id: UUID
    source: str = Field(description="Источник ответа")
    attributes: CNNAttributes | None = None
    image_path: str 
    model_version: str                              
    needs_human_review: bool
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    metadata: Metadata

    @model_validator(mode="after")
    def check_consistency(self):
        m = self.metadata
        if m.source == "fallback_rule":
            if not m.degraded or not self.needs_human_review:
                raise ValueError("Несогласованный резервный режим")
            if self.confidence is not None:
                raise ValueError("Резервный контракт не выдает вероятность")
        else:
            if m.degraded or self.confidence is None:
                raise ValueError("Несогласованный результат модели")
        if m.timestamp_utc.tzinfo is None:
            raise ValueError("Время должно содержать часовой пояс")
        return self

class OutfitApiResponse(BaseModel):
    items: list[dict]
    model_version: str
    needs_human_review: bool