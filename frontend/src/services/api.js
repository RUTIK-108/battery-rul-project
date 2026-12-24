// All HTTP calls in one place. Pages never build URLs themselves.
import axios from "axios";

const http = axios.create({ baseURL: "/api/v1", timeout: 8000 });

// Turn FastAPI error bodies ({detail: "..."} or a validation list) into one message.
export function errorMessage(err) {
  const detail = err?.response?.data?.detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => (typeof d === "string" ? d : `${(d.loc || []).slice(1).join(".")}: ${d.msg}`)).join("; ");
  }
  if (typeof detail === "string") return detail;
  if (err?.code === "ECONNABORTED") return "Request timed out";
  if (!err?.response) return "Backend unreachable";
  return `Request failed (${err.response.status})`;
}

const data = (p) => p.then((r) => r.data);

export const api = {
  overview: () => data(http.get("/dashboard/overview")),
  fleetStatus: () => data(http.get("/dashboard/fleet-status")),

  vehicles: (params) => data(http.get("/vehicles", { params: { limit: 200, ...params } })),
  vehicle: (id) => data(http.get(`/vehicles/${id}`)),
  vehicleTelemetry: (id, limit = 60) => data(http.get(`/vehicles/${id}/telemetry`, { params: { limit } })),
  createVehicle: (body) => data(http.post("/vehicles", body)),
  updateVehicle: (id, body) => data(http.put(`/vehicles/${id}`, body)),
  deleteVehicle: (id) => data(http.delete(`/vehicles/${id}`)),

  batteries: () => data(http.get("/batteries", { params: { limit: 200 } })),
  batteryHealth: (id) => data(http.get(`/batteries/${id}/health`)),
  batteryHistory: (id, limit = 400) => data(http.get(`/batteries/${id}/history`, { params: { limit } })),

  predictRul: (body) => data(http.post("/predictions/rul", body)),

  tasks: (params) => data(http.get("/maintenance/tasks", { params: { limit: 200, ...params } })),
  task: (id) => data(http.get(`/maintenance/tasks/${id}`)),
  createTask: (body) => data(http.post("/maintenance/tasks", body)),
  assignTask: (id, stationId) => data(http.post(`/maintenance/tasks/${id}/assign`, { station_id: stationId ?? null })),
  setTaskStatus: (id, status, note) => data(http.put(`/maintenance/tasks/${id}/status`, { status, note })),
  runScheduler: () => data(http.post("/maintenance/scheduler/run")),
  stations: () => data(http.get("/maintenance/stations")),
  setStationAvailability: (id, isAvailable) =>
    data(http.put(`/maintenance/stations/${id}/availability`, { is_available: isAvailable })),

  activeAlerts: () => data(http.get("/alerts/active")),
  events: (params) => data(http.get("/events", { params: { limit: 100, ...params } })),

  health: () => axios.get("/health", { timeout: 4000, validateStatus: () => true }).then((r) => r.data),
};
