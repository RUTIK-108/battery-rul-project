"""Maintenance task statuses and their allowed transitions."""
from enum import StrEnum


class TaskStatus(StrEnum):
    PENDING = "PENDING"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class Severity(StrEnum):
    """Why a task exists. Lower rank = more urgent."""
    FAULT = "FAULT"          # fault detected (e.g. over-temperature)
    CRITICAL = "CRITICAL"    # RUL at/below critical threshold
    LOW_RUL = "LOW_RUL"      # RUL at/below maintenance threshold
    ROUTINE = "ROUTINE"      # manually created

    @property
    def rank(self) -> int:
        return {"FAULT": 0, "CRITICAL": 1, "LOW_RUL": 2, "ROUTINE": 3}[self.value]


OPEN_STATUSES = (TaskStatus.PENDING, TaskStatus.ASSIGNED, TaskStatus.IN_PROGRESS)

TASK_TRANSITIONS: dict[TaskStatus, set[TaskStatus]] = {
    TaskStatus.PENDING: {TaskStatus.ASSIGNED, TaskStatus.FAILED},
    # ASSIGNED -> PENDING happens when a station goes offline before work starts.
    TaskStatus.ASSIGNED: {TaskStatus.IN_PROGRESS, TaskStatus.PENDING, TaskStatus.FAILED},
    TaskStatus.IN_PROGRESS: {TaskStatus.COMPLETED, TaskStatus.FAILED},
    TaskStatus.COMPLETED: set(),
    TaskStatus.FAILED: set(),
}


class InvalidTaskTransitionError(Exception):
    def __init__(self, current: TaskStatus, target: TaskStatus) -> None:
        self.current, self.target = current, target
        super().__init__(f"Task cannot move from {current} to {target}")


def check_task_transition(current: TaskStatus, target: TaskStatus) -> None:
    if TaskStatus(target) not in TASK_TRANSITIONS[TaskStatus(current)]:
        raise InvalidTaskTransitionError(TaskStatus(current), TaskStatus(target))
