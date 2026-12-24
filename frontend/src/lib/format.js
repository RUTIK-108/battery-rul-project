export const fmt = {
  int: (v) => (v == null ? "—" : Math.round(v).toLocaleString()),
  num: (v, d = 1) => (v == null ? "—" : Number(v).toFixed(d)),
  temp: (v) => (v == null ? "—" : `${Number(v).toFixed(1)} °C`),
  volt: (v) => (v == null ? "—" : `${Number(v).toFixed(3)} V`),
  time: (v) => (v ? new Date(v).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "—"),
  dateTime: (v) =>
    v ? new Date(v).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "—",
  ago: (v) => {
    if (!v) return "never";
    const s = Math.max(0, (Date.now() - new Date(v).getTime()) / 1000);
    if (s < 60) return `${Math.round(s)}s ago`;
    if (s < 3600) return `${Math.round(s / 60)}m ago`;
    if (s < 86400) return `${Math.round(s / 3600)}h ago`;
    return `${Math.round(s / 86400)}d ago`;
  },
  label: (v) => (v ? v.replaceAll("_", " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase()) : "—"),
};
