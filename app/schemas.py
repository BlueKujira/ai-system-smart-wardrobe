from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator

class CNNRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True,
        json_schema_extra={"example": {"item_id": "ITEM_001", "image_path": "tests/test_image1.jpg"}})
    item_id: str = Field(default="ITEM_DEMO", min_length=1, max_length=64,
                         pattern=r"^[A-Za-z0-9_-]+$", description="ID вещи, не признак модели")
    image_path: str = Field(min_length=1, max_length=500, pattern=r"^[^\x00-\x1F\x7F]+$",
        description="Относительный путь внутри tests/ или uploads/ на сервере")

class CNNAttributes(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    gender: int = Field(ge=0, le=4)
    masterCategory: int = Field(ge=0, le=6)
    subCategory: int = Field(ge=0, le=44)
    articleType: int = Field(ge=0, le=140)
    baseColour: int = Field(ge=0, le=45)
    season: int = Field(ge=0, le=3)
    usage: int = Field(ge=0, le=7)
    weather: int = Field(ge=0, le=3)

class ModelPrediction(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    attributes: CNNAttributes
    confidence: float = Field(ge=0, le=1)
    model_version: str = Field(min_length=1)
    needs_human_review: bool

class CNNResult(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    trace_id: UUID
    item_id: str = Field(min_length=1, max_length=64)
    source: Literal["ml_model", "fallback_rule"]
    attributes: CNNAttributes | None
    attribute_labels: dict[str, str] | None
    confidence: float | None = Field(ge=0, le=1)
    model_version: str = Field(min_length=1)
    needs_human_review: bool
    decision: Literal["classified", "manual_check"]
    threshold_used: float = Field(ge=0, le=1)
    degraded: bool
    timestamp_utc: datetime
    latency_ms: float = Field(ge=0)

    @model_validator(mode="after")
    def coherent_result(self):
        if self.timestamp_utc.utcoffset() is None:
            raise ValueError("timestamp_utc must contain a timezone")
        if self.source == "fallback_rule":
            if (not self.degraded or self.confidence is not None or self.attributes is not None
                or self.attribute_labels is not None or not self.needs_human_review
                or self.decision != "manual_check"):
                raise ValueError("Fallback must not fabricate a classification or score")
        else:
            if self.degraded or self.confidence is None or self.attributes is None or self.attribute_labels is None:
                raise ValueError("Model response must contain a real classification")
            review = self.confidence < self.threshold_used
            if self.needs_human_review != review or self.decision != ("manual_check" if review else "classified"):
                raise ValueError("Decision does not match the review threshold")
        return self

class ComponentError(Exception):
    pass
class InvalidInputError(ComponentError):
    pass
class ModelUnavailableError(ComponentError):
    pass
