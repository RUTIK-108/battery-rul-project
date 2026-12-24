"""Import every model so Base.metadata knows all tables (needed by Alembic)."""
from app.models.fleet import Battery, Vehicle
from app.models.maintenance import MaintenanceStation, MaintenanceTask, MaintenanceTaskEvent, SystemEvent
from app.models.telemetry import BatteryStateHistory, BatteryTelemetry, RULPrediction

__all__ = [
    "Battery",
    "BatteryStateHistory",
    "BatteryTelemetry",
    "MaintenanceStation",
    "MaintenanceTask",
    "MaintenanceTaskEvent",
    "RULPrediction",
    "SystemEvent",
    "Vehicle",
]
