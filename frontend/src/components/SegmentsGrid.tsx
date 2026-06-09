import { motion, Reorder } from "framer-motion";
import { useState } from "react";
import { api } from "../lib/api";
import type { Segment } from "../types";

interface Props {
  segments: Segment[];
}

function ScoreBadge({ score }: { score: number }) {
  const color =
    score >= 8
      ? "bg-[#22c55e]/20 text-[#22c55e] border-[#22c55e]/30"
      : score >= 5
      ? "bg-[#FFD700]/20 text-[#FFD700] border-[#FFD700]/30"
      : "bg-[#ef4444]/20 text-[#ef4444] border-[#ef4444]/30";

  return (
    <span className={`text-xs font-bold px-2 py-0.5 rounded-full border ${color}`}>
      {score.toFixed(1)}
    </span>
  );
}

function SegmentCard({ segment, index }: { segment: Segment; index: number }) {
  const [expanded, setExpanded] = useState(false);
  const thumbUrl = api.thumbnailUrl(`thumb_${segment.index}.jpg`);

  const fmt = (s: number) => {
    const m = Math.floor(s / 60);
    const sec = Math.floor(s % 60);
    return `${m}:${sec.toString().padStart(2, "0")}`;
  };

  return (
    <Reorder.Item
      value={segment}
      id={String(segment.index)}
      whileHover={{ scale: 1.02, boxShadow: "0 0 0 2px #FFD700, 0 20px 40px #00000088" }}
      whileDrag={{ scale: 1.04, zIndex: 50, boxShadow: "0 0 0 2px #FFD700, 0 30px 60px #00000099" }}
      className="bg-[#111] border border-[#222] rounded-2xl overflow-hidden cursor-grab active:cursor-grabbing"
      initial={{ opacity: 0, y: 32 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.05, type: "spring", stiffness: 200, damping: 24 }}
    >
      {/* Thumbnail */}
      <div className="relative aspect-video bg-[#1a1a1a] overflow-hidden">
        <img
          src={thumbUrl}
          alt={segment.title}
          className="w-full h-full object-cover"
          onError={(e) => {
            (e.currentTarget as HTMLImageElement).style.display = "none";
          }}
        />
        {/* Skeleton shimmer */}
        <div className="absolute inset-0 bg-gradient-to-t from-[#111]/80 to-transparent" />

        {/* Score badge top-right */}
        <div className="absolute top-2 right-2">
          <ScoreBadge score={segment.score} />
        </div>

        {/* Time range bottom-left */}
        <div className="absolute bottom-2 left-2 text-xs font-mono text-white/80 bg-black/60 px-2 py-0.5 rounded">
          {fmt(segment.start)} → {fmt(segment.end)}
        </div>

        {/* Duration bottom-right */}
        <div className="absolute bottom-2 right-2 text-xs font-mono text-white/60 bg-black/60 px-2 py-0.5 rounded">
          {segment.duration.toFixed(0)}s
        </div>
      </div>

      {/* Body */}
      <div className="p-4 space-y-2">
        <h3 className="text-sm font-semibold text-white leading-snug">{segment.title}</h3>

        <motion.p
          animate={{ height: expanded ? "auto" : "2.4em" }}
          className="text-xs text-[#888] overflow-hidden leading-relaxed"
        >
          {segment.reason}
        </motion.p>

        {segment.reason.length > 80 && (
          <button
            onClick={() => setExpanded((p) => !p)}
            className="text-xs text-[#FFD700]/70 hover:text-[#FFD700] transition-colors"
          >
            {expanded ? "Show less" : "Show more"}
          </button>
        )}
      </div>
    </Reorder.Item>
  );
}

export function SegmentsGrid({ segments }: Props) {
  const [items, setItems] = useState(segments);

  // Keep in sync if parent updates
  if (items.length !== segments.length) setItems(segments);

  return (
    <motion.div
      initial={{ opacity: 0, y: 24 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ type: "spring", stiffness: 120, damping: 20 }}
      className="w-full max-w-3xl mx-auto"
    >
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold text-white">
          Identified Segments{" "}
          <span className="text-[#FFD700]">({items.length})</span>
        </h2>
        <p className="text-xs text-[#555]">Drag to reorder</p>
      </div>

      <Reorder.Group
        axis="y"
        values={items}
        onReorder={setItems}
        className="space-y-4"
      >
        {items.map((seg, idx) => (
          <SegmentCard key={seg.index} segment={seg} index={idx} />
        ))}
      </Reorder.Group>
    </motion.div>
  );
}
