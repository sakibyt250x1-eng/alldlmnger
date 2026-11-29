from __future__ import annotations

import os
from dataclasses import dataclass

VALID_QUALITIES = ("240p", "360p", "480p", "720p", "1080p")


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Config:
    bot_token: str
    socialkit_key: str
    default_quality: str
    max_duration_seconds: int
    max_file_mb: int
    local_bot_api_url: str | None
    poll_interval: float
    job_timeout_seconds: int
    max_concurrent_jobs: int


def load_config() -> Config:
    token = os.getenv("BOT_TOKEN", "").strip()
    key = os.getenv("SOCIALKIT_KEY", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN is missing. Add it in Railway Variables or .env.")
    if not key:
        raise RuntimeError("SOCIALKIT_KEY is missing. Add it in Railway Variables or .env.")

    local_api = os.getenv("LOCAL_BOT_API_URL", "").strip().rstrip("/") or None
    default_max_mb = 2000 if local_api else 50

    quality = os.getenv("DEFAULT_QUALITY", "480p").strip()
    if quality not in VALID_QUALITIES:
        quality = "480p"

    max_file_mb = _env_int("MAX_FILE_MB", default_max_mb)
    max_file_mb = max(1, min(2000, max_file_mb))

    return Config(
        bot_token=token,
        socialkit_key=key,
        default_quality=quality,
        max
