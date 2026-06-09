import { motion, AnimatePresence } from "framer-motion";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { AppConfig } from "../types";

interface Props {
  open: boolean;
  onClose: () => void;
  onSaved: () => void;
  onError: (msg: string) => void;
}

function Slider({
  label,
  sublabel,
  value,
  min,
  max,
  step,
  onChange,
}: {
  label: string;
  sublabel?: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (v: number) => void;
}) {
  return (
    <div>
      <div className="flex justify-between mb-1">
        <span className="text-sm text-white">{label}</span>
        <span className="text-sm text-[#FFD700] font-mono">{value}</span>
      </div>
      {sublabel && <p className="text-xs text-[#555] mb-1.5">{sublabel}</p>}
      <input
        type="range"
        min={min}
        max={max}
        step={step ?? 1}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full accent-[#FFD700]"
      />
    </div>
  );
}

export function ConfigSidebar({ open, onClose, onSaved, onError }: Props) {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (open && !config) {
      api.getConfig().then(setConfig).catch(() => onError("Failed to load config"));
    }
  }, [open, config, onError]);

  const update = <K extends keyof AppConfig>(
    section: K,
    field: keyof AppConfig[K],
    value: AppConfig[K][keyof AppConfig[K]],
  ) => {
    setConfig((prev) =>
      prev
        ? {
            ...prev,
            [section]: { ...prev[section], [field]: value },
          }
        : prev,
    );
  };

  const handleSave = async () => {
    if (!config) return;
    setSaving(true);
    try {
      await api.putConfig(config);
      onSaved();
    } catch (e) {
      onError(e instanceof Error ? e.message : "Save failed");
    } finally {
      setSaving(false);
    }
  };

  return (
    <AnimatePresence>
      {open && (
        <>
          {/* Backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 bg-black/50 z-40 backdrop-blur-sm"
          />

          {/* Panel */}
          <motion.aside
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{ type: "spring", stiffness: 280, damping: 32 }}
            className="fixed right-0 top-0 bottom-0 w-80 bg-[#111] border-l border-[#222] z-50 flex flex-col overflow-hidden"
          >
            {/* Header */}
            <div className="flex items-center justify-between px-5 py-4 border-b border-[#222]">
              <h2 className="text-base font-semibold text-white">Configuration</h2>
              <button
                onClick={onClose}
                className="text-[#888] hover:text-white transition-colors text-lg w-8 h-8 flex items-center justify-center"
              >
                ✕
              </button>
            </div>

            {/* Body */}
            <div className="flex-1 overflow-y-auto px-5 py-5 space-y-7">
              {!config ? (
                <div className="space-y-3">
                  {[1, 2, 3, 4].map((i) => (
                    <div key={i} className="h-8 rounded-lg bg-[#1a1a1a] animate-pulse" />
                  ))}
                </div>
              ) : (
                <>
                  {/* Whisper */}
                  <section>
                    <h3 className="text-xs text-[#555] uppercase tracking-wider mb-4">
                      Transcription
                    </h3>
                    <div className="space-y-4">
                      <div>
                        <label className="text-sm text-white block mb-1.5">
                          Whisper Device
                        </label>
                        <div className="flex rounded-xl border border-[#222] overflow-hidden bg-[#1a1a1a]">
                          {(["cpu", "cuda"] as const).map((d) => (
                            <button
                              key={d}
                              onClick={() => update("whisper", "device", d)}
                              className={`flex-1 py-2.5 text-sm font-medium transition-colors ${
                                config.whisper.device === d
                                  ? "bg-[#FFD700] text-black"
                                  : "text-[#888] hover:text-white"
                              }`}
                            >
                              {d.toUpperCase()}
                            </button>
                          ))}
                        </div>
                      </div>
                    </div>
                  </section>

                  {/* Captions */}
                  <section>
                    <h3 className="text-xs text-[#555] uppercase tracking-wider mb-4">
                      Captions
                    </h3>
                    <div className="space-y-5">
                      <div>
                        <label className="text-sm text-white block mb-1.5">Font name</label>
                        <input
                          type="text"
                          value={config.captions.font}
                          onChange={(e) => update("captions", "font", e.target.value)}
                          className="w-full bg-[#1a1a1a] border border-[#222] rounded-xl px-3 py-2.5 text-white text-sm
                                     focus:outline-none focus:border-[#FFD700] transition-colors"
                        />
                      </div>

                      <Slider
                        label="Font size"
                        value={config.captions.font_size}
                        min={28}
                        max={120}
                        onChange={(v) => update("captions", "font_size", v)}
                      />

                      <Slider
                        label="Words per group"
                        value={config.captions.words_per_group}
                        min={1}
                        max={5}
                        onChange={(v) => update("captions", "words_per_group", v)}
                      />

                      <div>
                        <label className="text-sm text-white block mb-1.5">
                          Highlight color
                        </label>
                        <div className="flex gap-3 items-center">
                          <input
                            type="color"
                            value={config.captions.highlight_color}
                            onChange={(e) => update("captions", "highlight_color", e.target.value)}
                            className="w-10 h-10 rounded-lg border border-[#333] bg-transparent cursor-pointer"
                          />
                          <span className="text-sm font-mono text-[#888]">
                            {config.captions.highlight_color}
                          </span>
                        </div>
                      </div>
                    </div>
                  </section>

                  {/* Face tracking */}
                  <section>
                    <h3 className="text-xs text-[#555] uppercase tracking-wider mb-4">
                      Face Tracking
                    </h3>
                    <Slider
                      label="Crop smoothness (EMA α)"
                      sublabel="Lower = smoother pan, Higher = snappier tracking"
                      value={config.face_tracking.ema_alpha}
                      min={0}
                      max={1}
                      step={0.01}
                      onChange={(v) => update("face_tracking", "ema_alpha", v)}
                    />
                  </section>

                  {/* Output */}
                  <section>
                    <h3 className="text-xs text-[#555] uppercase tracking-wider mb-4">
                      Output Quality
                    </h3>
                    <Slider
                      label="CRF (quality)"
                      sublabel="Lower = better quality, larger file"
                      value={config.output.crf}
                      min={18}
                      max={28}
                      onChange={(v) => update("output", "crf", v)}
                    />
                  </section>
                </>
              )}
            </div>

            {/* Footer */}
            <div className="px-5 py-4 border-t border-[#222]">
              <motion.button
                whileHover={{ scale: 1.02 }}
                whileTap={{ scale: 0.98 }}
                onClick={handleSave}
                disabled={saving || !config}
                className="w-full py-3 rounded-xl font-semibold text-sm text-black
                           bg-gradient-to-r from-[#FFD700] to-[#FFA500]
                           disabled:opacity-40 disabled:cursor-not-allowed transition-opacity"
              >
                {saving ? "Saving…" : "Save Config"}
              </motion.button>
              <p className="text-xs text-[#444] text-center mt-2">
                Changes apply on the next run
              </p>
            </div>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}
