"""Heap-based allocation of pending maintenance tasks to stations.

Two min-heaps:
* task heap    - ordered by priority_key (most urgent on top)
* station heap - ordered by load (active / capacity), so work is spread evenly

Algorithm:
    while there are tasks and free stations:
        task    = pop most urgent task
        station = pop least-loaded station with free capacity
        assign; if the station still has capacity, push it back

Complexity, with n pending tasks, m stations and k = number of assignments
(k <= min(n, total free slots)):
    heapify tasks O(n) + heapify stations O(m) + k * (O(log n) + O(log m))
    => O(n + m + k log(n + m)). A naive "sort every time" approach is O(n log n)
    per assignment; the heap only pays log cost per pop.
"""
import heapq
from dataclasses import dataclass

from app.scheduling.priority import TaskCandidate, priority_key


@dataclass
class StationSlot:
    station_id: int
    capacity: int
    active_tasks: int
    available: bool = True

    @property
    def free(self) -> int:
        return max(0, self.capacity - self.active_tasks) if self.available else 0


@dataclass(frozen=True)
class Assignment:
    task_id: int
    station_id: int


def allocate(
    tasks: list[TaskCandidate],
    stations: list[StationSlot],
    policy: str = "severity_then_rul",
) -> list[Assignment]:
    task_heap = [(priority_key(t, policy), t.task_id) for t in tasks]
    heapq.heapify(task_heap)

    station_heap = [
        (s.active_tasks / s.capacity, s.station_id, s) for s in stations if s.free > 0
    ]
    heapq.heapify(station_heap)

    assignments: list[Assignment] = []
    while task_heap and station_heap:
        _, task_id = heapq.heappop(task_heap)
        _, _, station = heapq.heappop(station_heap)
        assignments.append(Assignment(task_id, station.station_id))
        station.active_tasks += 1
        if station.free > 0:
            heapq.heappush(station_heap, (station.active_tasks / station.capacity, station.station_id, station))
    return assignments


def pick_station(stations: list[StationSlot]) -> StationSlot | None:
    """Least-loaded station with free capacity (used for a single manual assignment)."""
    free = [s for s in stations if s.free > 0]
    return min(free, key=lambda s: (s.active_tasks / s.capacity, s.station_id)) if free else None
