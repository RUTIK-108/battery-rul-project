import { Fragment, useState } from "react";
import { Empty, Loading, Notice, PageHeader, Panel } from "../components/Panel";
import { PriorityTag, StatusTag } from "../components/Status";
import { usePolling } from "../hooks/usePolling";
import { fmt } from "../lib/format";
import { api, errorMessage } from "../services/api";

const TABS = ["PENDING", "ASSIGNED", "IN_PROGRESS", "COMPLETED", "FAILED"];

function TaskActions({ task, stations, run }) {
  const [station, setStation] = useState("");
  if (task.status === "PENDING") {
    const free = stations.filter((s) => s.is_available && s.active_tasks < s.capacity);
    return (
      <div className="flex gap-1.5 justify-end">
        <select className="field !w-auto !h-[26px]" value={station} onChange={(e) => setStation(e.target.value)}>
          <option value="">Best station</option>
          {free.map((s) => <option key={s.id} value={s.id}>{s.code}</option>)}
        </select>
        <button className="btn" onClick={() => run(() => api.assignTask(task.id, station ? Number(station) : null))}>Assign</button>
      </div>
    );
  }
  if (task.status === "ASSIGNED") {
    return (
      <div className="flex gap-1.5 justify-end">
        <button className="btn btn-primary" onClick={() => run(() => api.setTaskStatus(task.id, "IN_PROGRESS"))}>Start work</button>
      </div>
    );
  }
  if (task.status === "IN_PROGRESS") {
    return (
      <div className="flex gap-1.5 justify-end">
        <button className="btn btn-primary" onClick={() => run(() => api.setTaskStatus(task.id, "COMPLETED", "serviced"))}>Complete</button>
        <button className="btn btn-danger" onClick={() => {
          const note = window.prompt("Why did the task fail?", "parts unavailable");
          if (note) run(() => api.setTaskStatus(task.id, "FAILED", note));
        }}>Fail</button>
      </div>
    );
  }
  return null;
}

function TaskHistory({ id }) {
  const { data } = usePolling(() => api.task(id), [id], 8000);
  if (!data) return <div className="text-ink-3 text-[12px]">Loading…</div>;
  return (
    <ol className="text-[12px] space-y-0.5">
      {data.history.map((h) => (
        <li key={h.id} className="flex gap-3">
          <span className="num text-ink-3 w-36 shrink-0">{fmt.dateTime(h.created_at)}</span>
          <span className="w-44 shrink-0">{h.from_status ? `${fmt.label(h.from_status)} → ` : ""}{fmt.label(h.to_status)}</span>
          <span className="text-ink-2">{h.note}</span>
        </li>
      ))}
    </ol>
  );
}

export default function Maintenance() {
  const [tab, setTab] = useState("PENDING");
  const [expanded, setExpanded] = useState(null);
  const [error, setError] = useState(null);
  const tasks = usePolling(() => api.tasks());
  const stations = usePolling(api.stations);
  const overview = usePolling(api.overview);

  const run = async (fn) => {
    setError(null);
    try {
      await fn();
    } catch (err) {
      setError(errorMessage(err));
    }
    tasks.refresh();
    stations.refresh();
  };

  const all = tasks.data?.items || [];
  const counts = Object.fromEntries(TABS.map((s) => [s, all.filter((t) => t.status === s).length]));
  const rows = all.filter((t) => t.status === tab);

  return (
    <>
      <PageHeader title="Maintenance" description="Tasks generated from RUL predictions and faults, scheduled by priority onto stations.">
        <button className="btn" onClick={() => run(api.runScheduler)}>Run scheduler</button>
      </PageHeader>
      {(error || tasks.error) && <Notice>{error || tasks.error}</Notice>}

      <div className="grid grid-cols-[1fr_300px] gap-4 items-start">
        <Panel flush>
          <div className="flex border-b border-line px-1">
            {TABS.map((s) => (
              <button key={s} onClick={() => setTab(s)}
                className={`px-3 h-9 -mb-px border-b-2 text-[12px] ${tab === s ? "border-ink font-medium" : "border-transparent text-ink-2 hover:text-ink"}`}>
                {fmt.label(s)} <span className="num text-ink-3 ml-1">{counts[s]}</span>
              </button>
            ))}
          </div>
          {!tasks.data ? <Loading /> : !rows.length ? <Empty>No {fmt.label(tab).toLowerCase()} tasks.</Empty> : (
            <table className="tbl">
              <thead>
                <tr>
                  <th>Task</th><th>Priority</th><th>Vehicle / battery</th><th>Reason</th>
                  <th className="r">RUL</th><th>Station</th><th>Updated</th><th className="r">Action</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((t) => (
                  <Fragment key={t.id}>
                    <tr className="clickable" onClick={() => setExpanded(expanded === t.id ? null : t.id)}>
                      <td className="font-mono">#{t.id}</td>
                      <td><PriorityTag value={t.priority} /> <span className="text-ink-3 text-[11px] ml-1">{fmt.label(t.severity)}</span></td>
                      <td>
                        <span className="font-mono">{t.vehicle_id}</span>
                        <span className="text-ink-3 font-mono text-[12px] ml-1.5">{t.battery_id}</span>
                      </td>
                      <td className="text-ink-2 max-w-[240px] truncate" title={t.failure_reason || t.reason}>
                        {t.status === "FAILED" ? t.failure_reason : t.reason}
                      </td>
                      <td className="r num">{fmt.int(t.predicted_rul_cycles)}</td>
                      <td>{t.station_name ?? <span className="text-ink-3">—</span>}</td>
                      <td className="num text-ink-2">{fmt.ago(t.finished_at || t.started_at || t.assigned_at || t.created_at)}</td>
                      <td className="r" onClick={(e) => e.stopPropagation()}>
                        <TaskActions task={t} stations={stations.data || []} run={run} />
                      </td>
                    </tr>
                    {expanded === t.id && (
                      <tr>
                        <td colSpan={8} className="!bg-sunken"><TaskHistory id={t.id} /></td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          )}
        </Panel>

        <div className="space-y-4">
          <Panel title="Stations" flush>
            {!stations.data ? <Loading /> : (
              <ul className="divide-y divide-line">
                {stations.data.map((s) => (
                  <li key={s.id} className="px-3 py-2.5">
                    <div className="flex items-center gap-2">
                      <StatusTag value={s.is_available ? "ONLINE" : "OUT_OF_SERVICE"} label={s.is_available ? "open" : "closed"} />
                      <span className="font-medium">{s.name}</span>
                    </div>
                    <div className="flex items-center gap-2 mt-1.5">
                      <span className="font-mono text-ink-3 text-[12px]">{s.code}</span>
                      <span className="text-[12px] text-ink-2 num">{s.active_tasks} / {s.capacity} bays busy</span>
                      <button className="btn ml-auto"
                        onClick={() => run(() => api.setStationAvailability(s.id, !s.is_available))}>
                        {s.is_available ? "Close" : "Reopen"}
                      </button>
                    </div>
                    <div className="mt-1.5 h-[3px] bg-line">
                      <div className="h-full bg-ink-2" style={{ width: `${Math.min(100, (s.active_tasks / s.capacity) * 100)}%` }} />
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
          <Panel title="Scheduling policy">
            <div className="text-[12px] text-ink-2 space-y-1.5">
              <p>Pending tasks sit in a min-heap ordered by <strong className="font-medium text-ink">severity</strong> (P1 fault → P4 routine), then <strong className="font-medium text-ink">lowest predicted RUL</strong>, then age.</p>
              <p>Each free bay takes the top task; the least-loaded station is chosen. Closing a station requeues its assigned tasks and fails work in progress.</p>
              {overview.data && (
                <p className="text-ink-3">Maintenance threshold {overview.data.thresholds.maintenance_rul_cycles} cycles · critical {overview.data.thresholds.critical_rul_cycles} cycles.</p>
              )}
            </div>
          </Panel>
        </div>
      </div>
    </>
  );
}
