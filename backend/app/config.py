from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    app_name: str = "Orchard Lens API"
    environment: str = "development"

    database_url: str
    redis_url: str = "redis://localhost:6379/0"
    model_path: Path = PROJECT_ROOT / "models/best.pt"
    upload_directory: Path = PROJECT_ROOT / "data/uploads"
    max_upload_size_mb: int = 20
    max_batch_images: int = 100
    yolo_confidence: float = 0.27
    yolo_iou_threshold: float = 0.7
    yolo_image_size: int = 640
    groq_api_key: SecretStr | None = None
    groq_search_model: str = "openai/gpt-oss-20b"
    groq_vision_model: str = "qwen/qwen3.8-27b"

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("model_path", "upload_directory", mode="after")
    @classmethod
    def resolve_project_path(cls, value: Path) -> Path:
        """Resolve relative settings paths from the project root."""
        if value.is_absolute():
            return value

        return (PROJECT_ROOT / value).resolve()

# application reads the configuration once per process.
@lru_cache
def get_settings() -> Settings:
    """Load settings from the environment and cache them for this process."""
    return Settings()
