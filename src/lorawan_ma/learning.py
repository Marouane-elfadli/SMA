"""Decentralised (Double) Q-Learning agents for the (channel, SF) selection game.

Every active end device is an independent learner. In each learning epoch all devices act simultaneously
(one resource each), the network server measures the success rate of the packets sent on every resource
and publishes it on the load topic; each agent turns that observation into the reward

    r_i = w_i * (observed success rate of its resource) - c * ehat_i(resource)

(the same utility as the game, with the PDR replaced by a noisy measurement). No agent sees the others'
actions, the loads of the other resources, or the utilities of the other agents.

State  : discretised observation of the agent's *current* resource (success-rate bin, optionally x load bin).
Action : a resource r = (channel, SF). With `kb_mask=True` the action set is the feasible set A_i given by the
         knowledge base (SF >= sf_min, duty cycle); without it, infeasible actions stay selectable and are
         simply lost packets (ablation).
Update : tabular Q-Learning, or Double Q-Learning (two tables QA, QB; one chooses the greedy action, the
         other evaluates it), which reduces the maximisation bias under noisy rewards.

The learner is trained online. `switches` counts action changes (each one would need a downlink to the real
device); `downlinks` counts devices whose final greedy resource differs from the initial one.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

from .game import CongestionGame
from .strategies import AllocationResult, Strategy

SUCC_EDGES = np.array([0.5, 0.8, 0.95])      # -> 4 success-rate bins
LOAD_EDGES = np.array([0.25, 0.5, 0.75])     # -> 4 load bins (fraction of the capacity Gamma)


@dataclass
class LearningConfig:
    epochs: int = 400
    alpha: float = 0.1
    gamma: float = 0.5
    eps_start: float = 0.5
    eps_end: float = 0.02
    eps_decay: float = 0.985          # eps_t = max(eps_end, eps_start * decay**t)
    double: bool = True
    kb_mask: bool = True
    state_mode: str = "success"       # "success" | "success+load"
    optimistic: float = 0.0           # initial Q value (0 = neutral)
    epoch_seconds: float = 3600.0     # length of one measurement epoch (number of packets observed)
    p_act: float = 0.1                # probability that an agent may change its resource in an epoch (asynchrony)
    alpha_decay: float = 1.0          # alpha_t = max(alpha_min, alpha * alpha_decay**t)
    alpha_min: float = 0.02
    switch_margin: float = 0.0        # keep the current resource unless the best Q exceeds its Q by this margin (a switch costs a downlink)


class QLearningStrategy(Strategy):
    """Scenario 5: independent (Double) Q-learners with resource-level feedback."""
    name = "dql"

    def __init__(self, cfg: Optional[LearningConfig] = None, **kw):
        self.cfg = cfg or LearningConfig(**kw)
        if not self.cfg.double:
            self.name = "ql"

    # --- helpers -----------------------------------------------------------
    def _n_states(self) -> int:
        return 4 if self.cfg.state_mode == "success" else 16

    def _state(self, obs_succ: np.ndarray, load_frac: np.ndarray) -> np.ndarray:
        s = np.digitize(obs_succ, SUCC_EDGES)
        if self.cfg.state_mode == "success+load":
            s = s * 4 + np.digitize(load_frac, LOAD_EDGES)
        return s

    def decide(self, game, i, a_i, G, B, rng):  # online rule is the learned table; not used offline
        raise RuntimeError("learning agents act through allocate()")

    def allocate(self, game: CongestionGame, rng: np.random.Generator, a0: Optional[np.ndarray] = None) -> AllocationResult:
        c = self.cfg
        a = game.selfish_profile(rng) if a0 is None else a0.copy()
        start = a.copy()
        N, R = game.N, game.R
        players = np.flatnonzero(game.active)
        S = self._n_states()
        allowed = game.feas.copy() if c.kb_mask else np.broadcast_to(game.active[:, None], (N, R)).copy()
        feas = game.feas
        QA = np.full((N, S, R), c.optimistic)
        QB = np.full((N, S, R), c.optimistic)
        rows = players
        s_idx = np.zeros(N, dtype=int)
        s_idx[players] = 3                      # start from the "good" bin (optimistic: no feedback yet)
        pkts_per_epoch = np.maximum(1.0, c.epoch_seconds * game.lam)
        trace, switches, publishes = [], 0, 0
        violations = 0
        for t in range(c.epochs):
            eps = max(c.eps_end, c.eps_start * c.eps_decay ** t)
            Qm = 0.5 * (QA + QB) if c.double else QA
            qrow = Qm[rows, s_idx[rows]]                                   # (n, R)
            qrow = np.where(allowed[rows], qrow, -np.inf)
            noise = rng.random(qrow.shape) * 1e-9
            greedy = np.argmax(qrow + noise, axis=1)
            if c.switch_margin > 0:
                cur_q = qrow[np.arange(len(rows)), a[rows]]
                best_q = qrow[np.arange(len(rows)), greedy]
                greedy = np.where(best_q - cur_q > c.switch_margin, greedy, a[rows])
            explore = rng.random(len(rows)) < eps
            rand_a = np.array([rng.choice(np.flatnonzero(allowed[i])) for i in rows[explore]], dtype=int) if explore.any() else np.empty(0, int)
            choice = greedy.copy()
            choice[explore] = rand_a
            prev = a[rows].copy()
            if c.p_act < 1.0:                                              # asynchronous activation: the others repeat their action
                stay = rng.random(len(rows)) >= c.p_act
                choice[stay] = prev[stay]
            alpha = max(c.alpha_min, c.alpha * c.alpha_decay ** t)
            a_new = a.copy()
            a_new[rows] = choice
            switches += int((choice != prev).sum())
            a = a_new
            # --- environment: success probability of each device given the joint profile
            ok_pair = feas[rows, choice]
            violations += int((~ok_pair).sum())
            P = game.pdr(np.where(game.active, a, -1))
            P_eff = np.zeros(N); P_eff[rows] = np.where(ok_pair, P[rows], 0.0)
            # resource-level measurement published by the network server
            n_pk = pkts_per_epoch[rows]
            succ_pk = rng.binomial(np.maximum(n_pk.astype(int), 1), np.clip(P_eff[rows], 0, 1)).astype(float)
            tot_r = np.bincount(choice, weights=np.maximum(n_pk, 1.0), minlength=R)
            suc_r = np.bincount(choice, weights=succ_pk, minlength=R)
            obs_r = np.where(tot_r > 0, suc_r / np.maximum(tot_r, 1e-12), 1.0)
            G, _ = game.loads(np.where(game.active, a, -1))
            publishes += R                                                 # one load message per resource
            obs = obs_r[choice]
            lf = G[choice] / game.p.cap_G
            reward = game.w[rows] * obs - game.p.c * game.en_r[rows, choice]
            s_next = self._state(obs, lf)
            # --- Q update
            if c.double:
                upd_A = rng.random(len(rows)) < 0.5
                nxt_mask = np.where(allowed[rows], 0.0, -np.inf)
                # argmax by the table being updated, value from the other table
                qA_next = QA[rows, s_next] + nxt_mask
                qB_next = QB[rows, s_next] + nxt_mask
                aA = np.argmax(qA_next, axis=1); aB = np.argmax(qB_next, axis=1)
                tgtA = reward + c.gamma * QB[rows, s_next, aA]
                tgtB = reward + c.gamma * QA[rows, s_next, aB]
                cur_s = s_idx[rows]
                oldA = QA[rows, cur_s, choice]; oldB = QB[rows, cur_s, choice]
                QA[rows, cur_s, choice] = np.where(upd_A, oldA + alpha * (tgtA - oldA), oldA)
                QB[rows, cur_s, choice] = np.where(~upd_A, oldB + alpha * (tgtB - oldB), oldB)
            else:
                qn = np.max(QA[rows, s_next] + np.where(allowed[rows], 0.0, -np.inf), axis=1)
                cur_s = s_idx[rows]
                old = QA[rows, cur_s, choice]
                QA[rows, cur_s, choice] = old + alpha * (reward + c.gamma * qn - old)
            s_idx[rows] = s_next
            if t % 10 == 0 or t == c.epochs - 1:
                trace.append(game.welfare(np.where(game.active, a, -1)))
        # --- final greedy deployment (epsilon = 0)
        Qm = 0.5 * (QA + QB) if c.double else QA
        qrow = np.where(allowed[rows], Qm[rows, s_idx[rows]], -np.inf)
        final = a.copy()
        gr = np.argmax(qrow + rng.random(qrow.shape) * 1e-9, axis=1)
        if c.switch_margin > 0:
            cur_q = qrow[np.arange(len(rows)), a[rows]]
            gr = np.where(qrow[np.arange(len(rows)), gr] - cur_q > c.switch_margin, gr, a[rows])
        final[rows] = gr
        final = np.where(game.active, final, -1)
        reg = game.regret(final)
        return AllocationResult(self.name, final, iterations=c.epochs, mqtt_publishes=publishes,
                                downlinks=self._downlinks(start, final, game), converged=True, welfare_trace=trace,
                                extra={"switches": int(switches), "max_regret": float(reg.max()),
                                       "mean_regret": float(reg[game.active].mean()),
                                       "frac_regret_gt_0.01": float((reg[game.active] > 0.01).mean()),
                                       "infeasible_choices": int(violations),
                                       "is_eps_nash": bool(reg.max() <= 0.05)})
