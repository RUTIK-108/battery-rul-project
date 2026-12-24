"""Vehicle heartbeat and stale-telemetry detection.

* Any message (telemetry or heartbeat) marks a vehicle ONLINE.
* A periodic check marks vehicles STALE when nothing has arrived for
  `stale_after_seconds`, and records one COMMUNICATION_LOST event per outage.
* "Telemetry stale" (heartbeats still arriving but no cycle data while the vehicle
  is ACTIVE) is computed on read by the dashboard, because it is a condition,
  not an event.
"""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import as_utc, utcnow
from app.models import Vehicle
from app.services.events import record_event


def mark_seen(db: Session, vehicle: Vehicle, telemetry: bool) -> None:
    now = utcnow()
    if vehicle.connectivity_status == "STALE":
        outage = (now - as_utc(vehicle.last_seen_at)).total_seconds() if vehicle.last_seen_at else None
        record_event(
            db, "COMMUNICATION_RESTORED", "INFO",
            f"{vehicle.vehicle_id} is reporting again"
            + (f" after {outage:.0f} s" if outage is not None else ""),
            vehicle_id=vehicle.vehicle_id,
        )
    vehicle.connectivity_status = "ONLINE"
    vehicle.last_seen_at = now
    if telemetry:
        vehicle.last_telemetry_at = now


def detect_stale_vehicles(db: Session, stale_after_seconds: int) -> list[str]:
    """Mark ONLINE vehicles with no recent messages as STALE. Returns their ids."""
    cutoff = utcnow() - timedelta(seconds=stale_after_seconds)
    stale: list[str] = []
    for vehicle in db.scalars(select(Vehicle).where(Vehicle.connectivity_status == "ONLINE")).all():
        last = as_utc(vehicle.last_seen_at)
        if last is None or last < cutoff:
            vehicle.connectivity_status = "STALE"
            record_event(
                db, "COMMUNICATION_LOST", "WARNING",
                f"No telemetry or heartbeat from {vehicle.vehicle_id} for over {stale_after_seconds} s",
                vehicle_id=vehicle.vehicle_id,
                battery_id=vehicle.battery.battery_id if vehicle.battery else None,
            )
            stale.append(vehicle.vehicle_id)
    db.commit()
    return stale
