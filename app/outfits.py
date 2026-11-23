from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4
from pydantic import BaseModel, ConfigDict, Field

Role = Literal["top", "bottom", "outer", "shoes", "dress", "accessory"]
Season = Literal["all", "summer", "winter", "demi"]

class WardrobeItem(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    item_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=100)
    role: Role
    season: Season = "all"
    style: Literal["casual", "formal", "sport"] = "casual"
    available: bool = True
    open_shoes: bool = False

class OutfitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    items: list[WardrobeItem] = Field(max_length=100)
    temperature: float = Field(ge=-50, le=50)
    occasion: Literal["casual", "work", "walk"]
    rain: bool = False
    exclude_item_ids: list[str] = Field(default_factory=list, max_length=100)

class OutfitResponse(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    trace_id: UUID
    outfit_id: UUID
    source: Literal["rules"] = "rules"
    policy_version: str = "1.0.0"
    item_ids: list[str]
    complete: bool
    missing_categories: list[str]
    explanation: str
    warnings: list[str]
    timestamp_utc: datetime

def assemble(req, trace_id):
    if len({i.item_id for i in req.items}) != len(req.items):
        from fastapi import HTTPException
        raise HTTPException(422, "ID вещей не должны повторяться")
    available = [i for i in req.items if i.available and i.item_id not in req.exclude_item_ids]
    suitable = [i for i in available if not (
        (req.temperature > 22 and i.season == "winter")
        or (req.temperature < 5 and i.season == "summer")
        or (req.rain and i.role == "shoes" and i.open_shoes))]
    preferred = "formal" if req.occasion == "work" else "casual"
    season = "summer" if req.temperature > 22 else "winter" if req.temperature < 5 else "demi"
    def pick(role):
        items = [i for i in suitable if i.role == role]
        items.sort(key=lambda i: (i.style != preferred, i.season not in (season, "all"), i.item_id))
        return items[0] if items else None
    top, bottom, dress = pick("top"), pick("bottom"), pick("dress")
    if dress is not None and (top is None or bottom is None):
        required = [("dress", dress)]
    else:
        required = [("top", top), ("bottom", bottom)]
    required.append(("shoes", pick("shoes")))
    if req.temperature <= 12 or req.rain:
        required.append(("outer", pick("outer")))
    chosen = [item for _, item in required if item is not None]
    missing = [role for role, item in required if item is None]
    warnings = []
    if req.rain:
        warnings.append("Дождь: водостойкость вещей не проверена; при необходимости возьмите зонт.")
    if req.temperature < -10:
        warnings.append("Сильный холод: проверьте утепление вещей вручную.")
    return OutfitResponse(trace_id=trace_id, outfit_id=uuid4(), item_ids=[i.item_id for i in chosen],
        complete=not missing, missing_categories=missing,
        explanation="Подбор по категориям, сезону и поводу. Сочетаемость цветов и посадка не оцениваются.",
        warnings=warnings, timestamp_utc=datetime.now(timezone.utc))
