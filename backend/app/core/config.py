from functools import lru_cache
from pathlib import Path
from typing import List, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Application settings sourced strictly from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App
    APP_NAME: str = "PRAVIZ WORKSPACE"
    APP_ENV: str = "development"
    APP_TAGLINE: str = "Work Smart. Learn Better. Grow Together."
    APP_BASE_URL: str = "http://localhost:5173"
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database (MongoDB 7+)
    MONGODB_URI: str = "mongodb://localhost:27017"
    MONGODB_DB_NAME: str = "praviz_workspace"

    # Security / JWT
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"

    # File Uploads
    UPLOAD_DIR: str = "./storage/uploads"
    MAX_UPLOAD_SIZE_MB: int = 10
    ALLOWED_UPLOAD_EXTENSIONS: str = "pdf,doc,docx,xls,xlsx,csv,txt,md,png,jpg,jpeg,webp,zip"

    # Redis & Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    # Email / SMTP
    EMAIL_ENABLED: bool = False
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False
    SMTP_FROM_EMAIL: str = "noreply@praviz.local"
    SMTP_FROM_NAME: str = "PRAVIZ WORKSPACE"
    EMAIL_MAX_RETRIES: int = 3
    REMINDER_APPROACHING_HOURS: int = 24

    # Seed defaults (passwords must ALWAYS come from environment)
    SEED_ADMIN_EMAIL: str = "admin@praviz.local"
    SEED_ADMIN_PASSWORD: str = ""
    SEED_CTO_NAME: str = "Syed Zaid Ali"
    SEED_CTO_EMAIL: str = "zaid@praviz.local"
    SEED_CTO_PASSWORD: str = ""
    SEED_COO_NAME: str = "Pranjal Joshi"
    SEED_COO_EMAIL: str = "pranjal@praviz.local"
    SEED_COO_PASSWORD: str = ""

    @field_validator("CORS_ORIGINS")
    @classmethod
    def validate_cors(cls, v: str) -> str:
        return v.strip()

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def allowed_extensions_set(self) -> set[str]:
        return {
            ext.strip().lower().lstrip(".")
            for ext in self.ALLOWED_UPLOAD_EXTENSIONS.split(",")
            if ext.strip()
        }

    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def upload_path(self) -> Path:
        path = Path(self.UPLOAD_DIR)
        if not path.is_absolute():
            path = (BACKEND_DIR / path).resolve()
        return path

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"

    def require_runtime_secrets(self) -> None:
        missing = []
        if not self.MONGODB_URI:
            missing.append("MONGODB_URI")
        if not self.JWT_SECRET_KEY or len(self.JWT_SECRET_KEY) < 32:
            missing.append("JWT_SECRET_KEY (must be >= 32 characters)")
        if missing:
            raise RuntimeError(
                "Missing required environment configuration: " + ", ".join(missing)
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
