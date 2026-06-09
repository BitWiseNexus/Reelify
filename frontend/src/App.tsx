import { AnimatePresence, motion } from "framer-motion";
import { useCallback, useState } from "react";
import { ConfigSidebar } from "./components/ConfigSidebar";
import { InputPanel } from "./components/InputPanel";
import { OutputGallery } from "./components/OutputGallery";
import { PipelineProgress } from "./components/PipelineProgress";
import { SegmentsGrid } from "./components/SegmentsGrid";
import { ToastContainer } from "./components/Toast";
import { useSSE } from "./hooks/useSSE";
import { useToast } from "./hooks/useToast";
import type { LogEntry, Phase, Reel, Segment, Step, VideoMeta } from "./types";
import { api } from "./lib/api";

const INITIAL_STEPS: Step[] = [
  { id: 1, label: "Download", status: "waiting" },
  { id: 2, label: "Transcribe", status: "waiting" },
  { id: 3, label: "Analyze segments", status: "waiting" },
  { id: 4, label: "Crop & face-track", status: "waiting" },
  { id: 5, label: "Render captions", status: "waiting" },
];

function calcProgress(steps: Step[]): number {
  const done = steps.filter((s) => s.status === "done").length;
  const active = steps.find((s) => s.status === "active");
  return Math.round((done / steps.length) * 100 + (active ? 10 : 0));
}

export default function App() {
  const [phase, setPhase] = useState<Phase>("input");
  const [jobId, setJobId] = useState<string | null>(null);
  const [steps, setSteps] = useState<Step[]>(INITIAL_STEPS);
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [reels, setReels] = useState<Reel[]>([]);
  const [_meta, setMeta] = useState<VideoMeta | null>(null);
  const [configOpen, setConfigOpen] = useState(false);
  const { toasts, addToast, removeToast } = useToast();

  const setStepStatus = useCallback(
    (stepId: number, status: Step["status"]) => {
      setSteps((prev) =>
        prev.map((s) => (s.id === stepId ? { ...s, status } : s)),
      );
    },
    [],
  );

  const handleSubmit = async (params: {
    url: string;
    provider: string;
    modelSize: string;
    maxSegments: number;
  }) => {
    // Reset state for a new run
    setSteps(INITIAL_STEPS);
    setLogs([]);
    setSegments([]);
    setReels([]);
    setMeta(null);
    setPhase("generating");

    try {
      const { job_id } = await api.generate({
        url: params.url,
        provider: params.provider,
        model_size: params.modelSize,
        max_segments: params.maxSegments,
      });
      setJobId(job_id);
    } catch (e) {
      setPhase("input");
      addToast("error", e instanceof Error ? e.message : "Failed to start job");
    }
  };

  useSSE(jobId, {
    onMetadata: setMeta,

    onProgress: (step, _total, message) => {
      setSteps((prev) =>
        prev.map((s) => ({
          ...s,
          status:
            s.id === step
              ? "active"
              : s.id < step
              ? "done"
              : s.status === "active"
              ? "waiting"
              : s.status,
        })),
      );
      setLogs((prev) => [
        ...prev,
        { id: crypto.randomUUID(), level: "info", message },
      ]);
    },

    onStepDone: (step) => setStepStatus(step, "done"),

    onSegments: (segs) => {
      setSegments(segs);
    },

    onReelComplete: (reel) => {
      setReels((prev) => [...prev, reel]);
    },

    onLog: (entry) => {
      setLogs((prev) => [...prev.slice(-199), entry]);
    },

    onDone: async (count) => {
      // Mark all steps done
      setSteps((prev) => prev.map((s) => ({ ...s, status: "done" })));
      setPhase("done");
      addToast("success", `${count} reel${count !== 1 ? "s" : ""} generated successfully!`);

      // Fetch final reel list in case we missed any SSE events
      if (jobId) {
        try {
          const finalReels = await api.getReels(jobId);
          setReels(finalReels);
        } catch {
          // non-fatal
        }
      }
    },

    onError: (message) => {
      setSteps((prev) =>
        prev.map((s) =>
          s.status === "active" ? { ...s, status: "error" } : s,
        ),
      );
      setPhase("done");
      addToast("error", `Pipeline failed: ${message}`);
    },
  });

  const overallProgress = calcProgress(steps);
  const isGenerating = phase === "generating";
  const showProgress = phase === "generating" || phase === "done";

  return (
    <div className="min-h-screen bg-[#0a0a0a] text-white">
      {/* Toasts */}
      <ToastContainer toasts={toasts} onRemove={removeToast} />

      {/* Config sidebar */}
      <ConfigSidebar
        open={configOpen}
        onClose={() => setConfigOpen(false)}
        onSaved={() => {
          addToast("success", "Config saved — takes effect on next run");
          setConfigOpen(false);
        }}
        onError={(msg) => addToast("error", msg)}
      />

      {/* Config toggle button (fixed bottom-right) */}
      <motion.button
        whileHover={{ scale: 1.08, boxShadow: "0 0 20px #FFD70044" }}
        whileTap={{ scale: 0.95 }}
        onClick={() => setConfigOpen(true)}
        className="fixed bottom-6 right-6 z-30 w-12 h-12 rounded-full bg-[#111] border border-[#222]
                   flex items-center justify-center text-[#888] hover:text-white hover:border-[#FFD700]/50
                   transition-colors shadow-xl"
        title="Open configuration"
      >
        ⚙
      </motion.button>

      {/* Main content */}
      <main className="max-w-4xl mx-auto px-4 py-12 space-y-10">
        {/* Input panel — always visible, shrinks when generating */}
        <motion.div
          animate={{ scale: isGenerating ? 0.97 : 1, opacity: isGenerating ? 0.85 : 1 }}
          transition={{ type: "spring", stiffness: 200, damping: 24 }}
        >
          <InputPanel onSubmit={handleSubmit} disabled={isGenerating} />
        </motion.div>

        {/* Pipeline progress */}
        <AnimatePresence>
          {showProgress && (
            <motion.div
              key="progress"
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              transition={{ type: "spring", stiffness: 200, damping: 28 }}
            >
              <PipelineProgress
                steps={steps}
                logs={logs}
                overallProgress={overallProgress}
              />
            </motion.div>
          )}
        </AnimatePresence>

        {/* Segments grid */}
        <AnimatePresence>
          {segments.length > 0 && (
            <motion.div
              key="segments"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
            >
              <SegmentsGrid segments={segments} />
            </motion.div>
          )}
        </AnimatePresence>

        {/* Output gallery */}
        <AnimatePresence>
          {reels.length > 0 && (
            <motion.div
              key="gallery"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
            >
              <OutputGallery reels={reels} />
            </motion.div>
          )}
        </AnimatePresence>

        {/* Footer */}
        <motion.footer
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.8 }}
          className="text-center text-xs text-[#333] pt-4 pb-2"
        >
          Reelify — automated short-form video generator
        </motion.footer>
      </main>
    </div>
  );
}
