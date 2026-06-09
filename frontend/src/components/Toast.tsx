import { AnimatePresence, motion } from "framer-motion";
import type { Toast as ToastType } from "../types";

interface Props {
  toasts: ToastType[];
  onRemove: (id: string) => void;
}

export function ToastContainer({ toasts, onRemove }: Props) {
  return (
    <div className="fixed top-4 right-4 z-50 flex flex-col gap-2 pointer-events-none">
      <AnimatePresence mode="popLayout">
        {toasts.map((t) => (
          <motion.div
            key={t.id}
            layout
            initial={{ opacity: 0, x: 80, scale: 0.9 }}
            animate={{ opacity: 1, x: 0, scale: 1 }}
            exit={{ opacity: 0, x: 80, scale: 0.9 }}
            transition={{ type: "spring", stiffness: 400, damping: 30 }}
            className="pointer-events-auto"
          >
            <div
              className={`flex items-center gap-3 px-4 py-3 rounded-xl border shadow-2xl min-w-[280px] cursor-pointer
                ${t.type === "success"
                  ? "bg-[#111] border-[#22c55e]/40 text-[#22c55e]"
                  : "bg-[#111] border-[#ef4444]/40 text-[#ef4444]"
                }`}
              onClick={() => onRemove(t.id)}
            >
              <span className="text-lg">
                {t.type === "success" ? "✓" : "✕"}
              </span>
              <p className="text-sm font-medium text-white flex-1">{t.message}</p>
            </div>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
}
