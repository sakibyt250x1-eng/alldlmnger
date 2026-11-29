from __future__ import annotations

import re
from urllib.parse import urlparse

PLATFORMS = ("youtube", "instagram", "tiktok", "facebook")
AUDIO_FORMATS = {"mp3", "m4a", "ogg", "wav"}
VIDEO_FORMATS = {"mp4", "webm", "avi"}

MIN_QUALITY = {
    "240p": "240p",
    "360p": "240p",
    "480p": "360p",
    "720p": "480p",
    "1080p": "720p",
}

_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


def extract_url(text: str) -> str | None:
    match = _URL_RE.search(text or "")
    if not match:
        return None
    return match.group(0).rstrip(").,;!?")


def _host_matches(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def detect_platform(url: str) -> str | None:
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return None
    host = host.removeprefix("www.")

    if host == "youtu.be" or _host_matches(host, "youtube.com") or _host_matches(host, "youtube-nocookie.com"):
        return "youtube"
    if _host_matches(host, "tiktok.com"):
        return "tiktok"
    if _host_matches(host, "instagram.com") or host == "instagr.am":
        return "instagram"
    if _host_matches(host, "facebook.com") or host in {"fb.watch", "fb.com"}:
        return "facebook"
    return None


def parse_size_mb(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace(",", ".")
    match = re.search(r"([\d.]+)\s*(GB|MB|KB|B)", text, re.IGNORECASE)
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(2).upper()
    if unit == "GB":
        return amount * 1024
    if unit == "MB":
        return amount
    if unit == "KB":
        return amount / 1024
    return amount / (1024 * 1024)


def human_duration(seconds: object) -> str:
    try:
        total = int(float(seconds or 0))
    except (TypeError, ValueError):
        return "—"
    if total <= 0:
        return "—"
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def safe_filename(title: str | None, extension: str) -> str:
    base = re.sub(r"[^\w\s\-().]", "", title or "video", flags=re.UNICODE)
    base = re.sub(r"\s+", " ", base).strip()[:80] or "video"
    return f"{base}.{extension.lstrip('.')}"
