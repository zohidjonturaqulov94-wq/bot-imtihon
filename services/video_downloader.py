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
import os
import re
import shutil
import socket
import tempfile
from typing import Any
from urllib.parse import parse_qs, urlparse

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


def is_youtube_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower().lstrip("www.")
    return any(
        host == d or host.endswith("." + d)
        for d in ("youtube.com", "youtu.be", "m.youtube.com", "music.youtube.com")
    )


def normalize_youtube_url(url: str) -> str:
    """YouTube shorts/youtu.be/m.youtube havolalarini toza watch?v=ID ko'rinishiga keltiradi."""
    if not is_youtube_url(url):
        return url.strip()

    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower().lstrip("www.")
    path = parsed.path or ""
    video_id: str | None = None

    if host == "youtu.be":
        part = path.strip("/").split("/", 1)[0]
        if part:
            video_id = part
    else:
        qs = parse_qs(parsed.query)
        if qs.get("v"):
            video_id = qs["v"][0]
        else:
            m = re.match(r"^/(?:shorts|embed|live|v)/([A-Za-z0-9_-]{6,20})", path)
            if m:
                video_id = m.group(1)

    if video_id and re.fullmatch(r"[A-Za-z0-9_-]{6,20}", video_id):
        return f"https://www.youtube.com/watch?v={video_id}"
    return url.strip()


def _find_cookies_file() -> str | None:
    env_path = (os.getenv("YTDLP_COOKIES_FILE") or "").strip()
    if env_path and Path(env_path).is_file():
        return env_path
    default_path = Path(__file__).resolve().parent.parent / "cookies.txt"
    if default_path.is_file():
        return str(default_path)
    return None


def _build_js_runtimes() -> dict[str, dict[str, Any]]:
    runtimes: dict[str, dict[str, Any]] = {}
    for name in ("deno", "node", "bun"):
        if shutil.which(name):
            runtimes[name] = {}
    return runtimes


def _youtube_attempt_configs() -> list[dict[str, Any]]:
    """YouTube uchun ketma-ket sinab ko'riladigan yt-dlp sozlamalari."""
    return [
        # 1) JS challenge talab qilmaydigan tez mobil/VR klientlar
        {"extractor_args": {"youtube": {"player_client": ["android_vr", "android", "ios"]}}},
        # 2) yt-dlp standart klienti (mavjud JS runtime bilan)
        {},
        # 3) Qo'shimcha zaxira klientlar
        {"extractor_args": {"youtube": {"player_client": ["tv_simply", "tv", "web_safari", "mweb"]}}},
    ]


def extract_first_url(text: str | None) -> str | None:
    if not text:
        return None
    m = _URL_RE.search(text.strip())
    if not m:
        return None
    raw = m.group(0).rstrip(").,;!?]}>\"'")
    return normalize_youtube_url(raw)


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
    raw = str(exc)
    msg = raw.lower()

    if "private video" in msg or ("private" in msg and "video" in msg):
        return "Bu video yopiq (private) — uni yuklab bo'lmaydi."
    if (
        "sign in to confirm" in msg
        or "not a bot" in msg
        or "login required" in msg
        or "cookies" in msg
        or "authentication" in msg
        or "this content isn't available" in msg
    ):
        return (
            "YouTube / sayt bot tekshiruvi yoki login (cookies) so'ramoqda.\n"
            "Birozdan so'ng qayta urining yoki loyiha papkasiga <code>cookies.txt</code> qo'ying."
        )
    if "unsupported url" in msg:
        return "Bu havola qo'llab-quvvatlanmaydi. YouTube, Instagram, TikTok, Facebook, X yoki Pinterest linkini yuboring."
    if "age-restricted" in msg or "confirm your age" in msg or "inappropriate for some users" in msg:
        return "Bu video yosh chekloviga ega (18+)."
    if "geo" in msg or "not available in your country" in msg or "not made this video available in your country" in msg:
        return "Bu video mintaqaviy cheklov tufayli yuklab bo'lmaydi."
    if "live event will begin" in msg or "is live" in msg or "premieres in" in msg:
        return "Jonli efir (live stream) yoki hali boshlanmagan premyerani yuklab bo'lmaydi."
    if "http error 403" in msg or "403: forbidden" in msg:
        return "Server ruxsat bermadi (403 Forbidden). Birozdan so'ng qayta urinib ko'ring."
    if "requested format is not available" in msg or "no video formats found" in msg:
        return "Tanlangan format topilmadi. Pastroq sifatni (480p / 360p) yoki Audio ni tanlab ko'ring."
    if "timed out" in msg or "timeout" in msg:
        return "Tarmoq javob bermadi (timeout). Birozdan so'ng qayta urinib ko'ring."
    if (
        "has been removed" in msg
        or "has been deleted" in msg
        or "does not exist" in msg
        or "account associated with this video has been terminated" in msg
        or re.search(r"\bhttp error 404\b|\b404 not found\b", msg)
    ):
        return "Video haqiqatan ham o'chirilgan yoki topilmadi."
    if "video unavailable" in msg:
        return (
            "YouTube bu videoni hozirgi so'rov orqali bermadi (cheklov, bot himoyasi yoki format xatosi).\n"
            "Boshqa link sinab ko'ring yoki <code>yt-dlp</code> ni yangilang: <code>pip install -U yt-dlp</code>."
        )
    if "unable to extract" in msg or "failed to extract" in msg or "signature" in msg or "js challenge" in msg:
        return "Platforma sahifasi o'zgargan. <code>pip install -U yt-dlp</code> bilan kutubxonani yangilab ko'ring."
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
    }
    ffmpeg_loc = find_ffmpeg_location()
    if ffmpeg_loc:
        opts["ffmpeg_location"] = ffmpeg_loc
    cookies_file = _find_cookies_file()
    if cookies_file:
        opts["cookiefile"] = cookies_file
    js_runtimes = _build_js_runtimes()
    if js_runtimes:
        opts["js_runtimes"] = js_runtimes
    return opts


def _extract_with_fallback(
    url: str,
    base_opts: dict[str, Any],
    download: bool,
) -> dict[str, Any]:
    attempts = _youtube_attempt_configs() if is_youtube_url(url) else [{}]
    last_exc: Exception | None = None

    for idx, extra in enumerate(attempts, start=1):
        opts = dict(base_opts)
        if extra:
            opts.update(extra)
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=download)
            if info:
                return info
        except yt_dlp.utils.DownloadError as exc:
            last_exc = exc
            msg = str(exc).lower()
            logger.warning(f"yt-dlp urinish {idx}/{len(attempts)} muvaffaqiyatsiz ({url}): {exc}")
            # Haqiqatan o'chirilgan yoki yopiq video bo'lsa qayta urinish befoyda
            if any(
                k in msg
                for k in (
                    "has been removed",
                    "has been deleted",
                    "private video",
                    "unsupported url",
                    "live event will begin",
                    "premieres in",
                )
            ):
                break
            continue
        except Exception as exc:
            last_exc = exc
            logger.warning(f"yt-dlp kutilmagan xato {idx}/{len(attempts)} ({url}): {exc}")
            continue

    if last_exc is not None:
        raise last_exc
    raise DownloadError("Video ma'lumotlarini olib bo'lmadi.")


def fetch_media_info(url: str) -> MediaInfo:
    """Video/audio haqida qisqa ma'lumot oladi (yuklab olmasdan)."""
    safe_url = validate_public_url(normalize_youtube_url(url))
    opts = _base_ydl_opts()
    opts["skip_download"] = True

    try:
        info = _extract_with_fallback(safe_url, opts, download=False)
    except DownloadError:
        raise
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
    safe_url = validate_public_url(normalize_youtube_url(url))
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

        info = _extract_with_fallback(safe_url, opts, download=True)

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
