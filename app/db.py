from datetime import datetime
import json
import os
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base, Mapped, mapped_column
from sqlalchemy import String, Float, Integer, DateTime, select

DATABASE_URL = "sqlite+aiosqlite:///./wardrobe.db"

engine = create_async_engine(DATABASE_URL, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)
Base = declarative_base()

MAPPINGS_PATH = "app/model/mappings.json"
if os.path.exists(MAPPINGS_PATH):
    with open(MAPPINGS_PATH, "r", encoding="utf-8") as f:
        MAPPINGS = json.load(f)
else:
    MAPPINGS = {}

class WardrobePredictionLog(Base):
    __tablename__ = "wardrobe_prediction_logs"

    trace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    image_path: Mapped[str] = mapped_column(String(255), index=True) 
    confidence: Mapped[float] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True) 

class WardrobeItem(Base):
    __tablename__ = "wardrobe_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    image_path: Mapped[str] = mapped_column(String(255))
    
    gender: Mapped[int] = mapped_column(Integer)
    masterCategory: Mapped[int] = mapped_column(Integer)
    subCategory: Mapped[int] = mapped_column(Integer)
    articleType: Mapped[int] = mapped_column(Integer)
    baseColour: Mapped[int] = mapped_column(Integer)
    season: Mapped[int] = mapped_column(Integer)
    usage: Mapped[int] = mapped_column(Integer)
    weather: Mapped[int] = mapped_column(Integer)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

async def save_prediction_to_db(record_dict: dict):
    async with AsyncSessionLocal() as session:
        db_item = WardrobePredictionLog(**record_dict)
        session.add(db_item)
        await session.commit()

async def add_wardrobe_item(item_dict: dict):
    async with AsyncSessionLocal() as session:
        db_item = WardrobeItem(**item_dict)
        session.add(db_item)
        await session.commit()
        await session.refresh(db_item)
        return db_item.id

async def get_user_wardrobe(user_id: str):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(WardrobeItem).where(WardrobeItem.user_id == user_id)
        )
        items = result.scalars().all()
        return [
            {
                "id": item.id, "image_path": item.image_path,
                "gender": item.gender, "masterCategory": item.masterCategory,
                "subCategory": item.subCategory, "articleType": item.articleType,
                "baseColour": item.baseColour, "season": item.season,
                "usage": item.usage, "weather": item.weather
            } for item in items
        ]

def decode_attributes(attrs_dict: dict) -> dict:
    decoded = {}
    for key, value in attrs_dict.items():
        if key in MAPPINGS and isinstance(value, int):
            reverse_map = {v: k for k, v in MAPPINGS[key].items()}
            decoded[key] = reverse_map.get(value, str(value))
        else:
            decoded[key] = value
    return decoded