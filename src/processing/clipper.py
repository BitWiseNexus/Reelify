"""
Extracts a time-range clip from a video using FFmpeg (stream copy = lossless fast).
"""

import subprocess
from pathlib import Path

from src.utils.file_manager import temp_path
from src.utils.logger import get_logger

log = get_logger(__name__)


def extract_clip(video_path: Path, start: float, end: float, index: int) -> Path:
    """
    Cuts video_path from start to end seconds.
    Returns path to the extracted clip (temp/clip_{index}.mp4).
    Uses stream-copy for speed; re-encode only if needed for seeking accuracy.
    """
    out = temp_path(f"clip_{index}.mp4")
    duration = end - start

    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start),
        "-i", str(video_path),
        "-t", str(duration),
        "-c:v", "libx264",   # re-encode for frame-accurate cut
        "-c:a", "aac",
        "-preset", "ultrafast",
        "-crf", "18",
        "-avoid_negative_ts", "make_zero",
        str(out),
    ]

    log.info(f"Extracting clip {index}: [{start:.1f}s → {end:.1f}s]")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg clip extraction failed:\n{result.stderr[-1000:]}")

    log.info(f"[green]Clip {index} extracted[/green] → [cyan]{out.name}[/cyan]")
    return out
