"""Telemetry message schema — the JSON contract between vehicles and the backend.

One message = one completed charge/discharge cycle. Example:

{
  "message_id": "6f1c0e8e-...",
  "vehicle_id": "EV-101",
  "timestamp": "2026-12-23T10:15:00Z",
  "source": "simulated",
  "sequence": 42,
  "cycle_features": { "cycle_index": 412, "discharge_time_s": 5402.1, ... },
  "temperature_c": 31.4
}
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ORMModel

VEHICLE_ID_PATTERN = r"^EV-\d{3,6}$"


class CycleFeatures(BaseModel):
    """The 8 inputs of the RUL model, named in snake_case (see model_card.json)."""
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    cycle_index: float = Field(ge=1, description="Charge/discharge cycle number")
    discharge_time_s: float
    decrement_3_6_to_3_4v_s: float = Field(description="Time for voltage to fall 3.6 V -> 3.4 V")
    max_voltage_discharge_v: float
    min_voltage_charge_v: float
    time_at_4_15v_s: float
    time_constant_current_s: float
    charging_time_s: float


class TelemetryMessage(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    message_id: str = Field(min_length=8, max_length=64, description="Unique per message; used for de-duplication")
    vehicle_id: str = Field(pattern=VEHICLE_ID_PATTERN)
    timestamp: datetime
    source: Literal["simulated", "sensor"]
    sequence: int | None = Field(default=None, ge=0)
    cycle_features: CycleFeatures
    temperature_c: float | None = Field(
        default=None, ge=-50, le=150, description="Pack temperature (monitoring only; not a model input)"
    )


class HeartbeatMessage(BaseModel):
    vehicle_id: str = Field(pattern=VEHICLE_ID_PATTERN)
    timestamp: datetime


class IngestResult(BaseModel):
    status: Literal["stored", "duplicate"]
    telemetry_id: int | None = None
    predicted_rul_cycles: float | None = None
    battery_state: str | None = None


class TelemetryOut(ORMModel):
    id: int
    message_id: str
    vehicle_id: str
    battery_id: str
    source: str
    sequence: int | None
    recorded_at: datetime
    received_at: datetime
    cycle_index: float
    discharge_time_s: float
    decrement_3_6_to_3_4v_s: float
    max_voltage_discharge_v: float
    min_voltage_charge_v: float
    time_at_4_15v_s: float
    time_constant_current_s: float
    charging_time_s: float
    temperature_c: float | None
