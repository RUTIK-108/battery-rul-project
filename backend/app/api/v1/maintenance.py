from fastapi import APIRouter, status
from sqlalchemy import func, select

from app.api.deps import DB, Paging, Publisher
from app.core.config import get_settings
from app.models import MaintenanceStation, MaintenanceTask, MaintenanceTaskEvent
from app.scheduling.task_states import TaskStatus
from app.schemas.common import Page
from app.schemas.maintenance import (
    SchedulerRunResult, StationAvailability, StationCreate, StationOut,
    TaskAssign, TaskCreate, TaskDetail, TaskEventOut, TaskOut, TaskStatusUpdate,
)
from app.services import maintenance_service as svc
from app.services.commands import commit_and_dispatch
from app.services.errors import ConflictError

router = APIRouter(prefix="/maintenance", tags=["Maintenance"])


def _task_out(task: MaintenanceTask) -> TaskOut:
    out = TaskOut.model_validate(task)
    out.station_name = task.station.name if task.station else None
    return out


def _task_detail(db, task: MaintenanceTask) -> TaskDetail:
    history = db.scalars(
        select(MaintenanceTaskEvent).where(MaintenanceTaskEvent.task_id == task.id).order_by(MaintenanceTaskEvent.id)
    ).all()
    return TaskDetail(**_task_out(task).model_dump(), history=[TaskEventOut.model_validate(h) for h in history])


# ----- tasks -----

@router.get("/tasks", response_model=Page[TaskOut])
def list_tasks(db: DB, page: Paging, status_filter: TaskStatus | None = None, vehicle_id: str | None = None):
    query = select(MaintenanceTask)
    if status_filter:
        query = query.where(MaintenanceTask.status == status_filter)
    if vehicle_id:
        query = query.where(MaintenanceTask.vehicle_id == vehicle_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(
        query.order_by(MaintenanceTask.priority, MaintenanceTask.predicted_rul_cycles, MaintenanceTask.id.desc())
        .limit(page.limit).offset(page.offset)
    ).all()
    return Page(items=[_task_out(t) for t in items], total=total, limit=page.limit, offset=page.offset)


@router.post("/tasks", response_model=TaskDetail, status_code=status.HTTP_201_CREATED)
def create_task(data: TaskCreate, db: DB, publisher: Publisher):
    task = svc.create_manual_task(db, data.battery_id, data.reason, data.severity)
    svc.maybe_auto_assign(db)
    commit_and_dispatch(db, publisher)
    return _task_detail(db, task)


@router.get("/tasks/{task_id}", response_model=TaskDetail)
def get_task(task_id: int, db: DB):
    return _task_detail(db, svc.get_task(db, task_id))


@router.post("/tasks/{task_id}/assign", response_model=TaskDetail)
def assign_task(task_id: int, data: TaskAssign, db: DB, publisher: Publisher):
    task = svc.assign_task(db, task_id, data.station_id)
    commit_and_dispatch(db, publisher)
    return _task_detail(db, task)


@router.put("/tasks/{task_id}/status", response_model=TaskDetail)
def update_task_status(task_id: int, data: TaskStatusUpdate, db: DB, publisher: Publisher):
    task = svc.update_task_status(db, task_id, TaskStatus(data.status), data.note)
    commit_and_dispatch(db, publisher)
    return _task_detail(db, task)


@router.post("/scheduler/run", response_model=SchedulerRunResult)
def run_scheduler(db: DB, publisher: Publisher):
    """Assign every PENDING task that fits into free station capacity, by priority."""
    assigned = svc.run_scheduler(db)
    commit_and_dispatch(db, publisher)
    remaining = db.scalar(select(func.count()).where(MaintenanceTask.status == TaskStatus.PENDING))
    return SchedulerRunResult(
        policy=get_settings().scheduling_policy,
        assigned=[{"task_id": t, "station_id": s} for t, s in assigned],
        pending_remaining=remaining,
    )


# ----- stations -----

@router.get("/stations", response_model=list[StationOut])
def list_stations(db: DB):
    active = {s.station_id: s.active_tasks for s in svc.station_slots(db)}
    stations = db.scalars(select(MaintenanceStation).order_by(MaintenanceStation.id)).all()
    return [StationOut(**StationOut.model_validate(s).model_dump(exclude={"active_tasks"}), active_tasks=active.get(s.id, 0))
            for s in stations]


@router.post("/stations", response_model=StationOut, status_code=status.HTTP_201_CREATED)
def create_station(data: StationCreate, db: DB, publisher: Publisher):
    if db.scalar(select(MaintenanceStation).where(MaintenanceStation.code == data.code)):
        raise ConflictError(f"Station code {data.code} already exists")
    station = MaintenanceStation(**data.model_dump())
    db.add(station)
    db.flush()
    svc.maybe_auto_assign(db)
    commit_and_dispatch(db, publisher)
    return StationOut.model_validate(station)


@router.put("/stations/{station_id}/availability", response_model=StationOut)
def set_station_availability(station_id: int, data: StationAvailability, db: DB, publisher: Publisher):
    """Taking a station offline re-queues its ASSIGNED tasks and fails IN_PROGRESS ones."""
    station = svc.set_station_availability(db, station_id, data.is_available)
    commit_and_dispatch(db, publisher)
    active = {s.station_id: s.active_tasks for s in svc.station_slots(db)}
    out = StationOut.model_validate(station)
    out.active_tasks = active.get(station.id, 0)
    return out
