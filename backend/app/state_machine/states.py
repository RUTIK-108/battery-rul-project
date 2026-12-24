"""Battery lifecycle states and the events that move a battery between them."""
from enum import StrEnum


class BatteryState(StrEnum):
    HEALTHY = "HEALTHY"
    MAINTENANCE_REQUIRED = "MAINTENANCE_REQUIRED"
    UNDER_MAINTENANCE = "UNDER_MAINTENANCE"
    AVAILABLE = "AVAILABLE"
    FAULT = "FAULT"


class BatteryEvent(StrEnum):
    RUL_BELOW_THRESHOLD = "RUL_BELOW_THRESHOLD"      # prediction at/below maintenance threshold
    RUL_ABOVE_THRESHOLD = "RUL_ABOVE_THRESHOLD"      # healthy prediction after maintenance
    FAULT_DETECTED = "FAULT_DETECTED"                # e.g. over-temperature
    MAINTENANCE_REQUESTED = "MAINTENANCE_REQUESTED"  # operator created a manual task
    MAINTENANCE_STARTED = "MAINTENANCE_STARTED"      # task moved to IN_PROGRESS
    MAINTENANCE_COMPLETED = "MAINTENANCE_COMPLETED"  # task COMPLETED
    MAINTENANCE_FAILED = "MAINTENANCE_FAILED"        # task FAILED
