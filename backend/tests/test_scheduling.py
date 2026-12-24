"""Unit tests: priority calculation and heap-based task allocation (no database)."""
from datetime import datetime, timedelta, timezone

import pytest

from app.scheduling.allocator import StationSlot, allocate, pick_station
from app.scheduling.priority import TaskCandidate, classify_severity, priority_key, priority_label
from app.scheduling.task_states import (
    InvalidTaskTransitionError, Severity, TaskStatus, check_task_transition,
)

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def task(task_id, severity, rul, minutes=0):
    return TaskCandidate(task_id, severity, rul, T0 + timedelta(minutes=minutes))


# ----- priority -----

def test_fault_beats_lower_rul():
    fault = task(1, Severity.FAULT, 500)
    low = task(2, Severity.CRITICAL, 5)
    assert priority_key(fault) < priority_key(low)


def test_lower_rul_first_within_same_severity():
    assert priority_key(task(1, Severity.LOW_RUL, 40)) < priority_key(task(2, Severity.LOW_RUL, 120))


def test_fifo_breaks_ties():
    assert priority_key(task(2, Severity.LOW_RUL, 100, minutes=0)) < priority_key(task(1, Severity.LOW_RUL, 100, minutes=5))


def test_unknown_rul_sorts_last_within_severity():
    assert priority_key(task(1, Severity.ROUTINE, 10)) < priority_key(task(2, Severity.ROUTINE, None))


def test_fifo_policy_ignores_severity():
    old_routine = task(1, Severity.ROUTINE, None, minutes=0)
    new_fault = task(2, Severity.FAULT, 1, minutes=10)
    assert priority_key(old_routine, "fifo") < priority_key(new_fault, "fifo")


def test_unknown_policy_raises():
    with pytest.raises(ValueError):
        priority_key(task(1, Severity.ROUTINE, 1), "random")


@pytest.mark.parametrize("rul, fault, expected", [
    (10, True, Severity.FAULT), (30, False, Severity.CRITICAL),
    (50, False, Severity.CRITICAL), (120, False, Severity.LOW_RUL), (None, False, Severity.ROUTINE),
])
def test_classify_severity(rul, fault, expected):
    assert classify_severity(rul, critical_threshold=50, fault=fault) == expected


def test_priority_labels():
    assert [priority_label(s) for s in Severity] == ["P1", "P2", "P3", "P4"]


# ----- allocation -----

def test_most_urgent_tasks_get_the_free_slots():
    tasks = [task(1, Severity.LOW_RUL, 140), task(2, Severity.FAULT, 600), task(3, Severity.CRITICAL, 20)]
    stations = [StationSlot(10, capacity=1, active_tasks=0), StationSlot(11, capacity=1, active_tasks=0)]
    assigned = {a.task_id for a in allocate(tasks, stations)}
    assert assigned == {2, 3}   # FAULT and CRITICAL; LOW_RUL waits


def test_unavailable_and_full_stations_are_skipped():
    stations = [
        StationSlot(1, capacity=2, active_tasks=0, available=False),
        StationSlot(2, capacity=1, active_tasks=1),
        StationSlot(3, capacity=1, active_tasks=0),
    ]
    result = allocate([task(1, Severity.LOW_RUL, 10), task(2, Severity.LOW_RUL, 20)], stations)
    assert [(a.task_id, a.station_id) for a in result] == [(1, 3)]


def test_load_is_spread_across_stations():
    stations = [StationSlot(1, capacity=2, active_tasks=0), StationSlot(2, capacity=2, active_tasks=0)]
    result = allocate([task(i, Severity.LOW_RUL, i) for i in range(1, 5)], stations)
    per_station = {s: sum(a.station_id == s for a in result) for s in (1, 2)}
    assert per_station == {1: 2, 2: 2}


def test_no_stations_means_no_assignments():
    assert allocate([task(1, Severity.FAULT, 1)], []) == []


def test_pick_station_prefers_least_loaded():
    stations = [StationSlot(1, capacity=2, active_tasks=1), StationSlot(2, capacity=2, active_tasks=0)]
    assert pick_station(stations).station_id == 2
    assert pick_station([StationSlot(1, 1, 1)]) is None


# ----- task status rules -----

def test_task_status_rules():
    check_task_transition(TaskStatus.PENDING, TaskStatus.ASSIGNED)
    check_task_transition(TaskStatus.ASSIGNED, TaskStatus.PENDING)   # requeue
    with pytest.raises(InvalidTaskTransitionError):
        check_task_transition(TaskStatus.PENDING, TaskStatus.COMPLETED)
    with pytest.raises(InvalidTaskTransitionError):
        check_task_transition(TaskStatus.COMPLETED, TaskStatus.IN_PROGRESS)
