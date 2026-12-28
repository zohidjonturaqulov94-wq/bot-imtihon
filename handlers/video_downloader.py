import asyncio
import html
import logging
import secrets
from typing import Any

from aiogram import F, Router
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramAPIError, TelegramEntityTooLarge
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

from services.video_downloader import (
    DownloadError,
    VideoTooLargeError,
    download_media,
    extract_first_url,
    fetch_media_info,
    find_ffmpeg_location,
    format_duration,
    format_size,
)

logger = logging.getLogger(__name__)
router = Router()

VIDEO_DOWNLOADER_BUTTON_TEXT = "📥 Video Yuklash"

# Telegram callback_data 64 bayt bilan cheklanganligi uchun linklar qisqa token bilan saqlanadi
_PENDING_URLS: dict[str, dict[str, Any]] = {}
_MAX_PENDING = 100


class VideoDownloaderStates(StatesGroup):
    waiting_for_url = State()


def _get_cancel_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🔙 Asosiy Menyu")]],
        resize_keyboard=True,
    )


def _get_intro_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")]]
    )


def _get_format_keyboard(token: str) -> InlineKeyboardMarkup:
    audio_label = "🎵 Audio (MP3)" if find_ffmpeg_location() else "🎵 Audio"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎬 Eng yaxshi sifat (MP4)", callback_data=f"vd_dl:{token}:best")],
            [
                InlineKeyboardButton(text="📹 720p", callback_data=f"vd_dl:{token}:720"),
                InlineKeyboardButton(text="📹 480p", callback_data=f"vd_dl:{token}:480"),
                InlineKeyboardButton(text="📹 360p", callback_data=f"vd_dl:{token}:360"),
            ],
            [InlineKeyboardButton(text=audio_label, callback_data=f"vd_dl:{token}:audio")],
            [InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")],
        ]
    )


def _intro_text() -> str:
    return (
        "📥 <b>Video Yuklash</b>\n\n"
        "Video yoki Shorts/Reels havolasini shu yerga yuboring:\n"
        "• <b>YouTube</b> / Shorts\n"
        "• <b>Instagram</b> (Reels / Post)\n"
        "• <b>TikTok</b>\n"
        "• <b>Facebook</b>, <b>X (Twitter)</b>, <b>Pinterest</b>, <b>Reddit</b> va boshqalar\n\n"
        "ℹ️ <i>Telegram Bot API chegarasi tufayli 50 MB gacha bo'lgan video yoki audio yuklab beriladi. "
        "Uzun videolarda pastroq sifat (480p/360p) yoki Audio ni tanlashingiz mumkin.</i>"
    )


def _store_pending_url(url: str, title: str, platform: str) -> str:
    if len(_PENDING_URLS) >= _MAX_PENDING:
        oldest = next(iter(_PENDING_URLS))
        _PENDING_URLS.pop(oldest, None)
    token = secrets.token_hex(5)
    _PENDING_URLS[token] = {"url": url, "title": title, "platform": platform}
    return token


@router.message(Command("download"))
@router.message(F.text == VIDEO_DOWNLOADER_BUTTON_TEXT)
@router.message(F.text.lower().contains("video yuklash"))
async def open_video_downloader(message: Message, state: FSMContext):
    await state.set_state(VideoDownloaderStates.waiting_for_url)
    await message.answer(_intro_text(), reply_markup=_get_intro_keyboard(), parse_mode="HTML")
    await message.answer(
        "🔗 Video havolasini (link) yuboring:",
        reply_markup=_get_cancel_keyboard(),
    )


@router.callback_query(F.data.in_({"open_video_downloader", "vd_menu"}))
async def open_video_downloader_callback(callback: CallbackQuery, state: FSMContext):
    await state.set_state(VideoDownloaderStates.waiting_for_url)
    try:
        await callback.message.edit_text(_intro_text(), reply_markup=_get_intro_keyboard(), parse_mode="HTML")
    except TelegramAPIError:
        await callback.message.answer(_intro_text(), reply_markup=_get_intro_keyboard(), parse_mode="HTML")
    await callback.message.answer(
        "🔗 Video havolasini (link) yuboring:",
        reply_markup=_get_cancel_keyboard(),
    )
    await callback.answer()


@router.message(VideoDownloaderStates.waiting_for_url, F.text, ~F.text.startswith("/"))
async def handle_video_url(message: Message, state: FSMContext):
    url = extract_first_url(message.text)
    if not url:
        await message.answer(
            "⚠️ Iltimos, to'g'ri havola (<code>https://...</code>) yuboring.",
            parse_mode="HTML",
        )
        return

    status = await message.answer("⏳ <b>Havola tekshirilmoqda...</b>", parse_mode="HTML")
    try:
        info = await asyncio.to_thread(fetch_media_info, url)
    except DownloadError as exc:
        await status.edit_text(f"⚠️ {exc}", parse_mode="HTML")
        return
    except Exception:
        logger.exception("Video havolasini tekshirishda xatolik")
        await status.edit_text("⚠️ Havolani tekshirib bo'lmadi. Qayta urinib ko'ring.")
        return

    token = _store_pending_url(info.url, info.title, info.platform)
    author_line = f"👤 <b>Muallif:</b> {html.escape(info.uploader)}\n" if info.uploader else ""
    text = (
        f"🎬 <b>{html.escape(info.title)}</b>\n\n"
        f"🌐 <b>Platforma:</b> {html.escape(info.platform)}\n"
        f"{author_line}"
        f"⏱ <b>Davomiyligi:</b> {format_duration(info.duration)}\n\n"
        "👇 Yuklash sifatini tanlang:"
    )
    await status.edit_text(text, reply_markup=_get_format_keyboard(token), parse_mode="HTML")


@router.callback_query(F.data.startswith("vd_dl:"))
async def handle_video_download_callback(callback: CallbackQuery):
    parts = callback.data.split(":", 2)
    if len(parts) != 3:
        await callback.answer("Noto'g'ri so'rov.", show_alert=True)
        return

    _, token, mode = parts
    entry = _PENDING_URLS.get(token)
    if not entry:
        await callback.answer("Bu havola muddati tugagan. Linkni qayta yuboring.", show_alert=True)
        return

    if mode not in ("best", "720", "480", "360", "audio"):
        await callback.answer("Noma'lum format.", show_alert=True)
        return

    mode_labels = {
        "best": "Eng yaxshi sifat (MP4)",
        "720": "720p (MP4)",
        "480": "480p (MP4)",
        "360": "360p (MP4)",
        "audio": "Audio",
    }
    await callback.answer("Yuklash boshlandi...")
    status = await callback.message.answer(
        f"⏳ <b>Yuklanmoqda:</b> {mode_labels[mode]}\n<i>Iltimos, biroz kuting...</i>",
        parse_mode="HTML",
    )

    try:
        action = ChatAction.UPLOAD_VOICE if mode == "audio" else ChatAction.UPLOAD_VIDEO
        try:
            await callback.message.bot.send_chat_action(callback.message.chat.id, action)
        except TelegramAPIError:
            pass

        media = await asyncio.to_thread(download_media, entry["url"], mode)
    except VideoTooLargeError as exc:
        await status.edit_text(
            f"⚠️ {exc}",
            reply_markup=_get_format_keyboard(token),
            parse_mode="HTML",
        )
        return
    except DownloadError as exc:
        await status.edit_text(f"⚠️ {exc}", parse_mode="HTML")
        return
    except Exception:
        logger.exception("Video yuklashda kutilmagan xatolik")
        await status.edit_text("⚠️ Yuklab olishda xatolik yuz berdi. Qayta urinib ko'ring.")
        return

    try:
        caption = (
            f"🎬 <b>{html.escape(media.title)}</b>\n"
            f"🌐 {html.escape(entry['platform'])} • 💾 {format_size(media.file_size)}"
        )
        fs_file = FSInputFile(media.file_path, filename=media.file_path.name)

        if media.is_audio:
            await callback.message.answer_audio(
                audio=fs_file,
                caption=caption,
                title=media.title,
                performer=media.uploader or None,
                duration=media.duration or None,
                parse_mode="HTML",
                request_timeout=300,
            )
        else:
            await callback.message.answer_video(
                video=fs_file,
                caption=caption,
                duration=media.duration or None,
                width=media.width,
                height=media.height,
                supports_streaming=True,
                parse_mode="HTML",
                request_timeout=300,
            )

        try:
            await status.delete()
        except TelegramAPIError:
            pass
    except TelegramEntityTooLarge:
        await status.edit_text(
            "⚠️ Fayl Telegram chegarasidan (50 MB) katta.\n"
            "Pastroq sifat (<code>480p</code> / <code>360p</code>) yoki <b>Audio</b> ni tanlang!",
            reply_markup=_get_format_keyboard(token),
            parse_mode="HTML",
        )
    except TelegramAPIError as exc:
        logger.warning(f"Video Telegram'ga yuborishda xatolik: {exc}")
        await status.edit_text("⚠️ Faylni Telegram'ga yuborishda xatolik yuz berdi.")
    finally:
        media.cleanup()
