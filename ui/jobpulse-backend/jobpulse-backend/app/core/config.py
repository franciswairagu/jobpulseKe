import os
import json
from functools import lru_cache
from pathlib import Path
from typing import MutableMapping

from dotenv import dotenv_values


def _load_environment_files(backend_root: Path, environ: MutableMapping[str, str]) -> None:
    repository_root = next(
        (parent for parent in backend_root.parents if (parent / ".git").exists()),
        backend_root,
    )
    env_files = [backend_root / ".env"]
    if repository_root != backend_root:
        env_files.append(repository_root / ".env")

    for env_file in env_files:
        for key, value in dotenv_values(env_file).items():
            if value and value.strip():
                environ.setdefault(key, value)


_load_environment_files(Path(__file__).resolve().parents[2], os.environ)


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    # --- Database / cache ---
    DATABASE_URL: str = os.getenv("DATABASE_URL", "postgresql+psycopg2://jobpulse:jobpulse@localhost:5432/jobpulse")
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    # --- Auth ---
    SECRET_KEY: str = os.getenv("SECRET_KEY", "change-me-in-.env")
    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID", "")
    ADMIN_EMAILS: list[str] = [
        email.strip().lower()
        for email in os.getenv("ADMIN_EMAILS", "").split(",")
        if email.strip()
    ]
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
    REFRESH_TOKEN_EXPIRE_DAYS: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")

    # --- Email job alerts ---
    SMTP_HOST: str = os.getenv("SMTP_HOST", "")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USERNAME: str = os.getenv("SMTP_USERNAME", "")
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
    SMTP_FROM: str = os.getenv("SMTP_FROM", "")
    SMTP_USE_SSL: bool = _bool(os.getenv("SMTP_USE_SSL"))

    @property
    def EMAIL_ALERTS_CONFIGURED(self) -> bool:
        return bool(self.SMTP_HOST.strip() and self.SMTP_FROM.strip()) and (
            bool(self.SMTP_USERNAME) == bool(self.SMTP_PASSWORD)
        )

    # --- Storage ---
    STORAGE_PROVIDER: str = os.getenv("STORAGE_PROVIDER", "local")  # "local" or "s3"
    STORAGE_BUCKET: str = os.getenv("STORAGE_BUCKET", "")
    STORAGE_ENDPOINT_URL: str = os.getenv("STORAGE_ENDPOINT_URL", "")
    LOCAL_STORAGE_DIR: str = os.getenv("LOCAL_STORAGE_DIR", "./data/uploads")
    MAX_CV_UPLOAD_MB: int = int(os.getenv("MAX_CV_UPLOAD_MB", "10"))

    # --- ML model paths (loaded lazily, missing files degrade gracefully) ---
    CV_CATEGORY_MODEL_PATH: str = os.getenv("CV_CATEGORY_MODEL_PATH", "./data/models/tech_category_classifier.joblib")
    MODEL_DEVICE: str = os.getenv("MODEL_DEVICE", "cpu")

    # --- Job data ingestion ---
    JOB_DATASET_PATH: str = os.getenv("JOB_DATASET_PATH", "./data/processed/jobpulse_cleaned.parquet")
    AUTOMATED_INGEST_TOKEN: str = os.getenv("AUTOMATED_INGEST_TOKEN", "")

    # --- Misc ---
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    CORS_ORIGINS: list[str] = (
        # Handle JSON array format: ["http://a.com","http://b.com"]
        json.loads(raw)
        if (raw := os.getenv("CORS_ORIGINS") or os.getenv("CORS_ORIGIN", "")).strip().startswith("[")
        # Handle comma-separated or single URL: http://a.com, http://b.com
        else [o.strip() for o in raw.split(",") if o.strip()]
    ) or [
        "http://localhost:5173",
        "http://localhost:8000",
        "https://jobpulse-ke-seven.vercel.app",
    ]
    # Strip trailing slashes from origins so CORS matching works
    CORS_ORIGINS = [o.rstrip("/") for o in CORS_ORIGINS]


@lru_cache
def get_settings() -> Settings:
    return Settings()
