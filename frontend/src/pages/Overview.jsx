import { useNavigate } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AXIS, ChartTooltip, GRID } from "../components/charts";
import { Empty, Figures, Loading, Notice, PageHeader, Panel } from "../components/Panel";
import { Glyph, StatusTag, toneOf } from "../components/Status";
import { usePolling } from "../hooks/usePolling";
import { fmt } from "../lib/format";
import { api } from "../services/api";

function RulChart({ rows, thresholds }) {
  const data = rows
    .filter((r) => r.latest_rul_cycles != null)
    .map((r) => ({ id: r.vehicle_id, rul: Math.round(r.latest_rul_cycles), state: r.battery_state }))
    .sort((a, b) => a.rul - b.rul);
  if (!data.length) return <Empty>No predictions yet — waiting for telemetry.</Empty>;
  const maint = thresholds.maintenance_rul_cycles;
  const crit = thresholds.critical_rul_cycles;
  return (
    <ResponsiveContainer width="100%" height={Math.max(160, data.length * 30 + 40)}>
      <BarChart data={data} layout="vertical" margin={{ top: 18, right: 40, left: 4, bottom: 0 }} barCategoryGap={6}>
        <CartesianGrid {...GRID} horizontal={false} vertical />
        <XAxis type="number" {...AXIS} domain={[0, (max) => Math.max(1200, max)]} />
        <YAxis type="category" dataKey="id" {...AXIS} width={58} tick={{ ...AXIS.tick, fontFamily: "var(--font-mono)" }} />
        <Tooltip
          cursor={{ fill: "rgba(0,0,0,.035)" }}
          content={<ChartTooltip valueFormatter={(v) => `${v} cycles`} />}
        />
        <ReferenceLine x={maint} stroke="var(--color-ink-2)" strokeDasharray="3 3"
          label={{ value: `maintenance ≤ ${maint}`, position: "top", fill: "var(--color-ink-2)", fontSize: 11 }} />
        <ReferenceLine x={crit} stroke="var(--color-critical)" strokeDasharray="3 3"
          label={{ value: `critical ≤ ${crit}`, position: "insideTopRight", fill: "var(--color-critical)", fontSize: 11, dy: -16 }} />
        <Bar dataKey="rul" name="Predicted RUL" fill="var(--color-accent)" radius={[0, 4, 4, 0]} barSize={14}
          label={{ position: "right", fill: "var(--color-ink-2)", fontSize: 11, formatter: (v) => v }} />
      </BarChart>
    </ResponsiveContainer>
  );
}

function Conditions({ items }) {
  if (!items) return <Loading />;
  if (!items.length) return <Empty>Nothing needs attention.</Empty>;
  return (
    <ul className="divide-y divide-line">
      {items.slice(0, 10).map((c, i) => (
        <li key={i} className="flex items-start gap-2.5 px-3 py-2">
          <span className="mt-1"><Glyph tone={toneOf(c.severity)} /></span>
          <div className="min-w-0">
            <div>
              <span className="font-mono">{c.vehicle_id}</span>
              <span className="text-ink-2"> · {fmt.label(c.kind)}</span>
            </div>
            <div className="text-ink-3 text-[12px] truncate">{c.message}</div>
          </div>
        </li>
      ))}
    </ul>
  );
}

export default function Overview() {
  const navigate = useNavigate();
  const overview = usePolling(api.overview);
  const fleet = usePolling(api.fleetStatus);
  const conditions = usePolling(api.activeAlerts);
  const o = overview.data;

  return (
    <>
      <PageHeader title="Fleet overview" description="Live state of every vehicle battery, from the backend database.">
        <span className="text-ink-3 text-[12px]">Updated {fmt.time(overview.updatedAt)}</span>
      </PageHeader>
      {(overview.error || fleet.error) && <Notice>Could not load data: {overview.error || fleet.error}</Notice>}

      {!o ? <Loading /> : (
        <Figures items={[
          { label: "Vehicles", value: o.total_vehicles, note: `${o.vehicles_online} online · ${o.vehicles_stale} not reporting` },
          { label: "Healthy batteries", value: o.healthy_batteries, note: `${o.battery_states.AVAILABLE} back from service` },
          { label: "Maintenance required", value: o.maintenance_required, note: `RUL ≤ ${o.thresholds.maintenance_rul_cycles} cycles` },
          { label: "Faulty", value: o.faulty_batteries, note: `${o.critical_24h} critical events / 24 h` },
          { label: "Active tasks", value: o.active_tasks, note: `${o.tasks_by_status.PENDING} waiting for a station` },
          { label: "Fleet mean RUL", value: fmt.int(o.average_rul_cycles), suffix: "cycles", note: `${o.telemetry_messages_1h} messages in the last hour` },
        ]} />
      )}

      <div className="grid grid-cols-[1fr_340px] gap-4 mt-4">
        <Panel title="Predicted remaining useful life" meta="cycles left, lowest first">
          {fleet.data && o ? <RulChart rows={fleet.data} thresholds={o.thresholds} /> : <Loading />}
        </Panel>
        <Panel title="Needs attention" meta={conditions.data ? `${conditions.data.length}` : ""} flush>
          <Conditions items={conditions.data} />
        </Panel>
      </div>

      <Panel title="Fleet status" className="mt-4" flush>
        {!fleet.data ? <Loading /> : (
          <table className="tbl">
            <thead>
              <tr>
                <th>Vehicle</th><th>Battery</th><th>Battery state</th><th className="r">RUL (cycles)</th>
                <th className="r">Cycle</th><th className="r">Temp*</th><th>Link</th><th>Last message</th><th>Task</th>
              </tr>
            </thead>
            <tbody>
              {fleet.data.map((r) => (
                <tr key={r.vehicle_id} className="clickable" onClick={() => navigate(`/vehicles?id=${r.vehicle_id}`)}>
                  <td>
                    <div className="font-mono">{r.vehicle_id}</div>
                    <div className="text-ink-3 text-[12px]">{r.display_name}</div>
                  </td>
                  <td className="font-mono text-ink-2">{r.battery_id}</td>
                  <td><StatusTag value={r.battery_state} /></td>
                  <td className="r num font-medium">{fmt.int(r.latest_rul_cycles)}</td>
                  <td className="r num text-ink-2">{fmt.int(r.latest_cycle_index)}</td>
                  <td className="r num text-ink-2">{fmt.temp(r.latest_temperature_c)}</td>
                  <td>
                    <StatusTag value={r.connectivity_status} />
                    {r.telemetry_stale && <div className="text-[11px] text-ink-3">telemetry stale</div>}
                  </td>
                  <td className="num text-ink-2">{fmt.ago(r.last_seen_at)}</td>
                  <td>{r.open_task_id ? <span className="font-mono">#{r.open_task_id} <span className="text-ink-3">{fmt.label(r.open_task_status)}</span></span> : <span className="text-ink-3">—</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>
      <p className="text-ink-3 text-[11px] mt-2">* Temperature is synthetic (generated by the simulator); the RUL model does not use it.</p>
    </>
  );
}
