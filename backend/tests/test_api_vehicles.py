"""Integration tests: vehicle registration & retrieval through the API + database."""


def register(client, **overrides):
    body = {"display_name": "Test Van", "model": "eVan", "battery": {"chemistry": "Li-ion"}} | overrides
    return client.post("/api/v1/vehicles", json=body)


def test_register_generates_ids_and_initial_state(client):
    first = register(client)
    second = register(client)
    assert first.status_code == 201
    assert first.json()["vehicle_id"] == "EV-101"
    assert second.json()["vehicle_id"] == "EV-102"
    battery = first.json()["battery"]
    assert battery["battery_id"] == "BAT-101"
    assert battery["state"] == "HEALTHY"
    assert first.json()["connectivity_status"] == "UNKNOWN"


def test_register_with_explicit_id_and_duplicate_conflict(client):
    assert register(client, vehicle_id="EV-500").status_code == 201
    response = register(client, vehicle_id="EV-500")
    assert response.status_code == 409


def test_get_list_update_delete(client):
    register(client, vehicle_id="EV-201")
    register(client, vehicle_id="EV-202")

    assert client.get("/api/v1/vehicles/EV-201").json()["display_name"] == "Test Van"

    page = client.get("/api/v1/vehicles", params={"limit": 1, "offset": 1}).json()
    assert page["total"] == 2 and len(page["items"]) == 1 and page["items"][0]["vehicle_id"] == "EV-202"

    updated = client.put("/api/v1/vehicles/EV-201", json={"display_name": "Renamed"})
    assert updated.status_code == 200 and updated.json()["display_name"] == "Renamed"

    assert client.delete("/api/v1/vehicles/EV-201").status_code == 204
    assert client.get("/api/v1/vehicles/EV-201").status_code == 404
    # The battery and its history went with it.
    assert client.get("/api/v1/batteries/BAT-201/health").status_code == 404


def test_validation_errors(client):
    assert client.post("/api/v1/vehicles", json={}).status_code == 422                       # missing name
    assert register(client, vehicle_id="truck-1").status_code == 422                          # bad id format
    assert register(client, battery={"nominal_capacity_ah": -5}).status_code == 422           # negative capacity
    assert client.put("/api/v1/vehicles/EV-999", json={"display_name": "x"}).status_code == 404
    assert client.put("/api/v1/vehicles/EV-101", json={"operational_status": "FLYING"}).status_code == 422
    assert client.get("/api/v1/vehicles", params={"limit": 0}).status_code == 422


def test_battery_endpoints(client):
    register(client, vehicle_id="EV-301")
    batteries = client.get("/api/v1/batteries").json()
    assert batteries["total"] == 1
    health = client.get("/api/v1/batteries/BAT-301/health").json()
    assert health["state"] == "HEALTHY"
    assert "RUL_BELOW_THRESHOLD" in health["allowed_events"]
    history = client.get("/api/v1/batteries/BAT-301/history").json()
    assert history["points"] == []
    assert history["state_history"][0]["event"] == "REGISTERED"


def test_health_endpoint(client):
    body = client.get("/health").json()
    assert body["model"] == "ok" and body["model_version"] == "xgboost_rul_v1"
