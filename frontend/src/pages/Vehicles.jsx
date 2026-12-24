import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Empty, KeyValue, Loading, Notice, PageHeader, Panel } from "../components/Panel";
import { StatusTag } from "../components/Status";
import { usePolling } from "../hooks/usePolling";
import { fmt } from "../lib/format";
import { api, errorMessage } from "../services/api";

function RegisterForm({ onDone }) {
  const [form, setForm] = useState({ vehicle_id: "", display_name: "", model: "", chemistry: "", capacity: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const v = await api.createVehicle({
        vehicle_id: form.vehicle_id.trim() || null,
        display_name: form.display_name.trim(),
        model: form.model.trim() || null,
        battery: {
          chemistry: form.chemistry.trim() || null,
          nominal_capacity_ah: form.capacity ? Number(form.capacity) : null,
        },
      });
      onDone(v.vehicle_id);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-2.5">
      {error && <Notice>{error}</Notice>}
      <label className="block">
        <span className="text-ink-3 text-[12px]">Display name *</span>
        <input className="field mt-0.5" required value={form.display_name} onChange={set("display_name")} placeholder="Delivery Van 07" />
      </label>
      <div className="grid grid-cols-2 gap-2">
        <label className="block">
          <span className="text-ink-3 text-[12px]">Vehicle ID</span>
          <input className="field mt-0.5 font-mono" value={form.vehicle_id} onChange={set("vehicle_id")} placeholder="auto" />
        </label>
        <label className="block">
          <span className="text-ink-3 text-[12px]">Model</span>
          <input className="field mt-0.5" value={form.model} onChange={set("model")} />
        </label>
        <label className="block">
          <span className="text-ink-3 text-[12px]">Battery chemistry</span>
          <input className="field mt-0.5" value={form.chemistry} onChange={set("chemistry")} placeholder="e.g. NMC" />
        </label>
        <label className="block">
          <span className="text-ink-3 text-[12px]">Capacity (Ah)</span>
          <input className="field mt-0.5" type="number" step="any" min="0" value={form.capacity} onChange={set("capacity")} />
        </label>
      </div>
      <div className="flex gap-2 pt-1">
        <button className="btn btn-primary" disabled={busy}>Register vehicle</button>
        <button type="button" className="btn" onClick={() => onDone(null)}>Cancel</button>
      </div>
      <p className="text-ink-3 text-[11px]">A battery record is created with the vehicle. New vehicles appear as “unknown” until they send telemetry.</p>
    </form>
  );
}

function VehicleDetail({ id, onDeleted }) {
  const { data: v, error, refresh } = usePolling(() => api.vehicle(id), [id]);
  const [actionError, setActionError] = useState(null);

  if (error) return <Notice>{error}</Notice>;
  if (!v) return <Loading />;
  const t = v.latest_telemetry;
  const b = v.battery;

  const remove = async () => {
    if (!window.confirm(`Delete ${v.vehicle_id} and all of its battery history?`)) return;
    try {
      await api.deleteVehicle(v.vehicle_id);
      onDeleted();
    } catch (err) {
      setActionError(errorMessage(err));
    }
  };
  const setStatus = async (status) => {
    try {
      await api.updateVehicle(v.vehicle_id, { operational_status: status });
      refresh();
    } catch (err) {
      setActionError(errorMessage(err));
    }
  };

  return (
    <div className="space-y-4">
      {actionError && <Notice>{actionError}</Notice>}
      <Panel
        title={<span><span className="font-mono">{v.vehicle_id}</span> · {v.display_name}</span>}
        actions={<button className="btn btn-danger" onClick={remove}>Delete</button>}
      >
        <div className="grid grid-cols-2 gap-6">
          <KeyValue rows={[
            ["Model", v.model ?? "—"],
            ["Operation", <StatusTag key="o" value={v.operational_status} />],
            ["Link", <StatusTag key="c" value={v.connectivity_status} />],
            ["Last message", `${fmt.ago(v.last_seen_at)} (${fmt.time(v.last_seen_at)})`],
            ["Last cycle data", fmt.ago(v.last_telemetry_at)],
            ["Open task", v.open_task_id ? <Link key="t" className="underline" to="/maintenance">#{v.open_task_id}</Link> : "none"],
          ]} />
          <KeyValue rows={[
            ["Battery", <Link key="b" to={`/battery?id=${b?.battery_id}`} className="font-mono underline">{b?.battery_id}</Link>],
            ["State", <StatusTag key="s" value={b?.state} />],
            ["Predicted RUL", b?.latest_rul_cycles != null ? `${fmt.int(b.latest_rul_cycles)} cycles` : "—"],
            ["Predicted at", fmt.dateTime(b?.latest_prediction_at)],
            ["Chemistry", b?.chemistry ?? "—"],
            ["Capacity", b?.nominal_capacity_ah ? `${b.nominal_capacity_ah} Ah` : "—"],
          ]} />
        </div>
        <div className="flex items-center gap-2 mt-4 pt-3 border-t border-line">
          <span className="text-ink-3 text-[12px] mr-1">Set operation</span>
          {["ACTIVE", "OUT_OF_SERVICE"].map((s) => (
            <button key={s} className="btn" disabled={v.operational_status === s} onClick={() => setStatus(s)}>
              {fmt.label(s)}
            </button>
          ))}
        </div>
      </Panel>

      <Panel title="Latest telemetry" meta={t ? `${t.source} · cycle ${fmt.int(t.cycle_index)} · ${fmt.ago(t.recorded_at)}` : ""}>
        {!t ? <Empty>No telemetry received yet.</Empty> : (
          <div className="grid grid-cols-2 gap-6">
            <KeyValue rows={[
              ["Cycle index", fmt.int(t.cycle_index)],
              ["Discharge time", `${fmt.num(t.discharge_time_s)} s`],
              ["Decrement 3.6→3.4 V", `${fmt.num(t.decrement_3_6_to_3_4v_s)} s`],
              ["Max voltage (discharge)", fmt.volt(t.max_voltage_discharge_v)],
            ]} />
            <KeyValue rows={[
              ["Min voltage (charge)", fmt.volt(t.min_voltage_charge_v)],
              ["Time at 4.15 V", `${fmt.num(t.time_at_4_15v_s)} s`],
              ["Constant-current time", `${fmt.num(t.time_constant_current_s)} s`],
              ["Charging time", `${fmt.num(t.charging_time_s)} s`],
            ]} />
            <div className="col-span-2 text-ink-3 text-[11px]">
              Pack temperature {fmt.temp(t.temperature_c)} (synthetic, not a model input) · message <span className="font-mono">{t.message_id.slice(0, 8)}</span> · seq {t.sequence}
            </div>
          </div>
        )}
      </Panel>
    </div>
  );
}

export default function Vehicles() {
  const [params, setParams] = useSearchParams();
  const selected = params.get("id");
  const [registering, setRegistering] = useState(false);
  const { data, error, refresh } = usePolling(() => api.vehicles());

  const select = (id) => setParams(id ? { id } : {});

  return (
    <>
      <PageHeader title="Vehicles" description="Registered fleet, battery assignment and latest readings.">
        <button className="btn btn-primary" onClick={() => setRegistering(true)}>Register vehicle</button>
      </PageHeader>
      {error && <Notice>{error}</Notice>}
      <div className="grid grid-cols-[minmax(380px,1fr)_minmax(0,1.25fr)] gap-4 items-start">
        <Panel title="Fleet" meta={data ? `${data.total} vehicles` : ""} flush>
          {!data ? <Loading /> : !data.items.length ? <Empty>No vehicles registered.</Empty> : (
            <table className="tbl">
              <thead><tr><th>Vehicle</th><th>Battery state</th><th className="r">RUL</th><th>Link</th></tr></thead>
              <tbody>
                {data.items.map((v) => (
                  <tr key={v.vehicle_id} className={`clickable ${v.vehicle_id === selected ? "selected" : ""}`}
                    onClick={() => { setRegistering(false); select(v.vehicle_id); }}>
                    <td>
                      <div className="font-mono">{v.vehicle_id}</div>
                      <div className="text-ink-3 text-[12px]">{v.display_name}</div>
                    </td>
                    <td><StatusTag value={v.battery?.state} /></td>
                    <td className="r num">{fmt.int(v.battery?.latest_rul_cycles)}</td>
                    <td><StatusTag value={v.connectivity_status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Panel>
        <div>
          {registering ? (
            <Panel title="Register vehicle">
              <RegisterForm onDone={(id) => { setRegistering(false); refresh(); if (id) select(id); }} />
            </Panel>
          ) : selected ? (
            <VehicleDetail id={selected} onDeleted={() => { select(null); refresh(); }} />
          ) : (
            <Panel><Empty>Select a vehicle to see its battery and telemetry.</Empty></Panel>
          )}
        </div>
      </div>
    </>
  );
}
