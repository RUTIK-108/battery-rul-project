from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class TaskCreate(BaseModel):
    battery_id: str
    reason: str = Field(min_length=3, max_length=255)
    severity: Literal["FAULT", "CRITICAL", "LOW_RUL", "ROUTINE"] = "ROUTINE"


class TaskAssign(BaseModel):
    station_id: int | None = Field(default=None, description="Omit to let the scheduler pick the least-loaded station")


class TaskStatusUpdate(BaseModel):
    status: Literal["IN_PROGRESS", "COMPLETED", "FAILED"]
    note: str | None = Field(default=None, max_length=255)


class TaskOut(ORMModel):
    id: int
    battery_id: str
    vehicle_id: str | None
    station_id: int | None
    station_name: str | None = None
    status: str
    severity: str
    priority: str
    reason: str
    predicted_rul_cycles: float | None
    failure_reason: str | None
    created_at: datetime
    assigned_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None


class TaskEventOut(ORMModel):
    id: int
    task_id: int
    from_status: str | None
    to_status: str
    station_id: int | None
    note: str | None
    created_at: datetime


class TaskDetail(TaskOut):
    history: list[TaskEventOut]


class StationCreate(BaseModel):
    code: str = Field(pattern=r"^[A-Z0-9-]{2,32}$")
    name: str = Field(min_length=1, max_length=100)
    location: str | None = Field(default=None, max_length=200)
    capacity: int = Field(default=1, ge=1, le=50)


class StationAvailability(BaseModel):
    is_available: bool


class StationOut(ORMModel):
    id: int
    code: str
    name: str
    location: str | None
    capacity: int
    is_available: bool
    active_tasks: int = 0


class SchedulerRunResult(BaseModel):
    policy: str
    assigned: list[dict]
    pending_remaining: int
