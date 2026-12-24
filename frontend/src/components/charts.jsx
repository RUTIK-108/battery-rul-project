// Shared chart pieces: one y-axis per chart, thin 2px lines, recessive grid,
// labelled threshold lines, and a hover tooltip on every chart.
export const AXIS = {
  stroke: "var(--color-line-strong)",
  tick: { fill: "var(--color-ink-3)", fontSize: 11 },
  tickLine: false,
};
export const GRID = { stroke: "var(--color-line)", strokeDasharray: "0", vertical: false };

export function ChartTooltip({ active, payload, label, labelFormatter, valueFormatter }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-surface border border-line-strong rounded-[3px] px-2.5 py-1.5 text-[12px] shadow-[0_2px_6px_rgba(0,0,0,.06)]">
      <div className="text-ink-3 mb-0.5">{labelFormatter ? labelFormatter(label) : label}</div>
      {payload.map((p) => (
        <div key={p.dataKey} className="flex items-center gap-2">
          <span className="inline-block w-2.5 h-[2px]" style={{ background: p.color }} />
          <span className="text-ink-2">{p.name}</span>
          <span className="num ml-auto pl-3 font-medium">{valueFormatter ? valueFormatter(p.value, p) : p.value}</span>
        </div>
      ))}
    </div>
  );
}

export function Legend({ items }) {
  return (
    <div className="flex items-center gap-4 text-[12px] text-ink-2">
      {items.map((it) => (
        <span key={it.label} className="inline-flex items-center gap-1.5">
          <span className="inline-block w-3.5 h-[2px]" style={{ background: it.color }} />
          {it.label}
        </span>
      ))}
    </div>
  );
}
