from __future__ import annotations

import html

from utils import human_duration

PLATFORM_LABEL = {
    "youtube": "YouTube",
    "instagram": "Instagram",
    "tiktok": "TikTok",
    "facebook": "Facebook",
}

PLATFORM_ICON = {
    "youtube": "▶️",
    "instagram": "📸",
    "tiktok": "🎵",
    "facebook": "📘",
}

PLATFORM_EXAMPLE = {
    "youtube": "https://youtu.be/dQw4w9WgXcQ",
    "instagram": "https://www.instagram.com/reel/…",
    "tiktok": "https://www.tiktok.com/@user/video/…",
    "facebook": "https://www.facebook.com/watch/?v=…",
}

PULSE = ("◐", "◓", "◑", "◒")

WELCOME = (
    "<b>MEDIA SAVER</b>\n"
    "<i>YouTube · Instagram · TikTok · Facebook</i>\n\n"
    "Paste a public video link. Pick a quality. Get the file here.\n\n"
    "<b>How it works</b>\n"
    "1. Paste a link — the platform is detected automatically.\n"
    "2. Choose video quality or MP3.\n"
    "3. I poll SocialKit and send the finished file.\n\n"
    "<i>Tap a platform for a link example.</i>"
)


def help_text(max_file_mb: int) -> str:
    return (
        "<b>Commands</b>\n"
        "/start — main menu\n"
        "/help — this message\n"
        "/credits — SocialKit balance\n\n"
        "<b>Supported links</b>\n"
        "YouTube, Instagram, TikTok, Facebook. Public posts only — private or login-walled content fails at the source.\n\n"
        "<b>Limits</b>\n"
        f"Up to 1080p and 2 GB per SocialKit job. The bot uploads up to {max_file_mb} MB; larger files come back as a direct link."
    )


def platform_prompt(platform: str) -> str:
    label = PLATFORM_LABEL.get(platform, platform.title())
    icon = PLATFORM_ICON.get(platform, "🔗")
    example = PLATFORM_EXAMPLE.get(platform, "https://…")
    return (
        f"<b>{icon} {label}</b>\n"
        f"Paste a public {label} link.\n\n"
        f"Example: <code>{html.escape(example)}</code>"
    )


def quality_prompt(platform: str, url: str) -> str:
    label = PLATFORM_LABEL.get(platform, platform.title())
    icon = PLATFORM_ICON.get(platform, "🔗")
    short = url if len(url) <= 80 else url[:77] + "…"
    return (
        "<b>Choose output</b>\n"
        f"{icon} {label}\n"
        f"<code>{html.escape(short)}</code>\n\n"
        "Quality is measured on the shorter side, so the same setting works for landscape videos and Shorts/Reels."
    )


def starting_text(platform: str, quality: str, fmt: str) -> str:
    icon = PLATFORM_ICON.get(platform, "🔗")
    label = PLATFORM_LABEL.get(platform, platform.title())
    output = "Audio · MP3" if fmt in {"mp3", "m4a", "ogg", "wav"} else f"Video · {quality}"
    return f"<b>◐ Starting job…</b>\n{icon} {label} · {output}"


def progress_text(platform: str, job_id: str, state: str, elapsed: int) -> str:
    icon = PLATFORM_ICON.get(platform, "🔗")
    label = PLATFORM_LABEL.get(platform, platform.title())
    frame = PULSE[(elapsed // 2) % len(PULSE)]
    state_label = {
        "queued": "Queued — waiting for a worker",
        "processing": "Downloading from the source",
        "ready": "Ready",
        "failed": "Failed",
    }.get(state, state.title())
    return (
        f"<b>{frame} {state_label}</b>\n"
        f"{icon} {label}\n"
        f"<code>{html.escape(job_id)}</code>\n"
        f"⏱ {elapsed}s"
    )


def download_progress(label: str, done: int, total: int) -> str:
    done_mb = done / 1_048_576
    if total > 0:
        pct = max(0, min(100, int(done * 100 / total)))
        filled = int(10 * pct / 100)
        bar = "█" * filled + "░" * (10 - filled)
        return (
            f"<b>{html.escape(label)}</b>\n"
            f"{bar} {pct}%\n"
            f"<code>{done_mb:.1f} / {total / 1_048_576:.1f} MB</code>"
        )
    return f"<b>{html.escape(label)}</b>\n<code>{done_mb:.1f} MB</code>"


def ready_caption(job: dict, size_mb: float | None = None) -> str:
    title = html.escape(str(job.get("title") or "Untitled video"))
    platform = str(job.get("platform") or "")
    icon = PLATFORM_ICON.get(platform, "🔗")
    label = PLATFORM_LABEL.get(platform, platform.title() or "Video")
    quality = job.get("quality") or job.get("requestedQuality") or "—"
    duration = human_duration(job.get("durationSeconds"))
    size = job.get("fileSizeMB") or (f"{size_mb:.1f} MB" if size_mb is not None else "—")
    lines = [
        f"<b>{title}</b>",
        f"{icon} {label} · {quality} · {duration}",
        f"📦 {size}",
    ]
    if job.get("fallbackUsed"):
        lines.append(f"ℹ️ Requested {job.get('requestedQuality')}; delivered {quality}.")
    return "\n".join(lines)[:1024]


def large_file_caption(job: dict, size_mb: float | None, max_file_mb: int) -> str:
    base = ready_caption(job, size_mb)
    expires = int(job.get("expiresIn") or 3600) // 60
    size_text = f"{size_mb:.1f} MB" if size_mb is not None else "above the upload ceiling"
    return (
        f"{base}\n\n"
        "<b>Direct link ready</b>\n"
        f"The file is {size_text}, above the bot's {max_file_mb} MB upload ceiling. "
        f"Tap the button below. The link expires in about {expires} minutes."
    )[:1024]


def error_text(reason: str) -> str:
    return f"<b>Couldn’t finish that one</b>\n{html.escape(reason)}"


def unsupported_text() -> str:
    return (
        "<b>Link not recognized</b>\n"
        "Supported platforms: YouTube, Instagram, TikTok, Facebook.\n"
        "Paste the full public link."
    )


def credits_text(data: dict) -> str:
    total = data.get("totalRemaining", "—")
    monthly = data.get("monthly") or {}
    purchased = data.get("purchased") or {}
    return (
        "<b>SocialKit credits</b>\n"
        f"Total remaining: <b>{total}</b>\n"
        f"Monthly: {monthly.get('remaining', '—')} / {monthly.get('limit', '—')}\n"
        f"Purchased: {purchased.get('remaining', '—')}"
    )


def credits_error_text(reason: str) -> str:
    return f"<b>SocialKit credits</b>\n{html.escape(reason)}"
