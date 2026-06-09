import { motion, useSpring, useTransform } from "framer-motion";
import { useEffect } from "react";
import type { LogEntry, Step } from "../types";

interface Props {
  steps: Step[];
  logs: LogEntry[];
  overallProgress: number; // 0-100
}

const STEP_ICONS: Record<number, string> = {
  1: "⬇",
  2: "🎙",
  3: "✦",
  4: "✂",
  5: "✎",
};

function StepRow({ step }: { step: Step }) {
  const isDone = step.status === "done";
  const isActive = step.status === "active";
  const isError = step.status === "error";

  return (
    <div className="flex items-center gap-4">
      {/* Icon / status indicator */}
      <div
        className={`w-10 h-10 rounded-full flex items-center justify-center flex-shrink-0 border-2 transition-colors duration-300 ${
          isDone
            ? "border-[#22c55e] bg-[#22c55e]/20 text-[#22c55e]"
            : isActive
            ? "border-[#FFD700] bg-[#FFD700]/10 text-[#FFD700]"
            : isError
            ? "border-[#ef4444] bg-[#ef4444]/10 text-[#ef4444]"
            : "border-[#222] bg-[#1a1a1a] text-[#444]"
        }`}
      >
        {isDone ? (
          <motion.span
            initial={{ scale: 0 }}
            animate={{ scale: 1 }}
            transition={{ type: "spring", stiffness: 400, damping: 15 }}
            className="text-base"
          >
            ✓
          </motion.span>
        ) : (
          <span className="text-sm">
            {isError ? "✕" : STEP_ICONS[step.id]}
          </span>
        )}
      </div>

      {/* Label + progress bar */}
      <div className="flex-1 min-w-0">
        <div className="flex items-center justify-between mb-1.5">
          <span
            className={`text-sm font-medium transition-colors duration-300 ${
              isDone
                ? "text-[#22c55e]"
                : isActive
                ? "text-white"
                : isError
                ? "text-[#ef4444]"
                : "text-[#555]"
            }`}
          >
            {step.label}
          </span>
          {isActive && (
            <motion.span
              animate={{ opacity: [1, 0.3, 1] }}
              transition={{ duration: 1.4, repeat: Infinity }}
              className="text-xs text-[#FFD700]"
            >
              Running
            </motion.span>
          )}
        </div>

        {/* Animated progress bar */}
        <div className="h-1.5 bg-[#1a1a1a] rounded-full overflow-hidden">
          <motion.div
            initial={{ width: 0 }}
            animate={{
              width: isDone ? "100%" : isActive ? "65%" : isError ? "40%" : "0%",
            }}
            transition={
              isDone
                ? { type: "spring", stiffness: 120, damping: 20 }
                : isActive
                ? { type: "spring", stiffness: 60, damping: 20 }
                : { duration: 0.3 }
            }
            className={`h-full rounded-full ${
              isDone
                ? "bg-[#22c55e]"
                : isActive
                ? "bg-[#FFD700]"
                : isError
                ? "bg-[#ef4444]"
                : "bg-[#333]"
            }`}
          />
        </div>
      </div>
    </div>
  );
}

function ProgressRing({ value }: { value: number }) {
  const spring = useSpring(value, { stiffness: 80, damping: 20 });
  const circumference = 2 * Math.PI * 44; // r=44

  // Spring-driven stroke-dashoffset
  const dashOffset = useTransform(spring, (v) => circumference * (1 - v / 100));

  useEffect(() => {
    spring.set(value);
  }, [value, spring]);

  return (
    <div className="relative w-28 h-28 flex-shrink-0">
      <svg className="w-full h-full -rotate-90" viewBox="0 0 100 100">
        {/* Track */}
        <circle cx="50" cy="50" r="44" fill="none" stroke="#222" strokeWidth="8" />
        {/* Fill */}
        <motion.circle
          cx="50"
          cy="50"
          r="44"
          fill="none"
          stroke="#FFD700"
          strokeWidth="8"
          strokeLinecap="round"
          strokeDasharray={circumference}
          style={{ strokeDashoffset: dashOffset }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-xl font-bold text-[#FFD700]">{Math.round(value)}%</span>
        <span className="text-[10px] text-[#555] uppercase tracking-wider">Done</span>
      </div>
    </div>
  );
}

function LogFeed({ logs }: { logs: LogEntry[] }) {
  const levelColor: Record<LogEntry["level"], string> = {
    info: "text-[#ccc]",
    warning: "text-[#FFD700]",
    error: "text-[#ef4444]",
  };

  return (
    <div className="bg-[#0a0a0a] border border-[#1a1a1a] rounded-xl p-4 h-44 overflow-y-auto font-mono text-xs space-y-1 scroll-smooth">
      {logs.length === 0 ? (
        <span className="text-[#333]">Waiting for pipeline output…</span>
      ) : (
        logs.map((l) => (
          <motion.div
            key={l.id}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            className={`leading-relaxed ${levelColor[l.level]}`}
          >
            <span className="text-[#444] mr-2">›</span>
            {l.message}
          </motion.div>
        ))
      )}
    </div>
  );
}

export function PipelineProgress({ steps, logs, overallProgress }: Props) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 32 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ type: "spring", stiffness: 120, damping: 20 }}
      className="w-full max-w-3xl mx-auto"
    >
      <div className="bg-[#111] border border-[#222] rounded-2xl p-6 space-y-6 shadow-2xl">
        <div className="flex gap-6 items-start">
          {/* Steps list */}
          <div className="flex-1 space-y-4">
            {steps.map((s) => (
              <StepRow key={s.id} step={s} />
            ))}
          </div>

          {/* Progress ring */}
          <ProgressRing value={overallProgress} />
        </div>

        {/* Live log */}
        <div>
          <p className="text-xs text-[#555] uppercase tracking-wider mb-2">
            Pipeline log
          </p>
          <LogFeed logs={logs} />
        </div>
      </div>
    </motion.div>
  );
}
