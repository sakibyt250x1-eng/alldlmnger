from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="▶️ YouTube", callback_data="menu|youtube"),
                InlineKeyboardButton(text="📸 Instagram", callback_data="menu|instagram"),
            ],
            [
                InlineKeyboardButton(text="🎵 TikTok", callback_data="menu|tiktok"),
                InlineKeyboardButton(text="📘 Facebook", callback_data="menu|facebook"),
            ],
            [
                InlineKeyboardButton(text="❓ Help", callback_data="menu|help"),
                InlineKeyboardButton(text="💳 Credits", callback_data="menu|credits"),
            ],
        ]
    )


def back_only() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="‹ Main menu", callback_data="menu|back")]
        ]
    )


def quality_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="360p · fast · 1 cr/min", callback_data="q|360p|mp4"),
                InlineKeyboardButton(text="480p · default · 1 cr/min", callback_data="q|480p|mp4"),
            ],
            [
                InlineKeyboardButton(text="720p · HD · 4 cr/min", callback_data="q|720p|mp4"),
                InlineKeyboardButton(text="1080p · Full HD · 4 cr/min", callback_data="q|1080p|mp4"),
            ],
            [
                InlineKeyboardButton(text="🎵 Audio only · MP3", callback_data="q|480p|mp3"),
            ],
            [
                InlineKeyboardButton(text="‹ Main menu", callback_data="menu|back"),
            ],
        ]
    )


def after_delivery(
    job_id: str,
    source_url: str,
    direct_url: str | None = None,
    include_audio: bool = True,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if direct_url:
        rows.append([InlineKeyboardButton(text="⬇️ Direct download", url=direct_url)])
    row: list[InlineKeyboardButton] = []
    if include_audio:
        row.append(InlineKeyboardButton(text="🎵 Audio (MP3)", callback_data=f"audio|{job_id}"))
    row.append(InlineKeyboardButton(text="🔗 Source", url=source_url))
    rows.append(row)
    rows.append([InlineKeyboardButton(text="🆕 New download", callback_data="menu|back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
