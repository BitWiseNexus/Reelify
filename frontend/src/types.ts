export type StepStatus = "waiting" | "active" | "done" | "error";

export interface Step {
  id: number;
  label: string;
  status: StepStatus;
}

export interface Segment {
  index: number;
  start: number;
  end: number;
  duration: number;
  title: string;
  reason: string;
  score: number;
}

export interface Reel {
  index: number;
  filename: string;
  title: string;
  score: number;
  thumbnail: string;
  start: number;
  end: number;
  duration: number;
}

export interface LogEntry {
  id: string;
  level: "info" | "warning" | "error";
  message: string;
}

export interface Toast {
  id: string;
  type: "success" | "error";
  message: string;
}

export interface VideoMeta {
  title: string;
  duration: number;
  uploader: string;
  view_count: number;
}

export interface EnvInfo {
  ffmpeg: boolean;
  ytdlp: boolean;
  gemini_key: boolean;
  groq_key: boolean;
}

export interface AppConfig {
  whisper: {
    model_size: string;
    device: string;
    compute_type: string;
  };
  llm: {
    provider: string;
    model_gemini: string;
    model_groq: string;
    max_segments: number;
    min_duration: number;
    max_duration: number;
    transcript_word_limit: number;
  };
  face_tracking: {
    ema_alpha: number;
    model: string;
    confidence_threshold: number;
    fallback_to_center: boolean;
  };
  captions: {
    font: string;
    font_size: number;
    words_per_group: number;
    highlight_color: string;
    text_color: string;
    stroke_color: string;
    stroke_width: number;
    position_y_ratio: number;
    shadow_offset: [number, number];
    shadow_color: string;
  };
  output: {
    format: string;
    video_codec: string;
    audio_codec: string;
    fps: number;
    width: number;
    height: number;
    crf: number;
  };
}

export type Phase = "input" | "generating" | "done";
