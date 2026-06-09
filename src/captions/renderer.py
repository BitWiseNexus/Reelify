"""
Animated word-level caption renderer using MoviePy.

Strategy:
- Group words into small chunks (N words each).
- For each chunk, highlight the "current" word in accent color.
- Overlay each chunk as a TextClip at the appropriate timestamp.
- Composite all clips onto the cropped video.
"""

import os
import sys
from pathlib import Path

from moviepy import (
    VideoFileClip,
    CompositeVideoClip,
    TextClip,
)

from src.utils.config import cfg
from src.utils.file_manager import output_path
from src.utils.logger import get_logger

log = get_logger(__name__)

# System font search paths per platform
_FONT_SEARCH_DIRS: list[Path] = []
if sys.platform == "win32":
    _FONT_SEARCH_DIRS = [
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
    ]
elif sys.platform == "darwin":
    _FONT_SEARCH_DIRS = [
        Path("/Library/Fonts"),
        Path("/System/Library/Fonts"),
        Path.home() / "Library/Fonts",
    ]
else:
    _FONT_SEARCH_DIRS = [
        Path("/usr/share/fonts"),
        Path("/usr/local/share/fonts"),
        Path.home() / ".fonts",
    ]


def resolve_font(name: str) -> str:
    """
    Resolves a font name to an absolute .ttf/.otf path.
    If `name` is already a valid path, return it as-is.
    Otherwise, search system font directories for a matching file.
    Falls back to the first .ttf found in search dirs.
    """
    # Already an absolute path
    p = Path(name)
    if p.is_absolute() and p.exists():
        return str(p)

    # Common name → filename mappings for convenience
    _aliases = {
        "arial": "arial.ttf",
        "arial-bold": "arialbd.ttf",
        "arialbd": "arialbd.ttf",
        "impact": "impact.ttf",
        "helvetica": "Helvetica.ttf",
    }
    filename = _aliases.get(name.lower(), name if name.endswith((".ttf", ".otf")) else name + ".ttf")

    for directory in _FONT_SEARCH_DIRS:
        candidate = directory / filename
        if candidate.exists():
            return str(candidate)
        # Case-insensitive fallback
        if directory.exists():
            for f in directory.iterdir():
                if f.name.lower() == filename.lower():
                    return str(f)

    # Last resort: any .ttf in the first existing search dir
    for directory in _FONT_SEARCH_DIRS:
        if directory.exists():
            for f in directory.glob("*.ttf"):
                log.warning(f"Font '{name}' not found; falling back to {f.name}")
                return str(f)

    raise FileNotFoundError(
        f"Font '{name}' could not be resolved. "
        f"Set captions.font in config.yaml to a full .ttf path."
    )


def render_captions(cropped_path: Path, segment: dict, index: int) -> Path:
    """
    Overlays word-level captions on cropped_path.
    segment must have a "words" list with {word, start, end} entries
    where times are relative to the original video.
    Returns path to final reel mp4 in output/.
    """
    c = cfg("captions")
    c_out = cfg("output")

    # Resolve font name → absolute system path once
    font_path = resolve_font(c["font"])
    log.info(f"Using font: [dim]{font_path}[/dim]")

    seg_start = segment["start"]
    words = segment.get("words", [])

    # Convert absolute timestamps → relative to clip start
    rel_words = [
        {
            "word": w["word"],
            "start": round(w["start"] - seg_start, 3),
            "end": round(w["end"] - seg_start, 3),
        }
        for w in words
        if w["word"].strip()
    ]

    log.info(
        f"Rendering captions for clip {index} "
        f"({len(rel_words)} words)…"
    )

    video = VideoFileClip(str(cropped_path))
    clip_duration = video.duration

    caption_clips = _build_caption_clips(rel_words, clip_duration, c, c_out, font_path)

    if caption_clips:
        final = CompositeVideoClip([video] + caption_clips)
    else:
        log.warning(f"No caption clips generated for segment {index}.")
        final = video

    out = output_path(f"reel_{index}.mp4")
    log.info(f"Writing final reel → [cyan]{out.name}[/cyan]")
    final.write_videofile(
        str(out),
        codec=c_out["video_codec"],
        audio_codec=c_out["audio_codec"],
        fps=c_out["fps"],
        preset="fast",
        logger=None,   # suppress moviepy progress bar (we use Rich)
    )

    video.close()
    final.close()

    log.info(f"[green]Reel {index} complete[/green] → [cyan]{out}[/cyan]")
    return out


def _build_caption_clips(
    words: list[dict],
    clip_duration: float,
    c: dict,
    c_out: dict,
    font_path: str,
) -> list:
    """
    Returns a list of positioned TextClip objects to composite onto the video.
    Groups words in chunks of `words_per_group`; within each chunk every word
    is highlighted in sequence for its individual timestamp window.
    """
    n = c["words_per_group"]
    frame_w = c_out["width"]
    frame_h = c_out["height"]
    y_pos = int(frame_h * c["position_y_ratio"])

    clips = []
    groups = _chunk_words(words, n)

    for group in groups:
        group_start = group[0]["start"]
        group_end = group[-1]["end"]

        if group_end > clip_duration:
            group_end = clip_duration
        if group_start >= clip_duration:
            break

        for active_idx, active_word in enumerate(group):
            word_start = active_word["start"]
            word_end = active_word["end"]

            if word_end > clip_duration:
                word_end = clip_duration
            if word_start >= clip_duration:
                break

            # Render full group in white, then overlay the active word in gold.
            # MoviePy TextClip doesn't support inline per-word color markup,
            # so we composite two clips: one white background line + one gold active word.
            duration = word_end - word_start
            if duration <= 0:
                continue

            # Full group text in white (background layer)
            bg_text = " ".join(w["word"].upper() for w in group)
            txt_bg = _make_text_clip(
                bg_text,
                font_path,
                c["font_size"],
                c["text_color"],
                c["stroke_color"],
                c["stroke_width"],
                duration,
                frame_w,
            ).with_start(word_start).with_position(("center", y_pos))

            # Active word only in highlight color (overlay layer)
            txt_fg = _make_text_clip(
                active_word["word"].upper(),
                font_path,
                c["font_size"],
                c["highlight_color"],
                c["stroke_color"],
                c["stroke_width"],
                duration,
                frame_w,
            )
            fg_x = _word_x_offset(group, active_idx, c["font_size"], frame_w)
            txt_fg = txt_fg.with_start(word_start).with_position((fg_x, y_pos))

            clips.extend([txt_bg, txt_fg])

    return clips


def _make_text_clip(
    text: str,
    font_path: str,
    font_size: int,
    color: str,
    stroke_color: str,
    stroke_width: int,
    duration: float,
    frame_w: int,
) -> TextClip:
    return TextClip(
        text=text,
        font=font_path,
        font_size=font_size,
        color=color,
        stroke_color=stroke_color,
        stroke_width=stroke_width,
        method="caption",
        size=(frame_w - 80, None),
        text_align="center",
        duration=duration,
    )


def _word_x_offset(
    group: list[dict],
    active_idx: int,
    font_size: int,
    frame_w: int,
) -> int | str:
    """
    Approximates horizontal center of the active word within the group line.
    Falls back to "center" if approximation is rough.
    Because MoviePy TextClip width is hard to compute without rendering,
    we use a character-width estimate.
    """
    char_w = font_size * 0.55  # rough average for uppercase letters
    words_before = [g["word"] for g in group[:active_idx]]
    prefix_len = sum(len(w) + 1 for w in words_before)  # +1 for space
    full_len = sum(len(g["word"]) + 1 for g in group) - 1

    # Center of full text line
    line_x = (frame_w - full_len * char_w) / 2
    word_x = line_x + prefix_len * char_w
    # Center the active word clip on word_x
    return int(word_x)


def _chunk_words(words: list[dict], n: int) -> list[list[dict]]:
    """Split word list into groups of n."""
    return [words[i : i + n] for i in range(0, len(words), n)]
