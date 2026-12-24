from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import ORMModel


class Overview(BaseModel):
    generated_at: datetime
    total_vehicles: int
    vehicles_online: int
    vehicles_stale: int
    battery_states: dict[str, int]
    healthy_batteries: int
    maintenance_required: int
    faulty_batteries: int
    active_tasks: int
    tasks_by_status: dict[str, int]
    average_rul_cycles: float | None
    warnings_24h: int
    critical_24h: int
    telemetry_messages_1h: int
    thresholds: dict[str, float]


class FleetStatusRow(BaseModel):
    vehicle_id: str
    display_name: str
    operational_status: str
    connectivity_status: str
    last_seen_at: datetime | None
    seconds_since_seen: float | None
    telemetry_stale: bool
    battery_id: str | None
    battery_state: str | None
    latest_rul_cycles: float | None
    latest_cycle_index: float | None
    latest_temperature_c: float | None
    latest_max_voltage_discharge_v: float | None
    open_task_id: int | None
    open_task_status: str | None


class EventOut(ORMModel):
    id: int
    event_type: str
    severity: str
    vehicle_id: str | None
    battery_id: str | None
    message: str
    details: dict | None
    created_at: datetime


class ActiveCondition(BaseModel):
    """A problem that is true *right now* (as opposed to the event log)."""
    kind: str
    severity: str
    vehicle_id: str
    battery_id: str | None
    message: str
    since: datetime | None
