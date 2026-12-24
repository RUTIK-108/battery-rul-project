"""Raw telemetry, RUL predictions and battery state history (append-only tables)."""
from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.database.session import Base


class BatteryTelemetry(Base):
    __tablename__ = "battery_telemetry"
    __table_args__ = (Index("ix_telemetry_battery_time", "battery_id", "recorded_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Unique message id from the device: QoS 1 may deliver twice; the DB rejects the copy.
    message_id: Mapped[str] = mapped_column(String(64), unique=True)
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.vehicle_id", ondelete="CASCADE"), index=True)
    battery_id: Mapped[str] = mapped_column(ForeignKey("batteries.battery_id", ondelete="CASCADE"))
    source: Mapped[str] = mapped_column(String(16))          # "simulated" | "sensor"
    sequence: Mapped[int | None] = mapped_column(Integer)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))   # device clock
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    # The 8 model features (one completed charge/discharge cycle)
    cycle_index: Mapped[float] = mapped_column(Float)
    discharge_time_s: Mapped[float] = mapped_column(Float)
    decrement_3_6_to_3_4v_s: Mapped[float] = mapped_column(Float)
    max_voltage_discharge_v: Mapped[float] = mapped_column(Float)
    min_voltage_charge_v: Mapped[float] = mapped_column(Float)
    time_at_4_15v_s: Mapped[float] = mapped_column(Float)
    time_constant_current_s: Mapped[float] = mapped_column(Float)
    charging_time_s: Mapped[float] = mapped_column(Float)

    # Not used by the model; monitoring/fault detection only.
    temperature_c: Mapped[float | None] = mapped_column(Float)


class RULPrediction(Base):
    __tablename__ = "rul_predictions"
    __table_args__ = (Index("ix_predictions_battery_time", "battery_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    battery_id: Mapped[str] = mapped_column(ForeignKey("batteries.battery_id", ondelete="CASCADE"))
    vehicle_id: Mapped[str | None] = mapped_column(ForeignKey("vehicles.vehicle_id", ondelete="CASCADE"))
    telemetry_id: Mapped[int | None] = mapped_column(
        ForeignKey("battery_telemetry.id", ondelete="SET NULL"), index=True
    )
    cycle_index: Mapped[float] = mapped_column(Float)
    predicted_rul_cycles: Mapped[float] = mapped_column(Float)
    raw_model_output: Mapped[float] = mapped_column(Float)
    model_version: Mapped[str] = mapped_column(String(64))
    warnings: Mapped[list | None] = mapped_column(JSON)
    battery_state: Mapped[str] = mapped_column(String(32))   # state after this prediction was applied
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BatteryStateHistory(Base):
    __tablename__ = "battery_state_history"
    __table_args__ = (Index("ix_state_history_battery_time", "battery_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    battery_id: Mapped[str] = mapped_column(ForeignKey("batteries.battery_id", ondelete="CASCADE"))
    from_state: Mapped[str | None] = mapped_column(String(32))   # None for the initial state
    to_state: Mapped[str] = mapped_column(String(32))
    event: Mapped[str] = mapped_column(String(48))
    reason: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
