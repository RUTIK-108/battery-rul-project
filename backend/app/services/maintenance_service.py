"""Maintenance tasks and stations: creation, scheduling, status changes, reassignment."""
import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import utcnow
from app.models import Battery, MaintenanceStation, MaintenanceTask, MaintenanceTaskEvent
from app.scheduling.allocator import StationSlot, allocate, pick_station
from app.scheduling.priority import TaskCandidate, classify_severity, priority_label
from app.scheduling.task_states import OPEN_STATUSES, Severity, TaskStatus, check_task_transition
from app.services.commands import queue_command
from app.services.errors import ConflictError, NotFoundError
from app.services.events import record_event
from app.services.lifecycle import transition_battery, try_transition
from app.state_machine.states import BatteryEvent, BatteryState

logger = logging.getLogger(__name__)


# ---------- helpers ----------

def get_task(db: Session, task_id: int) -> MaintenanceTask:
    task = db.get(MaintenanceTask, task_id)
    if task is None:
        raise NotFoundError(f"Task {task_id} not found")
    return task


def get_station(db: Session, station_id: int) -> MaintenanceStation:
    station = db.get(MaintenanceStation, station_id)
    if station is None:
        raise NotFoundError(f"Station {station_id} not found")
    return station


def open_task_for_battery(db: Session, battery_id: str) -> MaintenanceTask | None:
    return db.scalar(
        select(MaintenanceTask)
        .where(MaintenanceTask.battery_id == battery_id, MaintenanceTask.status.in_(OPEN_STATUSES))
        .order_by(MaintenanceTask.created_at.desc())
    )


def _log_task(db: Session, task: MaintenanceTask, from_status: str | None, note: str | None = None) -> None:
    db.add(MaintenanceTaskEvent(
        task_id=task.id, from_status=from_status, to_status=task.status,
        station_id=task.station_id, note=note,
    ))


def _set_status(db: Session, task: MaintenanceTask, target: TaskStatus, note: str | None = None) -> None:
    check_task_transition(TaskStatus(task.status), target)
    previous = task.status
    task.status = target
    now = utcnow()
    if target == TaskStatus.ASSIGNED:
        task.assigned_at = now
    elif target == TaskStatus.IN_PROGRESS:
        task.started_at = now
    elif target in (TaskStatus.COMPLETED, TaskStatus.FAILED):
        task.finished_at = now
    elif target == TaskStatus.PENDING:
        task.station_id = None
        task.assigned_at = None
    db.flush()
    _log_task(db, task, previous, note)


def station_slots(db: Session, lock: bool = False) -> list[StationSlot]:
    """Current capacity picture. `lock` uses SELECT ... FOR UPDATE on PostgreSQL so the
    API and the telemetry processor cannot both fill the last free slot."""
    query = select(MaintenanceStation).order_by(MaintenanceStation.id)
    if lock:
        query = query.with_for_update()
    stations = db.scalars(query).all()
    active = dict(db.execute(
        select(MaintenanceTask.station_id, func.count())
        .where(MaintenanceTask.status.in_([TaskStatus.ASSIGNED, TaskStatus.IN_PROGRESS]))
        .group_by(MaintenanceTask.station_id)
    ).all())
    return [StationSlot(s.id, s.capacity, active.get(s.id, 0), s.is_available) for s in stations]


# ---------- task creation ----------

def ensure_open_task(
    db: Session, battery: Battery, severity: Severity, rul: float | None, reason: str
) -> MaintenanceTask:
    """Create a task for the battery, or update the existing open one.

    An existing task is escalated if the new severity is more urgent, and its
    RUL is refreshed so the scheduler always orders by the latest prediction.
    """
    task = open_task_for_battery(db, battery.battery_id)
    if task is not None:
        if rul is not None:
            task.predicted_rul_cycles = rul
        if Severity(severity).rank < Severity(task.severity).rank:
            task.severity = severity
            task.priority = priority_label(severity)
            task.reason = reason[:255]
            _log_task(db, task, task.status, f"escalated to {severity}")
        return task

    task = MaintenanceTask(
        battery_id=battery.battery_id,
        vehicle_id=battery.vehicle_id,
        status=TaskStatus.PENDING,
        severity=severity,
        priority=priority_label(severity),
        reason=reason[:255],
        predicted_rul_cycles=rul,
    )
    db.add(task)
    db.flush()
    _log_task(db, task, None, "created")
    record_event(
        db, "MAINTENANCE_TASK_CREATED", "INFO",
        f"Task #{task.id} ({task.priority}) created for {battery.battery_id}: {reason}",
        vehicle_id=battery.vehicle_id, battery_id=battery.battery_id,
    )
    return task


def create_manual_task(db: Session, battery_id: str, reason: str, severity: str) -> MaintenanceTask:
    battery = db.get(Battery, battery_id)
    if battery is None:
        raise NotFoundError(f"Battery {battery_id} not found")
    if open_task_for_battery(db, battery_id) is not None:
        raise ConflictError(f"Battery {battery_id} already has an open maintenance task")
    task = ensure_open_task(db, battery, Severity(severity), battery.latest_rul_cycles, reason)
    if battery.state in (BatteryState.HEALTHY, BatteryState.AVAILABLE):
        # A manual task means the battery needs attention; reflect that in its lifecycle.
        try_transition(db, battery, BatteryEvent.MAINTENANCE_REQUESTED, f"manual task #{task.id}: {reason}")
    return task


# ---------- scheduling ----------

def run_scheduler(db: Session) -> list[tuple[int, int]]:
    """Assign as many PENDING tasks as free station capacity allows."""
    settings = get_settings()
    slots = station_slots(db, lock=True)
    pending = db.scalars(select(MaintenanceTask).where(MaintenanceTask.status == TaskStatus.PENDING)).all()
    if not pending:
        return []
    candidates = [
        TaskCandidate(t.id, Severity(t.severity), t.predicted_rul_cycles, t.created_at) for t in pending
    ]
    by_id = {t.id: t for t in pending}
    result = []
    for a in allocate(candidates, slots, settings.scheduling_policy):
        task = by_id[a.task_id]
        task.station_id = a.station_id
        _set_status(db, task, TaskStatus.ASSIGNED, f"scheduler ({settings.scheduling_policy})")
        result.append((task.id, a.station_id))
    return result


def maybe_auto_assign(db: Session) -> None:
    if get_settings().auto_assign_tasks:
        run_scheduler(db)


def assign_task(db: Session, task_id: int, station_id: int | None) -> MaintenanceTask:
    task = get_task(db, task_id)
    if task.status != TaskStatus.PENDING:
        raise ConflictError(f"Only PENDING tasks can be assigned (task is {task.status})")
    slots = {s.station_id: s for s in station_slots(db, lock=True)}
    if station_id is None:
        chosen = pick_station(list(slots.values()))
        if chosen is None:
            raise ConflictError("No maintenance station has free capacity")
        station_id = chosen.station_id
    else:
        get_station(db, station_id)
        slot = slots[station_id]
        if not slot.available:
            raise ConflictError(f"Station {station_id} is unavailable")
        if slot.free == 0:
            raise ConflictError(f"Station {station_id} is at full capacity")
    task.station_id = station_id
    _set_status(db, task, TaskStatus.ASSIGNED, "manual assignment")
    return task


# ---------- status changes ----------

def update_task_status(db: Session, task_id: int, target: TaskStatus, note: str | None) -> MaintenanceTask:
    task = get_task(db, task_id)
    battery = db.get(Battery, task.battery_id)
    _set_status(db, task, target, note)

    if target == TaskStatus.IN_PROGRESS:
        transition_battery(db, battery, BatteryEvent.MAINTENANCE_STARTED, f"task #{task.id} started")
        queue_command(db, task.vehicle_id, "maintenance_started", task_id=task.id)

    elif target == TaskStatus.COMPLETED:
        transition_battery(db, battery, BatteryEvent.MAINTENANCE_COMPLETED, f"task #{task.id} completed")
        queue_command(db, task.vehicle_id, "maintenance_completed", task_id=task.id)
        maybe_auto_assign(db)  # a station slot just freed up

    elif target == TaskStatus.FAILED:
        task.failure_reason = (note or "marked failed")[:255]
        record_event(db, "MAINTENANCE_TASK_FAILED", "WARNING",
                     f"Task #{task.id} failed: {task.failure_reason}",
                     vehicle_id=task.vehicle_id, battery_id=task.battery_id)
        if battery.state == BatteryState.UNDER_MAINTENANCE:
            transition_battery(db, battery, BatteryEvent.MAINTENANCE_FAILED, f"task #{task.id} failed")
            queue_command(db, task.vehicle_id, "maintenance_aborted", task_id=task.id)
        # The battery still needs attention: open a follow-up task with the same severity.
        db.flush()
        ensure_open_task(db, battery, Severity(task.severity), battery.latest_rul_cycles,
                         f"retry of failed task #{task.id}")
        maybe_auto_assign(db)
    return task


# ---------- stations ----------

def set_station_availability(db: Session, station_id: int, available: bool) -> MaintenanceStation:
    """Taking a station offline: ASSIGNED tasks go back to PENDING and are rescheduled;
    IN_PROGRESS tasks are FAILED (work was interrupted) and get a follow-up task."""
    station = get_station(db, station_id)
    if station.is_available == available:
        return station
    station.is_available = available
    db.flush()

    if not available:
        record_event(db, "STATION_UNAVAILABLE", "WARNING", f"Station {station.code} went offline")
        tasks = db.scalars(select(MaintenanceTask).where(
            MaintenanceTask.station_id == station_id,
            MaintenanceTask.status.in_([TaskStatus.ASSIGNED, TaskStatus.IN_PROGRESS]),
        )).all()
        for task in tasks:
            if task.status == TaskStatus.ASSIGNED:
                _set_status(db, task, TaskStatus.PENDING, f"station {station.code} offline; requeued")
            else:
                update_task_status(db, task.id, TaskStatus.FAILED, f"station {station.code} went offline")
    else:
        record_event(db, "STATION_AVAILABLE", "INFO", f"Station {station.code} is back online")

    maybe_auto_assign(db)
    return station


def classify_for_rul(rul: float | None) -> Severity:
    return classify_severity(rul, get_settings().critical_rul_threshold_cycles)
