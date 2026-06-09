import { useEffect, useRef } from "react";
import { API_URL } from "../lib/api";
import type { LogEntry, Reel, Segment, VideoMeta } from "../types";

export interface SSEHandlers {
  onProgress?: (step: number, total: number, message: string) => void;
  onStepDone?: (step: number) => void;
  onMetadata?: (meta: VideoMeta) => void;
  onSegments?: (segments: Segment[]) => void;
  onReelComplete?: (reel: Reel) => void;
  onLog?: (entry: LogEntry) => void;
  onDone?: (count: number) => void;
  onError?: (message: string) => void;
}

export function useSSE(jobId: string | null, handlers: SSEHandlers) {
  // Keep handlers ref stable so effect doesn't retrigger on every render
  const handlersRef = useRef(handlers);
  handlersRef.current = handlers;

  useEffect(() => {
    if (!jobId) return;

    const es = new EventSource(`${API_URL}/api/jobs/${jobId}/stream`);
    let closed = false;

    es.onmessage = (e: MessageEvent) => {
      let event: Record<string, unknown>;
      try {
        event = JSON.parse(e.data as string);
      } catch {
        return;
      }

      const h = handlersRef.current;
      const type = event.type as string;

      if (type === "progress") {
        h.onProgress?.(
          event.step as number,
          event.total as number,
          event.message as string,
        );
      } else if (type === "step_done") {
        h.onStepDone?.(event.step as number);
      } else if (type === "metadata") {
        h.onMetadata?.(event.data as VideoMeta);
      } else if (type === "segments") {
        h.onSegments?.(event.data as Segment[]);
      } else if (type === "reel_complete") {
        h.onReelComplete?.(event as unknown as Reel);
      } else if (type === "log") {
        h.onLog?.({
          id: crypto.randomUUID(),
          level: (event.level as LogEntry["level"]) ?? "info",
          message: event.message as string,
        });
      } else if (type === "done") {
        h.onDone?.(event.count as number);
        if (!closed) {
          closed = true;
          es.close();
        }
      } else if (type === "error") {
        h.onError?.(event.message as string);
        if (!closed) {
          closed = true;
          es.close();
        }
      }
    };

    es.onerror = () => {
      if (!closed) {
        handlersRef.current.onError?.("Connection to server lost.");
        closed = true;
        es.close();
      }
    };

    return () => {
      if (!closed) {
        closed = true;
        es.close();
      }
    };
  }, [jobId]);
}
