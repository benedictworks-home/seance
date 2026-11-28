import Link from "next/link";
import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Séance — Talk to the Dead Web",
  description:
    "Capture, diff, and certify web sources over time. Built for Kiroween 2026.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="min-h-screen" style={{ background: "var(--bg)", color: "var(--text)" }}>
        <header
          className="border-b px-6 py-4 flex items-center gap-3"
          style={{ borderColor: "var(--border)", background: "var(--surface)" }}
        >
          <span className="text-2xl select-none">👻</span>
          <Link
            href="/"
            className="text-lg font-bold tracking-wide"
            style={{ color: "var(--accent)" }}
          >
            Séance
          </Link>
          <span
            className="text-xs ml-2 hidden sm:inline"
            style={{ color: "var(--text-muted)" }}
          >
            Talk to the dead web
          </span>
        </header>
        <main className="px-4 py-8 max-w-4xl mx-auto">{children}</main>
        <footer
          className="text-center py-6 text-xs"
          style={{ color: "var(--text-muted)" }}
        >
          Kiroween 2026 · Resurrection category
        </footer>
      </body>
    </html>
  );
}