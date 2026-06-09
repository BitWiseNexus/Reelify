import { motion } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import type { EnvInfo, VideoMeta } from "../types";

interface Props {
  onSubmit: (params: {
    url: string;
    provider: string;
    modelSize: string;
    maxSegments: number;
  }) => void;
  disabled: boolean;
}

export function InputPanel({ onSubmit, disabled }: Props) {
  const [url, setUrl] = useState("");
  const [provider, setProvider] = useState<"gemini" | "groq">("gemini");
  const [modelSize, setModelSize] = useState("base");
  const [maxSegments, setMaxSegments] = useState(3);
  const [meta, setMeta] = useState<VideoMeta | null>(null);
  const [metaLoading, setMetaLoading] = useState(false);
  const [envInfo, setEnvInfo] = useState<EnvInfo | null>(null);
  const metaTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    api.getInfo().then(setEnvInfo).catch(() => {});
  }, []);

  // Debounce metadata fetch when URL changes
  useEffect(() => {
    setMeta(null);
    if (metaTimerRef.current) clearTimeout(metaTimerRef.current);
    const trimmed = url.trim();
    if (!trimmed || (!trimmed.includes("youtube.com") && !trimmed.includes("youtu.be"))) return;

    metaTimerRef.current = setTimeout(async () => {
      setMetaLoading(true);
      try {
        // We use the backend info endpoint as a proxy health check;
        // actual metadata comes via SSE after job starts.
        await api.getInfo();
      } finally {
        setMetaLoading(false);
      }
    }, 800);

    return () => {
      if (metaTimerRef.current) clearTimeout(metaTimerRef.current);
    };
  }, [url]);

  const handlePaste = async () => {
    try {
      const text = await navigator.clipboard.readText();
      setUrl(text.trim());
    } catch {
      // clipboard access denied
    }
  };

  const handleSubmit = () => {
    const trimmed = url.trim();
    if (!trimmed || disabled) return;
    onSubmit({ url: trimmed, provider, modelSize, maxSegments });
  };

  const modelSizes = ["tiny", "base", "small", "medium", "large-v3"];

  return (
    <motion.div
      initial={{ opacity: 0, y: 24 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, ease: "easeOut" }}
      className="w-full max-w-3xl mx-auto"
    >
      {/* Header */}
      <div className="text-center mb-10">
        <motion.div
          initial={{ scale: 0.8, opacity: 0 }}
          animate={{ scale: 1, opacity: 1 }}
          transition={{ delay: 0.1, type: "spring", stiffness: 200 }}
          className="inline-block mb-4"
        >
          <span className="text-5xl font-bold tracking-tight">
            <span className="text-[#FFD700]">Reel</span>
            <span className="text-white">ify</span>
          </span>
        </motion.div>
        <p className="text-[#888] text-lg">
          Turn any YouTube video into viral short-form clips — automatically.
        </p>
      </div>

      {/* Env status bar */}
      {envInfo && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.2 }}
          className="flex flex-wrap gap-2 justify-center mb-6"
        >
          {[
            { label: "FFmpeg", ok: envInfo.ffmpeg },
            { label: "yt-dlp", ok: envInfo.ytdlp },
            { label: "Gemini Key", ok: envInfo.gemini_key },
            { label: "Groq Key", ok: envInfo.groq_key },
          ].map(({ label, ok }) => (
            <span
              key={label}
              className={`text-xs px-2.5 py-1 rounded-full border font-medium ${
                ok
                  ? "border-[#22c55e]/30 text-[#22c55e] bg-[#22c55e]/10"
                  : "border-[#ef4444]/30 text-[#ef4444] bg-[#ef4444]/10"
              }`}
            >
              {ok ? "✓" : "✕"} {label}
            </span>
          ))}
        </motion.div>
      )}

      {/* Card */}
      <div className="bg-[#111] border border-[#222] rounded-2xl p-6 space-y-5 shadow-2xl">
        {/* URL input */}
        <div>
          <label className="text-xs text-[#888] uppercase tracking-wider mb-2 block">
            YouTube URL
          </label>
          <div className="flex gap-2">
            <motion.input
              whileFocus={{ boxShadow: "0 0 0 2px #FFD700" }}
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleSubmit()}
              placeholder="https://youtube.com/watch?v=..."
              disabled={disabled}
              className="flex-1 bg-[#1a1a1a] border border-[#222] rounded-xl px-4 py-3 text-white placeholder-[#444]
                         text-sm focus:outline-none transition-shadow disabled:opacity-50"
            />
            <motion.button
              whileHover={{ scale: 1.05 }}
              whileTap={{ scale: 0.97 }}
              onClick={handlePaste}
              disabled={disabled}
              title="Paste from clipboard"
              className="px-4 py-3 bg-[#1a1a1a] border border-[#222] rounded-xl text-[#888] hover:text-white
                         hover:border-[#333] transition-colors text-sm disabled:opacity-50"
            >
              Paste
            </motion.button>
          </div>
        </div>

        {/* Video meta preview */}
        {metaLoading && (
          <div className="h-6 w-48 rounded bg-[#1a1a1a] animate-pulse" />
        )}
        {meta && (
          <motion.div
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            className="text-sm text-[#888] flex gap-4 flex-wrap"
          >
            <span className="text-white font-medium truncate max-w-xs">{meta.title}</span>
            <span>{Math.floor(meta.duration / 60)}m {meta.duration % 60}s</span>
            <span>{meta.view_count.toLocaleString()} views</span>
            <span>{meta.uploader}</span>
          </motion.div>
        )}

        {/* Options row */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {/* Provider toggle */}
          <div>
            <label className="text-xs text-[#888] uppercase tracking-wider mb-2 block">
              LLM Provider
            </label>
            <div className="flex rounded-xl border border-[#222] overflow-hidden bg-[#1a1a1a]">
              {(["gemini", "groq"] as const).map((p) => (
                <button
                  key={p}
                  onClick={() => setProvider(p)}
                  disabled={disabled}
                  className={`flex-1 py-2.5 text-sm font-medium transition-colors disabled:opacity-50 ${
                    provider === p
                      ? "bg-[#FFD700] text-black"
                      : "text-[#888] hover:text-white"
                  }`}
                >
                  {p.charAt(0).toUpperCase() + p.slice(1)}
                </button>
              ))}
            </div>
          </div>

          {/* Model size */}
          <div>
            <label className="text-xs text-[#888] uppercase tracking-wider mb-2 block">
              Whisper Model
            </label>
            <select
              value={modelSize}
              onChange={(e) => setModelSize(e.target.value)}
              disabled={disabled}
              className="w-full bg-[#1a1a1a] border border-[#222] rounded-xl px-4 py-2.5 text-white text-sm
                         focus:outline-none focus:border-[#FFD700] transition-colors disabled:opacity-50 cursor-pointer"
            >
              {modelSizes.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>

          {/* Max segments */}
          <div>
            <label className="text-xs text-[#888] uppercase tracking-wider mb-2 block">
              Max Clips: <span className="text-[#FFD700]">{maxSegments}</span>
            </label>
            <div className="flex items-center gap-3 h-[42px]">
              <span className="text-xs text-[#555]">1</span>
              <input
                type="range"
                min={1}
                max={10}
                value={maxSegments}
                onChange={(e) => setMaxSegments(Number(e.target.value))}
                disabled={disabled}
                className="flex-1 accent-[#FFD700] disabled:opacity-50 cursor-pointer"
              />
              <span className="text-xs text-[#555]">10</span>
            </div>
          </div>
        </div>

        {/* Submit button */}
        <motion.button
          whileHover={{ scale: disabled ? 1 : 1.02, boxShadow: disabled ? undefined : "0 0 30px #FFD70055" }}
          whileTap={{ scale: disabled ? 1 : 0.98 }}
          onClick={handleSubmit}
          disabled={disabled || !url.trim()}
          className="w-full py-4 rounded-xl font-semibold text-black text-base transition-all
                     disabled:opacity-40 disabled:cursor-not-allowed
                     bg-gradient-to-r from-[#FFD700] to-[#FFA500]"
        >
          {disabled ? "Generating…" : "Generate Reels"}
        </motion.button>
      </div>
    </motion.div>
  );
}
