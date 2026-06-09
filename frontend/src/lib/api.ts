import type { AppConfig, EnvInfo, Reel, Segment } from "../types";

export const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, init);
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  generate(body: {
    url: string;
    provider?: string;
    model_size?: string;
    max_segments?: number;
  }): Promise<{ job_id: string }> {
    return req("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },

  getSegments(jobId: string): Promise<Segment[]> {
    return req(`/api/jobs/${jobId}/segments`);
  },

  getReels(jobId: string): Promise<Reel[]> {
    return req(`/api/jobs/${jobId}/reels`);
  },

  getConfig(): Promise<AppConfig> {
    return req("/api/config");
  },

  putConfig(config: AppConfig): Promise<{ ok: boolean }> {
    return req("/api/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(config),
    });
  },

  getInfo(): Promise<EnvInfo> {
    return req("/api/info");
  },

  outputUrl(filename: string): string {
    return `${API_URL}/api/output/${encodeURIComponent(filename)}`;
  },

  thumbnailUrl(filename: string): string {
    return `${API_URL}/api/thumbnails/${encodeURIComponent(filename)}`;
  },
};
