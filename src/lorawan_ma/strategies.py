"""Coordination strategies (Strategy pattern) for the four comparison scenarios.

Each strategy has
  * `decide(...)`   : the agent-side rule used by EndDeviceAgent (online use over MQTT);
  * `allocate(...)` : an offline, vectorised reference run that returns the final profile
                      plus cost counters. Week 3 validates the MQTT runs against it.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional

import networkx as nx
import numpy as np

from .consensus import AverageConsensus, ConsensusAlgorithm, make_overlay
from .game import CongestionGame


@dataclass
class AllocationResult:
    name: str
    profile: np.ndarray
    iterations: int = 0               # outer iterations (decision rounds)
    consensus_rounds: int = 0         # inner averaging rounds (sum over outer iterations)
    mqtt_publishes: int = 0           # control-plane messages published by agents
    downlinks: int = 0                # devices that must be reconfigured by a LoRa downlink
    converged: bool = True
    welfare_trace: list[float] = field(default_factory=list)
    extra: dict = field(default_factory=dict)


class Strategy(ABC):
    name = "abstract"
    uses_consensus = False
    centralized = False

    @abstractmethod
    def decide(self, game: CongestionGame, i: int, a_i: int, G: np.ndarray, B: np.ndarray,
               rng: np.random.Generator) -> int:
        """Return the resource index chosen by agent i."""

    @abstractmethod
    def allocate(self, game: CongestionGame, rng: np.random.Generator, a0: Optional[np.ndarray] = None) -> AllocationResult:
        """Offline reference run."""

    @staticmethod
    def _downlinks(a0: np.ndarray, a: np.ndarray, game: CongestionGame) -> int:
        return int(((a0 != a) & game.active).sum())


class SelfishStrategy(Strategy):
    """Scenario 1: myopic selfish agents, no information on other agents."""
    name = "selfish"

    def decide(self, game, i, a_i, G, B, rng):
        cand = np.flatnonzero(game.feas[i])
        emin = game.en_r[i, cand].min()
        best = cand[game.en_r[i, cand] <= emin + 1e-12]
        if a_i in best:
            return int(a_i)
        return int(rng.choice(best))

    def allocate(self, game, rng, a0=None):
        a = game.selfish_profile(rng) if a0 is None else a0.copy()
        return AllocationResult(self.name, a, iterations=0, downlinks=0, welfare_trace=[game.welfare(a)])


class NashStrategy(Strategy):
    """Scenario 2: best response with exact load information until a Nash equilibrium."""
    name = "nash"

    def __init__(self, max_sweeps: int = 500):
        self.max_sweeps = max_sweeps

    def decide(self, game, i, a_i, G, B, rng):
        return game.best_response(i, a_i, G, B)

    def allocate(self, game, rng, a0=None):
        start = game.selfish_profile(rng) if a0 is None else a0.copy()
        res = game.nash_dynamics(start, rng, self.max_sweeps)
        return AllocationResult(self.name, res.profile, iterations=res.sweeps, mqtt_publishes=res.moves,
                                downlinks=self._downlinks(start, res.profile, game), converged=res.converged,
                                welfare_trace=res.welfare_trace, extra={"moves": res.moves})


class ConsensusStrategy(Strategy):
    """Scenario 3: average consensus on resource loads, then asynchronous best response."""
    name = "consensus"
    uses_consensus = True

    def __init__(self, algo: Optional[ConsensusAlgorithm] = None, degree: int = 4, rounds_per_iter: int = 20,
                 p_update: float = 0.2, max_iters: int = 200, seed_graph: int = 0, eps: float = 1e-2):
        self.algo = algo or AverageConsensus()
        self.degree = degree
        self.rounds = rounds_per_iter
        self.p_update = p_update
        self.max_iters = max_iters
        self.seed_graph = seed_graph
        self.eps = eps   # improvement threshold: the fixed point is an epsilon-Nash equilibrium

    def decide(self, game, i, a_i, G, B, rng):
        return game.best_response(i, a_i, G, B, tol=self.eps)

    def allocate(self, game, rng, a0=None, removed: Optional[list[int]] = None):
        a = game.selfish_profile(rng) if a0 is None else a0.copy()
        start = a.copy()
        players = np.flatnonzero(game.active)
        n_p = len(players)
        pos_of = {int(p): k for k, p in enumerate(players)}
        graph = make_overlay(n_p, self.degree, seed=self.seed_graph)
        R = game.R
        trace = [game.welfare(a)]
        consensus_rounds = publishes = 0
        converged = False
        last_err = 0.0
        iters = 0
        for it in range(1, self.max_iters + 1):
            iters = it
            # local estimates: each agent injects N * its own contribution
            X = np.zeros((n_p, 2 * R))
            for k, p in enumerate(players):
                X[k, a[p]] = n_p * game.g[p, a[p]]
                X[k, R + a[p]] = n_p * game.lam[p]
            X, err = self.algo.run(X, graph, self.rounds)
            last_err = err[-1]
            consensus_rounds += self.rounds
            publishes += n_p * self.rounds
            wanting = []
            for k, p in enumerate(players):
                new = game.best_response(p, int(a[p]), X[k, :R], X[k, R:], tol=self.eps)
                if new != a[p]:
                    wanting.append((p, new))
            if not wanting:
                converged = True
                break
            movers = [(p, new) for p, new in wanting if rng.random() < self.p_update]
            if not movers:
                movers = [wanting[int(rng.integers(len(wanting)))]]
            for p, new in movers:
                a[p] = new
            publishes += len(movers)
            trace.append(game.welfare(a))
        regret = game.regret(a)
        return AllocationResult(self.name, a, iterations=iters, consensus_rounds=consensus_rounds,
                                mqtt_publishes=publishes, downlinks=self._downlinks(start, a, game),
                                converged=converged, welfare_trace=trace,
                                extra={"final_consensus_error": last_err, "max_regret": float(regret.max()),
                                       "is_nash": bool(regret.max() <= 1e-7),
                                       "is_eps_nash": bool(regret.max() <= self.eps + 1e-3)})


class CentralizedStrategy(Strategy):
    """Scenario 4: the network server computes the welfare-maximising allocation and pushes downlinks."""
    name = "centralized"
    centralized = True

    def __init__(self, restarts: int = 4):
        self.restarts = restarts

    def decide(self, game, i, a_i, G, B, rng):
        raise RuntimeError("centralised agents follow the NS command; use allocate()")

    def allocate(self, game, rng, a0=None):
        start = game.selfish_profile(rng) if a0 is None else a0.copy()
        a = game.central_optimum(rng, restarts=self.restarts, seeds=[start])
        return AllocationResult(self.name, a, iterations=1, downlinks=self._downlinks(start, a, game),
                                mqtt_publishes=int(game.active.sum()), welfare_trace=[game.welfare(start), game.welfare(a)])


class TrackingConsensusStrategy(Strategy):
    """Scenario 3b: dynamic average consensus ("tracking").

    The estimate state X (one row per agent) is kept across decision rounds. In every round each agent
    (i) mixes its estimate with its overlay neighbours, X <- W X, (ii) best-responds to its own estimate
    with threshold eps, and (iii) when it moves, injects the change of its own contribution
    X_i += N (u_new - u_old). Because W is doubly stochastic the network mean of X always equals the
    mean of the true contributions, so estimates converge to the true loads once the profile settles,
    without restarting the averaging after each move.
    Offline reference only (the live MQTT run implements the restart variant, ConsensusStrategy).
    """
    name = "consensus_tracking"
    uses_consensus = True

    def __init__(self, algo: Optional[ConsensusAlgorithm] = None, degree: int = 4, p_update: float = 0.05,
                 max_rounds: int = 1500, patience: int = 30, seed_graph: int = 0, eps: float = 5e-3):
        self.algo = algo or AverageConsensus()
        self.degree, self.p_update, self.max_rounds, self.patience = degree, p_update, max_rounds, patience
        self.seed_graph, self.eps = seed_graph, eps

    def decide(self, game, i, a_i, G, B, rng):
        return game.best_response(i, a_i, G, B, tol=self.eps)

    def allocate(self, game, rng, a0=None):
        import scipy.sparse as sp
        a = game.selfish_profile(rng) if a0 is None else a0.copy()
        start = a.copy()
        players = np.flatnonzero(game.active)
        n_p, R = len(players), game.R
        graph = make_overlay(n_p, self.degree, seed=self.seed_graph)
        w = self.algo.weights(graph)
        rows, cols, vals = [], [], []
        for i, row in w.items():
            for j, v in row.items():
                rows.append(i); cols.append(j); vals.append(v)
        W = sp.csr_matrix((vals, (rows, cols)), shape=(n_p, n_p))
        X = np.zeros((n_p, 2 * R))
        for k, p in enumerate(players):
            X[k, a[p]] = n_p * game.g[p, a[p]]
            X[k, R + a[p]] = n_p * game.lam[p]
        trace = [game.welfare(a)]
        publishes = quiet = 0
        converged = False
        rounds = 0
        for rounds in range(1, self.max_rounds + 1):
            X = W @ X
            publishes += n_p
            wanting = []
            for k, p in enumerate(players):
                new = game.best_response(p, int(a[p]), X[k, :R], X[k, R:], tol=self.eps)
                if new != a[p]:
                    wanting.append((k, p, new))
            if not wanting:
                quiet += 1
                if quiet >= self.patience:
                    converged = True
                    break
                continue
            quiet = 0
            movers = [m for m in wanting if rng.random() < self.p_update] or [wanting[int(rng.integers(len(wanting)))]]
            for k, p, new in movers:
                old = int(a[p])
                X[k, old] -= n_p * game.g[p, old]; X[k, R + old] -= n_p * game.lam[p]
                X[k, new] += n_p * game.g[p, new]; X[k, R + new] += n_p * game.lam[p]
                a[p] = new
            publishes += len(movers)
            if rounds % 10 == 0:
                trace.append(game.welfare(a))
        regret = game.regret(a)
        return AllocationResult(self.name, a, iterations=rounds, consensus_rounds=rounds, mqtt_publishes=publishes,
                                downlinks=self._downlinks(start, a, game), converged=converged, welfare_trace=trace,
                                extra={"max_regret": float(regret.max()), "is_eps_nash": bool(regret.max() <= self.eps + 1e-3)})


def _lazy(name):
    def make(*a, **k):
        if name == "cnp":
            from .cnp import CNPStrategy as C
        elif name == "dql":
            from .learning import QLearningStrategy as C
        else:
            from .learning import QLearningStrategy as C
            k = dict(k, double=False)
        return C(*a, **k)
    return make


STRATEGIES = {
    "selfish": SelfishStrategy,
    "nash": NashStrategy,
    "consensus": ConsensusStrategy,
    "consensus_tracking": TrackingConsensusStrategy,
    "centralized": CentralizedStrategy,
    "cnp": _lazy("cnp"),
    "dql": _lazy("dql"),
    "ql": _lazy("ql"),
}
