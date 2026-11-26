"""MQTT transport. The only module that imports paho-mqtt, so everything else runs without it."""
from __future__ import annotations

import json

TOPIC_TEMPLATE = "sensors/{sensor_id}/data"


class MqttPublisher:
    def __init__(self, host: str = "localhost", port: int = 1883, qos: int = 1) -> None:
        import paho.mqtt.client as mqtt  # imported here: optional dependency

        try:  # paho-mqtt >= 2.0
            self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        except AttributeError:  # paho-mqtt 1.x
            self._client = mqtt.Client()
        self._host, self._port, self._qos = host, port, qos

    def __enter__(self) -> "MqttPublisher":
        self._client.connect(self._host, self._port)
        self._client.loop_start()
        return self

    def __exit__(self, *exc) -> None:
        self._client.loop_stop()
        self._client.disconnect()

    def publish(self, sensor_id: str, value: float) -> None:
        payload = json.dumps({"sensor_id": sensor_id, "value": value})
        info = self._client.publish(TOPIC_TEMPLATE.format(sensor_id=sensor_id), payload, qos=self._qos)
        info.wait_for_publish(timeout=5)
