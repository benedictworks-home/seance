"use client";

import { useState, useEffect } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api, Certificate } from "@/lib/api";
import { Spinner } from "@/components/Spinner";
import { ErrorBox } from "@/components/ErrorBox";

function HashRow({ label, value }: { label: string; value: string | null | undefined }) {
  if (!value) return null;
  return (
    <tr>
      <td
        className="pr-4 py-1 text-xs align-top whitespace-nowrap"
        style={{ color: "var(--text-muted)" }}
      >
        {label}
      </td>
      <td
        className="py-1 text-xs font-mono break-all"
        style={{ color: "var(--text)" }}
      >
        {value}
      </td>
    </tr>
  );
}

export default function CertificatePage() {
  const params = useParams<{ id: string }>();
  const captureId = params.id;

  const [cert, setCert] = useState<Certificate | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [verifying, setVerifying] = useState(false);
  const [verifyResult, setVerifyResult] = useState<{ verified: boolean; message: string } | null>(null);
  const [verifyError, setVerifyError] = useState("");

  useEffect(() => {
    api.getCertificate(captureId)
      .then((c) => { setCert(c); setLoading(false); })
      .catch((e: unknown) => {
        setError(e instanceof Error ? e.message : String(e));
        setLoading(false);
      });
  }, [captureId]);

  async function handleVerify() {
    setVerifying(true);
    setVerifyError("");
    setVerifyResult(null);
    try {
      const r = await api.verifyCertificate(captureId);
      setVerifyResult({ verified: r.verified, message: r.message });
    } catch (e: unknown) {
      setVerifyError(e instanceof Error ? e.message : String(e));
    } finally {
      setVerifying(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <div className="text-xs mb-1" style={{ color: "var(--text-muted)" }}>
          <Link href="/" className="hover:underline">Home</Link> /
        </div>
        <h1 className="text-xl font-bold" style={{ color: "var(--accent)" }}>
          🔖 Citation Certificate
        </h1>
      </div>

      {loading && <div className="flex justify-center py-8"><Spinner /></div>}
      {error && <ErrorBox message={error} />}

      {cert && (
        <div className="print-card space-y-6">
          {/* Certificate ID */}
          <div
            className="rounded px-5 py-4 space-y-1"
            style={{ background: "var(--surface)", border: "1px solid var(--border)" }}
          >
            <div className="text-xs" style={{ color: "var(--text-muted)" }}>
              Certificate ID
            </div>
            <div
              className="font-mono text-sm break-all"
              style={{ color: "var(--accent)" }}
            >
              {cert.certificate_id}
            </div>
          </div>

          {/* Details table */}
          <table className="w-full">
            <tbody>
              <HashRow label="Source URL" value={cert.source_url} />
              <HashRow label="Capture ID" value={cert.capture_id} />
              <HashRow label="Captured at" value={new Date(cert.captured_at).toLocaleString()} />
              <HashRow label="Adapter" value={cert.adapter} />
              {cert.archived_at && (
                <HashRow label="Archived at" value={new Date(cert.archived_at).toLocaleString()} />
              )}
              <HashRow label="SHA-256 (raw)" value={cert.raw_sha256} />
              <HashRow label="SHA-256 (normalized)" value={cert.normalized_sha256} />
              {cert.previous_normalized_sha256 && (
                <HashRow label="Previous SHA-256" value={cert.previous_normalized_sha256} />
              )}
              <HashRow
                label="Normalization fallback"
                value={String(cert.normalization_fallback)}
              />
            </tbody>
          </table>

          {/* Verify button */}
          <div className="flex flex-wrap items-center gap-4 no-print">
            <button
              onClick={handleVerify}
              disabled={verifying}
              className="px-5 py-2 rounded text-sm font-semibold flex items-center gap-2"
              style={{
                background: verifying ? "var(--accent-dim)" : "var(--accent)",
                color: "#000",
                cursor: verifying ? "not-allowed" : "pointer",
              }}
            >
              {verifying && <Spinner />}
              {verifying ? "Verifying…" : "✓ Verify now"}
            </button>

            <button
              onClick={() => window.print()}
              className="px-5 py-2 rounded text-sm font-semibold"
              style={{
                background: "var(--surface2)",
                border: "1px solid var(--border)",
                color: "var(--text)",
                cursor: "pointer",
              }}
            >
              🖨 Print
            </button>
          </div>

          {verifyError && <ErrorBox message={verifyError} />}

          {verifyResult && (
            <div
              className="rounded px-4 py-3 text-sm font-semibold"
              style={{
                background: verifyResult.verified ? "#0a1f0a" : "#1f0a0a",
                border: `1px solid ${verifyResult.verified ? "var(--ok)" : "var(--error)"}`,
                color: verifyResult.verified ? "var(--ok)" : "var(--error)",
              }}
            >
              {verifyResult.verified ? "✓ VERIFIED" : "✗ FAILED"} — {verifyResult.message}
            </div>
          )}

          {/* Print-only footer */}
          <div className="hidden print:block text-xs mt-8" style={{ color: "#666" }}>
            <p>Generated by Séance · Kiroween 2026</p>
            <p>Capture ID: {cert.capture_id}</p>
            <p>Certificate ID: {cert.certificate_id}</p>
          </div>
        </div>
      )}
    </div>
  );
}
