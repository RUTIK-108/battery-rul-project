"""Aggregations for the dashboard. All numbers come from the database."""
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import as_utc, utcnow
from app.models import Battery, BatteryTelemetry, MaintenanceTask, SystemEvent, Vehicle
from app.scheduling.task_states import OPEN_STATUSES, TaskStatus
from app.schemas.dashboard import ActiveCondition, FleetStatusRow, Overview
from app.state_machine.states import BatteryState


def overview(db: Session) -> Overview:
    s = get_settings()
    now = utcnow()
    states = {st.value: 0 for st in BatteryState}
    states.update(dict(db.execute(select(Battery.state, func.count()).group_by(Battery.state)).all()))
    tasks = {st.value: 0 for st in TaskStatus}
    tasks.update(dict(db.execute(select(MaintenanceTask.status, func.count()).group_by(MaintenanceTask.status)).all()))
    connectivity = dict(db.execute(select(Vehicle.connectivity_status, func.count()).group_by(Vehicle.connectivity_status)).all())
    day_ago = now - timedelta(hours=24)
    events = dict(db.execute(
        select(SystemEvent.severity, func.count()).where(SystemEvent.created_at >= day_ago).group_by(SystemEvent.severity)
    ).all())
    avg_rul = db.scalar(select(func.avg(Battery.latest_rul_cycles)))
    return Overview(
        generated_at=now,
        total_vehicles=db.scalar(select(func.count()).select_from(Vehicle)) or 0,
        vehicles_online=connectivity.get("ONLINE", 0),
        vehicles_stale=connectivity.get("STALE", 0),
        battery_states=states,
        healthy_batteries=states[BatteryState.HEALTHY] + states[BatteryState.AVAILABLE],
        maintenance_required=states[BatteryState.MAINTENANCE_REQUIRED],
        faulty_batteries=states[BatteryState.FAULT],
        active_tasks=sum(tasks[st] for st in OPEN_STATUSES),
        tasks_by_status=tasks,
        average_rul_cycles=round(float(avg_rul), 1) if avg_rul is not None else None,
        warnings_24h=events.get("WARNING", 0),
        critical_24h=events.get("CRITICAL", 0),
        telemetry_messages_1h=db.scalar(
            select(func.count()).select_from(BatteryTelemetry).where(BatteryTelemetry.received_at >= now - timedelta(hours=1))
        ) or 0,
        thresholds={
            "maintenance_rul_cycles": s.maintenance_rul_threshold_cycles,
            "critical_rul_cycles": s.critical_rul_threshold_cycles,
            "fault_temperature_c": s.fault_temperature_c,
        },
    )


def _latest_telemetry_by_vehicle(db: Session) -> dict[str, BatteryTelemetry]:
    latest_ids = select(func.max(BatteryTelemetry.id)).group_by(BatteryTelemetry.vehicle_id)
    rows = db.scalars(select(BatteryTelemetry).where(BatteryTelemetry.id.in_(latest_ids))).all()
    return {t.vehicle_id: t for t in rows}


def _open_tasks_by_battery(db: Session) -> dict[str, MaintenanceTask]:
    rows = db.scalars(select(MaintenanceTask).where(MaintenanceTask.status.in_(OPEN_STATUSES))).all()
    return {t.battery_id: t for t in rows}


def fleet_status(db: Session) -> list[FleetStatusRow]:
    s = get_settings()
    now = utcnow()
    telemetry = _latest_telemetry_by_vehicle(db)
    tasks = _open_tasks_by_battery(db)
    rows = []
    for v in db.scalars(select(Vehicle).order_by(Vehicle.vehicle_id)).all():
        b, t = v.battery, telemetry.get(v.vehicle_id)
        task = tasks.get(b.battery_id) if b else None
        seen = as_utc(v.last_seen_at)
        last_tel = as_utc(v.last_telemetry_at)
        rows.append(FleetStatusRow(
            vehicle_id=v.vehicle_id,
            display_name=v.display_name,
            operational_status=v.operational_status,
            connectivity_status=v.connectivity_status,
            last_seen_at=seen,
            seconds_since_seen=(now - seen).total_seconds() if seen else None,
            telemetry_stale=bool(
                v.operational_status == "ACTIVE" and v.connectivity_status == "ONLINE"
                and last_tel and (now - last_tel).total_seconds() > s.stale_after_seconds
            ),
            battery_id=b.battery_id if b else None,
            battery_state=b.state if b else None,
            latest_rul_cycles=b.latest_rul_cycles if b else None,
            latest_cycle_index=t.cycle_index if t else None,
            latest_temperature_c=t.temperature_c if t else None,
            latest_max_voltage_discharge_v=t.max_voltage_discharge_v if t else None,
            open_task_id=task.id if task else None,
            open_task_status=task.status if task else None,
        ))
    return rows


def active_conditions(db: Session) -> list[ActiveCondition]:
    """Problems that are true right now, most severe first."""
    conditions: list[ActiveCondition] = []
    for row in fleet_status(db):
        if row.connectivity_status == "STALE":
            conditions.append(ActiveCondition(
                kind="COMMUNICATION_LOST", severity="WARNING", vehicle_id=row.vehicle_id,
                battery_id=row.battery_id, since=row.last_seen_at,
                message=f"No messages for {row.seconds_since_seen:.0f} s" if row.seconds_since_seen else "No messages",
            ))
        if row.telemetry_stale:
            conditions.append(ActiveCondition(
                kind="TELEMETRY_STALE", severity="WARNING", vehicle_id=row.vehicle_id,
                battery_id=row.battery_id, since=None,
                message="Heartbeat OK but no cycle telemetry recently",
            ))
        if row.battery_state == BatteryState.FAULT:
            conditions.append(ActiveCondition(
                kind="BATTERY_FAULT", severity="CRITICAL", vehicle_id=row.vehicle_id,
                battery_id=row.battery_id, since=None, message="Battery in FAULT state",
            ))
        elif row.battery_state == BatteryState.MAINTENANCE_REQUIRED:
            conditions.append(ActiveCondition(
                kind="MAINTENANCE_REQUIRED", severity="WARNING", vehicle_id=row.vehicle_id,
                battery_id=row.battery_id, since=None,
                message=f"Predicted RUL {row.latest_rul_cycles:.0f} cycles" if row.latest_rul_cycles is not None else "Maintenance required",
            ))
    order = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}
    return sorted(conditions, key=lambda c: order.get(c.severity, 3))
