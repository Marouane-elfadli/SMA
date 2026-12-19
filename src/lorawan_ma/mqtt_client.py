"""Thin MQTT layer over paho-mqtt: wildcards, QoS, retained messages, Last Will, counters."""
from __future__ import annotations

import threading
from typing import Callable, Optional, Union

import paho.mqtt.client as mqtt
from paho.mqtt.client import topic_matches_sub

from .messages import Message

Callback = Callable[[str, Message], None]


class MqttClient:
    def __init__(self, client_id: str, host: str = "127.0.0.1", port: int = 1883,
                 username: Optional[str] = None, password: Optional[str] = None, keepalive: int = 10):
        self.client_id = client_id
        self.host, self.port, self.keepalive = host, port, keepalive
        self._c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id, protocol=mqtt.MQTTv311)
        if username:
            self._c.username_pw_set(username, password)
        self._c.on_message = self._on_message
        self._c.on_connect = self._on_connect
        self._subs: dict[str, tuple[Callback, int]] = {}
        self._connected = threading.Event()
        self._lock = threading.Lock()
        self.n_published = 0
        self.n_received = 0

    # ---------------------------------------------------------------- lifecycle
    def set_will(self, topic: str, message: Message, qos: int = 1, retain: bool = True) -> None:
        self._c.will_set(topic, message.to_json(), qos=qos, retain=retain)

    def connect(self, timeout: float = 5.0) -> None:
        self._c.connect(self.host, self.port, self.keepalive)
        self._c.loop_start()
        if not self._connected.wait(timeout):
            raise TimeoutError(f"{self.client_id}: broker {self.host}:{self.port} unreachable")

    def disconnect(self) -> None:
        """Graceful DISCONNECT: the broker does NOT publish the Last Will."""
        try:
            self._c.disconnect()
        finally:
            self._c.loop_stop()

    def kill(self) -> None:
        """Simulate a crash/network loss: close the socket without DISCONNECT, so the broker fires the LWT."""
        self._c.loop_stop()
        sock = self._c.socket()
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    # ---------------------------------------------------------------- pub/sub
    def publish(self, topic: str, msg: Union[Message, str], qos: int = 0, retain: bool = False, wait: bool = False) -> None:
        payload = msg.to_json() if isinstance(msg, Message) else msg
        info = self._c.publish(topic, payload, qos=qos, retain=retain)
        with self._lock:
            self.n_published += 1
        if wait:
            info.wait_for_publish(5.0)

    def clear_retained(self, topic: str) -> None:
        self._c.publish(topic, b"", qos=1, retain=True)

    def subscribe(self, topic_filter: str, callback: Callback, qos: int = 0) -> None:
        self._subs[topic_filter] = (callback, qos)
        if self._connected.is_set():
            self._c.subscribe(topic_filter, qos)

    # ---------------------------------------------------------------- paho callbacks
    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        for f, (_, qos) in self._subs.items():
            client.subscribe(f, qos)
        self._connected.set()

    def _on_message(self, client, userdata, mqtt_msg):
        if not mqtt_msg.payload:  # empty retained payload = clear marker
            return
        try:
            msg = Message.from_json(mqtt_msg.payload)
        except Exception:
            return  # malformed or non-conforming payload is dropped
        with self._lock:
            self.n_received += 1
        for f, (cb, _) in list(self._subs.items()):
            if topic_matches_sub(f, mqtt_msg.topic):
                cb(mqtt_msg.topic, msg)
