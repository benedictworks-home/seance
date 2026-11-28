"use client";

export function Spinner() {
  return (
    <span
      className="inline-block w-4 h-4 rounded-full border-2 animate-spin"
      style={{
        borderColor: "var(--accent-dim)",
        borderTopColor: "var(--accent)",
      }}
    />
  );
}
