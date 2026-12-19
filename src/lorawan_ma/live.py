"""Live multi-agent run over a real MQTT broker.

Protocol (all messages use the common JSON schema, topics from topics.py):
  NASH       NS publishes the channel loads of round k (retained, QoS 1). Each agent computes its
             best response against them, moves with probability p, and acknowledges on
             lora/consensus/{k}/choice/{eui} with valeur=[resource, wants_to_move].
  CONSENSUS  NS publishes sma/ns/cycle type="iter" (valeur = indices of the alive agents). Agents run
             M synchronous average-consensus rounds by exchanging estimates with their overlay
             neighbours (lora/consensus/{t}/estimate/{eui}), then best-respond to their own estimate
             and acknowledge like above. A crashed agent (Last Will) makes the NS restart the
             iteration with the surviving membership.
  CENTRALIZED NS computes the welfare-maximising profile itself and sends downlinks.
  SELFISH    no coordination, no downlink.
After the decision phase the NS sends one downlink per reconfigured device and waits for the
real applied state published by each actuator.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from . import topics
from .agents import (Actuator, ApplicationAgent, EndDeviceAgent, GatewayAgent, NetworkServerAgent, Sensor)
from .consensus import AverageConsensus, make_overlay
from .game import CongestionGame
from .kb import KnowledgeBase
from .messages import Message
from .mqtt_client import MqttClient
from .radio import N_SF, SF_LIST
from .strategies import AllocationResult, CentralizedStrategy, SelfishStrategy


class LiveEndDevice(EndDeviceAgent):
    """EndDeviceAgent with the Nash / consensus message handlers."""

    def __init__(self, *args, n_agents: int, rounds_per_iter: int, p_update: float, degree: int, graph_seed: int, **kw):
        super().__init__(*args, **kw)
        self.cur = self.action_index                 # resource currently held (virtual until downlink)
        self.n_agents, self.M, self.p, self.degree, self.graph_seed = n_agents, rounds_per_iter, p_update, degree, graph_seed
        self.lock = threading.RLock()
        self._load_round: dict[int, int] = {}
        self._handled_round = -1
        self.index = kw.get("index", None)
        # consensus state
        self.t = -1
        self.m = 0
        self.x: Optional[np.ndarray] = None
        self.est: dict[tuple[int, int], dict[int, np.ndarray]] = {}
        self.nbrs: list[int] = []
        self.w: dict[int, float] = {}
        self.members: list[int] = []
        self._subscribed: set[int] = set()
        self.eui_of: dict[int, str] = {}
        self.algo = AverageConsensus()

    # ---------------------------------------------------------------- subscriptions
    def setup_subscriptions(self) -> None:
        super().setup_subscriptions()
        self.mqtt.subscribe(topics.ns_cycle(), self._on_cycle, qos=1)
        self.mqtt.subscribe("lora/cnp/+/cfp", self._on_cfp, qos=1)
        self.mqtt.subscribe(f"lora/cnp/+/award/{self.eui}", self._on_award, qos=1)
        self.awarded = False

    # ---------------------------------------------------------------- messages
    def _ack(self, round_id: int, wants: bool, moved: bool) -> None:
        ch, s = divmod(self.cur, N_SF)
        self.mqtt.publish(topics.choice(round_id, self.eui),
                          Message(self.eui, [self.cur, 1 if wants else 0], "resource", type="choice", cycle=round_id,
                                  round=round_id, channel=ch, sf=SF_LIST[s]), qos=1)

    def _decide_and_ack(self, round_id: int, G: np.ndarray, B: np.ndarray) -> None:
        best = self.strategy.decide(self.game, self.i, self.cur, G, B, self.rng)
        wants = best != self.cur
        moved = False
        if wants and self.rng.random() < self.p:
            self.cur = int(best)
            moved = True
        self._ack(round_id, wants, moved)

    # Nash mode: decision is triggered by the K channel-load messages of a round
    def _on_channel_load(self, topic: str, msg: Message) -> None:
        super()._on_channel_load(topic, msg)
        if msg.round is None:
            return
        with self.lock:
            ch = int(topic.rsplit("/", 2)[-2])
            self._load_round[ch] = msg.round
            k = msg.round
            if k > self._handled_round and all(self._load_round.get(c) == k for c in range(self.game.K)):
                self._handled_round = k
                self._decide_and_ack(k, self.G_belief.copy(), self.B_belief.copy())

    # Contract Net Protocol: contractor side. CFP valeur = [cap, G_0..G_{R-1}, B_0..B_{R-1}] (committed loads).
    def _on_cfp(self, topic: str, msg: Message) -> None:
        with self.lock:
            rnd = int(topic.split("/")[2])
            if self.awarded and rnd > 0:
                return
            R = self.game.R
            v = np.asarray(msg.valeur, dtype=float)
            cap, G, B = v[0], v[1:1 + R], v[1 + R:1 + 2 * R]
            u, _ = self.game._utility_row(self.i, -1, G, B)
            fit = self.game.feas[self.i] & (G + self.game.g[self.i] <= cap)
            if fit.any():
                r = int(np.argmax(np.where(fit, u, -np.inf)))
                val = float(u[r])
            else:
                r, val = -1, -1e9
            self.mqtt.publish(topics.cnp_bid(rnd, self.eui), Message(self.eui, [r, val], "resource,utility", type="bid", cycle=rnd, round=rnd), qos=1)

    def _on_award(self, topic: str, msg: Message) -> None:
        with self.lock:
            r, ok = int(msg.valeur[0]), int(msg.valeur[1])
            if ok:
                self.awarded = True
                self.cur = r

    # Consensus mode: two-phase start. "prepare" -> subscribe to the overlay neighbours, reply "ready";
    # "iter" -> start the averaging rounds (all subscriptions are guaranteed to be active).
    def _on_cycle(self, topic: str, msg: Message) -> None:
        if msg.type not in ("prepare", "iter"):
            return
        with self.lock:
            t = int(msg.round)
            members = [int(v) for v in msg.valeur]
            if self.index not in members:
                return
            if msg.type == "prepare":
                if t <= self.t:
                    return
                graph = make_overlay(len(members), self.degree, seed=self.graph_seed)
                pos = members.index(self.index)
                w_all = self.algo.weights(graph)
                self._prep = (t, members, [members[j] for j in graph.neighbors(pos)],
                              {members[j]: v for j, v in w_all[pos].items()})
                for nb in self._prep[2]:
                    if nb not in self._subscribed:
                        self._subscribed.add(nb)
                        self.mqtt.subscribe(f"lora/consensus/+/estimate/{self.eui_of[nb]}", self._on_estimate, qos=1)
                        self.mqtt._c.subscribe(f"lora/consensus/+/estimate/{self.eui_of[nb]}", 1)
                self.mqtt.publish(topics.ready(t, self.eui), Message(self.eui, 1, "", type="ready", cycle=t, round=t), qos=1)
                return
            # msg.type == "iter"
            prep = getattr(self, "_prep", None)
            if prep is None or prep[0] != t or t <= self.t:
                return
            self.t, self.m = t, 0
            _, self.members, self.nbrs, self.w = prep
            R = self.game.R
            n = len(members)
            self.x = np.zeros(2 * R)
            self.x[self.cur] = n * self.game.g[self.i, self.cur]
            self.x[R + self.cur] = n * self.game.lam[self.i]
            self._start_round()

    def _start_round(self) -> None:
        self.m += 1
        self.mqtt.publish(topics.estimate(self.t, self.eui),
                          Message(self.eui, [float(v) for v in self.x], "erlang,hz", type="estimate", cycle=self.t, round=self.m), qos=1)
        self._try_advance()

    def _on_estimate(self, topic: str, msg: Message) -> None:
        nb_eui = topic.rsplit("/", 1)[-1]
        with self.lock:
            t = int(topic.split("/")[2])
            nb = next((k for k, v in self.eui_of.items() if v == nb_eui), None)
            self.est.setdefault((t, int(msg.round)), {})[nb] = np.asarray(msg.valeur, dtype=float)
            self._try_advance()

    def _try_advance(self) -> None:
        R = self.game.R
        while self.t >= 0 and 1 <= self.m <= self.M:
            got = self.est.get((self.t, self.m), {})
            if not all(nb in got for nb in self.nbrs):
                return
            new = self.w[self.index] * self.x
            for nb in self.nbrs:
                new = new + self.w[nb] * got[nb]
            self.x = new
            self.est.pop((self.t, self.m), None)
            if self.m < self.M:
                self._start_round()
                return
            self.m = self.M + 1
            self._decide_and_ack(self.t, self.x[:R].copy(), self.x[R:].copy())
            return


@dataclass
class LiveResult:
    result: AllocationResult
    initial: np.ndarray
    final_state: np.ndarray
    total_publishes: int
    downlinks: int
    restarts: int
    removed: list[int]
    duration_s: float
    states_confirmed: int


class LiveRun:
    def __init__(self, game: CongestionGame, kb: KnowledgeBase, port: int, seed: int = 0, host: str = "127.0.0.1",
                 keepalive: int = 10):
        self.game, self.kb, self.port, self.host, self.seed = game, kb, port, host, seed
        self.rng = np.random.default_rng(seed)
        self.keepalive = keepalive
        self.players = [int(i) for i in np.flatnonzero(game.active)]
        self.index_of = {p: k for k, p in enumerate(self.players)}
        self.agents: list[LiveEndDevice] = []
        self.ns: Optional[NetworkServerAgent] = None
        self.gateways: list[GatewayAgent] = []
        self.apps: dict[str, ApplicationAgent] = {}
        self.acks: dict[int, dict[int, tuple[int, int]]] = {}
        self.ready: dict[int, set[int]] = {}
        self.bids: dict[int, dict[int, tuple[int, float]]] = {}
        self.cv = threading.Condition()
        self.states: dict[str, int] = {}
        self.clients: list[MqttClient] = []

    # ---------------------------------------------------------------- retained-state hygiene
    def clear_retained(self) -> None:
        """Remove retained messages of this run (loads, cycle control, statuses, applied states).
        Needed when several runs share one broker: stale retained values would otherwise be replayed."""
        cleaner = MqttClient("cleaner", host=self.host, port=self.port)
        cleaner.connect()
        class_names = [c.name for c in self.game.pop.classes]
        tps = [topics.ns_cycle(), topics.statut("ns")]
        tps += [topics.channel_load(c) for c in range(8)]
        tps += [topics.statut(f"gw{g}") for g in range(len(self.game.pop.gateways))]
        tps += [topics.statut(f"app-{n}") for n in class_names]
        for k, i in enumerate(self.players):
            eui = f"70b3d57ed{k:07x}"
            tps += [topics.statut(eui), topics.state(class_names[int(self.game.pop.cls[i])], eui)]
        for t in tps:
            cleaner.clear_retained(t)
        time.sleep(0.4)
        cleaner.disconnect()

    # ---------------------------------------------------------------- setup
    def _mk(self, name: str) -> MqttClient:
        c = MqttClient(name, host=self.host, port=self.port, keepalive=self.keepalive)
        self.clients.append(c)
        return c

    def setup(self, initial: np.ndarray, strategy_name: str, rounds_per_iter: int = 20, p_update: float = 0.2,
              degree: int = 4) -> None:
        game = self.game
        class_names = [c.name for c in game.pop.classes]
        self.clear_retained()
        self.initial = initial.copy()
        self.ns = NetworkServerAgent("ns", game, self.kb, self._mk("ns"))
        self.ns.mqtt.subscribe("lora/consensus/+/choice/+", self._on_choice, qos=1)
        self.ns.mqtt.subscribe("lora/consensus/+/ready/+", self._on_ready, qos=1)
        self.ns.mqtt.subscribe("lora/cnp/+/bid/+", self._on_bid, qos=1)
        euis = {k: f"70b3d57ed{k:07x}" for k in range(len(self.players))}
        for k, i in enumerate(self.players):
            app = class_names[int(game.pop.cls[i])]
            ch, s = divmod(int(initial[i]), N_SF)
            ag = _build_agent(self, k, i, app, euis, ch, s, strategy_name, rounds_per_iter, p_update, degree)
            ag.index = k
            ag.eui_of = euis
            self.agents.append(ag)
        for g in range(len(game.pop.gateways)):
            self.gateways.append(GatewayAgent(f"gw{g}", tuple(game.pop.gateways[g]), self.kb, self._mk(f"gw{g}")))
        for name in class_names:
            self.apps[name] = ApplicationAgent(name, self.kb, self._mk(f"app-{name}"))
        for a in [self.ns, *self.gateways, *self.apps.values(), *self.agents]:
            a.start()
        time.sleep(0.5)

    def teardown(self) -> None:
        for a in [*self.agents, *self.gateways, *self.apps.values(), self.ns]:
            if a is not None and a.alive:
                try:
                    a.stop()
                except Exception:
                    pass
        time.sleep(0.2)
        self.clear_retained()

    # ---------------------------------------------------------------- callbacks
    def _on_choice(self, topic: str, msg: Message) -> None:
        k = int(topic.split("/")[2])
        eui = topic.rsplit("/", 1)[-1]
        idx = int(eui[len("70b3d57ed"):], 16)
        r, wants = int(msg.valeur[0]), int(msg.valeur[1])
        with self.cv:
            self.acks.setdefault(k, {})[idx] = (r, wants)
            self.cv.notify_all()

    def _on_ready(self, topic: str, msg: Message) -> None:
        k = int(topic.split("/")[2])
        idx = int(topic.rsplit("/", 1)[-1][len("70b3d57ed"):], 16)
        with self.cv:
            self.ready.setdefault(k, set()).add(idx)
            self.cv.notify_all()

    def _on_bid(self, topic: str, msg: Message) -> None:
        rnd = int(topic.split("/")[2])
        idx = int(topic.rsplit("/", 1)[-1][len("70b3d57ed"):], 16)
        with self.cv:
            self.bids.setdefault(rnd, {})[idx] = (int(msg.valeur[0]), float(msg.valeur[1]))
            self.cv.notify_all()

    def _run_cnp(self, profile: np.ndarray, phi: float, timeout: float, max_rounds: int = 50) -> tuple[np.ndarray, int, int]:
        """Manager side of the Contract Net Protocol over MQTT. Returns (profile, rounds, forced)."""
        game = self.game
        R = game.R
        cap = phi * game.p.cap_G
        G = np.zeros(R); B = np.zeros(R)
        prof = profile.copy()
        pending = set(self.alive_indices())
        rounds = 0
        while pending and rounds < max_rounds:
            rounds += 1
            self.ns.mqtt.publish(topics.cnp_cfp(rounds), Message("ns", [cap] + [float(x) for x in G] + [float(x) for x in B],
                                                                 "erlang,hz", type="cfp", cycle=rounds, round=rounds), qos=1)
            t0 = time.time()
            with self.cv:
                while not pending <= set(self.bids.get(rounds, {})) and time.time() - t0 < timeout:
                    self.cv.wait(0.05)
            got = {k: v for k, v in self.bids.get(rounds, {}).items() if k in pending and v[0] >= 0}
            if not got:
                break
            order = sorted(got.items(), key=lambda kv: (-kv[1][1], self.players[kv[0]]))
            won = set()
            for k, (r, val) in order:
                i = self.players[k]
                if G[r] + game.g[i, r] <= cap:
                    G[r] += game.g[i, r]; B[r] += game.lam[i]; prof[i] = r; won.add(k)
            for k, (r, val) in order:
                ok = k in won
                self.ns.mqtt.publish(topics.cnp_award(rounds, self.agents[k].eui),
                                     Message("ns", [r if ok else -1, 1 if ok else 0], "resource", type="award", cycle=rounds, round=rounds), qos=1)
            pending -= won
        forced = len(pending)
        for k in sorted(pending, key=lambda j: -game.w[self.players[j]]):
            i = self.players[k]
            u, _ = game._utility_row(i, -1, G, B)
            r = int(np.argmax(np.where(game.feas[i], u, -np.inf)))
            G[r] += game.g[i, r]; B[r] += game.lam[i]; prof[i] = r
        return prof, rounds, forced

    def _consensus_start(self, k: int, timeout: float) -> list[int]:
        """Phase 1 (prepare/ready) then phase 2 (iter). Returns the membership used."""
        members = self.alive_indices()
        self.ns.mqtt.publish(topics.ns_cycle(), Message("ns", members, "", type="prepare", cycle=k, round=k), qos=1, retain=True)
        t0 = time.time()
        with self.cv:
            while not set(self.alive_indices()) <= self.ready.get(k, set()) and time.time() - t0 < timeout:
                self.cv.wait(0.05)
        members = self.alive_indices()
        self.ns.mqtt.publish(topics.ns_cycle(), Message("ns", members, "", type="iter", cycle=k, round=k), qos=1, retain=True)
        return members

    # ---------------------------------------------------------------- helpers
    def alive_indices(self) -> list[int]:
        dead = {a.eui for a in self.agents if not a.alive}
        return [k for k, a in enumerate(self.agents) if a.alive and a.id not in self.ns.offline]

    def _wait_acks(self, k: int, timeout: float, members: Optional[list[int]] = None) -> tuple[bool, set[int]]:
        """Wait until every alive agent acknowledged round k. Returns early (False) when a member of the
        iteration went offline (Last Will seen by the NS) while others still wait for its estimates."""
        t0 = time.time()
        with self.cv:
            while True:
                alive = set(self.alive_indices())
                got = set(self.acks.get(k, {}))
                if alive <= got:
                    return True, alive
                if members is not None and not set(members) <= alive:
                    return False, alive
                if time.time() - t0 > timeout:
                    return False, alive
                self.cv.wait(0.05)

    def total_publishes(self) -> int:
        return sum(c.n_published for c in self.clients)

    # ---------------------------------------------------------------- main protocol
    def run(self, strategy_name: str, max_iters: int = 100, timeout: float = 20.0, kill: Optional[dict] = None,
            p_update: float = 0.2, phi: float = 0.2) -> LiveResult:
        game = self.game
        t_start = time.time()
        pub0 = self.total_publishes()
        profile = self.initial.copy()
        removed: list[int] = []
        restarts = 0
        converged = False
        iters = 0
        trace = [game.welfare(profile)]
        consensus_rounds = 0
        cur = {k: int(profile[self.players[k]]) for k in range(len(self.players))}

        if strategy_name == "selfish":
            converged = True
        elif strategy_name == "cnp":
            profile, iters, forced = self._run_cnp(profile, phi, timeout)
            trace.append(game.welfare(profile))
            converged = True
        elif strategy_name == "centralized":
            res = CentralizedStrategy().allocate(game, np.random.default_rng(self.seed), a0=profile)
            profile = res.profile
            trace.append(game.welfare(profile))
            iters, converged = 1, True
        else:
            offset = 0
            for it in range(1, max_iters + 1):
                iters = it
                k = it + offset                      # monotone iteration id (never reused after a restart)
                self.ns.cycle = k
                members = self.alive_indices()
                if strategy_name == "nash":
                    G, B = game.loads(profile)
                    _publish_loads_round(self.ns, G, B, k)
                else:
                    members = self._consensus_start(k, timeout)
                    consensus_rounds += self.agents[0].M
                if kill and kill.get("iter") == it:
                    victim = self.agents[kill["agent"]]
                    victim.stop(crash=True)
                    removed.append(victim.index)
                ok, alive = self._wait_acks(k, timeout, members if strategy_name == "consensus" else None)
                if not ok:
                    time.sleep(0.3)
                    dead = [a.index for a in self.agents if a.id in self.ns.offline]
                    if dead and strategy_name == "consensus":
                        restarts += 1
                        for d in dead:
                            if d not in removed:
                                removed.append(d)
                        self.acks.pop(k, None)
                        offset += 1000
                        k = it + offset
                        self.ns.cycle = k
                        members = self._consensus_start(k, timeout)
                        consensus_rounds += self.agents[0].M
                        ok, alive = self._wait_acks(k, timeout, members)
                        if not ok:
                            break
                    else:
                        break
                acks = self.acks.get(k, {})
                wants_any = False
                for idx in alive:
                    r, wants = acks[idx]
                    profile[self.players[idx]] = r
                    wants_any |= bool(wants)
                trace.append(game.welfare(profile))
                if not wants_any:
                    converged = True
                    break
        # --- downlinks: only for devices whose final resource differs from the applied one
        applied = self.initial
        cycle_id = 10_000
        self.ns.cycle = cycle_id
        n_dl = 0
        class_names = [c.name for c in game.pop.classes]
        expected = {}
        for k, a in enumerate(self.agents):
            i = self.players[k]
            if not a.alive:
                continue
            if profile[i] != applied[i]:
                self.ns.send_downlink(class_names[int(game.pop.cls[i])], a.eui, int(profile[i]))
                expected[a.eui] = int(profile[i])
                n_dl += 1
        t0 = time.time()
        while time.time() - t0 < timeout and not all(self.ns.states.get(e) == r for e, r in expected.items()):
            time.sleep(0.02)
        confirmed = sum(1 for e, r in expected.items() if self.ns.states.get(e) == r)
        final_state = np.array([a.action_index for a in self.agents])
        alive_players = [self.players[k] for k, a in enumerate(self.agents) if a.alive]
        # profile restricted to surviving agents (a crashed agent stops transmitting)
        prof_alive = profile.copy()
        for k, a in enumerate(self.agents):
            if not a.alive:
                prof_alive[self.players[k]] = -1
        res = AllocationResult(strategy_name, prof_alive, iterations=iters, consensus_rounds=consensus_rounds,
                               mqtt_publishes=self.total_publishes() - pub0, downlinks=n_dl, converged=converged,
                               welfare_trace=trace)
        return LiveResult(res, self.initial, final_state, self.total_publishes() - pub0, n_dl, restarts, removed,
                          time.time() - t_start, confirmed)

    # ---------------------------------------------------------------- data plane
    def data_phase(self, n_msgs: int = 50) -> dict:
        """Each (alive) agent publishes measurements through the broker; applications count them."""
        for a in self.agents[:n_msgs]:
            if a.alive:
                a.publish_measurement()
        time.sleep(0.5)
        return {name: {"up": ap.n_up, "alarm": ap.n_alarm} for name, ap in self.apps.items()}


def _build_agent(run: "LiveRun", k: int, i: int, app: str, euis: dict, ch: int, s: int, strategy_name: str,
                 M: int, p: float, degree: int) -> LiveEndDevice:
    from .strategies import NashStrategy, ConsensusStrategy
    strat = ConsensusStrategy() if strategy_name == "consensus" else NashStrategy()
    return LiveEndDevice(k, euis[k], app, run.game, run.kb, run._mk(euis[k]), strat,
                         Sensor(app, "unit", np.random.default_rng(run.seed * 1000 + k), alarm_prob=0.05),
                         Actuator(ch, SF_LIST[s]), np.random.default_rng(run.seed * 7919 + k),
                         n_agents=len(run.players), rounds_per_iter=M, p_update=p, degree=degree,
                         graph_seed=run.seed)


def _publish_loads_round(ns: NetworkServerAgent, G: np.ndarray, B: np.ndarray, k: int) -> None:
    for ch in range(ns.game.K):
        sl = slice(ch * N_SF, (ch + 1) * N_SF)
        ns.mqtt.publish(topics.channel_load(ch),
                        Message(ns.id, [float(v) for v in np.concatenate([G[sl], B[sl]])], "erlang,hz", type="load",
                                cycle=k, channel=ch, round=k), qos=1, retain=True)
