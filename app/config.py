import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

@dataclass(frozen=True)
class Settings:
    project_root: Path = PROJECT_ROOT
    model_path: Path = PROJECT_ROOT / "app/model/fashion_model.keras"
    mappings_path: Path = PROJECT_ROOT / "app/model/mappings.json"
    preprocessor_path: Path = PROJECT_ROOT / "app/artifacts/preprocessor.joblib"
    predict_token: str = field(default="", repr=False)
    readonly_token: str = field(default="", repr=False)
    limit: int = 60
    window_seconds: float = 60.0
    fallback_enabled: bool = False
    review_threshold: float = 0.5
    max_body_bytes: int = 2 * 1024 * 1024

    def __post_init__(self):
        if self.predict_token and self.predict_token == self.readonly_token:
            raise ValueError("Predict and read-only tokens must be different")
        if self.limit < 1 or self.window_seconds <= 0 or not 0 <= self.review_threshold <= 1:
            raise ValueError("Invalid quota or threshold settings")

    @classmethod
    def from_env(cls):
        return cls(
            model_path=Path(os.getenv("MODEL_PATH", str(cls.model_path))),
            mappings_path=Path(os.getenv("MAPPINGS_PATH", str(cls.mappings_path))),
            preprocessor_path=Path(os.getenv("PREPROCESSOR_PATH", str(cls.preprocessor_path))),
            predict_token=os.getenv("APP_DEMO_TOKEN", ""),
            readonly_token=os.getenv("APP_READONLY_TOKEN", ""),
            limit=int(os.getenv("RATE_LIMIT", "60")),
            window_seconds=float(os.getenv("RATE_WINDOW_SECONDS", "60")),
            fallback_enabled=os.getenv("FALLBACK_ENABLED", "false").lower() == "true",
        )
