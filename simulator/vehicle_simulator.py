"""EV fleet simulator.

Each simulated vehicle REPLAYS the cycle-by-cycle measurements of one real cell
from dataset/battery_rul.csv. Every message is tagged "source": "simulated".
Nothing here is real sensor data:

* cycle_features  - copied from the dataset (real lab measurements of a real cell),
                    replayed as if this vehicle had produced them
* temperature_c   - SYNTHETIC: generated here (the dataset has no temperature)

Demonstration behaviour (all configurable with environment variables):
* occasional over-temperature spikes   -> FAULT path
* occasional duplicate publish         -> de-duplication
* occasional malformed message         -> validation path
* one vehicle periodically goes silent -> stale-telemetry detection
* listens on ev/<n>/commands: pauses telemetry during maintenance and starts a
  fresh cell (cycle 1) when maintenance is completed.
"""
import logging
import os
import random
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from mqtt_publisher import MqttPublisher

logger = logging.getLogger("simulator")

FEATURE_COLUMNS = {
    "Cycle_Index": "cycle_index",
    "Discharge Time (s)": "discharge_time_s",
    "Decrement 3.6-3.4V (s)": "decrement_3_6_to_3_4v_s",
    "Max. Voltage Dischar. (V)": "max_voltage_discharge_v",
    "Min. Voltage Charg. (V)": "min_voltage_charge_v",
    "Time at 4.15V (s)": "time_at_4_15v_s",
    "Time constant current (s)": "time_constant_current_s",
    "Charging time (s)": "charging_time_s",
}


def env(name: str, default, cast=str):
    return cast(os.environ.get(name, default))


@dataclass
class Config:
    dataset_path: Path = Path(env("DATASET_PATH", Path(__file__).resolve().parents[1] / "dataset" / "battery_rul.csv"))
    vehicles: list[str] = field(default_factory=lambda: env("SIM_VEHICLES", "EV-101,EV-102,EV-103,EV-104,EV-105,EV-106").split(","))
    # Where in its life each vehicle's cell starts (fraction of cycles already used).
    start_fractions: list[float] = field(default_factory=lambda: [float(x) for x in env("SIM_START_FRACTIONS", "0.05,0.35,0.6,0.72,0.8,0.5").split(",")])
    publish_interval_s: float = env("SIM_PUBLISH_INTERVAL_S", 2.0, float)
    cycles_per_message: int = env("SIM_CYCLES_PER_MESSAGE", 3, int)     # speeds up ageing for the demo
    heartbeat_interval_s: float = env("SIM_HEARTBEAT_INTERVAL_S", 5.0, float)
    fault_probability: float = env("SIM_FAULT_PROBABILITY", 0.0007, float)
    duplicate_probability: float = env("SIM_DUPLICATE_PROBABILITY", 0.02, float)
    invalid_probability: float = env("SIM_INVALID_PROBABILITY", 0.005, float)
    dropout_vehicle: str = env("SIM_DROPOUT_VEHICLE", "EV-106")
    dropout_every_s: float = env("SIM_DROPOUT_EVERY_S", 240.0, float)
    dropout_duration_s: float = env("SIM_DROPOUT_DURATION_S", 50.0, float)
    seed: int = env("SIM_SEED", 7, int)


def load_cells(path: Path) -> list[pd.DataFrame]:
    """Split the dataset into one DataFrame per cell (Cycle_Index restarts at each new cell)."""
    data = pd.read_csv(path)
    cell_id = (data["Cycle_Index"].diff() < 0).cumsum()
    return [group.reset_index(drop=True) for _, group in data.groupby(cell_id)]


@dataclass
class SimVehicle:
    vehicle_id: str
    cell_index: int
    cell: pd.DataFrame
    position: int
    sequence: int = 0
    paused: bool = False   # during maintenance

    @property
    def number(self) -> str:
        return self.vehicle_id.split("-", 1)[1]


class FleetSimulator:
    def __init__(self, config: Config, publisher: MqttPublisher) -> None:
        self.cfg = config
        self.pub = publisher
        self.rng = random.Random(config.seed)
        self.cells = load_cells(config.dataset_path)
        self.next_cell = len(config.vehicles) % len(self.cells)
        self.lock = threading.Lock()
        self.started = time.monotonic()
        self.vehicles: dict[str, SimVehicle] = {}
        for i, vid in enumerate(config.vehicles):
            cell = self.cells[i % len(self.cells)]
            fraction = config.start_fractions[i % len(config.start_fractions)]
            self.vehicles[vid] = SimVehicle(vid, i % len(self.cells), cell, int(len(cell) * fraction))
        logger.info("Loaded %d cells; simulating %s", len(self.cells), ", ".join(self.vehicles))

    # ----- behaviour -----

    def silent(self, vehicle: SimVehicle) -> bool:
        """The dropout vehicle stops sending ANYTHING for a while (communication failure)."""
        if vehicle.vehicle_id != self.cfg.dropout_vehicle or self.cfg.dropout_every_s <= 0:
            return False
        elapsed = (time.monotonic() - self.started) % self.cfg.dropout_every_s
        return elapsed > self.cfg.dropout_every_s - self.cfg.dropout_duration_s

    def temperature(self, vehicle: SimVehicle) -> float:
        """Synthetic pack temperature: ambient + load noise, slightly warmer as the cell ages."""
        age = vehicle.position / max(1, len(vehicle.cell))
        value = 27 + 6 * age + self.rng.gauss(0, 1.5)
        if self.rng.random() < self.cfg.fault_probability:
            value = self.rng.uniform(63, 75)
            logger.warning("%s: injecting over-temperature %.1f °C", vehicle.vehicle_id, value)
        return round(value, 1)

    def build_message(self, vehicle: SimVehicle) -> dict:
        row = vehicle.cell.iloc[vehicle.position]
        vehicle.sequence += 1
        return {
            "message_id": str(uuid.uuid4()),
            "vehicle_id": vehicle.vehicle_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "source": "simulated",
            "sequence": vehicle.sequence,
            "cycle_features": {api: float(row[col]) for col, api in FEATURE_COLUMNS.items()},
            "temperature_c": self.temperature(vehicle),
        }

    def install_fresh_cell(self, vehicle: SimVehicle) -> None:
        with self.lock:
            vehicle.cell_index = self.next_cell
            vehicle.cell = self.cells[self.next_cell]
            self.next_cell = (self.next_cell + 1) % len(self.cells)
            vehicle.position = 0
        logger.info("%s: serviced battery -> replaying fresh cell #%d from cycle 1",
                    vehicle.vehicle_id, vehicle.cell_index)

    # ----- commands from the backend -----

    def on_command(self, vehicle_id: str, command: dict) -> None:
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle is None:
            return
        name = command.get("command")
        logger.info("%s: received command %s", vehicle_id, name)
        if name == "maintenance_started":
            vehicle.paused = True
        elif name == "maintenance_completed":
            self.install_fresh_cell(vehicle)
            vehicle.paused = False
        elif name == "maintenance_aborted":
            vehicle.paused = False

    # ----- loops -----

    def telemetry_tick(self) -> None:
        for vehicle in self.vehicles.values():
            if vehicle.paused or self.silent(vehicle):
                continue
            topic = f"ev/{vehicle.number}/telemetry"
            if self.rng.random() < self.cfg.invalid_probability:
                logger.info("%s: injecting malformed message", vehicle.vehicle_id)
                self.pub.publish(topic, {"vehicle_id": vehicle.vehicle_id, "voltage": "n/a"})
                continue
            message = self.build_message(vehicle)
            self.pub.publish(topic, message)
            if self.rng.random() < self.cfg.duplicate_probability:
                self.pub.publish(topic, message)   # same message_id: backend must drop it
            # Advance; at end of life keep reporting the last cycle until serviced.
            vehicle.position = min(vehicle.position + self.cfg.cycles_per_message, len(vehicle.cell) - 1)

    def heartbeat_tick(self) -> None:
        for vehicle in self.vehicles.values():
            if not self.silent(vehicle):
                self.pub.publish(f"ev/{vehicle.number}/heartbeat", {
                    "vehicle_id": vehicle.vehicle_id,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })

    def run(self, stop: threading.Event) -> None:
        last_heartbeat = 0.0
        while not stop.is_set():
            self.telemetry_tick()
            if time.monotonic() - last_heartbeat >= self.cfg.heartbeat_interval_s:
                self.heartbeat_tick()
                last_heartbeat = time.monotonic()
            stop.wait(self.cfg.publish_interval_s)


def main() -> None:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)-7s %(name)s | %(message)s")
    config = Config()
    publisher = MqttPublisher(
        host=os.environ.get("MQTT_HOST", "localhost"),
        port=int(os.environ.get("MQTT_PORT", "1883")),
        client_id=os.environ.get("SIM_CLIENT_ID", "ev-fleet-simulator"),
    )
    simulator = FleetSimulator(config, publisher)
    publisher.on_command = simulator.on_command
    publisher.start()
    stop = threading.Event()
    try:
        simulator.run(stop)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        publisher.stop()


if __name__ == "__main__":
    main()
