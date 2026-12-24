import { useState } from "react";
import { Empty, Loading, Notice, PageHeader, Panel } from "../components/Panel";
import { Glyph, StatusTag, toneOf } from "../components/Status";
import { usePolling } from "../hooks/usePolling";
import { fmt } from "../lib/format";
import { api } from "../services/api";

const TYPES = [
  "", "OVER_TEMPERATURE", "BATTERY_STATE_CHANGED", "COMMUNICATION_LOST", "COMMUNICATION_RESTORED",
  "INVALID_TELEMETRY", "UNKNOWN_VEHICLE", "PREDICTION_FAILED", "PREDICTION_WARNING",
  "MAINTENANCE_TASK_CREATED", "MAINTENANCE_TASK_FAILED", "STATION_UNAVAILABLE", "COMMAND_DELIVERY_FAILED",
];

export default function Alerts() {
  const [severity, setSeverity] = useState("");
  const [type, setType] = useState("");
  const [vehicle, setVehicle] = useState("");
  const active = usePolling(api.activeAlerts);
  const events = usePolling(
    () => api.events({ severity: severity || undefined, event_type: type || undefined, vehicle_id: vehicle || undefined }),
    [severity, type, vehicle],
  );

  return (
    <>
      <PageHeader title="Alerts & faults" description="Conditions that are true now, and the full event log behind them." />
      {(active.error || events.error) && <Notice>{active.error || events.error}</Notice>}

      <Panel title="Active now" meta={active.data ? `${active.data.length} conditions` : ""} flush>
        {!active.data ? <Loading /> : !active.data.length ? <Empty>All vehicles reporting, no faults, no maintenance due.</Empty> : (
          <table className="tbl">
            <thead><tr><th>Severity</th><th>Condition</th><th>Vehicle</th><th>Battery</th><th>Detail</th></tr></thead>
            <tbody>
              {active.data.map((c, i) => (
                <tr key={i}>
                  <td><StatusTag value={c.severity} /></td>
                  <td>{fmt.label(c.kind)}</td>
                  <td className="font-mono">{c.vehicle_id}</td>
                  <td className="font-mono text-ink-2">{c.battery_id}</td>
                  <td className="text-ink-2">{c.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>

      <Panel
        title="Event log"
        meta={events.data ? `${events.data.total} events` : ""}
        className="mt-4"
        flush
        actions={
          <>
            <select className="field !w-auto" value={severity} onChange={(e) => setSeverity(e.target.value)} aria-label="Severity">
              <option value="">All severities</option>
              <option>CRITICAL</option><option>WARNING</option><option>INFO</option>
            </select>
            <select className="field !w-auto" value={type} onChange={(e) => setType(e.target.value)} aria-label="Event type">
              {TYPES.map((t) => <option key={t} value={t}>{t ? fmt.label(t) : "All event types"}</option>)}
            </select>
            <input className="field !w-28 font-mono" placeholder="EV-101" value={vehicle}
              onChange={(e) => setVehicle(e.target.value.toUpperCase())} aria-label="Vehicle" />
          </>
        }
      >
        {!events.data ? <Loading /> : !events.data.items.length ? <Empty>No events match.</Empty> : (
          <table className="tbl">
            <thead><tr><th>Time</th><th></th><th>Type</th><th>Vehicle</th><th>Message</th></tr></thead>
            <tbody>
              {events.data.items.map((e) => (
                <tr key={e.id}>
                  <td className="num text-ink-2 whitespace-nowrap">{fmt.dateTime(e.created_at)}</td>
                  <td title={e.severity}><Glyph tone={toneOf(e.severity)} /></td>
                  <td className="whitespace-nowrap">{fmt.label(e.event_type)}</td>
                  <td className="font-mono">{e.vehicle_id ?? <span className="text-ink-3">—</span>}</td>
                  <td className="text-ink-2">{e.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>
    </>
  );
}
