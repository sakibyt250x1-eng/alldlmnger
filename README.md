# SocialKit Telegram Downloader

Telegram bot for YouTube, Instagram, TikTok, and Facebook downloads through SocialKit Async Download API v2.

## Features

- Auto-detects the platform from any pasted link.
- Quality picker: 360p, 480p, 720p, 1080p, or MP3 audio.
- Polls `GET /v2/downloads/{jobId}` until ready.
- Sends video directly when the file fits the current upload ceiling.
- Sends a clean direct-link card when the file is too large for the public Bot API.
- Inline buttons: direct download, audio extraction, source, new download.
- `/credits` reads the SocialKit balance without spending credits.
- In-memory job map and per-user concurrency guard.

## SocialKit API used

Start job:

```http
POST https://api.socialkit.dev/v2/{platform}/download
x-access-key: <SOCIALKIT_KEY>
Content-Type: application/json

{
  "url": "https://youtube.com/watch?v=...",
  "quality": "480p",
  "format": "mp4"
}
