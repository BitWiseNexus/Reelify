"""
Face-tracked 9:16 cropper.

Algorithm:
1. Load clip with OpenCV frame-by-frame.
2. Run YOLOv8n on each frame (every N frames for speed, interpolate between).
3. Track face center X with exponential moving average (EMA) to prevent jitter.
4. Crop a 9:16 window centered on the smoothed face position.
5. Write cropped frames back to video using OpenCV VideoWriter.
6. Mux audio from original clip with FFmpeg.
"""

import subprocess
from pathlib import Path

import cv2
from ultralytics import YOLO

from src.utils.config import cfg
from src.utils.file_manager import temp_path
from src.utils.logger import get_logger

log = get_logger(__name__)

_model: YOLO | None = None


def _get_model() -> YOLO:
    global _model
    if _model is None:
        model_name = cfg("face_tracking")["model"]
        log.info(f"Loading YOLO model [bold]{model_name}[/bold]…")
        _model = YOLO(model_name)
        log.info("[green]YOLO model ready.[/green]")
    return _model


def crop_to_916(clip_path: Path, index: int) -> Path:
    """
    Reads clip_path, applies face-tracked 9:16 crop, returns output path.
    Output: temp/cropped_{index}.mp4
    """
    c = cfg("face_tracking")
    c_out = cfg("output")
    alpha = c["ema_alpha"]
    conf_thresh = c["confidence_threshold"]
    fallback_center = c["fallback_to_center"]
    detect_interval = 3  # run YOLO every N frames

    out_w, out_h = c_out["width"], c_out["height"]  # 1080 x 1920

    cap = cv2.VideoCapture(str(clip_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open clip: {clip_path}")

    src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    src_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    # Crop window dimensions in source pixels
    crop_h = src_h
    crop_w = int(src_h * 9 / 16)
    if crop_w > src_w:
        # Video is already narrower than 9:16 — pad horizontally instead
        crop_w = src_w
        crop_h = int(src_w * 16 / 9)

    # Temp silent video path (audio added later via FFmpeg)
    silent_out = temp_path(f"cropped_silent_{index}.mp4")
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(silent_out), fourcc, fps, (out_w, out_h))

    model = _get_model()
    ema_cx = src_w / 2  # start centered
    last_face_cx = src_w / 2
    frame_idx = 0

    log.info(
        f"Cropping clip {index} "
        f"({src_w}×{src_h} → {out_w}×{out_h}) "
        f"[{total_frames} frames]…"
    )

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        # Face detection every N frames — class 0 = person in COCO
        if frame_idx % detect_interval == 0:
            results = model(frame, conf=conf_thresh, classes=[0], verbose=False)
            cx = _best_face_cx(results, src_w, fallback_center)
            last_face_cx = cx

        # EMA smoothing
        ema_cx = alpha * last_face_cx + (1 - alpha) * ema_cx

        # Compute crop box
        x1, y1, x2, y2 = _crop_box(
            int(ema_cx), src_w, src_h, crop_w, crop_h
        )
        cropped = frame[y1:y2, x1:x2]

        # Resize to target resolution
        resized = cv2.resize(cropped, (out_w, out_h), interpolation=cv2.INTER_LINEAR)
        writer.write(resized)
        frame_idx += 1

    cap.release()
    writer.release()

    # Mux audio from original clip
    final_out = temp_path(f"cropped_{index}.mp4")
    _mux_audio(silent_out, clip_path, final_out)
    silent_out.unlink(missing_ok=True)

    log.info(
        f"[green]Crop complete for clip {index}[/green] → [cyan]{final_out.name}[/cyan]"
    )
    return final_out


def _best_face_cx(results, src_w: int, fallback: bool) -> float:
    """Extract center-X of largest detected face bounding box."""
    best_area = 0
    best_cx = src_w / 2

    for r in results:
        if r.boxes is None:
            continue
        for box in r.boxes:
            x1, y1, x2, y2 = box.xyxy[0].tolist()
            area = (x2 - x1) * (y2 - y1)
            if area > best_area:
                best_area = area
                best_cx = (x1 + x2) / 2

    if best_area == 0 and not fallback:
        return src_w / 2
    return best_cx


def _crop_box(
    cx: int, src_w: int, src_h: int, crop_w: int, crop_h: int
) -> tuple[int, int, int, int]:
    """Clamp crop window to frame boundaries."""
    half_w = crop_w // 2
    half_h = crop_h // 2
    frame_cy = src_h // 2

    x1 = max(0, min(cx - half_w, src_w - crop_w))
    x2 = x1 + crop_w
    y1 = max(0, frame_cy - half_h)
    y2 = y1 + crop_h
    if y2 > src_h:
        y2 = src_h
        y1 = y2 - crop_h
    return x1, y1, x2, y2


def _mux_audio(video_path: Path, audio_source: Path, out_path: Path) -> None:
    """Combine silent cropped video with audio from original clip."""
    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-i", str(audio_source),
        "-c:v", "libx264",
        "-c:a", "aac",
        "-preset", "fast",
        "-crf", str(cfg("output")["crf"]),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-shortest",
        str(out_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg audio mux failed:\n{result.stderr[-1000:]}")
