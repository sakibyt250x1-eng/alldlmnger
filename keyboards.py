def quality_menu(platform: str) -> InlineKeyboardMarkup:
    preferred = {
        "youtube": "480p",
        "instagram": "1080p",
        "tiktok": "1080p",
        "facebook": "1080p",
    }.get(platform, "480p")

    order = [
        ("1080p", "1080p · Full HD · 4 cr/min"),
        ("720p", "720p · HD · 4 cr/min"),
        ("480p", "480p · default · 1 cr/min"),
        ("360p", "360p · fast · 1 cr/min"),
    ]

    rows: list[list[InlineKeyboardButton]] = []
    # Preferred row first, on its own, so one tap grabs the platform default.
    for q, label in order:
        if q == preferred:
            rows.append([InlineKeyboardButton(text=f"⭐ {label}", callback_data=f"q|{q}|mp4")])

    # Remaining video options in two columns.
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
