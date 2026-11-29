from __future__ import annotations

import os
from dataclasses import dataclass, field

VALID_QUALITIES = ("240p", "360p", "480p", "720p", "1080p")

# Per-platform default when the user has not picked a quality yet.
# FB / IG / TikTok start at max so short-form uploads are always full-res.
PLATFORM_DEFAULTS: dict[str, str] = {
    "youtube": "480p",
    "instagram": "1080p",
    "tiktok": "1080p",
    "facebook": "1080p",
}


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
    platform_defaults: dict[str, str] = field(default_factory=dict)
    max_duration_seconds: int = 3600
    max_file_mb: int = 50
    local_bot_api_url: str | None = None
    poll_interval: float = 3.0
    job_timeout_seconds: int = 1800
    max_concurrent_jobs: int = 3

    def quality_for(self, platform: str) -> str:
        return self.platform_defaults.get(platform, self.default_quality)


def load_config() -> Config:
    token = os.getenv("BOT_TOKEN", "").strip()
    key = os.getenv("SOCIALKIT_KEY", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN is missing. Add it in Railway Variables or .env.")
    if not key:
        raise RuntimeError("SOCIALKIT_KEY is missing. Add it in Railway Variables or .env.")

    local_api = os.getenv("LOCAL_BOT_API_URL", "").strip().rstrip("/") or None
    default_max_mb = 2000 if local_api else 50

    fallback = os.getenv("DEFAULT_QUALITY", "480p").strip()
    if fallback not in VALID_QUALITIES:
        fallback = "480p"

    # Override via env: PLATFORM_DEFAULT_FACEBOOK=1080p, PLATFORM_DEFAULT_TIKTOK=720p, etc.
    merged = dict(PLATFORM_DEFAULTS)
    for platform in PLATFORM_DEFAULTS:
        override = os.getenv(f"PLATFORM_DEFAULT_{platform.upper()}", "").strip()
        if override in VALID_QUALITIES:
            merged[platform] = override

    max_file_mb = _env_int("MAX_FILE_MB", default_max_mb)
    max_file_mb = max(1, min(2000, max_file_mb))

    return Config(
        bot_token=token,
        socialkit_key=key,
        default_quality=fallback,
        platform_defaults=merged,
        max_duration_seconds=max(60, _env_int("MAX_DURATION_SECONDS", 3600)),
        max_file_mb=max_file_mb,
        local_bot_api_url=local_api,
        poll_interval=max(1.5, _env_float("POLL_INTERVAL_SECONDS", 3.0)),
        job_timeout_seconds=max(120, _env_int("JOB_TIMEOUT_SECONDS", 1800)),
        max_concurrent_jobs=max(1, _env_int("MAX_CONCURRENT_JOBS", 3)),
    )
