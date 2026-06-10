"""
Transcribes audio with faster-whisper, producing word-level timestamps.
For Hindi/Devanagari languages, words are transliterated to Hinglish
so captions render correctly with Latin-script fonts.

Output JSON schema:
{
  "language": "hi",
  "duration": 123.4,
  "text": "full transcript text",
  "words": [{"word": "Hello", "start": 0.0, "end": 0.4, "probability": 0.99}, ...]
}
"""

import json
import re
from pathlib import Path

from faster_whisper import WhisperModel

from src.utils.config import cfg
from src.utils.file_manager import data_path
from src.utils.logger import get_logger

log = get_logger(__name__)

_model: WhisperModel | None = None

# Languages that use Devanagari script — transliterate to Hinglish for captions
_DEVANAGARI_LANGS = {"hi", "mr", "ne", "kok", "mai", "bho", "sa"}


def _get_model() -> WhisperModel:
    global _model
    if _model is None:
        c = cfg("whisper")
        log.info(
            f"Loading Whisper model [bold]{c['model_size']}[/bold] "
            f"on [bold]{c['device']}[/bold] ({c['compute_type']})..."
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
    For Hindi/Devanagari audio, word text is converted to Hinglish.
    Saves to data/transcript.json and returns the dict.
    """
    model = _get_model()
    log.info(f"Transcribing [cyan]{audio_path.name}[/cyan]...")

    segments, info = model.transcribe(
        str(audio_path),
        language=language,
        word_timestamps=True,
        vad_filter=True,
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

    # Transliterate Devanagari → Hinglish for caption rendering
    if info.language in _DEVANAGARI_LANGS:
        log.info(
            f"[cyan]Devanagari script detected ({info.language}) — "
            f"converting to Hinglish for captions...[/cyan]"
        )
        words = _transliterate_words(words)
        full_text = " ".join(w["word"] for w in words)
    else:
        full_text = " ".join(full_text_parts)

    transcript = {
        "language": info.language,
        "duration": info.duration,
        "text": full_text,
        "words": words,
    }

    out = data_path("transcript.json")
    out.write_text(json.dumps(transcript, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info(
        f"[green]Transcription done.[/green] "
        f"{len(words)} words → [cyan]{out}[/cyan]"
    )
    return transcript


def _transliterate_words(words: list[dict]) -> list[dict]:
    """Convert Devanagari word text to romanized Hinglish (ITRANS scheme)."""
    try:
        from indic_transliteration import sanscript
        from indic_transliteration.sanscript import transliterate
    except ImportError:
        log.warning(
            "indic-transliteration not installed. "
            "Captions will use Devanagari script (may render as boxes). "
            "Run: pip install indic-transliteration"
        )
        return words

    result = []
    for w in words:
        roman = transliterate(w["word"], sanscript.DEVANAGARI, sanscript.ITRANS)
        roman = _normalize_hinglish(roman)
        if roman.strip():
            result.append({**w, "word": roman})
        else:
            result.append(w)
    return result


def _normalize_hinglish(text: str) -> str:
    """
    Converts raw ITRANS output to readable Hinglish.

    ITRANS conventions handled:
    - A = long aa vowel (medial → 'aa', final → kept as 'a', not dropped)
    - I = long ii vowel → 'i'
    - U = long uu vowel → 'u'
    - M at word end = anusvara → 'n'  (e.g. maiM → main)
    - .N = chandrabindu → 'n'
    - .m = anusvara variant → 'n'
    - .h = visarga → removed
    - trailing inherent schwa = dropped (bahuta → bahut, tuma → tum)
      but NOT when the final 'a' came from an intentional long 'A' vowel
    """
    t = text

    # 1. Nasal markers (before vowel processing)
    t = t.replace('M', 'n')            # anusvara M anywhere → n (hiMdI → hindi)
    t = re.sub(r'\.m\b', 'n', t)
    t = re.sub(r'\.N\b', 'n', t)
    t = re.sub(r'\.h\b', '', t)
    t = re.sub(r'\|+', ' ', t)
    t = re.sub(r'[~{}]', '', t)

    # 2. Long vowel mapping (before lowercase so capitals are still distinct)
    #    Mark intentional final A with sentinel so schwa-dropper skips it
    _SENTINEL = '\x00'
    t = re.sub(r'A(?=\s|$)', _SENTINEL, t)  # final A → sentinel (intentional)
    t = t.replace('A', 'aa')                 # medial A → 'aa' (aaj, yaar, naam)
    t = t.replace('I', 'i')                  # long ii → 'i' (nahin, hindi)
    t = t.replace('U', 'u')                  # long uu → 'u'

    # 3. Lowercase (retroflexes T D N S → t d n s — acceptable in Hinglish)
    t = t.lower()

    # 4. Drop trailing inherent schwa from multi-syllable words
    #    Skip words that end with the sentinel (came from intentional long A)
    words_out = []
    for word in t.split():
        if (len(word) > 3
                and word.endswith('a')
                and not word.endswith('aa')
                and not word.endswith(_SENTINEL)
                and word[-2] not in 'aeiou'):
            word = word[:-1]
        words_out.append(word)
    t = ' '.join(words_out)

    # 5. Restore sentinel → 'a'
    t = t.replace(_SENTINEL, 'a')

    t = re.sub(r'\s+', ' ', t)
    return t.strip()


def load_transcript() -> dict:
    """Load previously saved transcript from disk."""
    p = data_path("transcript.json")
    if not p.exists():
        raise FileNotFoundError("transcript.json not found. Run transcription first.")
    return json.loads(p.read_text(encoding="utf-8"))
