from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel
from app.schemas.telemetry import VEHICLE_ID_PATTERN, CycleFeatures


class PredictionRequest(BaseModel):
    vehicle_id: str = Field(pattern=VEHICLE_ID_PATTERN)
    features: CycleFeatures
    temperature_c: float | None = Field(default=None, ge=-50, le=150, allow_inf_nan=False)


class PredictionResponse(BaseModel):
    vehicle_id: str
    battery_id: str
    predicted_rul_cycles: float
    raw_model_output: float
    rul_unit: str = "cycles"
    prediction_timestamp: datetime
    battery_status: str
    model_version: str
    warnings: list[str]


class PredictionOut(ORMModel):
    id: int
    battery_id: str
    vehicle_id: str | None
    telemetry_id: int | None
    cycle_index: float
    predicted_rul_cycles: float
    raw_model_output: float
    model_version: str
    warnings: list | None
    battery_state: str
    created_at: datetime


class StateHistoryOut(ORMModel):
    id: int
    battery_id: str
    from_state: str | None
    to_state: str
    event: str
    reason: str | None
    created_at: datetime


class Thresholds(BaseModel):
    maintenance_rul_cycles: float
    critical_rul_cycles: float
    fault_temperature_c: float


class BatteryHealth(BaseModel):
    battery_id: str
    vehicle_id: str | None
    state: str
    state_updated_at: datetime
    latest_rul_cycles: float | None
    latest_prediction_at: datetime | None
    latest_cycle_index: float | None
    latest_temperature_c: float | None
    open_task_id: int | None
    allowed_events: list[str]
    thresholds: Thresholds


class HistoryPoint(BaseModel):
    """One cycle: telemetry joined with the prediction made from it."""
    recorded_at: datetime
    cycle_index: float
    predicted_rul_cycles: float | None
    max_voltage_discharge_v: float
    min_voltage_charge_v: float
    discharge_time_s: float
    temperature_c: float | None
    source: str


class BatteryHistory(BaseModel):
    battery_id: str
    points: list[HistoryPoint]
    state_history: list[StateHistoryOut]
