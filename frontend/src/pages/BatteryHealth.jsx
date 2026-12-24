import { useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AXIS, ChartTooltip, GRID, Legend } from "../components/charts";
import { Empty, Figures, Loading, Notice, PageHeader, Panel } from "../components/Panel";
import { Glyph, StatusTag, toneOf } from "../components/Status";
import { usePolling } from "../hooks/usePolling";
import { fmt } from "../lib/format";
import { api } from "../services/api";

const timeTick = (v) => new Date(v).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
const tooltipLabel = (points) => (t) => {
  const p = points.find((x) => x.t === t);
  return `${fmt.time(t)} · cycle ${fmt.int(p?.cycle_index)}`;
};

function TimeChart({ points, height = 200, yDomain, yLabel, children }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={points} margin={{ top: 16, right: 16, left: 0, bottom: 0 }}>
        <CartesianGrid {...GRID} />
        <XAxis dataKey="t" type="number" scale="time" domain={["dataMin", "dataMax"]} tickFormatter={timeTick} {...AXIS} minTickGap={40} />
        <YAxis {...AXIS} width={52} domain={yDomain}
          label={yLabel ? { value: yLabel, angle: -90, position: "insideLeft", fill: "var(--color-ink-3)", fontSize: 11, dx: 6, dy: 30 } : undefined} />
        {children}
      </LineChart>
    </ResponsiveContainer>
  );
}

function BatteryPicker({ batteries, selected, onSelect }) {
  return (
    <div className="flex flex-wrap gap-1.5 mb-4">
      {batteries.map((b) => (
        <button key={b.battery_id} onClick={() => onSelect(b.battery_id)}
          className={`btn ${b.battery_id === selected ? "!border-ink !bg-sunken font-medium" : ""}`}>
          <Glyph tone={toneOf(b.state)} />
          <span className="font-mono">{b.battery_id}</span>
          <span className="text-ink-3 num">{fmt.int(b.latest_rul_cycles)}</span>
        </button>
      ))}
    </div>
  );
}

export default function BatteryHealth() {
  const [params, setParams] = useSearchParams();
  const batteries = usePolling(api.batteries);
  const selected = params.get("id") || batteries.data?.items?.[0]?.battery_id;

  useEffect(() => {
    if (!params.get("id") && selected) setParams({ id: selected }, { replace: true });
  }, [params, selected, setParams]);

  const health = usePolling(() => (selected ? api.batteryHealth(selected) : Promise.resolve(null)), [selected]);
  const history = usePolling(() => (selected ? api.batteryHistory(selected) : Promise.resolve(null)), [selected]);

  const h = health.data;
  const points = (history.data?.points || []).map((p) => ({ ...p, t: new Date(p.recorded_at).getTime() }));
  const th = h?.thresholds;
  const label = tooltipLabel(points);

  return (
    <>
      <PageHeader title="Battery health" description="Degradation trend, predictions and lifecycle history per battery." />
      {(batteries.error || health.error) && <Notice>{batteries.error || health.error}</Notice>}
      {batteries.data && <BatteryPicker batteries={batteries.data.items} selected={selected} onSelect={(id) => setParams({ id })} />}

      {!h ? <Loading /> : (
        <>
          <Figures items={[
            { label: "State", value: <StatusTag value={h.state} className="text-[15px] font-medium" />, note: `since ${fmt.dateTime(h.state_updated_at)}` },
            { label: "Predicted RUL", value: fmt.int(h.latest_rul_cycles), suffix: "cycles", note: `maintenance at ≤ ${th.maintenance_rul_cycles}` },
            { label: "Current cycle", value: fmt.int(h.latest_cycle_index), note: h.vehicle_id ? `installed in ${h.vehicle_id}` : "not installed" },
            { label: "Pack temp (synthetic)", value: fmt.num(h.latest_temperature_c), suffix: "°C", note: `fault above ${th.fault_temperature_c} °C` },
          ]} />

          <div className="grid grid-cols-[1fr_360px] gap-4 mt-4 items-start">
            <div className="space-y-4">
              <Panel title="Predicted remaining useful life" meta={`last ${points.length} cycles received · XGBoost, RUL in cycles`}>
                {!points.length ? <Empty>No telemetry for this battery yet.</Empty> : (
                  <TimeChart points={points} height={240} yDomain={[0, "auto"]} yLabel="cycles">
                    <Tooltip content={<ChartTooltip labelFormatter={label} valueFormatter={(v) => `${fmt.int(v)} cycles`} />} />
                    <ReferenceLine y={th.maintenance_rul_cycles} stroke="var(--color-ink-2)" strokeDasharray="3 3"
                      label={{ value: `maintenance ≤ ${th.maintenance_rul_cycles}`, position: "insideTopRight", fill: "var(--color-ink-2)", fontSize: 11 }} />
                    <ReferenceLine y={th.critical_rul_cycles} stroke="var(--color-critical)" strokeDasharray="3 3"
                      label={{ value: `critical ≤ ${th.critical_rul_cycles}`, position: "insideBottomRight", fill: "var(--color-critical)", fontSize: 11 }} />
                    <Line dataKey="predicted_rul_cycles" name="Predicted RUL" stroke="var(--color-accent)" strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
                  </TimeChart>
                )}
              </Panel>

              <Panel title="Cell voltage" meta="measured per cycle (replayed dataset)"
                actions={<Legend items={[{ label: "Max. voltage, discharge", color: "var(--color-accent)" }, { label: "Min. voltage, charge", color: "var(--color-accent-2)" }]} />}>
                {!points.length ? <Empty>No data.</Empty> : (
                  <TimeChart points={points} yDomain={["auto", "auto"]} yLabel="volts">
                    <Tooltip content={<ChartTooltip labelFormatter={label} valueFormatter={(v) => fmt.volt(v)} />} />
                    <Line dataKey="max_voltage_discharge_v" name="Max. discharge" stroke="var(--color-accent)" strokeWidth={2} dot={false} isAnimationActive={false} />
                    <Line dataKey="min_voltage_charge_v" name="Min. charge" stroke="var(--color-accent-2)" strokeWidth={2} dot={false} isAnimationActive={false} />
                  </TimeChart>
                )}
              </Panel>

              <Panel title="Pack temperature" meta="SYNTHETIC — generated by the simulator, used only for fault detection">
                {!points.length ? <Empty>No data.</Empty> : (
                  <TimeChart points={points} height={170} yDomain={[15, (max) => Math.max(th.fault_temperature_c + 8, max)]} yLabel="°C">
                    <Tooltip content={<ChartTooltip labelFormatter={label} valueFormatter={(v) => fmt.temp(v)} />} />
                    <ReferenceLine y={th.fault_temperature_c} stroke="var(--color-critical)" strokeDasharray="3 3"
                      label={{ value: `fault > ${th.fault_temperature_c} °C`, position: "insideTopRight", fill: "var(--color-critical)", fontSize: 11 }} />
                    <Line dataKey="temperature_c" name="Temperature" stroke="var(--color-ink-2)" strokeWidth={1.5} dot={false} isAnimationActive={false} />
                  </TimeChart>
                )}
              </Panel>
            </div>

            <Panel title="Lifecycle history" meta="state machine transitions" flush>
              {!history.data?.state_history?.length ? <Empty>No transitions.</Empty> : (
                <ol className="divide-y divide-line">
                  {history.data.state_history.map((s) => (
                    <li key={s.id} className="px-3 py-2">
                      <div className="flex items-center gap-2">
                        <StatusTag value={s.to_state} />
                        <span className="ml-auto text-ink-3 num text-[12px]">{fmt.dateTime(s.created_at)}</span>
                      </div>
                      <div className="text-ink-3 text-[12px] mt-0.5">
                        {s.from_state ? <>from {fmt.label(s.from_state)} · </> : null}{s.reason}
                      </div>
                    </li>
                  ))}
                </ol>
              )}
            </Panel>
          </div>
        </>
      )}
    </>
  );
}
