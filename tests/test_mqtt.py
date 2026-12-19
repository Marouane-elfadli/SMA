import queue
import time

from lorawan_ma.messages import Message
from lorawan_ma.mqtt_client import MqttClient


def _client(name, port):
    c = MqttClient(name, port=port)
    return c


def test_pubsub_with_wildcards_and_qos1(broker):
    sub, pub = _client("t-sub", broker), _client("t-pub", broker)
    q = queue.Queue()
    sub.subscribe("application/+/device/+/event/up", lambda t, m: q.put((t, m)), qos=1)
    sub.connect(); pub.connect()
    time.sleep(0.2)
    pub.publish("application/eau/device/70b3d57ed0001234/event/up",
                Message("70b3d57ed0001234", 1523.7, "m3", sf=9), qos=1, wait=True)
    pub.publish("application/eau/device/70b3d57ed0001234/command/down", Message("ns", 1, ""), qos=1, wait=True)
    topic, msg = q.get(timeout=3)
    assert topic.endswith("/event/up") and msg.sf == 9 and msg.valeur == 1523.7
    assert q.empty()  # '+' wildcard did not match the command topic
    sub.disconnect(); pub.disconnect()


def test_retained_message_reaches_late_subscriber(broker):
    pub = _client("t-pub2", broker); pub.connect()
    pub.publish("lora/channel/0/load", Message("ns", [0.1, 0.2], "erlang"), qos=1, retain=True, wait=True)
    q = queue.Queue()
    late = _client("t-late", broker)
    late.subscribe("lora/channel/#", lambda t, m: q.put(m), qos=1)
    late.connect()
    msg = q.get(timeout=3)
    assert msg.valeur == [0.1, 0.2]
    pub.clear_retained("lora/channel/0/load")
    pub.disconnect(); late.disconnect()


def test_last_will_published_on_crash_but_not_on_clean_disconnect(broker):
    watcher = _client("t-watch", broker)
    q = queue.Queue()
    watcher.subscribe("sma/agent/+/statut", lambda t, m: q.put((t, m.valeur)), qos=1)
    watcher.connect()

    crashing = _client("agent-crash", broker)
    crashing.set_will("sma/agent/agent-crash/statut", Message("agent-crash", "offline", ""))
    crashing.connect()
    crashing.publish("sma/agent/agent-crash/statut", Message("agent-crash", "online", ""), qos=1, retain=True, wait=True)
    assert q.get(timeout=3) == ("sma/agent/agent-crash/statut", "online")
    crashing.kill()
    assert q.get(timeout=5) == ("sma/agent/agent-crash/statut", "offline")

    clean = _client("agent-clean", broker)
    clean.set_will("sma/agent/agent-clean/statut", Message("agent-clean", "offline", ""))
    clean.connect()
    clean.publish("sma/agent/agent-clean/statut", Message("agent-clean", "online", ""), qos=1, retain=True, wait=True)
    assert q.get(timeout=3) == ("sma/agent/agent-clean/statut", "online")
    clean.disconnect()
    time.sleep(1.0)
    assert q.empty()  # graceful disconnect: no will
    watcher.clear_retained("sma/agent/agent-crash/statut")
    watcher.clear_retained("sma/agent/agent-clean/statut")
    watcher.disconnect()
