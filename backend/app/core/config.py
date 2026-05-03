"""Application configuration loaded from environment variables."""

from typing import List
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://facedet:facedet@db:5432/facedetection"

    # Security
    SECRET_KEY: str = "change-me-in-production-use-a-long-random-string"

    # CORS
    ALLOWED_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:80", "http://frontend:80"]

    # Video processing
    JPEG_QUALITY: int = 75          # 1-95; lower = smaller frames, less latency
    FRAME_SKIP: int = 1             # process every Nth frame (1 = every frame)
    MAX_FRAME_DIMENSION: int = 1280 # resize if larger than this

    # Face detection confidence threshold
    DETECTION_CONFIDENCE: float = 0.5

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
