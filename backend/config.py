"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings:
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8765"))

    ALLOWED_ORIGINS: list[str] = _parse_csv(
        os.getenv("ALLOWED_ORIGINS", "http://localhost:8765,http://127.0.0.1:8765")
    )

    MAX_FILE_MB: int = int(os.getenv("MAX_FILE_MB", "500"))
    MAX_DURATION_MIN: int = int(os.getenv("MAX_DURATION_MIN", "60"))
    MAX_CONCURRENT_DOWNLOADS: int = int(os.getenv("MAX_CONCURRENT_DOWNLOADS", "2"))

    TEMP_DIR: Path = Path(os.getenv("TEMP_DIR", str(BASE_DIR / "tmp_downloads"))).resolve()
    DB_PATH: Path = Path(os.getenv("DB_PATH", str(BASE_DIR / "data" / "downloader.db"))).resolve()
    COOKIES_PATH: Path = Path(os.getenv("COOKIES_PATH", str(BASE_DIR / "data" / "cookies.txt"))).resolve()

    FILE_TTL_MINUTES: int = int(os.getenv("FILE_TTL_MINUTES", "30"))
    RATE_LIMIT_PER_MIN: int = int(os.getenv("RATE_LIMIT_PER_MIN", "5"))
    STORE_HISTORY: bool = _parse_bool(os.getenv("STORE_HISTORY", "false"), default=False)
    AUTO_UPDATE_YTDLP: bool = _parse_bool(os.getenv("AUTO_UPDATE_YTDLP", "true"), default=True)


settings = Settings()
settings.TEMP_DIR.mkdir(parents=True, exist_ok=True)
settings.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
settings.COOKIES_PATH.parent.mkdir(parents=True, exist_ok=True)
