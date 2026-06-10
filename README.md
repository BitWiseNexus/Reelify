# Reelify

Automated pipeline that turns any YouTube video into short-form 9:16 clips — with LLM-selected segments, face-tracked cropping, and word-level animated captions.

Use it via the **web UI** or the **CLI**.

## How it works

```
YouTube URL
  → yt-dlp          download video + audio
  → faster-whisper  word-level transcript with timestamps
  → Gemini / Groq   identify top N viral segments
  → FFmpeg          extract each segment
  → YOLOv8 + OpenCV face-track and crop to 9:16
  → MoviePy         burn animated captions
  → output/reel_N.mp4
```

## Stack

| Layer | Tool |
|---|---|
| Download | yt-dlp |
| Transcription | faster-whisper (CTranslate2) |
| LLM analysis | Gemini 2.0 Flash (free) · Groq Llama-3.3 70b (free fallback) |
| Face detection | YOLOv8n · OpenCV |
| Video editing | MoviePy 2 · FFmpeg |
| Web server | FastAPI · uvicorn |
| Web UI | React 19 · Vite · Tailwind CSS v4 · Framer Motion |
| CLI | Click · Rich |

## Prerequisites

- Python 3.10+
- Node.js 18+
- FFmpeg on PATH — [download](https://ffmpeg.org/download.html)
- A free [Gemini API key](https://aistudio.google.com) and/or [Groq API key](https://console.groq.com)

## Setup

### Backend

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1        # Windows
# source venv/bin/activate         # macOS / Linux

pip install -r requirements.txt
```

Create `backend/.env`:
```
GEMINI_API_KEY=your_key
GROQ_API_KEY=your_key
```

### Frontend

```bash
cd frontend
npm install
cp .env.example .env   # sets VITE_API_URL=http://localhost:8000
```

## Running the web UI

Start both servers — each in its own terminal:

```powershell
# Terminal 1 — backend API
cd backend
.\venv\Scripts\Activate.ps1
uvicorn server:app --reload --port 8000

# Terminal 2 — frontend dev server
cd frontend
npm run dev
```

Then open [http://localhost:5173](http://localhost:5173).

The UI lets you paste a YouTube URL, pick a provider and Whisper model, watch the pipeline run step-by-step with a live log feed, preview identified segments, and download the finished reels — all without touching the terminal.

## CLI usage

```powershell
cd backend
.\venv\Scripts\Activate.ps1

# Full pipeline
python main.py generate "https://www.youtube.com/watch?v=VIDEO_ID"

# Resume — skip download and transcription if already done
python main.py generate "URL" --skip-download --skip-transcribe

# Force Groq instead of Gemini
python main.py generate "URL" --provider groq

# Use a more accurate Whisper model
python main.py generate "URL" --model-size small

# Output landscape clips (skip 9:16 crop)
python main.py generate "URL" --no-crop

# Check environment and config
python main.py info
```

Gemini is tried first; if the free-tier quota is exhausted it automatically falls back to Groq.

## Output

```
backend/output/
  reel_0.mp4
  reel_1.mp4
  thumb_0.jpg       ← thumbnails used by the web UI
  ...

backend/data/
  transcript.json   ← word-level timestamps
  segments.json     ← LLM-scored segments
```

## Configuration

All tunable parameters live in `backend/config.yaml`. You can edit the file directly or use the config panel (⚙ button in the web UI).

| Section | Key settings |
|---|---|
| `whisper` | `model_size` (tiny · base · small · medium · large-v3), `device` (cpu · cuda) |
| `llm` | `provider`, `max_segments`, `min_duration`, `max_duration` |
| `face_tracking` | `ema_alpha` (crop smoothness 0–1), `confidence_threshold` |
| `captions` | `font`, `font_size`, `words_per_group`, `highlight_color` |
| `output` | `width`, `height`, `fps`, `crf` |

## API

The FastAPI server exposes a REST + SSE API at `http://localhost:8000`. Interactive docs are at [http://localhost:8000/docs](http://localhost:8000/docs).

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/generate` | Start pipeline, returns `{ job_id }` |
| `GET` | `/api/jobs/{id}/stream` | SSE stream of pipeline events |
| `GET` | `/api/jobs/{id}/segments` | LLM-identified segments |
| `GET` | `/api/jobs/{id}/reels` | Completed reel metadata |
| `GET` | `/api/output/{filename}` | Download a finished reel |
| `GET` | `/api/thumbnails/{filename}` | Segment thumbnail image |
| `GET` | `/api/config` | Read current config.yaml |
| `PUT` | `/api/config` | Write config.yaml |
| `GET` | `/api/info` | Environment check (FFmpeg, API keys) |
