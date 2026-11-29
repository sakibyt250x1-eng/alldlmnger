from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BufferedInputFile, CallbackQuery, FSInputFile, Message

import keyboards as kb
import ui
from config import Config, load_config
from socialkit import SocialKitClient, SocialKitError
from utils import (
    AUDIO_FORMATS,
    MIN_QUALITY,
    PLATFORMS,
    detect_platform,
    extract_url,
    parse_size_mb,
    safe_filename,
)

log = logging.getLogger("socialkit-bot")
router = Router()

cfg: Config
client: SocialKitClient
semaphore: asyncio.Semaphore
tasks: set[asyncio.Task[Any]] = set()

JOBS: dict[str, "JobRecord"] = {}
ACTIVE_USERS: set[int] = set()


class Flow(StatesGroup):
    choosing_quality = State()


@dataclass
class JobRecord:
    job_id: str
    user_id: int
    chat_id: int
    status_message_id: int
    source_url: str
    platform: str
    quality: str
    fmt: str
    title: str | None = None
    download_url: str | None = None
    expires_in: int | None = None


def spawn(coro: Any) -> None:
    task = asyncio.create_task(coro)
    tasks.add(task)
    task.add_done_callback(tasks.discard)


async def edit_safe(message: Message, text: str, reply_markup=None) -> None:
    try:
        await message.edit_text(
            text,
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            log.debug("edit_text skipped: %s", exc)
    except TelegramRetryAfter:
        pass


async def edit_or_same(message: Message, text: str) -> Message:
    try:
        return await message.edit_text(text, reply_markup=None)
    except TelegramBadRequest:
        return message


def friendly_error(exc: SocialKitError) -> str:
    code = (exc.code or "").lower()
    mapping = {
        "insufficient_credits": "SocialKit credits are exhausted. Add credits in the SocialKit dashboard and try again.",
        "quality_unavailable": "That quality is not available for this video. Pick a lower quality.",
        "content_unavailable": "This link is private, deleted, or unavailable without signing in.",
        "content_restricted": "This content is restricted at the source. Try a public link.",
        "invalid_input": "That link or request was rejected. Check the URL and try again.",
        "file_too_large": "The source file is above SocialKit's 2 GB limit.",
        "duration_limit_exceeded": "The video is longer than the configured duration cap.",
        "unsupported_format": "The requested format or audio track is unavailable for this source.",
        "media_verification_failed": "SocialKit could not verify the file. Try again.",
        "media_not_ready": "The source is still processing. Try again later.",
        "operation_failed": "SocialKit could not complete the job. Try again.",
    }
    return mapping.get(code) or exc.message or "SocialKit returned an unknown error."


def is_too_big(exc: TelegramBadRequest) -> bool:
    text = str(exc).lower()
    return (
        "too big" in text
        or "file is too large" in text
        or "request entity too large" in text
    )


async def fetch_thumbnail(url: object) -> BufferedInputFile | None:
    if not url or not isinstance(url, str):
        return None
    try:
        data = await client.get_bytes(url, limit=200_000)
        if not data:
            return None
        return BufferedInputFile(data, filename="thumb.jpg")
    except Exception as exc:
        log.debug("thumbnail fetch failed: %s", exc)
        return None


async def download_file(url: str, status: Message, label: str, suffix: str) -> Path:
    handle, raw_path = tempfile.mkstemp(prefix="socialkit_", suffix=suffix)
    os.close(handle)
    path = Path(raw_path)
    try:
        async with client.stream(url) as response:
            response.raise_for_status()
            total = int(response.headers.get("content-length") or 0)
            done = 0
            last_edit = 0.0
            with path.open("wb") as file_handle:
                async for chunk in response.aiter_bytes(256 * 1024):
                    file_handle.write(chunk)
                    done += len(chunk)
                    now = time.monotonic()
                    if now - last_edit >= 3.0:
                        last_edit = now
                        await edit_safe(status, ui.download_progress(label, done, total))
        return path
    except httpx.HTTPError as exc:
        path.unlink(missing_ok=True)
        raise SocialKitError(
            "The download link expired or the transfer failed. Try the job again.",
            retryable=True,
        ) from exc
    except Exception:
        path.unlink(missing_ok=True)
        raise


async def poll_job(
    job_id: str,
    status: Message,
    platform: str,
    started: float,
) -> dict[str, Any]:
    deadline = started + cfg.job_timeout_seconds
    delay = cfg.poll_interval
    last_state: str | None = None

    while True:
        if time.monotonic() > deadline:
            raise SocialKitError(
                "The job timed out. Try a shorter video or a lower quality.",
                retryable=False,
            )

        try:
            job = await client.get_job(job_id)
        except SocialKitError as exc:
            if exc.retryable:
                await asyncio.sleep(delay)
                delay = min(delay * 1.6, 15.0)
                continue
            raise

        state = str(job.get("status") or "processing")
        if state == "ready":
            return job

        if state == "failed":
            raise SocialKitError(
                str(job.get("error") or "SocialKit could not complete this download."),
                code=str(job.get("errorCode") or "") or None,
                retryable=bool(job.get("retryable")),
            )

        elapsed = int(time.monotonic() - started)
        if state != last_state or elapsed % 6 < int(cfg.poll_interval):
            await edit_safe(status, ui.progress_text(platform, job_id, state, elapsed))
            last_state = state

        await asyncio.sleep(cfg.poll_interval)


async def process_job(
    status: Message,
    url: str,
    platform: str,
    quality: str,
    fmt: str,
    user_id: int,
    title_hint: str | None = None,
) -> None:
    tmp_path: Path | None = None
    started = time.monotonic()

    try:
        await edit_safe(status, ui.starting_text(platform, quality, fmt))

        video_quality = None if fmt in AUDIO_FORMATS else quality
        min_quality = MIN_QUALITY.get(quality) if video_quality else None

        job = await client.start_download(
            platform,
            url,
            quality=video_quality,
            fmt=fmt,
            min_quality=min_quality,
            max_duration=cfg.max_duration_seconds,
        )

        job_id = str(job.get("jobId") or "")
        if not job_id:
            raise SocialKitError("SocialKit did not return a job ID. Try again.", retryable=True)

        record = JobRecord(
            job_id=job_id,
            user_id=user_id,
            chat_id=status.chat.id,
            status_message_id=status.message_id,
            source_url=url,
            platform=platform,
            quality=quality,
            fmt=fmt,
            title=title_hint,
        )
        JOBS[job_id] = record
        if len(JOBS) > 800:
            for stale in list(JOBS)[:200]:
                JOBS.pop(stale, None)

        await edit_safe(status, ui.progress_text(platform, job_id, "queued", 0))
        ready = await poll_job(job_id, status, platform, started)

        record.title = str(ready.get("title") or title_hint or "Untitled video")
        record.download_url = ready.get("downloadUrl")
        record.expires_in = int(ready.get("expiresIn") or 0) or None

        size_mb = parse_size_mb(ready.get("fileSizeMB"))
        if size_mb is not None and size_mb > cfg.max_file_mb:
            await send_link_fallback(status, record, ready, size_mb)
            return

        download_url = ready.get("downloadUrl")
        if not isinstance(download_url, str) or not download_url:
            raise SocialKitError("SocialKit did not return a download link. Try again.", retryable=True)

        suffix = f".{fmt}" if fmt in AUDIO_FORMATS | {"mp4", "webm", "avi"} else ".mp4"
        label = "Downloading audio" if fmt in AUDIO_FORMATS else "Downloading video"
        tmp_path = await download_file(download_url, status, label, suffix)

        caption = ui.ready_caption(ready, size_mb)
        if fmt in AUDIO_FORMATS:
            await send_audio(status, record, ready, tmp_path, caption)
        else:
            await send_video(status, record, ready, tmp_path, caption)

    except SocialKitError as exc:
        log.warning("SocialKit job failed: %s (code=%s)", exc.message, exc.code)
        await edit_safe(status, ui.error_text(friendly_error(exc)), kb.back_only())
    except asyncio.CancelledError:
        raise
    except Exception:
        log.exception("Unexpected job failure")
        await edit_safe(status, ui.error_text("Something unexpected broke. Try again."), kb.back_only())
    finally:
        ACTIVE_USERS.discard(user_id)
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


async def send_video(
    status: Message,
    record: JobRecord,
    ready: dict[str, Any],
    path: Path,
    caption: str,
) -> None:
    filename = safe_filename(record.title, "mp4")
    thumbnail = await fetch_thumbnail(ready.get("thumbnail"))
    kwargs: dict[str, Any] = {
        "video": FSInputFile(path, filename=filename),
        "caption": caption,
        "supports_streaming": True,
        "reply_markup": kb.after_delivery(record.job_id, record.source_url),
    }
    if ready.get("width"):
        kwargs["width"] = int(ready["width"])
    if ready.get("height"):
        kwargs["height"] = int(ready["height"])
    if ready.get("durationSeconds"):
        kwargs["duration"] = int(ready["durationSeconds"])
    if thumbnail is not None:
        kwargs["thumbnail"] = thumbnail

    try:
        await status.answer_video(**kwargs)
        await edit_safe(status, "✅ Sent above. Tap 🎵 Audio if you want the MP3.")
    except TelegramBadRequest as exc:
        if is_too_big(exc):
            await send_link_fallback(status, record, ready, parse_size_mb(ready.get("fileSizeMB")))
            return
        log.warning("send_video failed, trying document: %s", exc)
        try:
            await status.answer_document(
                document=FSInputFile(path, filename=filename),
                caption=caption,
                reply_markup=kb.after_delivery(record.job_id, record.source_url),
            )
            await edit_safe(status, "✅ Sent as a file above. Tap 🎵 Audio for the MP3.")
        except TelegramBadRequest as second_exc:
            if is_too_big(second_exc):
                await send_link_fallback(status, record, ready, parse_size_mb(ready.get("fileSizeMB")))
                return
            raise


async def send_audio(
    status: Message,
    record: JobRecord,
    ready: dict[str, Any],
    path: Path,
    caption: str,
) -> None:
    extension = record.fmt if record.fmt in AUDIO_FORMATS else "mp3"
    filename = safe_filename(record.title, extension)
    kwargs: dict[str, Any] = {
        "audio": FSInputFile(path, filename=filename),
        "caption": caption,
        "title": (record.title or "Audio")[:64],
        "performer": "SocialKit",
        "reply_markup": kb.after_delivery(
            record.job_id,
            record.source_url,
            include_audio=False,
        ),
    }
    if ready.get("durationSeconds"):
        kwargs["duration"] = int(ready["durationSeconds"])

    try:
        await status.answer_audio(**kwargs)
        await edit_safe(status, "✅ Audio sent above.")
    except TelegramBadRequest as exc:
        if is_too_big(exc):
            await send_link_fallback(status, record, ready, parse_size_mb(ready.get("fileSizeMB")))
            return
        raise


async def send_link_fallback(
    status: Message,
    record: JobRecord,
    ready: dict[str, Any],
    size_mb: float | None,
) -> None:
    caption = ui.large_file_caption(ready, size_mb, cfg.max_file_mb)
    direct_url = ready.get("downloadUrl") if isinstance(ready.get("downloadUrl"), str) else None
    markup = kb.after_delivery(
        record.job_id,
        record.source_url,
        direct_url,
        include_audio=record.fmt not in AUDIO_FORMATS,
    )

    thumbnail_url = ready.get("thumbnail")
    if isinstance(thumbnail_url, str) and thumbnail_url:
        try:
            await status.answer_photo(photo=thumbnail_url, caption=caption, reply_markup=markup)
            await edit_safe(status, "✅ Link sent above. The direct link is valid for about an hour.")
            return
        except TelegramBadRequest as exc:
            log.debug("thumbnail photo failed: %s", exc)

    await status.answer(caption, reply_markup=markup, disable_web_page_preview=True)
    await edit_safe(status, "✅ Link sent above. The direct link is valid for about an hour.")


async def run_job(
    status: Message,
    url: str,
    platform: str,
    quality: str,
    fmt: str,
    user_id: int,
    title_hint: str | None = None,
) -> None:
    async with semaphore:
        await process_job(status, url, platform, quality, fmt, user_id, title_hint)


async def get_credits_text() -> str:
    try:
        return ui.credits_text(await client.credits())
    except SocialKitError as exc:
        return ui.credits_error_text(friendly_error(exc))


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(ui.WELCOME, reply_markup=kb.main_menu(), disable_web_page_preview=True)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        ui.help_text(cfg.max_file_mb),
        reply_markup=kb.back_only(),
        disable_web_page_preview=True,
    )


@router.message(Command("credits"))
async def cmd_credits(message: Message) -> None:
    await message.answer(
        await get_credits_text(),
        reply_markup=kb.back_only(),
        disable_web_page_preview=True,
    )


@router.callback_query(F.data == "menu|back")
async def cb_menu_back(callback: CallbackQuery) -> None:
    await callback.answer()
    if callback.message:
        await edit_safe(callback.message, ui.WELCOME, kb.main_menu())


@router.callback_query(F.data == "menu|help")
async def cb_menu_help(callback: CallbackQuery) -> None:
    await callback.answer()
    if callback.message:
        await edit_safe(callback.message, ui.help_text(cfg.max_file_mb), kb.back_only())


@router.callback_query(F.data == "menu|credits")
async def cb_menu_credits(callback: CallbackQuery) -> None:
    await callback.answer()
    if callback.message:
        await edit_safe(callback.message, await get_credits_text(), kb.back_only())


@router.callback_query(F.data.startswith("menu|"))
async def cb_menu_platform(callback: CallbackQuery) -> None:
    platform = callback.data.split("|", 1)[1]
    if platform not in PLATFORMS:
        await callback.answer("Unknown platform.", show_alert=True)
        return
    await callback.answer()
    if callback.message:
        await edit_safe(callback.message, ui.platform_prompt(platform), kb.back_only())


@router.message(F.text.regexp(r"https?://"))
async def on_link(message: Message, state: FSMContext) -> None:
    url = extract_url(message.text or "")
    if not url:
        await message.answer(ui.unsupported_text(), reply_markup=kb.main_menu())
        return

    platform = detect_platform(url)
    if not platform:
        await message.answer(ui.unsupported_text(), reply_markup=kb.main_menu())
        return

    await state.set_state(Flow.choosing_quality)
    await state.update_data(url=url, platform=platform)
    await message.answer(
        ui.quality_prompt(platform, url),
        reply_markup=kb.quality_menu(platform, cfg.quality_for(platform)),
    )


@router.callback_query(F.data.startswith("q|"))
async def cb_quality(callback: CallbackQuery, state: FSMContext) -> None:
    parts = callback.data.split("|")
    if len(parts) != 3:
        await callback.answer("Bad menu data.", show_alert=True)
        return

    quality, fmt = parts[1], parts[2]
    data = await state.get_data()
    url = data.get("url")
    platform = data.get("platform")

    if not isinstance(url, str) or platform not in PLATFORMS:
        await callback.answer("This menu expired. Send the link again.", show_alert=True)
        return

    if fmt not in {"mp4", *AUDIO_FORMATS}:
        await callback.answer("Unsupported format.", show_alert=True)
        return

    user_id = callback.from_user.id
    if user_id in ACTIVE_USERS:
        await callback.answer("You already have a download running. Wait for it to finish.", show_alert=True)
        return

    if not callback.message:
        await callback.answer("Open the chat and try again.", show_alert=True)
        return

    await state.clear()
    ACTIVE_USERS.add(user_id)
    await callback.answer("Starting…")

    try:
        status = await edit_or_same(callback.message, ui.starting_text(platform, quality, fmt))
    except Exception:
        ACTIVE_USERS.discard(user_id)
        await callback.answer("Could not start. Try again.", show_alert=True)
        return

    spawn(run_job(status, url, platform, quality, fmt, user_id))


@router.callback_query(F.data.startswith("audio|"))
async def cb_audio(callback: CallbackQuery) -> None:
    job_id = callback.data.split("|", 1)[1]
    record = JOBS.get(job_id)
    if record is None:
        await callback.answer("This job expired. Send the link again.", show_alert=True)
        return

    user_id = callback.from_user.id
    if user_id in ACTIVE_USERS:
        await callback.answer("You already have a download running. Wait for it to finish.", show_alert=True)
        return

    if not callback.message:
        await callback.answer("Open the chat and try again.", show_alert=True)
        return

    ACTIVE_USERS.add(user_id)
    await callback.answer("Extracting audio…")

    try:
        status = await edit_or_same(
            callback.message,
            ui.starting_text(record.platform, record.quality, "mp3"),
        )
    except Exception:
        ACTIVE_USERS.discard(user_id)
        await callback.answer("Could not start. Try again.", show_alert=True)
        return

    spawn(
        run_job(
            status,
            record.source_url,
            record.platform,
            record.quality,
            "mp3",
            user_id,
            title_hint=record.title,
        )
    )


@router.message(F.text & ~F.text.regexp(r"^/"))
async def on_text(message: Message) -> None:
    await message.answer(
        "Send a public video link, or tap /start for the menu.",
        reply_markup=kb.main_menu(),
    )


async def main() -> None:
    global cfg, client, semaphore

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)

    cfg = load_config()
    client = SocialKitClient(cfg.socialkit_key)
    semaphore = asyncio.Semaphore(cfg.max_concurrent_jobs)

    if cfg.local_bot_api_url:
        session = AiohttpSession(
            api=TelegramAPIServer.from_base(cfg.local_bot_api_url, is_local=True),
            timeout=300.0,
        )
    else:
        session = AiohttpSession(timeout=300.0)

    bot = Bot(
        token=cfg.bot_token,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher.include_router(router)

    me = await bot.get_me()
    log.info(
        "Bot started as @%s | max upload %s MB | local API: %s | defaults: %s",
        me.username,
        cfg.max_file_mb,
        bool(cfg.local_bot_api_url),
        cfg.platform_defaults,
    )

    try:
        with contextlib.suppress(Exception):
            await bot.delete_webhook(drop_pending_updates=True)
        await dispatcher.start_polling(
            bot,
            allowed_updates=dispatcher.resolve_used_update_types(),
        )
    finally:
        await client.close()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
