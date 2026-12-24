# Cloud-Based EV Battery Health Monitoring & Fleet Maintenance Management System

An end-to-end system that streams battery telemetry from a (simulated) EV fleet over
MQTT, predicts each battery's **Remaining Useful Life (RUL)** with an existing XGBoost
model, drives a **battery lifecycle state machine**, schedules **maintenance tasks onto
stations with a priority queue**, and shows everything on a React operations dashboard.

> **Data honesty.** Telemetry is **simulated**: each vehicle replays the cycle-by-cycle
> measurements of one real lab cell from `dataset/battery_rul.csv`, and pack temperature
> is synthetic. Every message carries `"source": "simulated"`. The RUL model is the
> original one, unchanged; its historical RMSE is **3.49 cycles** (see *ML model* below for
> what that number does and does not mean).

---

## 1. Problem statement

A fleet operator needs to know, per vehicle, how much life its battery has left, be told
when a battery needs service or has faulted, and get that work onto a limited number of
service bays in the right order, while vehicles connect and disconnect unreliably.

## 2. Architecture

```
 vehicle_simulator.py ──MQTT publish──▶ Mosquitto ──subscribe──▶ telemetry processor
   (6 vehicles,          ev/<n>/telemetry  (broker)                (app.mqtt.processor)
    dataset replay)      ev/<n>/heartbeat                               │
        ▲                                                               ▼
        │ ev/<n>/commands                              ┌──────── services layer ────────┐
        └──────────────────────────────────────────────│ telemetry → ML predictor       │
             (maintenance started / completed)         │   → health rules               │
                                                       │   → battery state machine      │
   React dashboard ──HTTP (polling 4 s)──▶ FastAPI ───▶│   → maintenance scheduler      │
   (Vite, Tailwind, Recharts)              /api/v1     │ fleet CRUD · dashboard queries │
                                                       └──────────────┬─────────────────┘
                                                                      ▼
                                                                 PostgreSQL
```

The **API** and the **telemetry processor** are separate processes built from the same
code base: both call the same service functions, so a prediction behaves identically
whether it arrives over MQTT or HTTP. Either can be scaled or redeployed independently.

### End-to-end data flow (one message)

1. The simulator publishes one completed charge/discharge cycle to `ev/105/telemetry`
   (QoS 1) with a unique `message_id`.
2. The processor validates the JSON (Pydantic), checks the topic matches the payload's
   `vehicle_id`, rejects unknown vehicles, and drops duplicates (unique `message_id`).
3. Raw telemetry is stored; the vehicle is marked `ONLINE`.
4. The **feature transformation layer** maps the 8 snake_case fields to the exact training
   columns in training order; the model (loaded once, checksum-verified) predicts RUL.
5. **Health rules**: temperature above the fault limit → `FAULT_DETECTED`; RUL at/below the
   maintenance threshold → `RUL_BELOW_THRESHOLD`. The **state machine** validates and applies
   the transition and records it in `battery_state_history`.
6. A battery needing work gets a **maintenance task** (P1 fault … P4 routine); the
   **scheduler** assigns it to the least-loaded free station.
7. When an operator starts / completes the task, the backend commits, then publishes a
   command on `ev/105/commands`; the simulator pauses, then installs a fresh cell.
8. The dashboard polls the API and renders the new state.

## 3. Features

| Module | What is implemented | Where |
|---|---|---|
| Fleet management | Register (auto IDs `EV-101…`), get, list (paginated), update, delete (refused while tasks are open); battery registered with vehicle | `api/v1/vehicles.py`, `services/fleet_service.py` |
| MQTT telemetry | Publisher, subscriber, Mosquitto, topic routing, JSON validation, duplicate handling, reconnect with back-off, persistent session, heartbeats, stale detection, invalid-message logging | `simulator/`, `app/mqtt/processor.py`, `services/connectivity.py` |
| RUL prediction | Model loaded once, SHA-256 + feature-order check, input validation, out-of-range warnings, error mapping, `POST /api/v1/predictions/rul` | `app/ml/`, `services/prediction_service.py` |
| State machine | 5 states, explicit transition table, invalid transitions raise, history with timestamps, fault detection, recovery via maintenance | `app/state_machine/`, `services/lifecycle.py` |
| Scheduling | Heap-based priority queue, configurable policy, station capacity, reassignment when a station goes offline, task history, follow-up task on failure | `app/scheduling/`, `services/maintenance_service.py` |
| REST API | All endpoints below, status codes, schemas, Swagger at `/docs` | `app/api/`, `app/main.py` |
| Dashboard | Overview, Vehicles, Battery health, Maintenance, Alerts & faults; live data only | `frontend/src/pages/` |
| Testing | 97 tests: unit + integration (API ↔ DB, MQTT processing, scheduling, migrations, model regression) | `backend/tests/` |
| Deployment | Dockerfiles, Compose with health checks, volumes, env config, log rotation | `docker-compose.yml` |

Not implemented: Dijkstra-based station routing (stations have no coordinates; adding
location data is listed under future work), authentication, WebSockets.

## 4. Technology stack and why

| Tech | Purpose |
|---|---|
| FastAPI + Pydantic | REST API with automatic validation and OpenAPI docs |
| SQLAlchemy 2 + Alembic | ORM and versioned migrations |
| PostgreSQL | Durable relational store (row locking used by the scheduler) |
| Mosquitto + paho-mqtt | Lightweight pub/sub for many small device messages |
| XGBoost, pandas, joblib | The existing model and its input format |
| React, Vite, Tailwind, Axios, Recharts | Dashboard |
| Pytest, FastAPI TestClient | Unit and integration tests |
| Docker Compose | One-command deployment of all six services |

## 5. ML model (preserved, not retrained)

* **Model**: `XGBRegressor` (500 trees, depth 10), trained by `ml_research/src/train_model.py`.
* **Inputs (per cycle)**: cycle index, discharge time, time to fall 3.6→3.4 V, max discharge
  voltage, min charge voltage, time at 4.15 V, constant-current time, charging time.
* **Output**: RUL in **charge cycles** (0 – 1133 in the data).
* **Frozen copy**: `backend/app/ml/artifacts/xgboost_rul_v1.pkl` + `model_card.json`
  (feature contract, training ranges, checksum). Retraining in `ml_research/` can never
  overwrite it.
* **Proof of preservation**: `tests/test_model_regression.py` rebuilds the original
  `random_state=42` test split and checks the backend reproduces the saved
  predictions and RMSE 3.4954.
* **Caveat**: the random row split puts cycles of the same cell in both train and test,
  and `Cycle_Index` alone is highly informative, so 3.49 is optimistic for a never-seen
  battery. No claim is made that this system improves accuracy.
* **Temperature is not a model input.** It is used only by the (configurable) fault rule.

## 6. Battery lifecycle

| From | Event | To |
|---|---|---|
| HEALTHY / AVAILABLE | RUL ≤ maintenance threshold, or manual task | MAINTENANCE_REQUIRED |
| HEALTHY / MAINTENANCE_REQUIRED / AVAILABLE | fault detected | FAULT |
| MAINTENANCE_REQUIRED / FAULT | task started | UNDER_MAINTENANCE |
| UNDER_MAINTENANCE | task completed | AVAILABLE |
| UNDER_MAINTENANCE | task failed | MAINTENANCE_REQUIRED |
| AVAILABLE | RUL above threshold | HEALTHY |

Thresholds are **policy settings** (`.env`), not facts derived from the dataset:
`MAINTENANCE_RUL_THRESHOLD_CYCLES=150`, `CRITICAL_RUL_THRESHOLD_CYCLES=50`,
`FAULT_TEMPERATURE_C=60`.

## 7. Scheduling policy and complexity

`severity_then_rul` (default) orders by `(severity rank, predicted RUL, created_at)`;
`fifo` orders by creation time. Pending tasks go into a min-heap and free stations into a
second min-heap keyed by load. Each assignment pops one of each.

With *n* pending tasks, *m* stations and *k* assignments:
**O(n + m + k·log(n + m))**: heapify both, then log-cost pops. A station going offline
requeues its `ASSIGNED` tasks (→ `PENDING`), fails `IN_PROGRESS` ones with a follow-up
task, and reruns the scheduler.

## 8. Database schema

| Table | Key columns | Notes |
|---|---|---|
| `vehicles` | `vehicle_id` PK | operational + connectivity status, last seen |
| `batteries` | `battery_id` PK, `vehicle_id` FK unique | specs, current state, latest RUL (cached) |
| `battery_telemetry` | `id` PK, `message_id` unique | 8 features + temperature; index (battery, time) |
| `rul_predictions` | `id` PK, FK telemetry | predicted + raw output, model version, warnings |
| `battery_state_history` | `id` PK, FK battery | from/to state, event, reason, time |
| `maintenance_stations` | `id` PK, `code` unique | capacity, availability |
| `maintenance_tasks` | `id` PK, FKs battery/vehicle/station | status, severity, priority, timestamps; index (status, station) |
| `maintenance_task_events` | `id` PK, FK task | task history |
| `system_events` | `id` PK | alerts/audit log; indexes on type, severity, time |

Created by Alembic (`backend/alembic/versions/`); `tests/test_migrations.py` asserts the
migration equals the models.

## 9. API

Interactive docs: **http://localhost:8000/docs**

| Method | Path | Purpose |
|---|---|---|
| GET/POST | `/api/v1/vehicles` | list (paginated `limit`/`offset`) / register |
| GET/PUT/DELETE | `/api/v1/vehicles/{id}` | detail / update / delete |
| GET | `/api/v1/vehicles/{id}/telemetry` | recent telemetry |
| GET | `/api/v1/batteries` | list (filter by `state`) |
| GET | `/api/v1/batteries/{id}/health` | state, RUL, thresholds, allowed events |
| GET | `/api/v1/batteries/{id}/history` | per-cycle telemetry + predictions + state history |
| GET | `/api/v1/batteries/{id}/predictions`, `/state-history` | raw history |
| POST | `/api/v1/predictions/rul` | predict RUL for a vehicle |
| GET/POST | `/api/v1/maintenance/tasks` | list / create manual task |
| GET | `/api/v1/maintenance/tasks/{id}` | task with history |
| POST | `/api/v1/maintenance/tasks/{id}/assign` | assign (station optional) |
| PUT | `/api/v1/maintenance/tasks/{id}/status` | IN_PROGRESS / COMPLETED / FAILED |
| POST | `/api/v1/maintenance/scheduler/run` | run the scheduler |
| GET/POST | `/api/v1/maintenance/stations` | list / add |
| PUT | `/api/v1/maintenance/stations/{id}/availability` | open/close a station |
| GET | `/api/v1/dashboard/overview`, `/fleet-status` | dashboard data |
| GET | `/api/v1/alerts/active`, `/api/v1/events` | current conditions / event log |
| POST | `/api/v1/telemetry` | HTTP ingestion (same pipeline as MQTT) |
| GET | `/health` | DB + model health (used by Docker) |

Status codes: `201` created, `204` deleted, `404` unknown id, `409` invalid state/task
transition or conflict, `422` validation error, `503` model unavailable.

Example:

```powershell
$body = '{"vehicle_id":"EV-101","features":{"cycle_index":100,"discharge_time_s":2500,"decrement_3_6_to_3_4v_s":1100,"max_voltage_discharge_v":4.2,"min_voltage_charge_v":3.5,"time_at_4_15v_s":2000,"time_constant_current_s":6700,"charging_time_s":10000}}'
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/v1/predictions/rul -ContentType application/json -Body $body
```

## 10. Running it

### Option A: Docker (all six services)

```powershell
cd d:\vs_code\battery_rul_project
copy .env.example .env        # then edit POSTGRES_PASSWORD
docker compose up --build
```

* Dashboard: http://localhost:8080 · API docs: http://localhost:8000/docs
* `docker compose logs -f processor` to watch telemetry being processed
* `docker compose down` stops; add `-v` to also delete the database volume

### Option B: local processes (no Docker; SQLite instead of PostgreSQL)

Needs an MQTT broker on `localhost:1883` (install Mosquitto for Windows, or run
`docker compose up mosquitto`). Then, each in its own terminal:

```powershell
cd d:\vs_code\battery_rul_project
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt

cd backend
alembic upgrade head            # creates backend\dev.db
python -m app.seed              # 6 vehicles, 3 stations
uvicorn app.main:app --port 8000

# terminal 2 (backend\):     python -m app.mqtt.processor
# terminal 3 (simulator\):   python vehicle_simulator.py
# terminal 4 (frontend\):    npm install ; npm run dev   -> http://localhost:5173
```

## 11. Testing

```powershell
cd backend
python -m pytest -v
```

97 tests, ~10 s. Integration tests use an isolated in-memory SQLite database per test and a
fake command publisher (no broker needed); the real model is loaded once per session.

## 12. Dashboard

| Page | Shows |
|---|---|
| Fleet overview | headline figures, RUL by vehicle against thresholds, what needs attention, fleet table |
| Vehicles | fleet list, register / edit / delete, battery info, latest telemetry |
| Battery health | RUL trend, cell voltages, synthetic temperature, lifecycle history |
| Maintenance | tasks by status with actions (assign / start / complete / fail), stations with open/close |
| Alerts & faults | conditions active now + filterable event log |

**Polling vs WebSockets**: the dashboard polls every 4 s, pausing while the tab is hidden.
State changes a few times per second at most, and polling needs no extra
server infrastructure and survives backend restarts. WebSockets are the upgrade path if
sub-second latency is needed.

*Screenshots: add images to `docs/screenshots/` after running the stack.*

## 13. Engineering decisions & trade-offs

* **Feature transformation layer instead of reshaping the model**: the model expects
  per-cycle features, so telemetry is defined *per completed cycle*; instantaneous readings
  (temperature) are carried alongside but never fed to the model.
* **Out-of-range inputs warn instead of rejecting**: the training data itself contains extreme
  values, so tighter limits would be invented.
* **Commands are published after the DB commit**: a vehicle is never told about a state
  change that was rolled back. If the broker is down, the change stands and a
  `COMMAND_DELIVERY_FAILED` alert is raised.
* **At-least-once delivery + idempotent storage**: QoS 1 can duplicate; the unique
  `message_id` makes reprocessing harmless.
* **Pure-logic cores** (`state_machine/`, `scheduling/`): no DB or HTTP imports, so they are
  unit-tested in microseconds and reused by both processes.
* **SQLite for tests, PostgreSQL in deployment**: tests are fast and need no server; models
  use portable types; the scheduler uses `SELECT … FOR UPDATE` on PostgreSQL to stop two
  processes filling the same bay.

## 14. Future improvements

* Station coordinates + Dijkstra/A* routing to the nearest available station
* Leave-one-battery-out evaluation of the model; model versioning / shadow deployment
* Authentication and role-based access; MQTT username/password + TLS
* WebSocket push; Prometheus metrics; message queue between processor and predictor
* Real CAN/BMS data ingestion alongside the simulator

## 15. Repository layout

```
backend/      FastAPI app (api, models, schemas, services, ml, state_machine,
              scheduling, mqtt, database), Alembic migrations, tests, Dockerfile
frontend/     React dashboard (pages, components, services, hooks), nginx config
simulator/    vehicle_simulator.py, mqtt_publisher.py
mqtt/         mosquitto.conf
ml_research/  original training code, results and model (unchanged logic)
dataset/      battery_rul.csv (15,064 rows, 14 cells)
```
