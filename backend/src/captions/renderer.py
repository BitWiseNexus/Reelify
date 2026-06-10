"""
Animated word-level caption renderer.

Uses Pillow for pixel-accurate text layout instead of MoviePy TextClip,
which only supports estimated character widths and can't align the gold
highlight word correctly. Each caption frame is a transparent RGBA image
composited onto the video via MoviePy ImageClip.
"""

import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy import VideoFileClip, CompositeVideoClip, ImageClip

from src.utils.config import cfg
from src.utils.file_manager import output_path
from src.utils.logger import get_logger

log = get_logger(__name__)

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
    Falls back to Arial Bold, then any available .ttf.
    """
    p = Path(name)
    if p.is_absolute() and p.exists():
        return str(p)

    _aliases = {
        "arial": "arialbd.ttf",        # use bold by default for captions
        "arial-bold": "arialbd.ttf",
        "arialbd": "arialbd.ttf",
        "impact": "impact.ttf",
        "helvetica": "Helvetica.ttf",
    }
    filename = _aliases.get(
        name.lower(),
        name if name.lower().endswith((".ttf", ".otf")) else name + ".ttf"
    )

    for directory in _FONT_SEARCH_DIRS:
        candidate = directory / filename
        if candidate.exists():
            return str(candidate)
        if directory.exists():
            for f in directory.iterdir():
                if f.name.lower() == filename.lower():
                    return str(f)

    # Fallback: Arial Bold, then any ttf
    for fallback in ("arialbd.ttf", "arial.ttf"):
        for directory in _FONT_SEARCH_DIRS:
            candidate = directory / fallback
            if candidate.exists():
                log.warning(f"Font '{name}' not found; using {fallback}")
                return str(candidate)

    for directory in _FONT_SEARCH_DIRS:
        if directory.exists():
            for f in directory.glob("*.ttf"):
                log.warning(f"Font '{name}' not found; falling back to {f.name}")
                return str(f)

    raise FileNotFoundError(
        f"Font '{name}' could not be resolved. "
        "Set captions.font in config.yaml to a full .ttf path."
    )


def render_captions(cropped_path: Path, segment: dict, index: int) -> Path:
    """
    Overlays animated word-level captions on cropped_path.
    Returns path to the final reel mp4 in output/.
    """
    c = cfg("captions")
    c_out = cfg("output")

    font_path = resolve_font(c["font"])
    log.info(f"Using font: [dim]{font_path}[/dim]")

    # Load PIL font once — used for all caption frames
    pil_font = ImageFont.truetype(font_path, c["font_size"])

    seg_start = segment["start"]
    words = segment.get("words", [])

    # Convert absolute timestamps to clip-relative
    rel_words = [
        {
            "word": w["word"],
            "start": round(w["start"] - seg_start, 3),
            "end": round(w["end"] - seg_start, 3),
        }
        for w in words
        if w["word"].strip()
    ]

    log.info(f"Rendering captions for clip {index} ({len(rel_words)} words)...")

    video = VideoFileClip(str(cropped_path))
    clip_duration = video.duration

    caption_clips = _build_caption_clips(rel_words, clip_duration, c, c_out, pil_font)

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
        logger=None,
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
    pil_font: ImageFont.FreeTypeFont,
) -> list:
    """
    Builds one ImageClip per word-activation window.
    Each clip is a transparent RGBA frame with the active word in gold
    and the rest of the group in white — rendered at exact pixel positions.
    """
    n = c["words_per_group"]
    frame_w = c_out["width"]
    frame_h = c_out["height"]
    y_pos = int(frame_h * c["position_y_ratio"])

    clips = []
    groups = _chunk_words(words, n)

    for group in groups:
        group_start = group[0]["start"]
        if group_start >= clip_duration:
            break

        for active_idx, active_word in enumerate(group):
            word_start = active_word["start"]
            word_end = min(active_word["end"], clip_duration)

            if word_start >= clip_duration:
                break

            duration = word_end - word_start
            if duration <= 0:
                continue

            # Build RGBA caption image with Pillow
            frame_arr = _make_caption_frame(
                group,
                active_idx,
                pil_font,
                c["text_color"],
                c["highlight_color"],
                c["stroke_color"],
                int(c["stroke_width"]),
                frame_w,
            )

            # Split RGBA → RGB clip + float mask for MoviePy compositing
            rgb = frame_arr[:, :, :3]
            alpha = frame_arr[:, :, 3].astype(float) / 255.0

            cap = ImageClip(rgb, duration=duration)
            mask = ImageClip(alpha, duration=duration, is_mask=True)
            cap = (
                cap.with_mask(mask)
                .with_start(word_start)
                .with_position((0, y_pos))
            )
            clips.append(cap)

    return clips


def _make_caption_frame(
    group: list[dict],
    active_idx: int,
    font: ImageFont.FreeTypeFont,
    text_color: str,
    highlight_color: str,
    stroke_color: str,
    stroke_width: int,
    frame_w: int,
) -> np.ndarray:
    """
    Renders a word group as a transparent RGBA numpy array.
    Active word is drawn in highlight_color; others in text_color.
    Uses Pillow's built-in stroke rendering for precise outlines.
    """
    words_text = [w["word"].upper() for w in group]

    # Measure each word's pixel width (with stroke expansion)
    space_w = _measure_w(" ", font, stroke_width)
    word_widths = [_measure_w(w, font, stroke_width) for w in words_text]
    total_w = sum(word_widths) + space_w * max(0, len(words_text) - 1)

    # Image height: font metrics + stroke + vertical padding
    ascent, descent = font.getmetrics()
    img_h = ascent + descent + stroke_width * 2 + 20

    # Full-width transparent canvas so MoviePy doesn't shift it
    img = Image.new("RGBA", (frame_w, img_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Center the word group horizontally
    x = max(40, (frame_w - total_w) // 2)
    y = stroke_width + 10

    stroke_c = _hex_rgba(stroke_color)

    for i, (word, w) in enumerate(zip(words_text, word_widths)):
        fill_c = _hex_rgba(highlight_color if i == active_idx else text_color)
        draw.text(
            (x, y),
            word,
            font=font,
            fill=fill_c,
            stroke_width=stroke_width,
            stroke_fill=stroke_c,
        )
        x += w + space_w

    return np.array(img)


def _measure_w(text: str, font: ImageFont.FreeTypeFont, stroke_width: int = 0) -> int:
    """Returns the pixel width of text including stroke expansion."""
    bbox = font.getbbox(text, stroke_width=stroke_width)
    return bbox[2] - bbox[0]


def _hex_rgba(hex_color: str, alpha: int = 255) -> tuple:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4)) + (alpha,)


def _chunk_words(words: list[dict], n: int) -> list[list[dict]]:
    return [words[i: i + n] for i in range(0, len(words), n)]
