"""Packet-level radio simulator (time-domain ALOHA) used to *measure* PDR.

It validates the analytic PDR of `CongestionGame` (assumption A2) and provides the
measured PDR, per-class PDR and energy used in the experiments.
A packet is lost if its air interval overlaps the interval of any other packet on
the same (channel, SF) resource (no capture by default).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .game import CongestionGame


@dataclass
class RadioResult:
    sent: np.ndarray        # packets sent per device
    delivered: np.ndarray   # packets received per device
    pdr: np.ndarray         # delivered / sent (0 for inactive devices)
    energy_j: np.ndarray    # transmit energy per device over the run
    airtime_s: np.ndarray   # airtime per device over the run
    duration_s: float

    def mean_pdr(self, mask: np.ndarray | None = None) -> float:
        m = np.ones_like(self.sent, dtype=bool) if mask is None else mask
        s = self.sent[m].sum()
        return float(self.delivered[m].sum() / s) if s > 0 else 0.0

    def energy_per_received_packet_j(self) -> float:
        d = self.delivered.sum()
        return float(self.energy_j.sum() / d) if d > 0 else float("inf")


def simulate_radio(game: CongestionGame, a: np.ndarray, duration_s: float, rng: np.random.Generator,
                   mode: str = "periodic", jitter: float = 0.1, capture_prob: float = 0.0,
                   v_supply: float = 3.3, i_tx_a: float = 0.028) -> RadioResult:
    """Simulate `duration_s` seconds of uplink traffic for the profile `a`."""
    N = game.N
    act = np.flatnonzero(game.active & (a >= 0))
    starts, dev, res = [], [], []
    for i in act:
        T = 1.0 / game.lam[i]
        if mode == "periodic":
            n = int(duration_s / T) + 1
            t = rng.uniform(0, T) + np.arange(n) * T + rng.uniform(-jitter * T, jitter * T, n)
        elif mode == "poisson":
            n = rng.poisson(duration_s / T)
            t = rng.uniform(0, duration_s, n)
        else:
            raise ValueError(mode)
        t = t[(t >= 0) & (t < duration_s)]
        starts.append(t); dev.append(np.full(len(t), i)); res.append(np.full(len(t), a[i]))
    starts = np.concatenate(starts); dev = np.concatenate(dev); res = np.concatenate(res)
    tau = game.tau_r[dev, res]
    lost = np.zeros(len(starts), dtype=bool)
    for r in np.unique(res):
        idx = np.flatnonzero(res == r)
        order = idx[np.argsort(starts[idx], kind="stable")]
        s = starts[order]; e = s + tau[order]
        cummax_prev = np.concatenate(([-np.inf], np.maximum.accumulate(e)[:-1]))
        overlap_prev = s < cummax_prev
        overlap_next = np.concatenate((s[1:] < e[:-1], [False]))
        # the "next" test must use the running max of ends of earlier packets: handled by overlap_prev of the next one
        collided = overlap_prev | overlap_next
        lost[order] = collided
    if capture_prob > 0.0:
        survive = rng.random(len(lost)) < capture_prob
        lost &= ~survive
    sent = np.bincount(dev, minlength=N).astype(float)
    delivered = np.bincount(dev[~lost], minlength=N).astype(float)
    airtime = np.bincount(dev, weights=tau, minlength=N)
    pdr = np.divide(delivered, sent, out=np.zeros(N), where=sent > 0)
    return RadioResult(sent, delivered, pdr, airtime * v_supply * i_tx_a, airtime, duration_s)
