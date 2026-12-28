"""yt-dlp asosidagi universal video/audio yuklovchi xizmat.

Qo'llab-quvvatlanadigan platformalar (yt-dlp qo'llaydiganlar):
YouTube / Shorts, Instagram Reels/Post, TikTok, Facebook, X/Twitter,
Pinterest, Reddit, VK, Vimeo va boshqalar.
"""

from __future__ import annotations

from dataclasses import dataclass
import ipaddress
import logging
from pathlib import Path
import re
import shutil
import socket
import tempfile
from typing import Any
from urllib.parse import urlparse

import yt_dlp

logger = logging.getLogger(__name__)

# Telegram standart Bot API fayl yuklash chegarasi (~50 MB)
MAX_TELEGRAM_UPLOAD_BYTES = 49 * 1024 * 1024

_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)

_PLATFORM_NAMES = (
    (("youtube.com", "youtu.be", "m.youtube.com"), "YouTube"),
    (("instagram.com", "instagr.am"), "Instagram"),
    (("tiktok.com", "vm.tiktok.com", "vt.tiktok.com"), "TikTok"),
    (("facebook.com", "fb.watch", "fb.com"), "Facebook"),
    (("twitter.com", "x.com", "t.co"), "X (Twitter)"),
    (("pinterest.com", "pin.it"), "Pinterest"),
    (("reddit.com", "redd.it"), "Reddit"),
    (("vk.com", "vkvideo.ru"), "VK"),
    (("vimeo.com",), "Vimeo"),
    (("soundcloud.com",), "SoundCloud"),
    (("dailymotion.com", "dai.ly"), "Dailymotion"),
)


class DownloadError(Exception):
    """Foydalanuvchiga ko'rsatish mumkin bo'lgan o'zbekcha xato."""


class VideoTooLargeError(DownloadError):
    """Fayl Telegram 50 MB chegarasidan katta."""


@dataclass
class MediaInfo:
    url: str
    title: str
    uploader: str
    duration: int
    platform: str
    thumbnail: str | None = None
    is_live: bool = False


@dataclass
class DownloadedMedia:
    file_path: Path
    temp_dir: tempfile.TemporaryDirectory[str]
    title: str
    uploader: str
    duration: int
    width: int | None
    height: int | None
    is_audio: bool
    file_size: int

    def cleanup(self) -> None:
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass


def find_ffmpeg_location() -> str | None:
    """Tizimdagi yoki imageio-ffmpeg paketidagi ffmpeg yo'lini topadi."""
    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        return sys_ffmpeg
    try:
        import imageio_ffmpeg  # type: ignore

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).is_file():
            return exe
    except Exception:
        pass
    return None


def extract_first_url(text: str | None) -> str | None:
    if not text:
        return None
    m = _URL_RE.search(text.strip())
    if not m:
        return None
    return m.group(0).rstrip(").,;!?")


def detect_platform(url: str) -> str:
    host = (urlparse(url).hostname or "").lower().lstrip("www.")
    for domains, label in _PLATFORM_NAMES:
        if any(host == d or host.endswith("." + d) for d in domains):
            return label
    return host or "Video"


def validate_public_url(url: str) -> str:
    """Faqat xavfsiz tashqi http/https havolalarga ruxsat beradi (SSRF himoya)."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise DownloadError("Noto'g'ri havola. Iltimos, <code>https://...</code> bilan boshlanuvchi link yuboring.")

    host = parsed.hostname.lower()
    if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        raise DownloadError("Bu havolani yuklab bo'lmaydi.")

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise DownloadError("Ichki/lokal manzildan yuklab bo'lmaydi.")
    except ValueError:
        # Domain name — check resolved IP best-effort
        try:
            infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
            for info in infos:
                ip = ipaddress.ip_address(info[4][0])
                if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                    raise DownloadError("Ichki/lokal manzildan yuklab bo'lmaydi.")
        except socket.gaierror:
            pass

    return url.strip()


def format_duration(seconds: int | float | None) -> str:
    if not seconds or seconds <= 0:
        return "—"
    total = int(seconds)
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs:
        return f"{hrs}:{mins:02d}:{secs:02d}"
    return f"{mins}:{secs:02d}"


def format_size(size_bytes: int) -> str:
    mb = size_bytes / (1024 * 1024)
    return f"{mb:.1f} MB"


def _humanize_ytdlp_error(exc: Exception) -> str:
    msg = str(exc).lower()
    if "private" in msg:
        return "Bu video yopiq (private) — uni yuklab bo'lmaydi."
    if "login" in msg or "sign in" in msg or "cookies" in msg or "authentication" in msg:
        return "Bu sayt kirish (login/cookies) talab qilmoqda, shu sababli yuklab bo'lmadi."
    if "unsupported url" in msg:
        return "Bu havola qo'llab-quvvatlanmaydi. YouTube, Instagram, TikTok, Facebook, X yoki Pinterest linkini yuboring."
    if "unavailable" in msg or "removed" in msg or "deleted" in msg or "404" in msg:
        return "Video topilmadi yoki o'chirilgan."
    if "geo" in msg or "country" in msg or "not available in your" in msg:
        return "Bu video mintaqaviy cheklov tufayli yuklab bo'lmadi."
    if "timed out" in msg or "timeout" in msg:
        return "Tarmoq javob bermadi (timeout). Birozdan so'ng qayta urinib ko'ring."
    if "live" in msg:
        return "Jonli efir (live stream) videolarini yuklab bo'lmaydi."
    if "age" in msg:
        return "Bu video yosh chekloviga ega (18+)."
    return "Videoni yuklab bo'lmadi. Havolani tekshirib qayta urinib ko'ring."


def _base_ydl_opts() -> dict[str, Any]:
    opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 25,
        "retries": 2,
        "fragment_retries": 2,
        "geo_bypass": True,
        "concurrent_fragment_downloads": 3,
        "http_headers": {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            )
        },
    }
    ffmpeg_loc = find_ffmpeg_location()
    if ffmpeg_loc:
        opts["ffmpeg_location"] = ffmpeg_loc
    return opts


def fetch_media_info(url: str) -> MediaInfo:
    """Video/audio haqida qisqa ma'lumot oladi (yuklab olmasdan)."""
    safe_url = validate_public_url(url)
    opts = _base_ydl_opts()
    opts["skip_download"] = True

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(safe_url, download=False)
    except yt_dlp.utils.DownloadError as exc:
        raise DownloadError(_humanize_ytdlp_error(exc)) from exc
    except Exception as exc:
        logger.warning(f"fetch_media_info xatolik ({safe_url}): {exc}")
        raise DownloadError(_humanize_ytdlp_error(exc)) from exc

    if not info:
        raise DownloadError("Video ma'lumotlarini olib bo'lmadi.")

    # If extractor returned a playlist-like wrapper, grab the first entry
    if info.get("_type") == "playlist" and info.get("entries"):
        first = next((e for e in info["entries"] if e), None)
        if first:
            info = first

    title = (info.get("title") or "Video").strip()
    uploader = (info.get("uploader") or info.get("channel") or info.get("creator") or "").strip()
    duration = int(info.get("duration") or 0)
    is_live = bool(info.get("is_live"))
    if is_live:
        raise DownloadError("Jonli efir (live stream) videolarini yuklab bo'lmaydi.")

    return MediaInfo(
        url=safe_url,
        title=title[:180],
        uploader=uploader[:100],
        duration=duration,
        platform=detect_platform(safe_url),
        thumbnail=info.get("thumbnail"),
        is_live=is_live,
    )


def _select_format_string(mode: str, has_ffmpeg: bool) -> str:
    if mode == "audio":
        return "bestaudio[ext=m4a]/bestaudio/best"

    if mode in ("720", "480", "360"):
        h = mode
        if has_ffmpeg:
            return (
                f"bestvideo[height<={h}][ext=mp4]+bestaudio[ext=m4a]/"
                f"bestvideo[height<={h}]+bestaudio/"
                f"best[height<={h}][ext=mp4]/best[height<={h}]/best"
            )
        return f"best[height<={h}][ext=mp4]/best[height<={h}]/best[ext=mp4]/best"

    # mode == "best" (prefer <50MB MP4 so Telegram accepts it directly)
    if has_ffmpeg:
        return (
            "bestvideo[ext=mp4][filesize<45M]+bestaudio[ext=m4a][filesize<10M]/"
            "best[ext=mp4][filesize<48M]/"
            "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/"
            "best[height<=720][ext=mp4]/"
            "best[ext=mp4]/best"
        )
    return (
        "best[ext=mp4][filesize<48M]/"
        "best[height<=720][ext=mp4]/"
        "best[ext=mp4]/best"
    )


def download_media(url: str, mode: str = "best") -> DownloadedMedia:
    """Video yoki audioni vaqtinchalik papkaga yuklab qaytaradi."""
    safe_url = validate_public_url(url)
    has_ffmpeg = bool(find_ffmpeg_location())
    temp_dir = tempfile.TemporaryDirectory(prefix="bot_vd_")

    try:
        opts = _base_ydl_opts()
        opts["outtmpl"] = str(Path(temp_dir.name) / "%(id)s.%(ext)s")
        opts["format"] = _select_format_string(mode, has_ffmpeg)
        opts["max_filesize"] = MAX_TELEGRAM_UPLOAD_BYTES

        if mode == "audio":
            if has_ffmpeg:
                opts["postprocessors"] = [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": "192",
                    }
                ]
        else:
            if has_ffmpeg:
                opts["merge_output_format"] = "mp4"

        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(safe_url, download=True)

        if not info:
            raise DownloadError("Faylni yuklab bo'lmadi.")

        if info.get("_type") == "playlist" and info.get("entries"):
            info = next((e for e in info["entries"] if e), info)

        # Find the resulting file inside temp_dir
        candidates = [
            p
            for p in Path(temp_dir.name).iterdir()
            if p.is_file() and not p.name.endswith((".part", ".ytdl", ".temp"))
        ]
        if not candidates:
            raise VideoTooLargeError(
                "Fayl Telegram chegarasidan (50 MB) katta bo'lishi mumkin.\n"
                "Past sifatni (480p / 360p) yoki <b>Audio</b> ni tanlab ko'ring!"
            )

        # Prefer mp3 for audio or mp4 for video if multiple files exist
        if mode == "audio":
            preferred = [p for p in candidates if p.suffix.lower() in (".mp3", ".m4a", ".ogg", ".opus")]
        else:
            preferred = [p for p in candidates if p.suffix.lower() == ".mp4"]
        file_path = max(preferred or candidates, key=lambda p: p.stat().st_size)

        file_size = file_path.stat().st_size
        if file_size > MAX_TELEGRAM_UPLOAD_BYTES:
            raise VideoTooLargeError(
                f"Yuklangan fayl hajmi <b>{format_size(file_size)}</b> — Telegram Bot API chegarasi 50 MB.\n"
                "Iltimos, pastroq sifat (<code>480p</code> / <code>360p</code>) yoki <b>Audio</b> ni tanlang!"
            )

        return DownloadedMedia(
            file_path=file_path,
            temp_dir=temp_dir,
            title=(info.get("title") or "Video").strip()[:180],
            uploader=(info.get("uploader") or info.get("channel") or "").strip()[:100],
            duration=int(info.get("duration") or 0),
            width=info.get("width") if isinstance(info.get("width"), int) else None,
            height=info.get("height") if isinstance(info.get("height"), int) else None,
            is_audio=(mode == "audio"),
            file_size=file_size,
        )
    except DownloadError:
        temp_dir.cleanup()
        raise
    except yt_dlp.utils.DownloadError as exc:
        temp_dir.cleanup()
        msg = str(exc).lower()
        if "larger than max-filesize" in msg or "file is larger" in msg:
            raise VideoTooLargeError(
                "Bu sifatdagi video 50 MB dan katta.\n"
                "Iltimos, pastroq sifat (<code>480p</code> / <code>360p</code>) yoki <b>Audio</b> ni tanlang!"
            ) from exc
        raise DownloadError(_humanize_ytdlp_error(exc)) from exc
    except Exception as exc:
        temp_dir.cleanup()
        logger.exception(f"download_media kutilmagan xatolik ({safe_url}, {mode})")
        raise DownloadError(_humanize_ytdlp_error(exc)) from exc
