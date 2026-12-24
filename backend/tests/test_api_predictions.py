"""Integration tests: RUL prediction API -> model -> database -> state machine."""
import pytest


@pytest.fixture
def vehicle(client):
    client.post("/api/v1/vehicles", json={"vehicle_id": "EV-101", "display_name": "Van"})
    client.post("/api/v1/maintenance/stations", json={"code": "ST-A", "name": "A", "capacity": 1})
    return "EV-101"


def test_healthy_prediction_is_stored(client, vehicle, valid_features):
    response = client.post("/api/v1/predictions/rul", json={"vehicle_id": vehicle, "features": valid_features})
    assert response.status_code == 200
    body = response.json()
    assert body["battery_id"] == "BAT-101"
    assert body["rul_unit"] == "cycles"
    assert body["predicted_rul_cycles"] == pytest.approx(1112, abs=15)   # true RUL of this dataset row
    assert body["battery_status"] == "HEALTHY"
    assert body["prediction_timestamp"]

    stored = client.get("/api/v1/batteries/BAT-101/predictions").json()
    assert len(stored) == 1 and stored[0]["model_version"] == "xgboost_rul_v1"


def test_low_rul_moves_battery_to_maintenance_and_creates_task(client, vehicle, end_of_life_features):
    body = client.post("/api/v1/predictions/rul",
                       json={"vehicle_id": vehicle, "features": end_of_life_features}).json()
    assert body["predicted_rul_cycles"] < 50
    assert body["battery_status"] == "MAINTENANCE_REQUIRED"

    tasks = client.get("/api/v1/maintenance/tasks").json()["items"]
    assert len(tasks) == 1
    assert tasks[0]["severity"] == "CRITICAL" and tasks[0]["priority"] == "P2"
    assert tasks[0]["status"] == "ASSIGNED"   # auto-assigned to the free station

    history = client.get("/api/v1/batteries/BAT-101/state-history").json()
    assert [h["to_state"] for h in history] == ["HEALTHY", "MAINTENANCE_REQUIRED"]


def test_over_temperature_is_a_fault(client, vehicle, valid_features):
    body = client.post("/api/v1/predictions/rul",
                       json={"vehicle_id": vehicle, "features": valid_features, "temperature_c": 72}).json()
    assert body["battery_status"] == "FAULT"
    task = client.get("/api/v1/maintenance/tasks").json()["items"][0]
    assert task["priority"] == "P1"
    assert client.get("/api/v1/vehicles/EV-101").json()["operational_status"] == "OUT_OF_SERVICE"


def test_out_of_range_input_returns_warning(client, vehicle, valid_features):
    valid_features["max_voltage_discharge_v"] = 5.5
    body = client.post("/api/v1/predictions/rul", json={"vehicle_id": vehicle, "features": valid_features}).json()
    assert any("outside the training range" in w for w in body["warnings"])


@pytest.mark.parametrize("mutate, code", [
    (lambda f: f.pop("cycle_index"), 422),                       # missing feature
    (lambda f: f.update(cycle_index=0), 422),                    # below 1
    (lambda f: f.update(discharge_time_s="fast"), 422),          # not a number
    (lambda f: f.update(unknown_feature=1.0), 422),              # unexpected field
])
def test_invalid_features_rejected(client, vehicle, valid_features, mutate, code):
    mutate(valid_features)
    assert client.post("/api/v1/predictions/rul",
                       json={"vehicle_id": vehicle, "features": valid_features}).status_code == code


def test_unknown_vehicle_is_404(client, valid_features):
    response = client.post("/api/v1/predictions/rul", json={"vehicle_id": "EV-999", "features": valid_features})
    assert response.status_code == 404
