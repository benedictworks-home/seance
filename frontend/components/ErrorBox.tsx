"use client";

export function ErrorBox({ message }: { message: string }) {
  return (
    <div
      className="rounded px-4 py-3 text-sm"
      style={{
        background: "#1f0a0a",
        border: "1px solid var(--error)",
        color: "var(--error)",
      }}
    >
      ⚠ {message}
    </div>
  );
}
