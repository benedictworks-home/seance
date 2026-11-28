"use client";

import { useState, useEffect, useCallback } from "react";
import Link from "next/link";
import { api, Source } from "@/lib/api";
import { Spinner } from "@/components/Spinner";
import { ErrorBox } from "@/components/ErrorBox";

export default function HomePage() {
  const [sources, setSources] = useState<Source[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [url, setUrl] = useState("");
  const [summoning, setSummoning] = useState(false);
  const [summonError, setSummonError] = useState("");

  const fetchSources = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setSources(await api.listSources());
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchSources(); }, [fetchSources]);

  async function handleSummon(e: React.FormEvent) {
    e.preventDefault();
    if (!url.trim()) return;
    setSummoning(true);
    setSummonError("");
    try {
      const source = await api.createSource(url.trim());
      await api.triggerCapture(source.id);
      setUrl("");
      await fetchSources();
    } catch (e: unknown) {
      setSummonError(e instanceof Error ? e.message : String(e));
    } finally {
      setSummoning(false);
    }
  }

  return (
    <div className="space-y-10">
      {/* Hero */}
      <div className="text-center space-y-2">
        <div className="text-5xl">👻</div>
        <h1 className="text-3xl font-bold" style={{ color: "var(--accent)" }}>
          Summon a Source
        </h1>
        <p className="text-sm" style={{ color: "var(--text-muted)" }}>
          Capture a URL, detect what changes, resurrect dead pages, certify what
          it said.
        </p>
      </div>

      {/* Summon form */}
      <form
        onSubmit={handleSummon}
        className="flex gap-2 max-w-2xl mx-auto"
      >
        <input
          type="url"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://example.com"
          required
          className="flex-1 rounded px-4 py-2 text-sm outline-none"
          style={{
            background: "var(--surface2)",
            border: "1px solid var(--border)",
            color: "var(--text)",
          }}
        />
        <button
          type="submit"
          disabled={summoning}
          className="px-5 py-2 rounded text-sm font-semibold flex items-center gap-2"
          style={{
            background: summoning ? "var(--accent-dim)" : "var(--accent)",
            color: "#000",
            cursor: summoning ? "not-allowed" : "pointer",
          }}
        >
          {summoning && <Spinner />}
          {summoning ? "Summoning…" : "✦ Summon"}
        </button>
      </form>

      {summonError && <ErrorBox message={summonError} />}

      {/* Sources list */}
      <section>
        <h2
          className="text-xs uppercase tracking-widest mb-4"
          style={{ color: "var(--text-muted)" }}
        >
          Watched Sources
        </h2>

        {loading && (
          <div className="flex justify-center py-8">
            <Spinner />
          </div>
        )}
        {error && <ErrorBox message={error} />}

        {!loading && !error && sources.length === 0 && (
          <p className="text-sm text-center py-8" style={{ color: "var(--text-muted)" }}>
            No sources yet. Summon your first URL above.
          </p>
        )}

        {!loading && sources.length > 0 && (
          <ul className="space-y-2">
            {sources.map((s) => (
              <li key={s.id}>
                <Link
                  href={`/sources/${s.id}`}
                  className="flex items-center justify-between rounded px-4 py-3 group"
                  style={{
                    background: "var(--surface)",
                    border: "1px solid var(--border)",
                  }}
                >
                  <span
                    className="text-sm truncate max-w-xs group-hover:underline"
                    style={{ color: "var(--accent)" }}
                  >
                    {s.url}
                  </span>
                  {s.label && (
                    <span
                      className="text-xs ml-2"
                      style={{ color: "var(--text-muted)" }}
                    >
                      {s.label}
                    </span>
                  )}
                  <span
                    className="text-xs ml-auto"
                    style={{ color: "var(--text-muted)" }}
                  >
                    →
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
