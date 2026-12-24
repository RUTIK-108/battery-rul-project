// Generic building blocks used by every page.

export function Panel({ title, meta, actions, children, className = "", flush = false }) {
  return (
    <section className={`bg-surface border border-line rounded-[3px] ${className}`}>
      {(title || actions) && (
        <header className="flex items-center gap-3 px-3 h-9 border-b border-line">
          <h2 className="text-[12px] font-semibold tracking-wide">{title}</h2>
          {meta && <span className="text-ink-3 text-[12px]">{meta}</span>}
          <div className="ml-auto flex items-center gap-2">{actions}</div>
        </header>
      )}
      <div className={flush ? "" : "p-3"}>{children}</div>
    </section>
  );
}

export function PageHeader({ title, description, children }) {
  return (
    <div className="flex items-end gap-4 mb-4">
      <div>
        <h1 className="text-[18px] font-semibold leading-tight">{title}</h1>
        {description && <p className="text-ink-2 mt-0.5">{description}</p>}
      </div>
      <div className="ml-auto flex items-center gap-2">{children}</div>
    </div>
  );
}

export function Notice({ tone = "critical", children }) {
  const border = tone === "critical" ? "border-critical" : "border-warning";
  return (
    <div className={`border-l-2 ${border} bg-surface border border-line px-3 py-2 mb-3 text-[12px]`} role="alert">
      {children}
    </div>
  );
}

export function Empty({ children }) {
  return <div className="text-ink-3 text-center py-8 text-[12px]">{children}</div>;
}

export function Loading() {
  return <div className="text-ink-3 py-8 text-center text-[12px]">Loading…</div>;
}

// A row of headline numbers separated by rules (not floating cards).
export function Figures({ items }) {
  return (
    <div className="grid bg-surface border border-line rounded-[3px]" style={{ gridTemplateColumns: `repeat(${items.length}, minmax(0, 1fr))` }}>
      {items.map((it, i) => (
        <div key={it.label} className={`px-4 py-3 ${i ? "border-l border-line" : ""}`}>
          <div className="text-[11px] uppercase tracking-wider text-ink-3">{it.label}</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="num text-[24px] font-semibold leading-none">{it.value}</span>
            {it.suffix && <span className="text-ink-3 text-[12px]">{it.suffix}</span>}
          </div>
          {it.note && <div className="mt-1.5 text-[12px] text-ink-2">{it.note}</div>}
        </div>
      ))}
    </div>
  );
}

export function KeyValue({ rows }) {
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1.5">
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-ink-3">{k}</dt>
          <dd className="num">{v}</dd>
        </div>
      ))}
    </dl>
  );
}
