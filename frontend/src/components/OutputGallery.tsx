import { AnimatePresence, motion } from "framer-motion";
import { useRef, useState } from "react";
import { api } from "../lib/api";
import type { Reel } from "../types";

interface Props {
  reels: Reel[];
}

function ScoreBadge({ score }: { score: number }) {
  const color =
    score >= 8
      ? "bg-[#22c55e]/90 text-black"
      : score >= 5
      ? "bg-[#FFD700]/90 text-black"
      : "bg-[#ef4444]/90 text-white";
  return (
    <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded ${color}`}>
      {score.toFixed(1)}
    </span>
  );
}

function ReelCard({ reel }: { reel: Reel }) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [hovered, setHovered] = useState(false);
  const videoUrl = api.outputUrl(reel.filename);
  const thumbUrl = api.thumbnailUrl(reel.thumbnail);

  const fmt = (s: number) => {
    const m = Math.floor(s / 60);
    const sec = Math.floor(s % 60);
    return `${m}:${sec.toString().padStart(2, "0")}`;
  };

  const handleMouseEnter = () => {
    setHovered(true);
    videoRef.current?.play().catch(() => {});
  };

  const handleMouseLeave = () => {
    setHovered(false);
    if (videoRef.current) {
      videoRef.current.pause();
      videoRef.current.currentTime = 0;
    }
  };

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.92, y: 20 }}
      animate={{ opacity: 1, scale: 1, y: 0 }}
      transition={{ type: "spring", stiffness: 200, damping: 24 }}
      whileHover={{ scale: 1.02 }}
      className="relative bg-[#111] border border-[#222] rounded-2xl overflow-hidden shadow-2xl"
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
    >
      {/* Video player */}
      <div className="relative aspect-[9/16] bg-[#0a0a0a]">
        {/* Thumbnail shown when not hovered */}
        <img
          src={thumbUrl}
          alt={reel.title}
          className={`absolute inset-0 w-full h-full object-cover transition-opacity duration-300 ${
            hovered ? "opacity-0" : "opacity-100"
          }`}
          onError={(e) => {
            (e.currentTarget as HTMLImageElement).style.display = "none";
          }}
        />

        <video
          ref={videoRef}
          src={videoUrl}
          muted
          loop
          playsInline
          className="w-full h-full object-cover"
        />

        {/* Controls overlay on hover */}
        <AnimatePresence>
          {hovered && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/80 to-transparent p-3 flex items-center gap-2"
            >
              <a
                href={videoUrl}
                download={reel.filename}
                onClick={(e) => e.stopPropagation()}
                className="flex-1 text-center text-xs font-semibold py-2 rounded-lg bg-[#FFD700] text-black
                           hover:bg-[#FFC000] transition-colors"
              >
                ↓ Download
              </a>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Score badge top-right */}
        <div className="absolute top-2 right-2">
          <ScoreBadge score={reel.score} />
        </div>

        {/* Duration top-left */}
        <div className="absolute top-2 left-2 text-[10px] font-mono text-white/70 bg-black/60 px-1.5 py-0.5 rounded">
          {fmt(reel.duration)}
        </div>
      </div>

      {/* Footer */}
      <div className="p-3">
        <p className="text-sm font-medium text-white truncate">{reel.title}</p>
        <p className="text-xs text-[#555] mt-0.5">
          {fmt(reel.start)} – {fmt(reel.end)}
        </p>
      </div>
    </motion.div>
  );
}

export function OutputGallery({ reels }: Props) {
  if (reels.length === 0) return null;

  return (
    <motion.div
      initial={{ opacity: 0, y: 24 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ type: "spring", stiffness: 120, damping: 20 }}
      className="w-full max-w-3xl mx-auto"
    >
      <div className="flex items-center gap-3 mb-5">
        <h2 className="text-lg font-semibold text-white">
          Output Reels{" "}
          <span className="text-[#22c55e]">({reels.length})</span>
        </h2>
        <span className="text-xs text-[#555]">Hover to preview · Click download to save</span>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
        <AnimatePresence>
          {reels.map((reel) => (
            <ReelCard key={reel.index} reel={reel} />
          ))}
        </AnimatePresence>
      </div>
    </motion.div>
  );
}
