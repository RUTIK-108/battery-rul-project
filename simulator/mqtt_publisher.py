"""Thin wrapper around paho-mqtt for the simulator.

* QoS 1 publishing, JSON serialisation
* automatic reconnect with back-off (paho's loop_start thread handles it)
* subscribes to ev/+/commands and forwards commands to a callback
"""
import json
import logging
import time
from collections.abc import Callable

import paho.mqtt.client as mqtt

logger = logging.getLogger("simulator.mqtt")


class MqttPublisher:
    def __init__(self, host: str, port: int, client_id: str) -> None:
        self.host, self.port = host, port
        self.on_command: Callable[[str, dict], None] | None = None
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

    def _on_connect(self, client, _userdata, _flags, reason_code, _props):
        if reason_code.is_failure:
            logger.error("Connect failed: %s", reason_code)
            return
        client.subscribe("ev/+/commands", qos=1)
        logger.info("Connected to MQTT broker %s:%s", self.host, self.port)

    def _on_disconnect(self, _client, _userdata, _flags, reason_code, _props):
        logger.warning("Disconnected (%s); paho will reconnect", reason_code)

    def _on_message(self, _client, _userdata, msg):
        try:
            vehicle_id = f"EV-{msg.topic.split('/')[1]}"
            if self.on_command:
                self.on_command(vehicle_id, json.loads(msg.payload))
        except Exception:
            logger.exception("Bad command on %s", msg.topic)

    def start(self) -> None:
        while True:
            try:
                self.client.connect(self.host, self.port, keepalive=30)
                break
            except OSError as exc:
                logger.warning("Broker %s:%s not reachable (%s); retrying in 3 s", self.host, self.port, exc)
                time.sleep(3)
        self.client.loop_start()

    def publish(self, topic: str, payload: dict) -> None:
        # While disconnected paho queues QoS 1 messages and sends them after reconnect.
        self.client.publish(topic, json.dumps(payload), qos=1)

    def stop(self) -> None:
        self.client.loop_stop()
        self.client.disconnect()
