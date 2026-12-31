"""Application configuration classes."""

import os
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

_DEFAULT_SQLITE_URI = f"sqlite:///{(BASE_DIR / 'instance' / 'attendance.db').as_posix()}"


def _normalize_database_url(raw_url: str | None, default_uri: str) -> str:
    """Normalize PostgreSQL URLs to use the psycopg2 driver for SQLAlchemy 2.x."""
    url = (raw_url or "").strip()
    if not url:
        return default_uri
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


def _parse_cors_origins(raw_origins: str | None) -> list[str]:
    """Parse comma-separated CORS origins from environment variable."""
    if not raw_origins:
        return []
    return [origin.strip() for origin in raw_origins.split(",") if origin.strip()]


class Config:
    """Base configuration shared across environments."""

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-fallback-secret-key")
    SQLALCHEMY_DATABASE_URI = _normalize_database_url(
        os.getenv("DATABASE_URL"), _DEFAULT_SQLITE_URI
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    CORS_ORIGINS = _parse_cors_origins(os.getenv("CORS_ORIGINS"))
    JWT_EXPIRATION_MINUTES = int(os.getenv("JWT_EXPIRATION_MINUTES", "60"))
    WTF_CSRF_ENABLED = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=60)

    # Camera & ONNX Model Paths
    CAMERA_INDEX = int(os.getenv("CAMERA_INDEX", "0"))
    FRAME_WIDTH = int(os.getenv("FRAME_WIDTH", "640"))
    FRAME_HEIGHT = int(os.getenv("FRAME_HEIGHT", "480"))
    YUNET_MODEL_PATH = str(
        BASE_DIR / os.getenv("YUNET_MODEL_PATH", "models/face_detection_yunet_2023mar.onnx")
    )
    SFACE_MODEL_PATH = str(
        BASE_DIR / os.getenv("SFACE_MODEL_PATH", "models/face_recognition_sface_2021dec.onnx")
    )

    # Approved Project-Wide Recognition & Attendance Rules
    RECOGNITION_COSINE_THRESHOLD = float(os.getenv("RECOGNITION_COSINE_THRESHOLD", "0.42"))
    RECOGNITION_AMBIGUITY_MARGIN = float(os.getenv("RECOGNITION_AMBIGUITY_MARGIN", "0.05"))
    RECOGNITION_CONFIRM_HITS = int(os.getenv("RECOGNITION_CONFIRM_HITS", "3"))
    RECOGNITION_CONFIRM_WINDOW = int(os.getenv("RECOGNITION_CONFIRM_WINDOW", "5"))
    LATE_THRESHOLD_MINUTES = int(os.getenv("LATE_THRESHOLD_MINUTES", "15"))
    APP_TIMEZONE = os.getenv("APP_TIMEZONE", "UTC")
    LOW_ATTENDANCE_THRESHOLD = float(os.getenv("LOW_ATTENDANCE_THRESHOLD", "75.0"))
    DELETE_RAW_AFTER_VERIFICATION = (
        os.getenv("DELETE_RAW_AFTER_VERIFICATION", "True").lower() == "true"
    )
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))

    # Stage 8 Live Classroom Recognition Settings
    LIVE_FRAME_INTERVAL_MS = int(os.getenv("LIVE_FRAME_INTERVAL_MS", "500"))
    LIVE_MAX_FRAME_DIM = int(os.getenv("LIVE_MAX_FRAME_DIM", "640"))
    LIVE_TRACK_EXPIRATION_FRAMES = int(os.getenv("LIVE_TRACK_EXPIRATION_FRAMES", "6"))
    LIVE_TRACK_IOU_THRESHOLD = float(os.getenv("LIVE_TRACK_IOU_THRESHOLD", "0.30"))
    LIVE_MAX_FRAME_BYTES = int(os.getenv("LIVE_MAX_FRAME_BYTES", str(2 * 1024 * 1024)))

    # Dataset Directories
    DATASET_RAW_DIR = str(BASE_DIR / "dataset" / "raw")
    DATASET_PROCESSED_DIR = str(BASE_DIR / "dataset" / "processed")
    DATASET_METADATA_DIR = str(BASE_DIR / "dataset" / "metadata")


class DevelopmentConfig(Config):
    """Local development configuration."""

    DEBUG = True


class TestingConfig(Config):
    """Pytest configuration using an in-memory SQLite database."""

    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"


class ProductionConfig(Config):
    """Production configuration for Render + Supabase PostgreSQL."""

    DEBUG = False
    TESTING = False
    SESSION_COOKIE_SECURE = (
        os.getenv("SESSION_COOKIE_SECURE", "True").lower() == "true"
    )
    PREFERRED_URL_SCHEME = "https"


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
