"""Maintenance priority calculation.

Policy "severity_then_rul" (default) orders tasks by:
    1. severity rank   FAULT < CRITICAL < LOW_RUL < ROUTINE
    2. predicted RUL   fewer cycles left = more urgent
    3. created_at      older first (FIFO tie-break, prevents starvation among equals)
Policy "fifo" orders purely by creation time.

The key is a plain tuple, so Python's heapq can compare keys directly.
"""
import math
from dataclasses import dataclass
from datetime import datetime

from app.scheduling.task_states import Severity

POLICIES = ("severity_then_rul", "fifo")


@dataclass(frozen=True)
class TaskCandidate:
    task_id: int
    severity: Severity
    predicted_rul: float | None
    created_at: datetime


def priority_key(task: TaskCandidate, policy: str = "severity_then_rul") -> tuple:
    if policy == "fifo":
        return (task.created_at, task.task_id)
    if policy == "severity_then_rul":
        rul = task.predicted_rul if task.predicted_rul is not None else math.inf
        return (Severity(task.severity).rank, rul, task.created_at, task.task_id)
    raise ValueError(f"Unknown scheduling policy '{policy}'. Choose one of {POLICIES}")


def classify_severity(rul: float | None, critical_threshold: float, fault: bool = False) -> Severity:
    if fault:
        return Severity.FAULT
    if rul is not None and rul <= critical_threshold:
        return Severity.CRITICAL
    if rul is not None:
        return Severity.LOW_RUL
    return Severity.ROUTINE


def priority_label(severity: Severity) -> str:
    """Human label for the dashboard: P1 (most urgent) .. P4."""
    return f"P{Severity(severity).rank + 1}"
