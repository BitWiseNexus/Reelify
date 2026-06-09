"""
Transcribes audio with faster-whisper, producing word-level timestamps.
Output JSON schema:
{
  "text": "full transcript",
  "words": [{"word": "Hello", "start": 0.0, "end": 0.4, "probability": 0.99}, ...]
}
"""

import json
from pathlib import Path

from faster_whisper import WhisperModel

from src.utils.config import cfg
from src.utils.file_manager import data_path
from src.utils.logger import get_logger

log = get_logger(__name__)

_model: WhisperModel | None = None


def _get_model() -> WhisperModel:
    global _model
    if _model is None:
        c = cfg("whisper")
        log.info(
            f"Loading Whisper model [bold]{c['model_size']}[/bold] "
            f"on [bold]{c['device']}[/bold] ({c['compute_type']})…"
        )
        _model = WhisperModel(
            c["model_size"],
            device=c["device"],
            compute_type=c["compute_type"],
        )
        log.info("[green]Whisper model loaded.[/green]")
    return _model


def transcribe(audio_path: Path, language: str | None = None) -> dict:
    """
    Transcribes audio_path and returns the transcript dict.
    Saves to data/transcript.json and returns the dict.
    """
    model = _get_model()
    log.info(f"Transcribing [cyan]{audio_path.name}[/cyan]…")

    segments, info = model.transcribe(
        str(audio_path),
        language=language,
        word_timestamps=True,
        vad_filter=True,            # skip silence
        vad_parameters={"min_silence_duration_ms": 500},
    )

    log.info(
        f"Detected language: [bold]{info.language}[/bold] "
        f"(prob={info.language_probability:.2f})"
    )

    words: list[dict] = []
    full_text_parts: list[str] = []

    for segment in segments:
        full_text_parts.append(segment.text.strip())
        if segment.words:
            for w in segment.words:
                words.append({
                    "word": w.word.strip(),
                    "start": round(w.start, 3),
                    "end": round(w.end, 3),
                    "probability": round(w.probability, 4),
                })

    transcript = {
        "language": info.language,
        "duration": info.duration,
        "text": " ".join(full_text_parts),
        "words": words,
    }

    out = data_path("transcript.json")
    out.write_text(json.dumps(transcript, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info(
        f"[green]Transcription done.[/green] "
        f"{len(words)} words → [cyan]{out}[/cyan]"
    )
    return transcript


def load_transcript() -> dict:
    """Load previously saved transcript from disk."""
    p = data_path("transcript.json")
    if not p.exists():
        raise FileNotFoundError("transcript.json not found. Run transcription first.")
    return json.loads(p.read_text(encoding="utf-8"))
