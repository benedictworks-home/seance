"use client";

const COLOR: Record<string, string> = {
  ok: "var(--ok)",
  http_error: "var(--error)",
  fetch_error: "var(--error)",
  internal_error: "var(--error)",
  robots_forbidden: "var(--warn)",
  robots_unavailable: "var(--warn)",
  ssrf_blocked: "var(--warn)",
};

export function StatusBadge({ status }: { status: string }) {
  const color = COLOR[status] ?? "var(--text-muted)";
  return (
    <span
      className="inline-block text-xs px-2 py-0.5 rounded font-mono"
      style={{ color, border: `1px solid ${color}`, background: "transparent" }}
    >
      {status}
    </span>
  );
}
