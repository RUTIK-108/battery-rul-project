"""Shared test fixtures.

Integration tests use an isolated in-memory SQLite database per test (created
from the same SQLAlchemy models), a fake command publisher instead of MQTT, and
the real ML model loaded once per session.
"""
import os

# Must be set before the app is imported (settings are read at import time).
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["MQTT_ENABLED"] = "false"
os.environ["AUTO_ASSIGN_TASKS"] = "true"

from pathlib import Path  # noqa: E402

import pandas as pd  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.models  # noqa: E402,F401
from app.api.deps import predictor_dep, publisher_dep  # noqa: E402
from app.core.config import DEFAULT_MODEL_DIR  # noqa: E402
from app.database.session import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.ml.feature_contract import ModelCard, load_model_card  # noqa: E402
from app.ml.predictor import RULPredictor  # noqa: E402
from app.models import MaintenanceStation  # noqa: E402
from app.schemas.fleet import VehicleCreate  # noqa: E402
from app.services.commands import NullCommandPublisher  # noqa: E402
from app.services.fleet_service import register_vehicle  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = REPO_ROOT / "dataset" / "battery_rul.csv"
HISTORICAL_PREDICTIONS_PATH = REPO_ROOT / "ml_research" / "results" / "predictions.csv"


# ---------- ML ----------

@pytest.fixture(scope="session")
def dataset() -> pd.DataFrame:
    return pd.read_csv(DATASET_PATH)


@pytest.fixture(scope="session")
def card() -> ModelCard:
    return load_model_card(DEFAULT_MODEL_DIR)


@pytest.fixture(scope="session")
def predictor() -> RULPredictor:
    # Session scope: the model is loaded once for the whole test run.
    return RULPredictor(DEFAULT_MODEL_DIR)


@pytest.fixture
def valid_features() -> dict[str, float]:
    """First row of the real dataset, using API (snake_case) names. True RUL = 1112."""
    return {
        "cycle_index": 1.0,
        "discharge_time_s": 2595.3,
        "decrement_3_6_to_3_4v_s": 1151.4885,
        "max_voltage_discharge_v": 3.67,
        "min_voltage_charge_v": 3.211,
        "time_at_4_15v_s": 5460.001,
        "time_constant_current_s": 6755.01,
        "charging_time_s": 10777.82,
    }


@pytest.fixture(scope="session")
def end_of_life_features(dataset) -> dict[str, float]:
    """A real dataset row with true RUL of about 20 cycles (should trigger maintenance)."""
    row = dataset[dataset["RUL"] == 20].iloc[0].drop("RUL")
    names = ["cycle_index", "discharge_time_s", "decrement_3_6_to_3_4v_s", "max_voltage_discharge_v",
             "min_voltage_charge_v", "time_at_4_15v_s", "time_constant_current_s", "charging_time_s"]
    return dict(zip(names, (float(v) for v in row.values)))


# ---------- Database ----------

@pytest.fixture
def session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()


@pytest.fixture
def db(session_factory):
    with session_factory() as session:
        yield session


@pytest.fixture
def publisher() -> NullCommandPublisher:
    return NullCommandPublisher()


@pytest.fixture
def client(session_factory, predictor, publisher):
    def override_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[predictor_dep] = lambda: predictor
    app.dependency_overrides[publisher_dep] = lambda: publisher
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def fleet(db):
    """Two vehicles and two stations (capacity 1 each)."""
    register_vehicle(db, VehicleCreate(vehicle_id="EV-101", display_name="Van 1"))
    register_vehicle(db, VehicleCreate(vehicle_id="EV-102", display_name="Van 2"))
    db.add_all([
        MaintenanceStation(code="ST-A", name="Station A", capacity=1),
        MaintenanceStation(code="ST-B", name="Station B", capacity=1),
    ])
    db.commit()
    return db
