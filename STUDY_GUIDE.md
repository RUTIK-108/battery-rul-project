# Study Guide: EV Battery Health Monitoring & Fleet Maintenance System

This guide explains **everything we built**, in the order that makes it easiest to learn.
Read it top to bottom once, then use the "Study plan" at the end to go deeper, one part at a time.

---

## 1. Where we started

You already had a **machine-learning project**:

- A dataset: `dataset/battery_rul.csv`. It has 14 battery cells and 15,064 rows. Each row is one charge/discharge cycle of one cell.
- An **XGBoost regression model** that reads 8 numbers about a cycle and predicts the
  **RUL (Remaining Useful Life)**: how many more cycles the battery can do before it is worn out.
- The result: **RMSE 3.49 cycles** on a test set.

That project ends at "here is a model that predicts a number". It doesn't *do* anything with the
prediction.

## 2. What we turned it into

A complete system that **uses** that model the way an EV company would:

```
 Fake EVs                Message broker         Backend (brain)                    Dashboard
┌───────────┐  MQTT     ┌────────────┐  MQTT   ┌───────────────────────────────┐  HTTP  ┌──────────┐
│ simulator │ ────────► │ Mosquitto  │ ──────► │ processor → ML model →        │ ◄───── │  React   │
│ EV-101..  │ ◄──────── │ (broker)   │ ◄────── │ state machine → scheduler     │        │  website │
└───────────┘ commands  └────────────┘         │            ↓                  │        └──────────┘
                                               │        PostgreSQL DB          │
                                               └───────────────────────────────┘
```

In one sentence: **vehicles send battery data → the backend predicts RUL with your model → it
decides whether the battery needs maintenance → it books a repair station → the dashboard shows
it all live.**

---

## 3. The folder layout

```
battery_rul_project/
├── dataset/            the CSV (shared by everything)
├── ml_research/        your ORIGINAL project, moved here, unchanged except file paths
├── simulator/          fake electric vehicles
├── mqtt/               config file for the Mosquitto broker
├── backend/            FastAPI server + MQTT processor (most of the code)
│   ├── app/            the application code
│   ├── tests/          97 automated tests
│   └── alembic/        database migration scripts
├── frontend/           React dashboard
├── docker-compose.yml  starts all services with one command
├── .env.example        settings template (real .env holds the DB password, not in git)
└── README.md           how to run it
```

---

## 4. Part by part

### 4.1 `ml_research/`: your original project

**What we did:** we moved `main.py`, `src/`, `models/` and `results/` into this folder. The only
code change was fixing file paths so it still finds `dataset/battery_rul.csv`.

**Why:** to keep research (training) separate from production (using the model). Production
code must never retrain by accident.

**Key fact:** the model was **not retrained**. RMSE 3.49 is kept as a *historical* result.

**Honest caveat (good to say in interviews):** the original test split was *random*. Cycles from
the same battery ended up in both training and test data, so the model had "seen" those
batteries. That makes 3.49 look better than it would be on a completely new battery. A fairer
test would hold out whole batteries.

---

### 4.2 `backend/app/ml/`: using the model safely

| File | Job |
|---|---|
| `artifacts/xgboost_rul_v1.pkl` | a frozen **copy** of your trained model |
| `artifacts/model_card.json` | describes the model: feature names, units, training min/max, RMSE, caveat |
| `feature_contract.py` | reads the model card |
| `preprocessing.py` | **feature transformation layer**: turns incoming data into the exact 8-number row the model expects |
| `predictor.py` | loads the model and makes predictions |
| `exceptions.py` | clear error types (ModelLoadError, FeatureValidationError, PredictionError) |

**The 8 features, in the exact order the model was trained with:**

| Name in telemetry (snake_case) | Column name in the CSV / model |
|---|---|
| cycle_index | Cycle_Index |
| discharge_time_s | Discharge Time (s) |
| decrement_3_6_3_4v_s | Decrement 3.6-3.4V (s) |
| max_voltage_discharge_v | Max. Voltage Dischar. (V) |
| min_voltage_charge_v | Min. Voltage Charg. (V) |
| time_at_4_15v_s | Time at 4.15V (s) |
| time_constant_current_s | Time constant current (s) |
| charging_time_s | Charging time (s) |

**Why a transformation layer?** The CSV column names have spaces, dots and brackets, which are
bad names for JSON/API fields. So the outside world uses clean names (`discharge_time_s`), and
`preprocessing.py` maps them back to the training names **in the right order**. If the order
were wrong, the model would silently give garbage.

**What `preprocessing.py` checks:**
- Rejects data with a missing feature, text instead of numbers, true/false values, NaN or infinity, or `cycle_index < 1`.
- **Warns** (doesn't reject) when a value is outside the range seen in training. The model is less trustworthy there.
- Ignores extra fields.

**What `predictor.py` does:**
- Checks the model file's **SHA-256 checksum**, so a corrupted or swapped file is refused.
- Checks that the model's internal feature order matches the model card.
- If the model predicts a negative RUL (e.g. -0.007), it **clips to 0** and records a warning.
- `get_predictor()` loads the model **once** and reuses it (`lru_cache`). Loading it on every request would be slow.

**Proof it works:** `tests/test_model_regression.py` re-runs the model on the original test data
and checks it still gives RMSE ≈ 3.49 and the same predictions as `results/predictions.csv`
(max difference 0.00006).

---

### 4.3 `simulator/`: fake electric vehicles

We have no real cars, so `vehicle_simulator.py` **replays real dataset cells** as if 6 vehicles
were driving:

- 6 vehicles, **EV-101 … EV-106**. Each one is assigned one battery cell from the dataset.
- They start at different ages (5%, 35%, 60%, 72%, 80%, 50% through the cell's life), so the
  dashboard shows a mix of healthy and ageing batteries right away.
- Every **2 seconds** each vehicle sends one message. Each message skips ahead **3 cycles**, so
  the batteries age quickly enough to watch.
- Every **5 seconds** each vehicle sends a **heartbeat** ("I'm alive").

**Deliberate problems, to show the system handles them:**

| Injected problem | How often | What the backend should do |
|---|---|---|
| Duplicate message | 2% | ignore the copy |
| Malformed message | 0.5% | reject it and log it |
| Over-temperature (fault) | 0.07% per message | battery → FAULT, P1 repair task |
| EV-106 goes silent | 50 s every 240 s | mark it stale / communication lost, then restored |

**Temperature is synthetic** (made up). The dataset has no temperature column, and temperature
is **never** fed into the model. Every message has `"source": "simulated"` so simulated data is
never confused with real sensor data.

**It also listens for commands** from the backend on `ev/<number>/commands`:
- `maintenance_started` → the vehicle pauses
- `maintenance_completed` → it gets a **fresh battery cell** and starts again
- `maintenance_aborted` → it resumes

---

### 4.4 MQTT: how vehicles talk to the backend

**MQTT** is a lightweight "publish/subscribe" messaging protocol used in IoT.
- Senders **publish** to a *topic* (like a channel name).
- Receivers **subscribe** to topics.
- A **broker** (Mosquitto) sits in the middle and delivers messages.

Our topics:
- `ev/101/telemetry`: cycle data from EV-101
- `ev/101/heartbeat`: "I'm alive" from EV-101
- `ev/101/commands`: backend → EV-101
- `ev/+/telemetry`: the `+` is a wildcard, meaning "all vehicles"

**Reliability features (important concepts):**
- **QoS 1** ("at least once"): the broker keeps resending until it's acknowledged. The catch is
  that a message can arrive **twice**. So every message has a unique `message_id`, and the
  database has a **unique** rule on it, which means duplicates are detected and dropped. This is
  called **idempotent** processing.
- **clean_session=False**: if the processor restarts, the broker keeps its queued messages, so
  nothing is lost.
- **Auto-reconnect**: if the broker connection drops, the processor reconnects by itself.

---

### 4.5 `backend/app/mqtt/processor.py`: the message receiver

A separate program (not part of the web API) that:
1. Subscribes to `ev/+/telemetry` and `ev/+/heartbeat`.
2. For each message calls `handle(topic, payload)`, which passes it to the services below.
3. Runs a **stale watcher** in a background thread every 5 s. Any vehicle not heard from for
   30 s is marked **stale** and a `COMMUNICATION_LOST` event is recorded. When it speaks again,
   `COMMUNICATION_RESTORED` is recorded.

`handle()` is a plain function of (topic, payload), so tests can call it **without a real broker**.

---

### 4.6 What happens to ONE telemetry message (the most important flow)

Follow it through `services/telemetry_service.py` → `services/health_service.py`:

1. **Validate** with Pydantic (`schemas/telemetry.py`). Wrong shape → rejected and logged as `INVALID_TELEMETRY`.
2. **Known vehicle?** Unknown vehicle IDs are rejected.
3. **Duplicate?** Is the `message_id` already stored? If so, ignore it.
4. **Store** the raw reading in `battery_telemetry`.
5. **Predict** RUL with the model.
6. **Decide** (`health_service.apply_prediction`):
   - temperature > **60 °C** → `FAULT_DETECTED` → battery goes to **FAULT**, a **FAULT** task is created.
   - RUL ≤ **150 cycles** → `RUL_BELOW_THRESHOLD` → **MAINTENANCE_REQUIRED**, and a task is created
     (**CRITICAL** if RUL ≤ **50**, otherwise **LOW_RUL**).
   - RUL > 150 while AVAILABLE (just repaired) → back to **HEALTHY**.
7. **Store** the prediction in `rul_predictions`.
8. If a task was created → **auto-assign** it to a station (the scheduler).
9. **Commit** the database, and only *then* send any commands to the vehicle (see 4.9).

All the numbers (150, 50, 60 °C, 30 s) are **settings**, not hard-coded. They live in
`core/config.py` and can be changed with environment variables / `.env`.

---

### 4.7 `backend/app/state_machine/`: battery lifecycle

A **state machine** means a thing is always in exactly one *state*, and only specific *events*
can move it to another state.

**States:** HEALTHY, MAINTENANCE_REQUIRED, UNDER_MAINTENANCE, AVAILABLE, FAULT

```
HEALTHY ──RUL low / manual request──► MAINTENANCE_REQUIRED ──start──► UNDER_MAINTENANCE
   ▲                                       ▲                             │        │
   │                                       └────────── failed ───────────┘        │ completed
   │                                                                              ▼
   └──────────────────── RUL healthy ─────────────────────────────────────── AVAILABLE

FAULT ◄── fault detected (from HEALTHY, MAINTENANCE_REQUIRED or AVAILABLE)
FAULT ──start──► UNDER_MAINTENANCE   (a faulty battery can only recover through maintenance)
```

**How it's coded:** the whole thing is **one dictionary** in `machine.py`:
`(current_state, event) → next_state`. Anything not in the dictionary is illegal and raises
`InvalidTransitionError`. For example, you can't go straight from FAULT to HEALTHY.

**Why this design:** it's pure logic with no database and no web, so it is tiny to test (all
combinations are tested in `test_state_machine.py`) and both the API and the MQTT processor
share it.

Every change is saved in `battery_state_history`, giving a full audit trail.

---

### 4.8 `backend/app/scheduling/`: maintenance scheduling (the DSA part)

**Task lifecycle** (`task_states.py`):
```
PENDING → ASSIGNED → IN_PROGRESS → COMPLETED
   │          │            │
   └──────────┴────────────┴──► FAILED
ASSIGNED → PENDING   (if its station goes offline before work starts)
```

**Priority** (`priority.py`). Each task gets a priority key (a tuple):
```
(severity rank, predicted RUL, created time, task id)
```
| Severity | Rank | Label | Meaning |
|---|---|---|---|
| FAULT | 0 | P1 | over-temperature |
| CRITICAL | 1 | P2 | RUL ≤ 50 |
| LOW_RUL | 2 | P3 | RUL ≤ 150 |
| ROUTINE | 3 | P4 | created by hand |

Python compares tuples left to right. So the most severe task wins first; between equals, the
one with **less RUL** wins; then the **older** task wins, so nobody waits forever (no
*starvation*). There's also a simple `fifo` policy (first come, first served) that you can choose
in settings.

**Allocation** (`allocator.py`) uses **two min-heaps** (Python `heapq`):
- **task heap**: most urgent task on top
- **station heap**: least-loaded station on top (load = active tasks ÷ capacity)

```
while there are tasks AND free stations:
    take the most urgent task
    take the least-loaded station
    assign them
    if the station still has room, put it back in the heap
```

**Complexity:** O(n + m + k log(n+m)), where n = tasks, m = stations, k = assignments.
Building a heap is O(n), and each pop/push is O(log n). That beats re-sorting the whole list
before every assignment.

**Stations** (from `seed.py`): ST-NORTH (capacity 2), ST-CENTRAL, ST-SOUTH.

**Concurrency safety:** when assigning, the station rows are locked with **SELECT … FOR UPDATE**,
so two processes can't fill the same last slot at the same moment.

**Not implemented:** route planning / Dijkstra between vehicles and stations.

---

### 4.9 `backend/app/services/`: the business logic

| File | Job |
|---|---|
| `telemetry_service.py` | the flow in 4.6: validate, dedupe, store, predict |
| `health_service.py` | turns a prediction into state changes and tasks |
| `lifecycle.py` | applies state-machine transitions and saves history; keeps the vehicle's status in sync |
| `maintenance_service.py` | create, assign and update tasks; run the scheduler; station availability |
| `connectivity.py` | heartbeat "last seen" times; stale-vehicle detection |
| `commands.py` | sends MQTT commands to vehicles |
| `prediction_service.py` | on-demand prediction for the API |
| `fleet_service.py` | vehicle CRUD (create, read, update, delete) |
| `dashboard_service.py` | the numbers for the dashboard (overview, fleet table, active alerts) |
| `events.py` | writes rows to `system_events` (the alert/event log) |

**Commands are sent only after the commit.** Commands are queued first and published after the
database commit succeeds (`commit_and_dispatch`). Otherwise the vehicle could be told
"maintenance started" while the database save failed, and the two would disagree.

---

### 4.10 The database: `backend/app/models/` + Alembic

Tables (SQLAlchemy ORM classes):

| Table | Holds |
|---|---|
| `vehicles` | EV-101 … with status, last-seen time |
| `batteries` | one per vehicle: current state, latest RUL |
| `battery_telemetry` | every raw reading (unique `message_id`) |
| `rul_predictions` | every prediction, with model version and warnings |
| `battery_state_history` | every state change: from, to, event, reason, time |
| `maintenance_stations` | stations with capacity and availability |
| `maintenance_tasks` | repair jobs: severity, priority, status, station |
| `maintenance_task_events` | history of each task's status changes |
| `system_events` | alert log (faults, warnings, communication lost, invalid data…) |

- **PostgreSQL** in Docker, **SQLite** (a single file, `dev.db`) for local runs and tests. The
  same code works with both because of SQLAlchemy.
- **Alembic** = version control for the database structure. `alembic upgrade head` creates or
  updates the tables. The migration is in `alembic/versions/`.
- `seed.py` adds the starting stations and vehicles.

---

### 4.11 `backend/app/api/`: the REST API (FastAPI)

Interactive docs: **http://localhost:8000/docs** (try every endpoint in the browser).

| Area | Endpoints |
|---|---|
| Vehicles | `GET/POST /api/v1/vehicles`, `GET/PUT/DELETE /api/v1/vehicles/{id}`, `GET …/{id}/telemetry` |
| Batteries | `GET /api/v1/batteries`, `…/{id}/health`, `…/history`, `…/predictions`, `…/state-history` |
| Prediction | `POST /api/v1/predictions/rul`: send 8 features, get RUL |
| Maintenance | `GET/POST /api/v1/maintenance/tasks`, `GET …/tasks/{id}`, `POST …/tasks/{id}/assign`, `PUT …/tasks/{id}/status`, `POST …/scheduler/run`, `GET/POST …/stations`, `PUT …/stations/{id}/availability` |
| Dashboard | `GET /api/v1/dashboard/overview`, `…/dashboard/fleet-status`, `GET /api/v1/alerts/active`, `GET /api/v1/events`, `POST /api/v1/telemetry` |
| Health | `GET /health`: is the DB OK, is the model loaded |

- **Pydantic schemas** (`schemas/`) define exactly what each request/response looks like.
  Bad input gets an automatic **422** error.
- `main.py` turns errors into proper HTTP codes: **404** not found, **409** conflict (e.g. an
  illegal state change), **422** bad data, **503** model not available, **500** unexpected.
- `deps.py` provides shared things (DB session, predictor) to endpoints. This is **dependency
  injection**, which also lets tests swap them out.

---

### 4.12 `backend/app/core/`: configuration

`config.py` reads all settings from **environment variables / `.env`** using `pydantic-settings`:
database URL, MQTT host/port, the thresholds (150 / 50 / 60 °C / 30 s), scheduling policy,
auto-assign on/off, allowed web origins (CORS).

**Rule we followed:** no passwords or keys in the code. The real `.env` (with a random DB
password) is in `.gitignore`. `.env.example` is the safe template that goes into git.

---

### 4.13 `frontend/`: the dashboard (React + Vite + Tailwind + Recharts)

| Page | Shows |
|---|---|
| **Overview** | fleet KPIs (online, healthy, faults, average RUL), state counts, active alerts |
| **Vehicles** | table of all vehicles: status, battery state, RUL, last seen |
| **Battery Health** | pick a battery → RUL over time chart, raw telemetry, state history |
| **Maintenance** | task queue with P1–P4 priorities, stations and their load, start/complete/fail buttons |
| **Alerts** | the event log, filterable by severity |

- `services/api.js`: all HTTP calls (Axios) in one place.
- `hooks/usePolling.js`: refreshes data every **4 seconds**. This is simpler than WebSockets,
  and good enough for a dashboard.
- `components/Status.jsx`: each status has a **shape and a text label**, not just a colour, so it
  still works for colour-blind users.
- Design: a dense "operations console" look (like real fleet/ops tools), not a generic template.

---

### 4.14 `backend/tests/`: 97 automated tests (pytest)

| File | Proves |
|---|---|
| `test_model_regression.py` | the model still gives RMSE ≈ 3.49 and the same predictions |
| `test_preprocessing.py` | bad features are rejected, out-of-range ones are warned about |
| `test_predictor.py` | checksum check, feature order, negative clipping |
| `test_state_machine.py` | every legal and illegal transition |
| `test_scheduling.py` | priority order, heap allocation, capacity limits |
| `test_api_vehicles.py` | vehicle CRUD through the API |
| `test_api_predictions.py` | prediction endpoint, 422 on bad input |
| `test_mqtt_processing.py` | valid, duplicate, malformed and unknown-vehicle messages; heartbeats; stale detection |
| `test_maintenance_flow.py` | the full cycle: low RUL → task → assign → start → complete → healthy |
| `test_migrations.py` | the Alembic migration matches the models |

Run them:
```powershell
cd D:\vs_code\battery_rul_project\backend
..\.venv\Scripts\python.exe -m pytest
```
Tests use a temporary SQLite database, so they never touch your real data.

---

### 4.15 Docker: `docker-compose.yml`

Six containers:

| Service | What | Port |
|---|---|---|
| postgres | database | 5433 |
| mosquitto | MQTT broker | 1883 |
| backend | FastAPI (runs migrations + seed on start) | 8000 |
| processor | MQTT processor | – |
| simulator | fake EVs | – |
| frontend | built dashboard served by nginx | 8080 |

`depends_on` + **health checks** make them start in the right order (e.g. the backend waits for
Postgres to be ready). Status: the files are written and `docker compose config` validates them,
but **the full Docker run hasn't been done yet** (Docker Desktop needs reinstalling).

---

## 5. What was verified by actually running it

From the live local run (SQLite + a Python MQTT broker instead of Postgres + Mosquitto):
- /health OK, model loaded.
- 736 messages received → 736 predictions.
- EV-105 dropped below RUL 150 → task created and auto-assigned → started → completed → the
  simulator fitted a fresh cell → HEALTHY again (RUL 1107).
- Over-temperature → FAULT with a P1 task.
- EV-106 went silent → COMMUNICATION_LOST → came back → COMMUNICATION_RESTORED.
- 13 duplicates dropped, 4 malformed messages rejected.
- 97/97 tests pass. The frontend builds.

**Not yet done / not built:** Docker run with real PostgreSQL & Mosquitto, Dijkstra routing,
user login/authentication, screenshots.

---

## 6. Words you should know (glossary)

| Term | Meaning |
|---|---|
| RUL | Remaining Useful Life: cycles left before end of life |
| RMSE | Root Mean Square Error: the average size of prediction errors |
| Telemetry | data sent automatically by a device |
| MQTT / broker / topic | lightweight IoT messaging; the broker routes messages by topic |
| QoS 1 | "at least once" delivery (can duplicate) |
| Idempotent | processing the same message twice has the same effect as once |
| REST API | URLs + HTTP methods (GET/POST/PUT/DELETE) for working with data |
| Pydantic | Python library that validates data shapes |
| ORM (SQLAlchemy) | write Python classes instead of raw SQL |
| Migration (Alembic) | a versioned change to the database structure |
| State machine | allowed states + allowed moves between them |
| Heap / priority queue | a structure that always gives you the smallest item in O(log n) |
| Starvation | a low-priority job never getting served; the age tie-break prevents it |
| Dependency injection | passing shared objects (DB, model) into functions instead of creating them inside |
| Container (Docker) | a packaged app with everything it needs, runs the same anywhere |
| Polling | asking the server for new data every few seconds |

---

## 7. Study plan (suggested order)

1. **Day 1 – The big picture:** read sections 1–3 of this guide, open the dashboard, and watch it for 5 minutes.
2. **Day 2 – The model:** `backend/app/ml/preprocessing.py` and `predictor.py`. Try `POST /api/v1/predictions/rul` at http://localhost:8000/docs.
3. **Day 3 – The data source:** `simulator/vehicle_simulator.py`. Learn MQTT topics and QoS.
4. **Day 4 – The pipeline:** `mqtt/processor.py` → `services/telemetry_service.py` → `services/health_service.py` (section 4.6).
5. **Day 5 – State machine:** `state_machine/machine.py` + `tests/test_state_machine.py`.
6. **Day 6 – Scheduling (DSA):** `scheduling/priority.py`, `allocator.py` + `tests/test_scheduling.py`. Work through the heap algorithm by hand with 3 tasks and 2 stations.
7. **Day 7 – Database & API:** `models/`, `api/v1/`, then Alembic.
8. **Day 8 – Frontend:** `frontend/src/pages/Overview.jsx`, `services/api.js`, `hooks/usePolling.js`.
9. **Day 9 – Tests & Docker:** run pytest; read `docker-compose.yml`.

**Practice questions to answer in your own words:**
- Why can't we feed the JSON field names straight into the model?
- What goes wrong if two copies of the same MQTT message arrive, and how do we prevent it?
- Why is FAULT → HEALTHY not allowed directly?
- Why use a heap instead of sorting the task list every time? What is the complexity?
- Why are commands sent to the vehicle *after* the database commit?
- Why might RMSE 3.49 be over-optimistic?
- Which values are configurable, and where do you change them?
