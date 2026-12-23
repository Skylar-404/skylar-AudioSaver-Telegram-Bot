import os
import re
import shutil
import tempfile
from pathlib import Path
import yt_dlp


_BASE_OPTS = {
    "socket_timeout": 30,
    "retries": 5,
    "force_ipv4": True,
    "noplaylist": True,
    "quiet": True,
    "no_warnings": True,
}

_COOKIES_FILE = Path(__file__).parent / "cookies.txt"
if _COOKIES_FILE.exists():
    _BASE_OPTS["cookiefile"] = str(_COOKIES_FILE)


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _make_tempdir() -> str:
    return tempfile.mkdtemp(prefix="ytdl_")


def _safe_filename(name: str, fallback: str = "download") -> str:
    name = re.sub(r'[\\/*?:"<>|]', "", name).strip()[:80]
    return name or fallback


def _find_file(tmpdir: str) -> Path:
    files = list(Path(tmpdir).glob("*.*"))
    if not files:
        raise FileNotFoundError("No output file found.")
    return files[0]


# ─── Video Download ───────────────────────────────────────────────────────────

def download_video(url: str) -> Path:
    tmpdir = _make_tempdir()
    output_template = os.path.join(tmpdir, "%(title).80s.%(ext)s")

    ydl_opts = {
        "format": (
            "bv*[ext=mp4][vcodec^=avc1][height<=720][filesize<48M]+ba[ext=m4a]/"
            "b[ext=mp4][height<=720][filesize<48M]/"
            "bv*[height<=720]+ba/b[height<=720]/b"
        ),
        "outtmpl": output_template,
        "merge_output_format": "mp4",
        "recode_video": "mp4",
        **_BASE_OPTS,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        file_path = _find_file(tmpdir)

        safe_name = _safe_filename(file_path.stem, fallback="video") + ".mp4"
        safe_path = file_path.with_name(safe_name)
        if safe_path != file_path:
            file_path.rename(safe_path)

        return safe_path

    except Exception as e:
        shutil.rmtree(tmpdir, ignore_errors=True)
        raise RuntimeError(f"Video download failed: {e}")


# ─── Audio Download ───────────────────────────────────────────────────────────

def download_audio(url: str) -> Path:
    tmpdir = _make_tempdir()
    output_template = os.path.join(tmpdir, "%(title).80s.%(ext)s")

    ydl_opts = {
        "format": "bestaudio/best",
        "outtmpl": output_template,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ],
        **_BASE_OPTS,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        file_path = _find_file(tmpdir)

        safe_name = _safe_filename(file_path.stem, fallback="audio") + ".mp3"
        safe_path = file_path.with_name(safe_name)
        if safe_path != file_path:
            file_path.rename(safe_path)

        return safe_path

    except Exception as e:
        shutil.rmtree(tmpdir, ignore_errors=True)
        raise RuntimeError(f"Audio download failed: {e}")


# ─── Metadata ─────────────────────────────────────────────────────────────────

def get_video_info(url: str) -> dict:
    ydl_opts = {
        "skip_download": True,
        **_BASE_OPTS,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

        return {
            "title": info.get("title", "Unknown"),
            "duration": info.get("duration", 0),
            "uploader": info.get("uploader", "Unknown"),
        }

    except Exception as e:
        raise RuntimeError(f"Failed to fetch video info: {e}")
