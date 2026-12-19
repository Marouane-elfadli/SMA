"""MQTT topic tree: single source of truth for the code and docs/design/mqtt_spec.md."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TopicSpec:
    pattern: str
    role: str
    publisher: str
    subscribers: str
    qos: int
    retained: bool
    justification: str


TOPIC_SPEC: tuple[TopicSpec, ...] = (
    TopicSpec("application/{app}/device/{eui}/event/up", "Uplink telemetry / alert measurement",
              "Sensor (via EndDeviceAgent)", "GatewayAgent, ApplicationAgent", 0, False,
              "Periodic data: a lost sample is replaced by the next one; QoS 0 avoids broker overhead at 1000 devices."),
    TopicSpec("application/{app}/device/{eui}/event/alarm", "Critical uplink (alarm)",
              "Sensor (via EndDeviceAgent)", "GatewayAgent, ApplicationAgent", 1, False,
              "An alarm must not be lost between device agent and broker: at-least-once delivery."),
    TopicSpec("application/{app}/device/{eui}/command/down", "Downlink command: new (channel, SF)",
              "NetworkServerAgent", "EndDeviceAgent (Actuator)", 1, False,
              "Downlinks are rare and expensive; must arrive. Commands carry a cycle id, so duplicates are idempotent."),
    TopicSpec("application/{app}/device/{eui}/state", "Real state applied by the actuator",
              "EndDeviceAgent (Actuator)", "NetworkServerAgent", 1, True,
              "Last known configuration is needed by late joiners and by the NS after a restart: retained."),
    TopicSpec("lora/gateway/{id}/stats", "Gateway statistics (received, collisions)",
              "GatewayAgent", "NetworkServerAgent", 0, False,
              "Periodic monitoring data; the next report supersedes a lost one."),
    TopicSpec("lora/channel/{id}/load", "Estimated load per SF of channel {id}",
              "NetworkServerAgent", "EndDeviceAgent, GatewayAgent", 1, True,
              "Decisions depend on it and newcomers need the latest value immediately: retained, QoS 1."),
    TopicSpec("lora/consensus/{cycle}/choice/{eui}", "(channel, SF) proposed at an iteration",
              "EndDeviceAgent", "NetworkServerAgent, EndDeviceAgent", 1, False,
              "Choices define the next loads; loss would bias the equilibrium search. Not retained: valid for one cycle only."),
    TopicSpec("lora/consensus/{cycle}/estimate/{eui}", "Consensus estimate vector (round in payload)",
              "EndDeviceAgent", "overlay neighbours of {eui}", 1, False,
              "Average consensus conserves the sum only if exchanges are not lost: QoS 1."),
    TopicSpec("lora/consensus/{cycle}/ready/{eui}", "Agent confirms its overlay subscriptions are active",
              "EndDeviceAgent", "NetworkServerAgent", 1, False,
              "Two-phase start (prepare, ready, iter): without it the first estimates are published before the neighbours' subscriptions exist and are lost."),
    TopicSpec("sma/ns/cycle", "Cycle control: prepare, iter (start), converged, timeout, restart",
              "NetworkServerAgent", "all agents", 1, True,
              "Late joiners must learn the current cycle: retained."),
    TopicSpec("sma/agent/{id}/statut", "online / offline (offline set by the Last Will)",
              "each agent (and the broker for the LWT)", "NetworkServerAgent, peers", 1, True,
              "Failure detection: the retained value is the agent's liveness; the broker publishes offline on crash."),
)

# Example subscriptions (wildcards)
SUBSCRIPTIONS = {
    "all uplinks": "application/+/device/+/event/up",
    "all alarms": "application/+/device/+/event/alarm",
    "all channel loads": "lora/channel/#",
    "all gateway statistics": "lora/gateway/+/stats",
    "one consensus cycle": "lora/consensus/{cycle}/#",
    "liveness of all agents": "sma/agent/+/statut",
}


def uplink(app: str, eui: str) -> str:
    return f"application/{app}/device/{eui}/event/up"


def alarm(app: str, eui: str) -> str:
    return f"application/{app}/device/{eui}/event/alarm"


def command(app: str, eui: str) -> str:
    return f"application/{app}/device/{eui}/command/down"


def state(app: str, eui: str) -> str:
    return f"application/{app}/device/{eui}/state"


def gw_stats(gw: str) -> str:
    return f"lora/gateway/{gw}/stats"


def channel_load(ch: int) -> str:
    return f"lora/channel/{ch}/load"


def choice(cycle: int, eui: str) -> str:
    return f"lora/consensus/{cycle}/choice/{eui}"


def ready(cycle: int, eui: str) -> str:
    return f"lora/consensus/{cycle}/ready/{eui}"


def estimate(cycle: int, eui: str) -> str:
    return f"lora/consensus/{cycle}/estimate/{eui}"


def ns_cycle() -> str:
    return "sma/ns/cycle"


def statut(agent_id: str) -> str:
    return f"sma/agent/{agent_id}/statut"


def cnp_cfp(round_id: int) -> str:
    return f"lora/cnp/{round_id}/cfp"


def cnp_bid(round_id: int, eui: str) -> str:
    return f"lora/cnp/{round_id}/bid/{eui}"


def cnp_award(round_id: int, eui: str) -> str:
    return f"lora/cnp/{round_id}/award/{eui}"
