import { NavLink, Outlet } from "react-router-dom";
import { usePolling } from "../hooks/usePolling";
import { api } from "../services/api";
import { Glyph } from "./Status";

const NAV = [
  { to: "/", label: "Fleet overview", end: true },
  { to: "/vehicles", label: "Vehicles" },
  { to: "/battery", label: "Battery health" },
  { to: "/maintenance", label: "Maintenance" },
  { to: "/alerts", label: "Alerts & faults" },
];

function SystemStatus() {
  const { data, error } = usePolling(api.health, [], 10000);
  const ok = data?.status === "ok" && !error;
  return (
    <div className="px-4 py-3 border-t border-line text-[12px] space-y-1">
      <div className="flex items-center gap-2">
        <Glyph tone={ok ? "good" : "critical"} />
        <span>{ok ? "Backend healthy" : error ? "Backend unreachable" : "Backend degraded"}</span>
      </div>
      <div className="text-ink-3">
        Model <span className="font-mono">{data?.model_version ?? "—"}</span>
      </div>
      <div className="text-ink-3">Refresh every 4 s</div>
    </div>
  );
}

export default function Layout() {
  return (
    <div className="h-full grid grid-cols-[208px_1fr]">
      <aside className="bg-surface border-r border-line flex flex-col">
        <div className="px-4 h-12 flex items-center border-b border-line">
          <div>
            <div className="font-semibold tracking-tight text-[14px]">Fleet Battery Ops</div>
            <div className="text-[11px] text-ink-3 -mt-0.5">RUL monitoring &amp; maintenance</div>
          </div>
        </div>
        <nav className="py-2 flex-1">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                `block px-4 py-1.5 border-l-2 ${
                  isActive ? "border-ink text-ink font-medium bg-sunken" : "border-transparent text-ink-2 hover:text-ink"
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="px-4 py-2 text-[11px] text-ink-3 leading-snug border-t border-line">
          Telemetry is <strong className="text-ink-2 font-medium">simulated</strong>: real lab cycle data replayed per
          vehicle; temperature is synthetic.
        </div>
        <SystemStatus />
      </aside>
      <main className="overflow-auto">
        <div className="max-w-[1320px] mx-auto px-6 py-5">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
