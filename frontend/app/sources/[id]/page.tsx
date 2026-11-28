"use client";

import { useState, useEffect, useCallback } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api, Capture } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";
import { Spinner } from "@/components/Spinner";
import { ErrorBox } from "@/components/ErrorBox";

function fmt(iso: string) {
  return new Date(iso).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function CaptureRow({
  cap,
  sourceId,
}: {
  cap: Capture;
  sourceId: string;
}) {
  const isGhost = cap.is_ghost;
  return (
    <li
      className="rounded px-4 py-3 space-y-1"
      style={{
        background: isGhost ? "#11112a" : "var(--surface)",
        border: `1px solid ${isGhost ? "var(--ghost)" : "var(--border)"}`,
      }}
    >
      <div className="flex flex-wrap items-center gap-2 text-xs">
        {isGhost && (
          <span style={{ color: "var(--ghost)" }} className="font-semibold">
            👻 Ghost (Wayback)
          </span>
        )}
        <StatusBadge status={cap.status} />
        <span style={{ color: "var(--text-muted)" }}>{fmt(cap.captured_at)}</span>
        {cap.archived_at && (
          <span style={{ color: "var(--ghost)" }}>
            archived {fmt(cap.archived_at)}
          </span>
        )}
        {cap.status_code > 0 && (
          <span style={{ color: "var(--text-muted)" }}>HTTP {cap.status_code}</span>
        )}
        {cap.truncated && (
          <span style={{ color: "var(--warn)" }}>truncated</span>
        )}
      </div>
      <div className="text-xs" style={{ color: "var(--text-muted)" }}>
        {cap.final_url !== cap.requested_url && (
          <span>→ {cap.final_url} · </span>
        )}
        {cap.content_type && <span>{cap.content_type} · </span>}
        {cap.normalized_sha256 && (
          <span
            className="font-mono"
            title={cap.normalized_sha256}
          >
            {cap.normalized_sha256.slice(0, 12)}…
          </span>
        )}
      </div>
      {cap.id && cap.status === "ok" && (
        <div className="flex gap-3 pt-1 text-xs">
          <Link
            href={`/captures/${cap.id}/certificate`}
            style={{ color: "var(--accent)" }}
            className="hover:underline"
          >
            🔖 Certificate
          </Link>
          <Link
            href={`/sources/${sourceId}/diff?from=${cap.id}`}
            style={{ color: "var(--accent)" }}
            className="hover:underline"
          >
            ⇄ Diff
          </Link>
        </div>
      )}
      {cap.error_reason && (
        <div className="text-xs" style={{ color: "var(--error)" }}>
          {cap.error_reason}
        </div>
      )}
    </li>
  );
}

export default function SourcePage() {
  const params = useParams<{ id: string }>();
  const sourceId = params.id;

  const [captures, setCaptures] = useState<Capture[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [capturing, setCapturing] = useState(false);
  const [captureError, setCaptureError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setCaptures(await api.listCaptures(sourceId));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [sourceId]);

  useEffect(() => { load(); }, [load]);

  async function handleCapture() {
    setCapturing(true);
    setCaptureError("");
    try {
      await api.triggerCapture(sourceId);
      await load();
    } catch (e: unknown) {
      setCaptureError(e instanceof Error ? e.message : String(e));
    } finally {
      setCapturing(false);
    }
  }

  const url = captures[0]?.requested_url ?? "…";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="text-xs mb-1" style={{ color: "var(--text-muted)" }}>
            <Link href="/" className="hover:underline">Home</Link> /
          </div>
          <h1
            className="text-lg font-bold break-all"
            style={{ color: "var(--accent)" }}
          >
            {url}
          </h1>
        </div>
        <button
          onClick={handleCapture}
          disabled={capturing}
          className="px-4 py-2 rounded text-sm font-semibold flex items-center gap-2 no-print"
          style={{
            background: capturing ? "var(--accent-dim)" : "var(--accent)",
            color: "#000",
            cursor: capturing ? "not-allowed" : "pointer",
          }}
        >
          {capturing && <Spinner />}
          {capturing ? "Capturing…" : "↺ Capture again"}
        </button>
      </div>

      {captureError && <ErrorBox message={captureError} />}

      {/* Diff link instructions */}
      <p className="text-xs" style={{ color: "var(--text-muted)" }}>
        Click <strong>⇄ Diff</strong> on a capture to compare it against another.
      </p>

      {loading && <div className="flex justify-center py-8"><Spinner /></div>}
      {error && <ErrorBox message={error} />}

      {!loading && !error && captures.length === 0 && (
        <p className="text-sm text-center py-8" style={{ color: "var(--text-muted)" }}>
          No captures yet.
        </p>
      )}

      {!loading && captures.length > 0 && (
        <ul className="space-y-3">
          {captures.map((c) => (
            <CaptureRow key={c.id ?? c.captured_at} cap={c} sourceId={sourceId} />
          ))}
        </ul>
      )}
    </div>
  );
}
