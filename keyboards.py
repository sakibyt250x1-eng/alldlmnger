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


def quality_menu(platform: str, preferred: str = "480p") -> InlineKeyboardMarkup:
    order = [
        ("1080p", "1080p · Full HD · 4 cr/min"),
        ("720p", "720p · HD · 4 cr/min"),
        ("480p", "480p · standard · 1 cr/min"),
        ("360p", "360p · fast · 1 cr/min"),
    ]

    rows: list[list[InlineKeyboardButton]] = []
    for q, label in order:
        if q == preferred:
            rows.append([InlineKeyboardButton(text=f"⭐ {label}", callback_data=f"q|{q}|mp4")])

    rest = [(q, label) for q, label in order if q != preferred]
    for i in range(0, len(rest), 2):
        pair = rest[i : i + 2]
        rows.append(
            [
                InlineKeyboardButton(text=label, callback_data=f"q|{q}|mp4")
                for q, label in pair
            ]
        )

    rows.append([InlineKeyboardButton(text="🎵 Audio only · MP3", callback_data="q|480p|mp3")])
    rows.append([InlineKeyboardButton(text="‹ Main menu", callback_data="menu|back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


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
