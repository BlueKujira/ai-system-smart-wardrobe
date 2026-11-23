"""Client copy of the versioned API contract; no model imports."""
from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator

class Attributes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    gender: int = Field(ge=0, le=4)
    masterCategory: int = Field(ge=0, le=6)
    subCategory: int = Field(ge=0, le=44)
    articleType: int = Field(ge=0, le=140)
    baseColour: int = Field(ge=0, le=45)
    season: int = Field(ge=0, le=3)
    usage: int = Field(ge=0, le=7)
    weather: int = Field(ge=0, le=3)

class ApiResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    trace_id: UUID
    item_id: str = Field(min_length=1, max_length=64)
    source: Literal["ml_model", "fallback_rule"]
    attributes: Attributes | None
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
    def check_consistency(self):
        if self.timestamp_utc.utcoffset() is None:
            raise ValueError("Timezone required")
        if self.source == "fallback_rule":
            if (not self.degraded or self.confidence is not None or self.attributes is not None
                or self.attribute_labels is not None or not self.needs_human_review or self.decision != "manual_check"):
                raise ValueError("Inconsistent fallback")
        else:
            if self.degraded or self.confidence is None or self.attributes is None or self.attribute_labels is None:
                raise ValueError("Missing real model result")
            if set(self.attribute_labels) != set(Attributes.model_fields):
                raise ValueError("Missing attribute labels")
            review = self.confidence < self.threshold_used
            if self.needs_human_review != review or self.decision != ("manual_check" if review else "classified"):
                raise ValueError("Decision and threshold differ")
        return self

class UploadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    image_id: UUID
    image_path: str = Field(pattern=r"^uploads/[a-f0-9]{32}\.jpg$")

    @model_validator(mode="after")
    def matched_id(self):
        if self.image_path != "uploads/" + self.image_id.hex + ".jpg":
            raise ValueError("Image ID does not match server path")
        return self

class OutfitResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    trace_id: UUID
    outfit_id: UUID
    source: Literal["rules"]
    policy_version: str = Field(min_length=1)
    item_ids: list[str]
    complete: bool
    missing_categories: list[Literal["top", "bottom", "outer", "shoes", "dress"]]
    explanation: str
    warnings: list[str]
    timestamp_utc: datetime

    @model_validator(mode="after")
    def coherent(self):
        if self.timestamp_utc.utcoffset() is None or self.complete != (not self.missing_categories):
            raise ValueError("Inconsistent outfit")
        if len(self.item_ids) != len(set(self.item_ids)):
            raise ValueError("Duplicate outfit items")
        if self.complete and not self.item_ids:
            raise ValueError("A complete outfit cannot be empty")
        return self
