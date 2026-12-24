// Status indicators. Every status has a distinct glyph shape AND a text label,
// so meaning never depends on colour alone (colour-blind safe, print safe).
const TONES = {
  good: { color: "var(--color-good)", glyph: "dot" },
  warning: { color: "var(--color-warning)", glyph: "triangle" },
  serious: { color: "var(--color-serious)", glyph: "diamond" },
  critical: { color: "var(--color-critical)", glyph: "square" },
  info: { color: "var(--color-info)", glyph: "ring" },
  active: { color: "var(--color-ink)", glyph: "half" },
};

const MAP = {
  // battery lifecycle
  HEALTHY: "good",
  AVAILABLE: "info",
  MAINTENANCE_REQUIRED: "warning",
  UNDER_MAINTENANCE: "active",
  FAULT: "critical",
  // connectivity
  ONLINE: "good",
  STALE: "serious",
  UNKNOWN: "info",
  // vehicle operation
  ACTIVE: "good",
  IN_MAINTENANCE: "active",
  OUT_OF_SERVICE: "critical",
  // tasks
  PENDING: "warning",
  ASSIGNED: "info",
  IN_PROGRESS: "active",
  COMPLETED: "good",
  FAILED: "critical",
  // severities / priorities
  CRITICAL: "critical",
  WARNING: "warning",
  INFO: "info",
  P1: "critical",
  P2: "serious",
  P3: "warning",
  P4: "info",
};

export function Glyph({ tone = "info", size = 8 }) {
  const { color, glyph } = TONES[tone] || TONES.info;
  const s = size;
  return (
    <svg width={s} height={s} viewBox="0 0 10 10" aria-hidden="true" className="shrink-0">
      {glyph === "dot" && <circle cx="5" cy="5" r="4.5" fill={color} />}
      {glyph === "ring" && <circle cx="5" cy="5" r="3.6" fill="none" stroke={color} strokeWidth="1.8" />}
      {glyph === "triangle" && <path d="M5 0.5 L9.6 9.3 H0.4 Z" fill={color} />}
      {glyph === "diamond" && <path d="M5 0.3 L9.7 5 L5 9.7 L0.3 5 Z" fill={color} />}
      {glyph === "square" && <rect x="0.8" y="0.8" width="8.4" height="8.4" fill={color} />}
      {glyph === "half" && (
        <>
          <circle cx="5" cy="5" r="4" fill="none" stroke={color} strokeWidth="1.4" />
          <path d="M5 1 A4 4 0 0 1 5 9 Z" fill={color} />
        </>
      )}
    </svg>
  );
}

export function toneOf(value) {
  return MAP[value] || "info";
}

export function StatusTag({ value, label, className = "" }) {
  if (!value) return <span className="text-ink-3">—</span>;
  const text = label ?? value.replaceAll("_", " ").toLowerCase();
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap ${className}`}>
      <Glyph tone={toneOf(value)} />
      <span className="first-letter:uppercase">{text}</span>
    </span>
  );
}

export function PriorityTag({ value }) {
  return (
    <span className="inline-flex items-center gap-1.5 font-mono text-[12px]">
      <Glyph tone={toneOf(value)} />
      {value}
    </span>
  );
}
