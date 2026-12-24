"""Idempotent demo data: maintenance stations and the simulated fleet.

Run:  python -m app.seed
Existing rows are left untouched, so it is safe to run on every start.
The battery specs are DEMO values describing the replayed dataset cells.
"""
import logging

from sqlalchemy import select

from app.core.logging import configure_logging
from app.database.session import SessionLocal
from app.models import MaintenanceStation, Vehicle
from app.schemas.fleet import BatteryCreate, VehicleCreate
from app.services.fleet_service import register_vehicle

logger = logging.getLogger("seed")

STATIONS = [
    {"code": "ST-NORTH", "name": "North Depot Bay", "location": "North depot", "capacity": 2},
    {"code": "ST-CENTRAL", "name": "Central Service Hub", "location": "City centre", "capacity": 1},
    {"code": "ST-SOUTH", "name": "South Depot Bay", "location": "South depot", "capacity": 1},
]

FLEET = [
    ("EV-101", "Delivery Van 01", "eVan L2"),
    ("EV-102", "Delivery Van 02", "eVan L2"),
    ("EV-103", "Shuttle 03", "eShuttle 9"),
    ("EV-104", "Shuttle 04", "eShuttle 9"),
    ("EV-105", "Service Car 05", "eCompact"),
    ("EV-106", "Service Car 06", "eCompact"),
]

DEMO_BATTERY = BatteryCreate(
    chemistry="Li-ion 18650 cell (dataset replay)",
    manufacturer="Simulated",
    specs={"data_source": "battery_rul.csv replay", "note": "demo specification, not measured"},
)


def seed() -> None:
    with SessionLocal() as db:
        for station in STATIONS:
            if not db.scalar(select(MaintenanceStation).where(MaintenanceStation.code == station["code"])):
                db.add(MaintenanceStation(**station))
                logger.info("Added station %s", station["code"])
        for vehicle_id, name, model in FLEET:
            if db.get(Vehicle, vehicle_id) is None:
                register_vehicle(db, VehicleCreate(
                    vehicle_id=vehicle_id, display_name=name, model=model, battery=DEMO_BATTERY,
                ))
                logger.info("Registered %s", vehicle_id)
        db.commit()


if __name__ == "__main__":
    configure_logging()
    seed()
    logger.info("Seed complete")
