"""Integration tests: maintenance task creation, assignment, reassignment, completion,
and the battery state history they produce."""
import pytest


@pytest.fixture
def setup(client):
    for vid in ("EV-101", "EV-102", "EV-103"):
        client.post("/api/v1/vehicles", json={"vehicle_id": vid, "display_name": vid})
    a = client.post("/api/v1/maintenance/stations", json={"code": "ST-A", "name": "A", "capacity": 1}).json()
    b = client.post("/api/v1/maintenance/stations", json={"code": "ST-B", "name": "B", "capacity": 1}).json()
    return a["id"], b["id"]


def create_task(client, battery_id, severity="ROUTINE"):
    response = client.post("/api/v1/maintenance/tasks",
                           json={"battery_id": battery_id, "reason": "inspection", "severity": severity})
    assert response.status_code == 201, response.text
    return response.json()


def set_status(client, task_id, status, note=None):
    return client.put(f"/api/v1/maintenance/tasks/{task_id}/status", json={"status": status, "note": note})


def test_full_task_lifecycle_and_state_history(client, setup, publisher):
    task = create_task(client, "BAT-101")
    assert task["status"] == "ASSIGNED"           # auto-assigned
    assert [h["to_status"] for h in task["history"]] == ["PENDING", "ASSIGNED"]

    assert set_status(client, task["id"], "IN_PROGRESS").json()["status"] == "IN_PROGRESS"
    assert client.get("/api/v1/batteries/BAT-101/health").json()["state"] == "UNDER_MAINTENANCE"
    assert client.get("/api/v1/vehicles/EV-101").json()["operational_status"] == "IN_MAINTENANCE"

    done = set_status(client, task["id"], "COMPLETED").json()
    assert done["status"] == "COMPLETED" and done["finished_at"]
    assert client.get("/api/v1/batteries/BAT-101/health").json()["state"] == "AVAILABLE"

    states = [h["to_state"] for h in client.get("/api/v1/batteries/BAT-101/state-history").json()]
    assert states == ["HEALTHY", "MAINTENANCE_REQUIRED", "UNDER_MAINTENANCE", "AVAILABLE"]

    # The vehicle was told (after commit) to pause and then resume.
    assert [c["command"] for _, c in publisher.sent] == ["maintenance_started", "maintenance_completed"]


def test_invalid_task_transition_is_409(client, setup):
    task = create_task(client, "BAT-101")
    assert set_status(client, task["id"], "COMPLETED").status_code == 409   # ASSIGNED -> COMPLETED skips work


def test_duplicate_open_task_is_409(client, setup):
    create_task(client, "BAT-101")
    response = client.post("/api/v1/maintenance/tasks", json={"battery_id": "BAT-101", "reason": "again"})
    assert response.status_code == 409


def test_priority_order_when_capacity_is_short(client, setup):
    station_a, station_b = setup
    client.put(f"/api/v1/maintenance/stations/{station_b}/availability", json={"is_available": False})
    routine = create_task(client, "BAT-101", "ROUTINE")        # takes the only slot
    fault = create_task(client, "BAT-102", "FAULT")            # waits
    assert routine["status"] == "ASSIGNED" and fault["status"] == "PENDING"

    # Station B returns: the waiting FAULT task is assigned there.
    client.put(f"/api/v1/maintenance/stations/{station_b}/availability", json={"is_available": True})
    assert client.get(f"/api/v1/maintenance/tasks/{fault['id']}").json()["station_id"] == station_b


def test_station_going_offline_reassigns_and_fails_work(client, setup):
    station_a, station_b = setup
    t1 = create_task(client, "BAT-101")
    t2 = create_task(client, "BAT-102")
    stations = {t1["station_id"], t2["station_id"]}
    assert stations == {station_a, station_b}

    # t1 started; t2 only assigned. Take t1's station offline.
    set_status(client, t1["id"], "IN_PROGRESS")
    offline = t1["station_id"]
    client.put(f"/api/v1/maintenance/stations/{offline}/availability", json={"is_available": False})

    failed = client.get(f"/api/v1/maintenance/tasks/{t1['id']}").json()
    assert failed["status"] == "FAILED" and "offline" in failed["failure_reason"]
    assert client.get("/api/v1/batteries/BAT-101/health").json()["state"] == "MAINTENANCE_REQUIRED"

    # A follow-up task exists for BAT-101 and waits for the remaining (busy) station.
    open_tasks = client.get("/api/v1/maintenance/tasks", params={"vehicle_id": "EV-101"}).json()["items"]
    follow_up = [t for t in open_tasks if t["id"] != t1["id"]][0]
    assert follow_up["status"] == "PENDING"


def test_assigned_task_requeued_when_station_offline(client, setup):
    station_a, station_b = setup
    t1 = create_task(client, "BAT-101")
    t2 = create_task(client, "BAT-102")
    set_status(client, t2["id"], "IN_PROGRESS")          # t2's station stays busy
    client.put(f"/api/v1/maintenance/stations/{t1['station_id']}/availability", json={"is_available": False})
    detail = client.get(f"/api/v1/maintenance/tasks/{t1['id']}").json()
    assert detail["status"] == "PENDING" and detail["station_id"] is None
    assert [h["to_status"] for h in detail["history"]][-1] == "PENDING"


def test_manual_assign_rejects_full_station(client, setup):
    station_a, station_b = setup
    client.put(f"/api/v1/maintenance/stations/{station_b}/availability", json={"is_available": False})
    create_task(client, "BAT-101")                         # fills station A
    t2 = create_task(client, "BAT-102")
    assert t2["status"] == "PENDING"
    response = client.post(f"/api/v1/maintenance/tasks/{t2['id']}/assign", json={"station_id": station_a})
    assert response.status_code == 409


def test_failed_task_creates_follow_up(client, setup):
    task = create_task(client, "BAT-101")
    set_status(client, task["id"], "IN_PROGRESS")
    set_status(client, task["id"], "FAILED", "parts missing")
    tasks = client.get("/api/v1/maintenance/tasks", params={"vehicle_id": "EV-101"}).json()["items"]
    assert len(tasks) == 2
    assert {t["status"] for t in tasks} == {"FAILED", "ASSIGNED"}


def test_dashboard_reflects_database(client, setup):
    create_task(client, "BAT-101", "FAULT")
    overview = client.get("/api/v1/dashboard/overview").json()
    assert overview["total_vehicles"] == 3
    assert overview["maintenance_required"] == 1
    assert overview["active_tasks"] == 1
    rows = client.get("/api/v1/dashboard/fleet-status").json()
    assert {r["vehicle_id"] for r in rows} == {"EV-101", "EV-102", "EV-103"}
    alerts = client.get("/api/v1/alerts/active").json()
    assert any(a["kind"] == "MAINTENANCE_REQUIRED" for a in alerts)
