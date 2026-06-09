"""
FastAPI server for Reelify — wraps the existing src/ pipeline with SSE streaming.

Start: uvicorn server:app --reload --port 8000
"""

import json
import logging
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Generator

import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

# ── Bootstrap ─────────────────────────────────────────────────────────────────
_BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(_BASE))

# Load .env before any src imports
from dotenv import load_dotenv
load_dotenv(_BASE / ".env")

# ── App setup ─────────────────────────────────────────────────────────────────
app = FastAPI(title="Reelify API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_executor = ThreadPoolExecutor(max_workers=2)
_jobs: dict[str, "Job"] = {}

# ── Job model ─────────────────────────────────────────────────────────────────

class Job:
    def __init__(self, job_id: str):
        self.id = job_id
        self.q: queue.Queue = queue.Queue()
        self.segments: list[dict] = []
        self.reels: list[dict] = []
        self.done = False


# ── SSE log bridge ────────────────────────────────────────────────────────────

class _SSELogHandler(logging.Handler):
    """Bridges Python logging → SSE log events for a specific job."""

    # Strip Rich markup: [bold], [/green], [dim], etc.
    _markup_re = re.compile(r"\[/?[^\[\]]*\]")

    def __init__(self, job: Job):
        super().__init__()
        self.job = job

    def emit(self, record: logging.LogRecord):
        try:
            msg = record.getMessage()
            msg = self._markup_re.sub("", msg).strip()
            if msg:
                self.job.q.put({
                    "type": "log",
                    "level": record.levelname.lower(),
                    "message": msg,
                })
        except Exception:
            pass


# ── Request schemas ───────────────────────────────────────────────────────────

class GenerateRequest(BaseModel):
    url: str
    provider: str | None = None
    model_size: str | None = None
    max_segments: int | None = None


# ── Pipeline runner ───────────────────────────────────────────────────────────

def _put(job: Job, event: dict):
    job.q.put(event)


def _extract_thumbnail(video_path: Path, start: float, out_path: Path) -> None:
    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start),
        "-i", str(video_path),
        "-vframes", "1",
        "-q:v", "2",
        str(out_path),
    ]
    subprocess.run(cmd, capture_output=True)


def _run_pipeline(
    job: Job,
    url: str,
    provider: str | None,
    model_size: str | None,
    max_segments: int | None,
) -> None:
    """Runs the full pipeline in a background thread, emitting SSE events."""
    # Attach log handler so pipeline logs flow to SSE
    handler = _SSELogHandler(job)
    handler.setLevel(logging.INFO)
    root_log = logging.getLogger()
    root_log.addHandler(handler)

    try:
        import src.utils.config as config_module
        from src.utils.file_manager import ensure_dirs, temp_path

        # Invalidate config cache so any saved config changes apply
        config_module._cfg = None
        ensure_dirs()
        config = config_module.get_config()

        # Apply per-request overrides
        if provider:
            config["llm"]["provider"] = provider
        if model_size:
            config["whisper"]["model_size"] = model_size
        if max_segments:
            config["llm"]["max_segments"] = max_segments

        # ── Step 1: Download ──────────────────────────────────────────────────
        _put(job, {"type": "progress", "step": 1, "total": 5, "message": "Downloading video & audio…"})
        from src.ingestion.downloader import download, get_video_metadata

        try:
            meta = get_video_metadata(url)
            _put(job, {"type": "metadata", "data": meta})
        except Exception as exc:
            _put(job, {"type": "log", "level": "warning", "message": f"Metadata fetch failed (non-fatal): {exc}"})

        video_path, audio_path = download(url)
        _put(job, {"type": "step_done", "step": 1})

        # ── Step 2: Transcribe ────────────────────────────────────────────────
        _put(job, {"type": "progress", "step": 2, "total": 5, "message": "Transcribing audio…"})
        from src.transcription.transcriber import transcribe

        transcript = transcribe(audio_path)
        _put(job, {"type": "step_done", "step": 2})

        # ── Step 3: LLM segment analysis ──────────────────────────────────────
        _put(job, {"type": "progress", "step": 3, "total": 5, "message": "Analyzing transcript for viral segments…"})
        from src.analysis.segment_picker import pick_segments

        segments = pick_segments(transcript)
        job.segments = segments

        # Strip per-word data before sending over SSE (too large)
        segments_lean = [
            {k: v for k, v in s.items() if k != "words"}
            for s in segments
        ]
        _put(job, {"type": "segments", "data": segments_lean})
        _put(job, {"type": "step_done", "step": 3})

        # ── Steps 4+5: Per-segment crop & caption ─────────────────────────────
        for seg in segments:
            i = seg["index"]
            n = len(segments)

            # Step 4: Extract + crop
            _put(job, {
                "type": "progress", "step": 4, "total": 5,
                "message": f"Cropping segment {i + 1}/{n}…",
            })
            from src.processing.clipper import extract_clip
            clip_path = extract_clip(video_path, seg["start"], seg["end"], i)

            from src.processing.cropper import crop_to_916
            clip_path = crop_to_916(clip_path, i)

            # Step 5: Caption
            _put(job, {
                "type": "progress", "step": 5, "total": 5,
                "message": f"Rendering captions for segment {i + 1}/{n}…",
            })
            from src.captions.renderer import render_captions
            final_path = render_captions(clip_path, seg, i)

            # Thumbnail: extract frame at segment start from raw video
            thumb_name = f"thumb_{i}.jpg"
            thumb_path = _BASE / "output" / thumb_name
            _extract_thumbnail(video_path, seg["start"], thumb_path)

            reel_info: dict[str, Any] = {
                "index": i,
                "filename": final_path.name,
                "title": seg["title"],
                "score": seg["score"],
                "thumbnail": thumb_name,
                "start": seg["start"],
                "end": seg["end"],
                "duration": seg["duration"],
            }
            job.reels.append(reel_info)
            _put(job, {"type": "reel_complete", **reel_info})

        _put(job, {"type": "step_done", "step": 5})
        _put(job, {"type": "done", "count": len(job.reels)})

    except Exception as exc:
        import traceback
        _put(job, {"type": "error", "message": str(exc)})
        _put(job, {"type": "log", "level": "error", "message": traceback.format_exc()})
    finally:
        root_log.removeHandler(handler)
        job.done = True


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.post("/api/generate")
def generate(req: GenerateRequest):
    job_id = str(uuid.uuid4())
    job = Job(job_id)
    _jobs[job_id] = job
    _executor.submit(_run_pipeline, job, req.url, req.provider, req.model_size, req.max_segments)
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}/stream")
def stream_events(job_id: str):
    job = _jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    def _generate() -> Generator[str, None, None]:
        while True:
            try:
                event = job.q.get(timeout=1.0)
                yield f"data: {json.dumps(event)}\n\n"
                if event.get("type") in ("done", "error"):
                    break
            except queue.Empty:
                if job.done:
                    break
                # Keep-alive heartbeat so the connection stays open
                yield ": heartbeat\n\n"

    return StreamingResponse(
        _generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/jobs/{job_id}/segments")
def get_segments(job_id: str):
    job = _jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return [{k: v for k, v in s.items() if k != "words"} for s in job.segments]


@app.get("/api/jobs/{job_id}/reels")
def get_reels(job_id: str):
    job = _jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job.reels


@app.get("/api/output/{filename}")
def serve_output(filename: str):
    # Prevent path traversal
    path = (_BASE / "output" / Path(filename).name).resolve()
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(str(path), media_type="video/mp4")


@app.get("/api/thumbnails/{filename}")
def serve_thumbnail(filename: str):
    path = (_BASE / "output" / Path(filename).name).resolve()
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Thumbnail not found")
    return FileResponse(str(path), media_type="image/jpeg")


@app.get("/api/config")
def get_config_endpoint():
    with open(_BASE / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


@app.put("/api/config")
async def put_config(request: Request):
    data = await request.json()
    with open(_BASE / "config.yaml", "w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True)
    # Invalidate config cache
    import src.utils.config as config_module
    config_module._cfg = None
    return {"ok": True}


@app.get("/api/info")
def get_info():
    ffmpeg_ok = shutil.which("ffmpeg") is not None
    ytdlp_ok = shutil.which("yt-dlp") is not None
    gemini_key = bool(
        os.getenv("GEMINI_API_KEY", "").strip().replace("your_gemini_api_key_here", "")
    )
    groq_key = bool(
        os.getenv("GROQ_API_KEY", "").strip().replace("your_groq_api_key_here", "")
    )
    return {
        "ffmpeg": ffmpeg_ok,
        "ytdlp": ytdlp_ok,
        "gemini_key": gemini_key,
        "groq_key": groq_key,
    }
