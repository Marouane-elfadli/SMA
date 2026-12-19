"""Multi-agent layer: abstract Agent, UtilityAgent and the four specialised agents.

Agents communicate exclusively through the MQTT broker (MqttClient). Each
EndDeviceAgent only reads *its own* row of the game model (its parameters) and
the load beliefs it receives; it never reads other agents' state directly.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

import numpy as np

from . import topics
from .game import CongestionGame
from .kb import KnowledgeBase
from .messages import Message
from .mqtt_client import MqttClient
from .radio import N_SF, SF_LIST
from .strategies import Strategy
from .utility import UtilityFunction


# ------------------------------------------------------------------------ devices
class Sensor:
    """Produces measurements (here a cumulative meter reading or an event flag)."""

    def __init__(self, kind: str, unit: str, rng: np.random.Generator, alarm_prob: float = 0.0):
        self.kind, self.unit, self.rng, self.alarm_prob = kind, unit, rng, alarm_prob
        self.value = float(rng.uniform(0, 1000))

    def read(self) -> float:
        self.value += float(self.rng.uniform(0, 2))
        return round(self.value, 1)

    def alarm_triggered(self) -> bool:
        return bool(self.rng.random() < self.alarm_prob)


class Actuator:
    """Applies (channel, SF) commands and reports the real applied state."""

    def __init__(self, channel: int, sf: int):
        self.channel, self.sf = channel, sf
        self.last_cycle = -1

    def apply(self, channel: int, sf: int, cycle: int) -> bool:
        """Idempotent: a command with an old or repeated cycle id is ignored."""
        if cycle <= self.last_cycle:
            return False
        self.channel, self.sf, self.last_cycle = channel, sf, cycle
        return True


# ------------------------------------------------------------------------ agents
class Agent(ABC):
    def __init__(self, agent_id: str, kb: KnowledgeBase, mqtt: MqttClient):
        self.id, self.kb, self.mqtt = agent_id, kb, mqtt
        self.alive = False

    def start(self) -> None:
        self.mqtt.set_will(topics.statut(self.id), Message(self.id, "offline", "", type="status"))
        self.setup_subscriptions()
        self.mqtt.connect()
        self.mqtt.publish(topics.statut(self.id), Message(self.id, "online", "", type="status"), qos=1, retain=True, wait=True)
        self.alive = True

    def stop(self, crash: bool = False) -> None:
        if crash:
            self.mqtt.kill()          # abrupt: the broker publishes the Last Will
        else:
            self.mqtt.publish(topics.statut(self.id), Message(self.id, "offline", "", type="status"), qos=1, retain=True, wait=True)
            self.mqtt.disconnect()
        self.alive = False

    @abstractmethod
    def setup_subscriptions(self) -> None: ...


class UtilityAgent(Agent):
    """Chooses a* = argmax_a U(a) over the actions allowed by the knowledge base."""

    def __init__(self, agent_id, kb, mqtt, utility: UtilityFunction):
        super().__init__(agent_id, kb, mqtt)
        self.utility = utility

    @abstractmethod
    def decide(self, *beliefs) -> int: ...


class EndDeviceAgent(UtilityAgent):
    def __init__(self, index: int, eui: str, app: str, game: CongestionGame, kb: KnowledgeBase,
                 mqtt: MqttClient, strategy: Strategy, sensor: Sensor, actuator: Actuator,
                 rng: np.random.Generator):
        p = kb.app_params(app)
        super().__init__(eui, kb, mqtt, UtilityFunction(w=p["w"], c=game.p.c))
        self.i, self.eui, self.app, self.game, self.strategy = index, eui, app, game, strategy
        self.sensor, self.actuator, self.rng = sensor, actuator, rng
        self.critical = bool(p["critical"])
        self.cycle = 0
        self.G_belief: Optional[np.ndarray] = None
        self.B_belief: Optional[np.ndarray] = None
        self.last_choice: Optional[int] = None
        # internal state S_t, updated by S_t = Model(S_{t-1}, O_t, A_{t-1})
        self.state: dict = {"n_obs": 0, "last_value": None, "alarm_seen": False, "last_action": self.action_index}

    @property
    def action_index(self) -> int:
        """Resource index r = channel * 6 + (SF - 7) of the applied configuration."""
        return self.actuator.channel * N_SF + (self.actuator.sf - 7)

    def setup_subscriptions(self) -> None:
        self.mqtt.subscribe(topics.command(self.app, self.eui), self._on_command, qos=1)
        self.mqtt.subscribe("lora/channel/#", self._on_channel_load, qos=1)
        # observations O_t: the agent receives its sensor's measurements through the broker
        self.mqtt.subscribe(topics.uplink(self.app, self.eui), self._on_observation, qos=0)
        self.mqtt.subscribe(topics.alarm(self.app, self.eui), self._on_observation, qos=1)

    def update_state(self, obs: Message) -> None:
        """S_t = Model(S_{t-1}, O_t, A_{t-1}): counts observations, tracks last value, alarm flag, last action."""
        self.state = {
            "n_obs": self.state["n_obs"] + 1,
            "last_value": obs.valeur,
            "alarm_seen": bool(obs.critical) or self.state["alarm_seen"],
            "last_action": self.action_index,   # A_{t-1}
        }

    def _on_observation(self, topic: str, msg: Message) -> None:
        self.update_state(msg)

    # -- decision -------------------------------------------------------------------
    def decide(self, G: np.ndarray, B: np.ndarray) -> int:
        self.last_choice = self.strategy.decide(self.game, self.i, self.action_index, G, B, self.rng)
        return self.last_choice

    def propose(self, cycle: int, r: int) -> None:
        ch, sf = divmod(r, N_SF)
        self.mqtt.publish(topics.choice(cycle, self.eui),
                          Message(self.eui, r, "resource", type="choice", cycle=cycle, channel=ch, sf=SF_LIST[sf]), qos=1)

    # -- data plane -----------------------------------------------------------------
    def publish_measurement(self) -> None:
        alarm = self.critical and self.sensor.alarm_triggered()
        topic = topics.alarm(self.app, self.eui) if alarm else topics.uplink(self.app, self.eui)
        self.mqtt.publish(topic, Message(self.eui, self.sensor.read(), self.sensor.unit, type="measurement",
                                         sf=self.actuator.sf, channel=self.actuator.channel, critical=alarm or None),
                          qos=1 if alarm else 0)

    def publish_state(self) -> None:
        self.mqtt.publish(topics.state(self.app, self.eui),
                          Message(self.eui, self.action_index, "resource", type="state", sf=self.actuator.sf,
                                  channel=self.actuator.channel, cycle=max(self.actuator.last_cycle, 0)), qos=1, retain=True)

    # -- callbacks ------------------------------------------------------------------
    def _on_command(self, topic: str, msg: Message) -> None:
        if self.actuator.apply(int(msg.channel), int(msg.sf), int(msg.cycle)):
            self.publish_state()

    def _on_channel_load(self, topic: str, msg: Message) -> None:
        # payload valeur = [G_s7..G_s12, B_s7..B_s12] for channel {id}
        ch = int(topic.rsplit("/", 2)[-2])
        if self.G_belief is None:
            self.G_belief = np.zeros(self.game.R); self.B_belief = np.zeros(self.game.R)
        v = np.asarray(msg.valeur, dtype=float)
        self.G_belief[ch * N_SF:(ch + 1) * N_SF] = v[:N_SF]
        self.B_belief[ch * N_SF:(ch + 1) * N_SF] = v[N_SF:]


class GatewayAgent(Agent):
    def __init__(self, gw_id: str, position_km: tuple[float, float], kb: KnowledgeBase, mqtt: MqttClient):
        super().__init__(gw_id, kb, mqtt)
        self.position_km = position_km
        self.received = 0
        self.collisions = 0

    def setup_subscriptions(self) -> None:
        self.mqtt.subscribe("application/+/device/+/event/#", self._on_uplink, qos=1)

    def _on_uplink(self, topic: str, msg: Message) -> None:
        self.received += 1

    def publish_stats(self, received: int, collisions: int) -> None:
        self.mqtt.publish(topics.gw_stats(self.id),
                          Message(self.id, {"received": received, "collisions": collisions}, "packets", type="stats"), qos=0)


class NetworkServerAgent(Agent):
    """Aggregates loads, runs the cycle, sends downlinks, detects offline agents (LWT)."""

    def __init__(self, ns_id: str, game: CongestionGame, kb: KnowledgeBase, mqtt: MqttClient):
        super().__init__(ns_id, kb, mqtt)
        self.game = game
        self.cycle = 0
        self.offline: set[str] = set()
        self.states: dict[str, int] = {}
        self.downlinks_sent = 0

    def setup_subscriptions(self) -> None:
        self.mqtt.subscribe("sma/agent/+/statut", self._on_status, qos=1)
        self.mqtt.subscribe("application/+/device/+/state", self._on_state, qos=1)

    def _on_status(self, topic: str, msg: Message) -> None:
        agent = topic.split("/")[2]
        if msg.valeur == "offline":
            self.offline.add(agent)
        else:
            self.offline.discard(agent)

    def _on_state(self, topic: str, msg: Message) -> None:
        self.states[topic.split("/")[3]] = int(msg.valeur)

    def publish_loads(self, G: np.ndarray, B: np.ndarray) -> None:
        for ch in range(self.game.K):
            sl = slice(ch * N_SF, (ch + 1) * N_SF)
            self.mqtt.publish(topics.channel_load(ch),
                              Message(self.id, list(map(float, np.concatenate([G[sl], B[sl]]))), "erlang,hz",
                                      type="load", cycle=self.cycle, channel=ch), qos=1, retain=True)

    def send_downlink(self, app: str, eui: str, r: int) -> None:
        ch, sf = divmod(r, N_SF)
        self.mqtt.publish(topics.command(app, eui),
                          Message(self.id, r, "resource", type="command", cycle=self.cycle, channel=ch, sf=SF_LIST[sf]), qos=1)
        self.downlinks_sent += 1

    def announce(self, what: str) -> None:
        self.mqtt.publish(topics.ns_cycle(), Message(self.id, what, "", type="cycle", cycle=self.cycle), qos=1, retain=True)


class ApplicationAgent(Agent):
    """Business application: counts what it receives per class and states its criticality (from the KB)."""

    def __init__(self, app: str, kb: KnowledgeBase, mqtt: MqttClient):
        super().__init__(f"app-{app}", kb, mqtt)
        self.app = app
        self.criticality = kb.criticality(app)
        self.n_up = 0
        self.n_alarm = 0

    def setup_subscriptions(self) -> None:
        self.mqtt.subscribe(f"application/{self.app}/device/+/event/up", lambda t, m: self._up(), qos=0)
        self.mqtt.subscribe(f"application/{self.app}/device/+/event/alarm", lambda t, m: self._alarm(), qos=1)

    def _up(self) -> None:
        self.n_up += 1

    def _alarm(self) -> None:
        self.n_alarm += 1
