"""Contract Net Protocol (CNP) allocation of (channel, SF) resources.

Roles
  Manager     : the network-server agent (NS). It owns the committed load of every resource.
  Contractors : the end-device agents that have not yet been awarded a resource.
Protocol, repeated until every contractor holds a contract
  1. CFP     (NS -> all)        : announces, for each resource, the committed load G_r and the remaining
                                  capacity phi * Gamma - G_r  (one message per resource).
  2. BID     (contractor -> NS) : the contractor evaluates its utility on every resource it is still allowed to
                                  use (feasible by the knowledge base and fitting in the remaining capacity),
                                  and proposes for the best one; the bid value is that utility, so devices of
                                  critical applications (large weight w_i) bid higher.
  3. AWARD   (NS -> contractor) : per resource, bids are ranked by value and awarded while the capacity holds;
                                  the others receive a REFUSE and re-bid in the next round on updated announcements.
If no resource has enough remaining capacity, the leftover contractors are awarded their best feasible
resource in order of bid value (the capacity constraint is then violated, as in any overloaded cell).
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from .game import CongestionGame
from .strategies import AllocationResult, Strategy


class CNPStrategy(Strategy):
    name = "cnp"

    PHI_GRID = (0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 1.0)

    def __init__(self, phi="auto", max_rounds: int = 200):
        """phi: admission level, the NS awards a resource only while its load stays below phi * Gamma.
        phi="auto": the manager runs the protocol for each phi of PHI_GRID, keeps the awarded profile with the
        highest welfare, and all messages of all trials are counted."""
        self.phi = phi
        self.max_rounds = max_rounds
        if phi == "auto":
            self.name = "cnp"

    def decide(self, game, i, a_i, G, B, rng):
        raise RuntimeError("CNP contractors act through allocate()")

    def allocate(self, game: CongestionGame, rng: np.random.Generator, a0: Optional[np.ndarray] = None) -> AllocationResult:
        start = game.selfish_profile(rng) if a0 is None else a0.copy()
        if self.phi != "auto":
            return self._run(game, start, float(self.phi))
        best, tot_msgs, tot_rounds = None, 0, 0
        for phi in self.PHI_GRID:
            r = self._run(game, start, phi)
            tot_msgs += r.mqtt_publishes; tot_rounds += r.iterations
            if best is None or game.welfare(r.profile) > game.welfare(best.profile):
                best = r; best.extra["phi"] = phi
        best.mqtt_publishes = tot_msgs
        best.iterations = tot_rounds
        return best

    def _run(self, game: CongestionGame, start: np.ndarray, phi: float) -> AllocationResult:
        N, R = game.N, game.R
        cap = phi * game.p.cap_G
        a = np.full(N, -1, dtype=int)
        G = np.zeros(R); B = np.zeros(R)
        pending = list(np.flatnonzero(game.active))
        rounds = msgs = 0
        trace = []
        while pending and rounds < self.max_rounds:
            rounds += 1
            msgs += R                                                         # CFP, one per resource
            bids = []                                                         # (value, i, r)
            for i in pending:
                u, Go = game._utility_row(i, -1, G, B)                        # utility given committed loads
                fit = game.feas[i] & (G + game.g[i] <= cap)
                if not fit.any():
                    continue
                r = int(np.argmax(np.where(fit, u, -np.inf)))
                bids.append((float(u[r]), int(i), r))
            msgs += len(bids)
            if not bids:
                break                                                         # nobody can fit any more
            bids.sort(key=lambda t: (-t[0], t[1]))
            awarded = []
            for val, i, r in bids:
                if G[r] + game.g[i, r] <= cap:
                    a[i] = r; G[r] += game.g[i, r]; B[r] += game.lam[i]
                    awarded.append(i)
            msgs += len(bids)                                                 # AWARD or REFUSE for every bid
            aw = set(awarded)
            pending = [i for i in pending if i not in aw]
            trace.append(game.welfare(a))
        # overload fallback: best feasible resource (given committed loads), highest weight first
        forced = len(pending)
        for i in sorted(pending, key=lambda j: -game.w[j]):
            u, Go = game._utility_row(i, -1, G, B)
            r = int(np.argmax(np.where(game.feas[i], u, -np.inf)))
            a[i] = r; G[r] += game.g[i, r]; B[r] += game.lam[i]
            msgs += 2
        reg = game.regret(a)
        return AllocationResult(self.name, a, iterations=rounds, mqtt_publishes=msgs,
                                downlinks=self._downlinks(start, a, game), converged=True,
                                welfare_trace=trace + [game.welfare(a)],
                                extra={"phi": phi, "forced": forced, "max_regret": float(reg.max()),
                                       "mean_regret": float(reg[game.active].mean()),
                                       "is_eps_nash": bool(reg.max() <= 1e-2)})
