"""
Sends the transcript to an LLM and asks it to identify the most viral/engaging
short-form segments. Returns a validated list of segment dicts.
"""

import json
import re
from pathlib import Path

from src.analysis.llm_clients import get_llm_client, QuotaExhaustedError
from src.utils.config import cfg
from src.utils.file_manager import data_path
from src.utils.logger import get_logger

log = get_logger(__name__)

_PROMPT_TEMPLATE = """\
You are an expert viral content strategist and video editor. \
Your task is to identify the most engaging, shareable, and emotionally resonant \
segments from the following transcript to turn into short-form social media clips.

The transcript includes [MM:SS] timestamp markers at regular intervals so you \
can accurately identify the start and end time of each segment you pick.

RULES:
- Each segment MUST be between {min_dur}s and {max_dur}s long.
- Pick exactly {n} segments (or fewer if the transcript is short).
- Prioritize: strong opinions, surprising facts, emotional peaks, humor, \
  controversy, or clear actionable insight.
- Segments must be self-contained — a viewer who hasn't seen the full video \
  should immediately understand what's happening.
- Use the [MM:SS] markers to determine accurate start and end seconds.
- DO NOT overlap segments.

TRANSCRIPT:
{transcript}

Respond ONLY with a valid JSON array — no markdown, no explanation — in this schema:
[
  {{
    "index": 0,
    "start": 12.5,
    "end": 67.3,
    "title": "Short clip title (in English even if transcript is non-English)",
    "reason": "Why this segment is viral",
    "score": 8.5
  }}
]
where score is 1–10 virality rating and start/end are in seconds.
"""


def pick_segments(transcript: dict) -> list[dict]:
    """
    Calls the configured LLM and returns a list of segment dicts with keys:
    index, start, end, title, reason, score.
    Also saves to data/segments.json.
    """
    c_llm = cfg("llm")

    provider = c_llm["provider"]
    model = c_llm[f"model_{provider}"]
    client = get_llm_client(provider, model)

    words = transcript["words"]
    word_limit = c_llm.get("transcript_word_limit", 4000)
    capped_words = words[:word_limit]
    if len(words) > word_limit:
        log.warning(f"Transcript truncated to {word_limit} words for LLM context.")

    # Build timestamped transcript: insert [MM:SS] marker every 30 words
    # so the LLM can reference accurate start/end times.
    timestamped_text = _build_timestamped_text(capped_words, marker_every=30)

    prompt = _PROMPT_TEMPLATE.format(
        min_dur=c_llm["min_duration"],
        max_dur=c_llm["max_duration"],
        n=c_llm["max_segments"],
        transcript=timestamped_text,
    )

    log.info(f"Sending transcript to [bold]{provider}/{model}[/bold] for segment analysis…")
    try:
        raw = client.generate(prompt)
    except QuotaExhaustedError:
        # Auto-fallback to Groq if Gemini quota is exhausted
        if provider == "gemini":
            groq_model = c_llm.get("model_groq", "llama3-8b-8192")
            log.warning(
                f"[yellow]Gemini quota exhausted — falling back to Groq/{groq_model}[/yellow]"
            )
            fallback = get_llm_client("groq", groq_model)
            raw = fallback.generate(prompt)
        else:
            raise
    log.info("[green]LLM response received.[/green]")

    segments = _parse_segments(raw, transcript["duration"])

    # Enrich with word lists for caption alignment
    for seg in segments:
        seg["words"] = [
            w for w in words
            if w["start"] >= seg["start"] and w["end"] <= seg["end"]
        ]

    out = data_path("segments.json")
    out.write_text(json.dumps(segments, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info(
        f"[green]{len(segments)} segments identified.[/green] → [cyan]{out}[/cyan]"
    )
    return segments


def _build_timestamped_text(words: list[dict], marker_every: int = 30) -> str:
    """
    Joins word text and inserts [MM:SS] timestamp markers every `marker_every` words
    so the LLM knows exactly when each part of the transcript occurs.
    """
    parts: list[str] = []
    for i, w in enumerate(words):
        if i % marker_every == 0:
            t = w["start"]
            mins = int(t // 60)
            secs = int(t % 60)
            parts.append(f"[{mins:02d}:{secs:02d}]")
        parts.append(w["word"])
    return " ".join(parts)


def _parse_segments(raw: str, total_duration: float) -> list[dict]:
    """Extract, validate, and enforce duration rules on the LLM JSON response."""
    c_llm = cfg("llm")
    min_dur = float(c_llm.get("min_duration", 30))
    max_dur = float(c_llm.get("max_duration", 90))

    # Strip markdown code fences if present
    raw = re.sub(r"```(?:json)?", "", raw).strip()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        match = re.search(r"\[.*\]", raw, re.DOTALL)
        if not match:
            raise ValueError(f"LLM returned unparseable response:\n{raw[:500]}")
        data = json.loads(match.group())

    validated = []
    for i, seg in enumerate(data):
        start = float(seg.get("start", 0))
        end = float(seg.get("end", 0))

        if end <= start:
            log.warning(f"Segment {i}: invalid range ({start:.1f}s–{end:.1f}s), skipping.")
            continue

        duration = end - start

        # Reject segments shorter than minimum — LLM didn't follow instructions
        if duration < min_dur:
            log.warning(
                f"Segment {i} '{seg.get('title', '')}': duration {duration:.1f}s < "
                f"min {min_dur}s. Extending end to {start + min_dur:.1f}s."
            )
            end = min(start + min_dur, total_duration)
            duration = end - start

        # Clamp segments that overshoot the video
        if end > total_duration + 5:
            log.warning(f"Segment {i} end ({end:.1f}s) exceeds video duration, clamping.")
            end = total_duration
            duration = end - start

        # Trim segments longer than maximum
        if duration > max_dur:
            end = start + max_dur
            duration = max_dur

        if duration <= 0:
            log.warning(f"Segment {i}: zero duration after clamping, skipping.")
            continue

        validated.append({
            "index": i,
            "start": round(start, 2),
            "end": round(end, 2),
            "duration": round(duration, 2),
            "title": seg.get("title", f"Clip {i+1}"),
            "reason": seg.get("reason", ""),
            "score": float(seg.get("score", 5.0)),
        })

    validated.sort(key=lambda s: s["score"], reverse=True)
    return validated


def load_segments() -> list[dict]:
    p = data_path("segments.json")
    if not p.exists():
        raise FileNotFoundError("segments.json not found. Run segment analysis first.")
    return json.loads(p.read_text(encoding="utf-8"))
