"use client";

import { useState, useEffect } from "react";
import { useParams, useSearchParams } from "next/navigation";
import Link from "next/link";
import { api, Capture, DiffResult } from "@/lib/api";
import { Spinner } from "@/components/Spinner";
import { ErrorBox } from "@/components/ErrorBox";

function fmt(iso: string) {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "short", timeStyle: "short" });
}

function UnifiedDiff({ text }: { text: string }) {
  const lines = text.split("\n");
  return (
    <pre
      className="text-xs overflow-x-auto rounded p-3"
      style={{ background: "var(--surface2)", border: "1px solid var(--border)" }}
    >
      {lines.map((line, i) => {
        let color = "var(--text)";
        if (line.startsWith("+") && !line.startsWith("+++")) color = "var(--ok)";
        else if (line.startsWith("-") && !line.startsWith("---")) color = "var(--error)";
        else if (line.startsWith("@@")) color = "var(--ghost)";
        else if (line.startsWith("+++") || line.startsWith("---")) color = "var(--text-muted)";
        return (
          <span key={i} style={{ color }} className="block">
            {line}
          </span>
        );
      })}
    </pre>
  );
}

function JsonDiff({ changes }: { changes: DiffResult["diff"]["changes"] }) {
  if (!changes || changes.length === 0) {
    return <p className="text-sm" style={{ color: "var(--text-muted)" }}>No field-level changes detected.</p>;
  }
  return (
    <ul className="space-y-2 text-xs font-mono">
      {changes.map((c, i) => (
        <li
          key={i}
          className="rounded px-3 py-2"
          style={{ background: "var(--surface2)", border: "1px solid var(--border)" }}
        >
          <span style={{ color: "var(--ghost)" }}>{c.path}</span>
          {c.op === "added" && (
            <span style={{ color: "var(--ok)" }}> + {JSON.stringify(c.new)}</span>
          )}
          {c.op === "removed" && (
            <span style={{ color: "var(--error)" }}> − {JSON.stringify(c.old)}</span>
          )}
          {!c.op && (
            <>
              <span style={{ color: "var(--error)" }}> {JSON.stringify(c.old)}</span>
              <span style={{ color: "var(--text-muted)" }}> → </span>
              <span style={{ color: "var(--ok)" }}>{JSON.stringify(c.new)}</span>
            </>
          )}
        </li>
      ))}
    </ul>
  );
}

export default function DiffPage() {
  const params = useParams<{ id: string }>();
  const searchParams = useSearchParams();
  const sourceId = params.id;

  const [captures, setCaptures] = useState<Capture[]>([]);
  const [fromId, setFromId] = useState(searchParams.get("from") ?? "");
  const [toId, setToId] = useState("");
  const [diff, setDiff] = useState<DiffResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [diffLoading, setDiffLoading] = useState(false);
  const [error, setError] = useState("");
  const [diffError, setDiffError] = useState("");

  useEffect(() => {
    api.listCaptures(sourceId)
      .then((cs) => {
        setCaptures(cs.filter((c) => c.status === "ok" && c.id));
        setLoading(false);
      })
      .catch((e: unknown) => {
        setError(e instanceof Error ? e.message : String(e));
        setLoading(false);
      });
  }, [sourceId]);

  async function handleCompare(e: React.FormEvent) {
    e.preventDefault();
    if (!fromId || !toId || fromId === toId) return;
    setDiffLoading(true);
    setDiffError("");
    setDiff(null);
    try {
      setDiff(await api.getDiff(fromId, toId));
    } catch (e: unknown) {
      setDiffError(e instanceof Error ? e.message : String(e));
    } finally {
      setDiffLoading(false);
    }
  }

  const okCaptures = captures;

  return (
    <div className="space-y-6">
      <div>
        <div className="text-xs mb-1" style={{ color: "var(--text-muted)" }}>
          <Link href="/" className="hover:underline">Home</Link> /{" "}
          <Link href={`/sources/${sourceId}`} className="hover:underline">Source</Link> /
        </div>
        <h1 className="text-xl font-bold" style={{ color: "var(--accent)" }}>
          ⇄ Diff
        </h1>
      </div>

      {loading && <div className="flex justify-center py-8"><Spinner /></div>}
      {error && <ErrorBox message={error} />}

      {!loading && !error && (
        <form onSubmit={handleCompare} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>
                From capture
              </label>
              <select
                value={fromId}
                onChange={(e) => setFromId(e.target.value)}
                required
                className="w-full rounded px-3 py-2 text-xs"
                style={{
                  background: "var(--surface2)",
                  border: "1px solid var(--border)",
                  color: "var(--text)",
                }}
              >
                <option value="">— select —</option>
                {okCaptures.map((c) => (
                  <option key={c.id} value={c.id!}>
                    {fmt(c.captured_at)}{c.is_ghost ? " 👻" : ""}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>
                To capture
              </label>
              <select
                value={toId}
                onChange={(e) => setToId(e.target.value)}
                required
                className="w-full rounded px-3 py-2 text-xs"
                style={{
                  background: "var(--surface2)",
                  border: "1px solid var(--border)",
                  color: "var(--text)",
                }}
              >
                <option value="">— select —</option>
                {okCaptures.map((c) => (
                  <option key={c.id} value={c.id!}>
                    {fmt(c.captured_at)}{c.is_ghost ? " 👻" : ""}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <button
            type="submit"
            disabled={diffLoading || !fromId || !toId}
            className="px-5 py-2 rounded text-sm font-semibold flex items-center gap-2"
            style={{
              background: diffLoading ? "var(--accent-dim)" : "var(--accent)",
              color: "#000",
              cursor: diffLoading || !fromId || !toId ? "not-allowed" : "pointer",
            }}
          >
            {diffLoading && <Spinner />}
            {diffLoading ? "Comparing…" : "Compare"}
          </button>
        </form>
      )}

      {diffError && <ErrorBox message={diffError} />}

      {diff && (
        <section className="space-y-4">
          <div
            className="flex flex-wrap gap-4 text-xs rounded px-4 py-3"
            style={{ background: "var(--surface)", border: "1px solid var(--border)" }}
          >
            <span>Kind: <strong style={{ color: "var(--accent)" }}>{diff.diff.kind}</strong></span>
            {diff.diff.added_lines !== undefined && (
              <span style={{ color: "var(--ok)" }}>+{diff.diff.added_lines} lines</span>
            )}
            {diff.diff.removed_lines !== undefined && (
              <span style={{ color: "var(--error)" }}>−{diff.diff.removed_lines} lines</span>
            )}
            {diff.diff.kind === "unchanged" && (
              <span style={{ color: "var(--text-muted)" }}>
                Content is identical.
              </span>
            )}
          </div>

          {diff.diff.unified_diff && (
            <UnifiedDiff text={diff.diff.unified_diff} />
          )}
          {diff.diff.changes && (
            <JsonDiff changes={diff.diff.changes} />
          )}
        </section>
      )}
    </div>
  );
}