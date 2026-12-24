"""Vehicles and batteries.

A vehicle has (at most) one installed battery. Latest RUL and lifecycle state
are cached on the battery row so the dashboard does not need to scan history.
"""
from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.database.session import Base
from app.state_machine.states import BatteryState


class Vehicle(Base):
    __tablename__ = "vehicles"

    vehicle_id: Mapped[str] = mapped_column(String(32), primary_key=True)       # e.g. "EV-101"
    display_name: Mapped[str] = mapped_column(String(100))
    model: Mapped[str | None] = mapped_column(String(100))
    # ACTIVE | IN_MAINTENANCE | OUT_OF_SERVICE
    operational_status: Mapped[str] = mapped_column(String(32), default="ACTIVE", index=True)
    # UNKNOWN (never heard from) | ONLINE | STALE (no telemetry/heartbeat recently)
    connectivity_status: Mapped[str] = mapped_column(String(16), default="UNKNOWN", index=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_telemetry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    battery: Mapped["Battery | None"] = relationship(
        back_populates="vehicle", uselist=False, cascade="all, delete-orphan"
    )


class Battery(Base):
    __tablename__ = "batteries"

    battery_id: Mapped[str] = mapped_column(String(32), primary_key=True)       # e.g. "BAT-101"
    vehicle_id: Mapped[str | None] = mapped_column(
        ForeignKey("vehicles.vehicle_id", ondelete="CASCADE"), unique=True
    )
    chemistry: Mapped[str | None] = mapped_column(String(64))
    nominal_capacity_ah: Mapped[float | None] = mapped_column(Float)
    nominal_voltage_v: Mapped[float | None] = mapped_column(Float)
    manufacturer: Mapped[str | None] = mapped_column(String(100))
    specs: Mapped[dict | None] = mapped_column(JSON)                             # any extra spec fields

    state: Mapped[str] = mapped_column(String(32), default=BatteryState.HEALTHY, index=True)
    state_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    latest_rul_cycles: Mapped[float | None] = mapped_column(Float)
    latest_prediction_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    vehicle: Mapped[Vehicle | None] = relationship(back_populates="battery")
