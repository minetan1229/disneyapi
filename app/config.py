"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("DISNEYAPI_APP_NAME", "DisneyAPI (TDR Wait Times, DPA, Weather & Prediction)")
    db_path: Path = Path(os.getenv("DISNEYAPI_DB_PATH", "data/disneyapi.db"))
    poll_interval_seconds: int = int(os.getenv("DISNEYAPI_POLL_INTERVAL_SECONDS", "300"))
    enable_scheduler: bool = _env_bool("DISNEYAPI_ENABLE_SCHEDULER", True)
    cache_ttl_seconds: int = int(os.getenv("DISNEYAPI_CACHE_TTL_SECONDS", "60"))
    weather_cache_ttl_seconds: int = int(os.getenv("DISNEYAPI_WEATHER_CACHE_TTL_SECONDS", "600"))
    http_timeout_seconds: float = float(os.getenv("DISNEYAPI_HTTP_TIMEOUT_SECONDS", "15.0"))
    user_agent: str = os.getenv(
        "DISNEYAPI_USER_AGENT",
        "disneyapi/1.0 (+https://github.com/minetan1229/disneyapi)",
    )
    themeparks_base_url: str = os.getenv("DISNEYAPI_THEMEPARKS_BASE_URL", "https://api.themeparks.wiki/v1")
    open_meteo_base_url: str = os.getenv("DISNEYAPI_OPEN_METEO_BASE_URL", "https://api.open-meteo.com/v1")


def get_settings() -> Settings:
    return Settings()
