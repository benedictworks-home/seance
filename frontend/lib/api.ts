// Séance API client — typed wrappers around the FastAPI backend.

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export interface Source {
  id: string;
  url: string;
  label: string | null;
  created_at: string | null;
  watch_schedule: string | null;
}

export interface Capture {
  id: string | null;
  source_id: string;
  requested_url: string;
  final_url: string;
  captured_at: string;
  adapter: string;
  status_code: number;
  status: string;
  error_reason: string | null;
  content_type: string | null;
  raw_sha256: string | null;
  normalized_sha256: string | null;
  normalizer_version: string | null;
  normalization_fallback: boolean;
  truncated: boolean;
  storage_path: string | null;
  archived_at: string | null;
  is_ghost: boolean;
}

export interface DiffResult {
  from_capture_id: string;
  to_capture_id: string;
  diff: {
    kind: string;
    unified_diff?: string;
    added_lines?: number;
    removed_lines?: number;
    changes?: Array<{ path: string; old: unknown; new: unknown; op?: string }>;
    content_type?: string;
    from_size?: number;
    to_size?: number;
  };
}

export interface Certificate {
  certificate_id: string;
  source_url: string;
  capture_id: string;
  captured_at: string;
  raw_sha256: string;
  normalized_sha256: string;
  previous_normalized_sha256: string | null;
  adapter: string;
  normalization_fallback: boolean;
  archived_at: string | null;
}

export interface VerifyResult {
  capture_id: string;
  verified: boolean;
  message: string;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`${res.status} ${text}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  listSources: () => req<Source[]>("/sources"),

  createSource: (url: string, label?: string) =>
    req<Source>("/sources", {
      method: "POST",
      body: JSON.stringify({ url, label: label ?? null }),
    }),

  listCaptures: (sourceId: string) =>
    req<Capture[]>(`/sources/${sourceId}/captures`),

  triggerCapture: (sourceId: string) =>
    req<Capture>(`/sources/${sourceId}/capture`, { method: "POST" }),

  getDiff: (fromId: string, toId: string) =>
    req<DiffResult>(`/captures/${fromId}/diff?against=${toId}`),

  getCertificate: (captureId: string) =>
    req<Certificate>(`/captures/${captureId}/certificate`),

  verifyCertificate: (captureId: string) =>
    req<VerifyResult>(`/certificates/verify?capture_id=${captureId}`),
};
