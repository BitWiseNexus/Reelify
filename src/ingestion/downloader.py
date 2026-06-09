"""
Downloads video and audio from a YouTube URL using yt-dlp.
Audio is downloaded separately (faster for Whisper ingestion).
"""

import subprocess
from pathlib import Path

from src.utils.file_manager import temp_path
from src.utils.logger import get_logger

log = get_logger(__name__)


def download(url: str) -> tuple[Path, Path]:
    """
    Returns (video_path, audio_path).
    Video: best mp4 up to 1080p.
    Audio: best m4a/mp3 for Whisper.
    """
    video_out = temp_path("raw_video.mp4")
    audio_out = temp_path("raw_audio.m4a")

    _download_video(url, video_out)
    _download_audio(url, audio_out)

    return video_out, audio_out


def _download_video(url: str, out: Path) -> None:
    log.info(f"Downloading video → [cyan]{out.name}[/cyan]")
    cmd = [
        "yt-dlp",
        "--format", "bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "--merge-output-format", "mp4",
        "--output", str(out),
        "--no-playlist",
        "--quiet",
        "--progress",
        url,
    ]
    _run(cmd, "video download")
    log.info("[green]Video download complete.[/green]")


def _download_audio(url: str, out: Path) -> None:
    log.info(f"Downloading audio → [cyan]{out.name}[/cyan]")
    cmd = [
        "yt-dlp",
        "--format", "bestaudio[ext=m4a]/bestaudio",
        "--extract-audio",
        "--audio-format", "m4a",
        "--output", str(out),
        "--no-playlist",
        "--quiet",
        "--progress",
        url,
    ]
    _run(cmd, "audio download")
    log.info("[green]Audio download complete.[/green]")


def _run(cmd: list[str], label: str) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"yt-dlp {label} failed:\n{result.stderr}")


def get_video_metadata(url: str) -> dict:
    """Returns title, duration, uploader from yt-dlp JSON dump."""
    import json
    cmd = ["yt-dlp", "--dump-json", "--no-playlist", url]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Metadata fetch failed:\n{result.stderr}")
    data = json.loads(result.stdout)
    return {
        "title": data.get("title", "unknown"),
        "duration": data.get("duration", 0),
        "uploader": data.get("uploader", "unknown"),
        "view_count": data.get("view_count", 0),
    }
