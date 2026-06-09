# Reelify — Project Context & Architecture

## Overview
Automated Video Shorts Generator & Auto-Captioner.  
Takes a long-form YouTube URL → downloads → transcribes → LLM-picks viral segments → face-tracks & crops to 9:16 → burns animated word-level captions → outputs polished short-form clips.

## Tech Stack (all free-tier)
| Layer | Tool |
|---|---|
| Video/Audio Download | yt-dlp |
| Transcription + Timestamps | faster-whisper (CTranslate2 backend) |
| LLM Analysis | Google Gemini 1.5 Flash (free) or Groq Llama-3 (free) |
| Face Detection | YOLOv8n-face via ultralytics |
| Scene Detection | PySceneDetect |
| Video Processing | OpenCV (cv2) |
| Video Compositing | MoviePy v2 + FFmpeg |
| CLI Orchestration | Click + Rich (pretty terminal UI) |
| Config | python-dotenv + YAML (PyYAML) |

## Architecture & Data Flow

```
YouTube URL
    │
    ▼
[1. Ingestion — src/ingestion/downloader.py]
    yt-dlp downloads:
      - best video  → temp/raw_video.mp4
      - best audio  → temp/raw_audio.m4a  (for whisper)
    │
    ▼
[2. Transcription — src/transcription/transcriber.py]
    faster-whisper (model: base / small / medium)
      - word-level timestamps
      - full transcript text
    Outputs → data/transcript.json
    │
    ▼
[3. LLM Segment Analysis — src/analysis/segment_picker.py]
    Sends transcript to Gemini/Groq
    Prompt: identify N most engaging/viral segments (30-90s each)
    Returns: list of {start_time, end_time, reason, score}
    Outputs → data/segments.json
    │
    ▼
[4. For each segment — pipeline loop]
    │
    ├─[4a. Video Clip Extraction — src/processing/clipper.py]
    │     FFmpeg cuts raw_video.mp4 to segment timerange
    │     → temp/clip_{i}.mp4
    │
    ├─[4b. Face Tracking & 9:16 Crop — src/processing/cropper.py]
    │     - YOLOv8n-face detects face bounding boxes per frame
    │     - Smooth tracking: exponential moving average on face center X
    │     - Crop window: 9:16 ratio, horizontally follows face, vertically full
    │     - OpenCV writes cropped frames → temp/cropped_{i}.mp4
    │
    └─[4c. Caption Rendering — src/captions/renderer.py]
          - Word timestamps filtered to segment window
          - Each word gets a display duration
          - Style: bold colored word highlight (current word = accent color)
          - MoviePy TextClips composited onto cropped video
          → output/reel_{i}.mp4
    │
    ▼
[5. Output]
    output/reel_0.mp4
    output/reel_1.mp4
    ...
    output/report.json  (segment metadata, scores, reasons)
```

## Folder Structure
```
Reelify/
├── CONTEXT.md                  ← this file (project memory)
├── README.md
├── .env                        ← API keys (GEMINI_API_KEY or GROQ_API_KEY)
├── config.yaml                 ← tunable parameters
├── requirements.txt
├── main.py                     ← CLI entry point
│
├── src/
│   ├── __init__.py
│   ├── ingestion/
│   │   ├── __init__.py
│   │   └── downloader.py       ← yt-dlp wrapper
│   │
│   ├── transcription/
│   │   ├── __init__.py
│   │   └── transcriber.py      ← faster-whisper wrapper, outputs word timestamps
│   │
│   ├── analysis/
│   │   ├── __init__.py
│   │   ├── segment_picker.py   ← LLM prompt + response parser
│   │   └── llm_clients.py      ← Gemini + Groq client abstraction
│   │
│   ├── processing/
│   │   ├── __init__.py
│   │   ├── clipper.py          ← FFmpeg clip extraction
│   │   └── cropper.py          ← YOLOv8 face track + 9:16 crop
│   │
│   ├── captions/
│   │   ├── __init__.py
│   │   └── renderer.py         ← Word-level animated caption overlay
│   │
│   └── utils/
│       ├── __init__.py
│       ├── logger.py           ← Rich-based logging
│       └── file_manager.py     ← Temp/output path management, cleanup
│
├── temp/                       ← Ephemeral working files (gitignored)
├── output/                     ← Final reels (gitignored)
└── data/                       ← Transcript & segment JSON (gitignored)
```

## Key Design Decisions
1. **Audio-only for Whisper**: Download audio separately (faster, less disk I/O than decoding video frames for audio).
2. **YOLOv8n-face**: Lightest face model; runs at ~30fps on CPU. Face centers smoothed with EMA (α=0.2) to prevent jitter.
3. **Crop strategy**: Fixed 9:16 window, center X follows face EMA. If no face detected, use frame center. Vertical crop = full height, horizontal crop = width × (9/16 × height / width).
4. **Caption style**: 3-4 words visible at a time; current word highlighted in accent color, others in white. Shadow + stroke for readability on any background.
5. **LLM prompt**: Sends first 4000 words of transcript with clear JSON schema instruction. Falls back to Groq if Gemini quota exceeded.
6. **MoviePy v2 API**: Uses `CompositeVideoClip`, `TextClip` with `font_size` param (not `fontsize`).

## Configuration (config.yaml)
```yaml
whisper:
  model_size: base          # tiny / base / small / medium / large
  device: cpu               # cpu / cuda
  compute_type: int8        # int8 / float16 / float32

llm:
  provider: gemini          # gemini / groq
  model_gemini: gemini-1.5-flash
  model_groq: llama3-8b-8192
  max_segments: 5
  min_duration: 30          # seconds
  max_duration: 90          # seconds

face_tracking:
  ema_alpha: 0.2
  model: yolov8n.pt         # will auto-download on first run

captions:
  font: Arial-Bold
  font_size: 60
  words_per_frame: 3
  highlight_color: "#FFD700"  # gold
  text_color: "#FFFFFF"
  stroke_color: "#000000"
  stroke_width: 2

output:
  format: mp4
  fps: 30
  resolution: [1080, 1920]  # 9:16
```

## Environment Variables (.env)
```
GEMINI_API_KEY=your_key_here
GROQ_API_KEY=your_key_here      # optional fallback
```

## Phase Status
- [x] Phase 0: Architecture & context file
- [x] Phase 1: Ingestion (downloader.py)
- [x] Phase 2: Transcription (transcriber.py)
- [x] Phase 3: LLM Analysis (segment_picker.py, llm_clients.py)
- [x] Phase 4: Processing (clipper.py, cropper.py)
- [x] Phase 5: Captions (renderer.py)
- [x] Phase 6: CLI orchestration (main.py)

## Known Notes
- Use `google.genai` (google-genai 2.8.0), NOT deprecated `google.generativeai`
- Windows terminal needs `$env:PYTHONIOENCODING="utf-8"` for Rich output
- `yt-dlp` is venv-local; `shutil.which("yt-dlp")` in `info` command only shows
  installed if venv is active or yt-dlp is also on system PATH

## Session Notes
- Virtual env: `venv/` inside project root
- Activate: `.\venv\Scripts\Activate.ps1` (Windows PowerShell)
- Python target: 3.10+ (faster-whisper requires ≥3.8)
- FFmpeg must be on PATH (install via winget or choco)
