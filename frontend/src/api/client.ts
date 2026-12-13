import { HealthResponse, HiringRequestPayload, RunResponse } from "../types/brief";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/+$/, "");

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `Request failed with status ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) {
        detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // Ignore JSON parse failure on error body
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE}/api/health`);
  return handleJson<HealthResponse>(res);
}

export async function startScoutRun(payload: HiringRequestPayload): Promise<RunResponse> {
  const res = await fetch(`${API_BASE}/api/runs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleJson<RunResponse>(res);
}

export async function resumeScoutRun(threadId: string, resumeData: unknown): Promise<RunResponse> {
  const res = await fetch(`${API_BASE}/api/runs/${encodeURIComponent(threadId)}/resume`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ resume_data: resumeData }),
  });
  return handleJson<RunResponse>(res);
}

export function getExportUrl(threadId: string, format: "json" | "markdown"): string {
  return `${API_BASE}/api/runs/${encodeURIComponent(threadId)}/export?format=${format}`;
}
