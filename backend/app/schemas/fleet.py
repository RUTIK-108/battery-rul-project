from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel
from app.schemas.telemetry import VEHICLE_ID_PATTERN, TelemetryOut

OperationalStatus = Literal["ACTIVE", "IN_MAINTENANCE", "OUT_OF_SERVICE"]


class BatteryCreate(BaseModel):
    battery_id: str | None = Field(default=None, pattern=r"^BAT-[A-Z0-9-]{1,24}$")
    chemistry: str | None = Field(default=None, max_length=64)
    nominal_capacity_ah: float | None = Field(default=None, gt=0)
    nominal_voltage_v: float | None = Field(default=None, gt=0)
    manufacturer: str | None = Field(default=None, max_length=100)
    specs: dict | None = None


class VehicleCreate(BaseModel):
    vehicle_id: str | None = Field(
        default=None, pattern=VEHICLE_ID_PATTERN, description="Leave empty to auto-generate (EV-101, EV-102, ...)"
    )
    display_name: str = Field(min_length=1, max_length=100)
    model: str | None = Field(default=None, max_length=100)
    battery: BatteryCreate = Field(default_factory=BatteryCreate)


class VehicleUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    model: str | None = Field(default=None, max_length=100)
    operational_status: OperationalStatus | None = None


class BatteryOut(ORMModel):
    battery_id: str
    vehicle_id: str | None
    chemistry: str | None
    nominal_capacity_ah: float | None
    nominal_voltage_v: float | None
    manufacturer: str | None
    specs: dict | None
    state: str
    state_updated_at: datetime
    latest_rul_cycles: float | None
    latest_prediction_at: datetime | None


class VehicleOut(ORMModel):
    vehicle_id: str
    display_name: str
    model: str | None
    operational_status: str
    connectivity_status: str
    last_seen_at: datetime | None
    last_telemetry_at: datetime | None
    created_at: datetime
    battery: BatteryOut | None


class VehicleDetail(VehicleOut):
    latest_telemetry: TelemetryOut | None = None
    open_task_id: int | None = None
