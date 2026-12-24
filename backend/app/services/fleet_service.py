"""Vehicle and battery registration / CRUD."""
import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Battery, BatteryTelemetry, MaintenanceTask, Vehicle
from app.scheduling.task_states import OPEN_STATUSES
from app.schemas.fleet import VehicleCreate, VehicleUpdate
from app.services.errors import ConflictError, NotFoundError
from app.services.lifecycle import record_initial_state

FIRST_VEHICLE_NUMBER = 101


def _next_vehicle_id(db: Session) -> str:
    """EV-101, EV-102, ... (one higher than the largest existing number)."""
    numbers = [int(m.group(1)) for vid in db.scalars(select(Vehicle.vehicle_id))
               if (m := re.fullmatch(r"EV-(\d+)", vid))]
    return f"EV-{max(numbers, default=FIRST_VEHICLE_NUMBER - 1) + 1}"


def get_vehicle(db: Session, vehicle_id: str) -> Vehicle:
    vehicle = db.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise NotFoundError(f"Vehicle {vehicle_id} not found")
    return vehicle


def get_battery(db: Session, battery_id: str) -> Battery:
    battery = db.get(Battery, battery_id)
    if battery is None:
        raise NotFoundError(f"Battery {battery_id} not found")
    return battery


def register_vehicle(db: Session, data: VehicleCreate) -> Vehicle:
    vehicle_id = data.vehicle_id or _next_vehicle_id(db)
    if db.get(Vehicle, vehicle_id) is not None:
        raise ConflictError(f"Vehicle {vehicle_id} already exists")
    battery_id = data.battery.battery_id or f"BAT-{vehicle_id.split('-', 1)[1]}"
    if db.get(Battery, battery_id) is not None:
        raise ConflictError(f"Battery {battery_id} already exists")

    vehicle = Vehicle(vehicle_id=vehicle_id, display_name=data.display_name, model=data.model)
    battery = Battery(
        battery_id=battery_id,
        chemistry=data.battery.chemistry,
        nominal_capacity_ah=data.battery.nominal_capacity_ah,
        nominal_voltage_v=data.battery.nominal_voltage_v,
        manufacturer=data.battery.manufacturer,
        specs=data.battery.specs,
    )
    vehicle.battery = battery
    db.add(vehicle)
    db.flush()
    record_initial_state(db, battery)
    return vehicle


def list_vehicles(db: Session, limit: int, offset: int, status: str | None = None) -> tuple[list[Vehicle], int]:
    query = select(Vehicle)
    if status:
        query = query.where(Vehicle.operational_status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(query.order_by(Vehicle.vehicle_id).limit(limit).offset(offset)).all()
    return list(items), total


def update_vehicle(db: Session, vehicle_id: str, data: VehicleUpdate) -> Vehicle:
    vehicle = get_vehicle(db, vehicle_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(vehicle, field, value)
    return vehicle


def delete_vehicle(db: Session, vehicle_id: str) -> None:
    """Deleting removes the vehicle, its battery and their history.
    Refused while maintenance work is open, to avoid orphaning a station slot."""
    vehicle = get_vehicle(db, vehicle_id)
    open_tasks = db.scalar(select(func.count()).where(
        MaintenanceTask.vehicle_id == vehicle_id, MaintenanceTask.status.in_(OPEN_STATUSES)
    ))
    if open_tasks:
        raise ConflictError(f"Vehicle {vehicle_id} has {open_tasks} open maintenance task(s); close them first")
    db.delete(vehicle)


def latest_telemetry(db: Session, vehicle_id: str) -> BatteryTelemetry | None:
    return db.scalar(
        select(BatteryTelemetry).where(BatteryTelemetry.vehicle_id == vehicle_id)
        .order_by(BatteryTelemetry.recorded_at.desc(), BatteryTelemetry.id.desc()).limit(1)
    )
