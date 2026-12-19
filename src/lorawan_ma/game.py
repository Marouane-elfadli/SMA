"""Congestion game for (channel, SF) selection in a dense LoRaWAN cell.

Model summary (full derivation in docs/design/mathematical_model.md)
--------------------------------------------------------------------
* Players i = 1..N, resources r = (k, s), k = channel, s = SF (R = K * 6).
* lam_i = packet rate, tau_i(s) = time on air, g_i(r) = lam_i * tau_i(s_r).
* Offered load on r: G_r = sum_{j on r} g_j(r);  rate sum: B_r = sum_{j on r} lam_j.
* Success of a packet of i on r (Poisson/ALOHA, vulnerable window tau_i + tau_j):
      PDR_i = exp( -(1 - kappa) * ( tau_i * (B_r - lam_i) + (G_r - g_i) ) )
* Utility U_i = w_i * PDR_i - c * Ehat_i(s),  Ehat = ToA(s) / ToA(12) in (0, 1].
* Feasible set A_i: s >= sf_min_i and ToA_i(s) / T_i <= duty-cycle limit.
* Capacity (coupling) constraint: G_r <= cap_G.
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .config import GameParams, channel_plan, subband_duty
from .radio import N_SF, SF_LIST, UNREACHABLE, time_on_air
from .scenario import Population

EPS = 1e-12


@dataclass
class NashResult:
    profile: np.ndarray
    converged: bool
    sweeps: int
    moves: int
    welfare_trace: list[float] = field(default_factory=list)


class CongestionGame:
    def __init__(self, pop: Population, params: GameParams | None = None):
        self.pop = pop
        self.p = params or GameParams()
        self.N = pop.n
        self.K = self.p.n_channels
        self.R = self.K * N_SF
        self.res_sf = np.arange(self.R) % N_SF          # SF index of each resource
        self.res_ch = np.arange(self.R) // N_SF         # channel index of each resource
        self.kappa_c = 1.0 - self.p.kappa

        plan = channel_plan(self.K)
        self.delta_ch = np.array([subband_duty(sb) for _, sb in plan])  # (K,)

        # Airtime (N, 6) and normalised energy (N, 6)
        tau = np.zeros((self.N, N_SF))
        cache: dict[int, np.ndarray] = {}
        for i, L in enumerate(pop.payload):
            L = int(L)
            if L not in cache:
                cache[L] = np.array([time_on_air(s, L) for s in SF_LIST])
            tau[i] = cache[L]
        self.tau = tau
        self.en = tau / tau[:, -1:]

        # Effective rate: throttle when even the best channel cannot satisfy duty cycle at sf_min.
        lam = 1.0 / pop.period
        sfmin_idx = np.clip(pop.sf_min - 7, 0, N_SF - 1)
        reachable = pop.sf_min < UNREACHABLE
        tau_at_min = tau[np.arange(self.N), sfmin_idx]
        lam_cap = self.delta_ch.max() / tau_at_min
        self.throttled = reachable & (lam > lam_cap)
        self.lam = np.where(self.throttled, lam_cap, lam)

        # Per-resource arrays
        self.tau_r = tau[:, self.res_sf]                          # (N, R)
        self.en_r = self.en[:, self.res_sf]                       # (N, R)
        self.g = self.lam[:, None] * self.tau_r                   # (N, R) load contribution
        sf_ok = (pop.sf_min[:, None] <= (self.res_sf + 7)[None, :]) & reachable[:, None]
        duty_ok = self.g <= self.delta_ch[self.res_ch][None, :] * (1.0 + 1e-9)
        self.feas = sf_ok & duty_ok
        self.active = self.feas.any(axis=1)
        self.w = pop.weight.astype(float)

    # ---------------------------------------------------------------- aggregates
    def loads(self, a: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        idx = np.flatnonzero(self.active & (a >= 0))
        G = np.bincount(a[idx], weights=self.g[idx, a[idx]], minlength=self.R)
        B = np.bincount(a[idx], weights=self.lam[idx], minlength=self.R)
        return G, B

    def pdr(self, a: np.ndarray) -> np.ndarray:
        G, B = self.loads(a)
        out = np.zeros(self.N)
        idx = np.flatnonzero(self.active & (a >= 0))
        r = a[idx]
        x = self.kappa_c * (self.tau_r[idx, r] * (B[r] - self.lam[idx]) + (G[r] - self.g[idx, r]))
        out[idx] = np.exp(-np.maximum(x, 0.0))
        return out

    def utilities(self, a: np.ndarray) -> np.ndarray:
        P = self.pdr(a)
        u = np.zeros(self.N)
        idx = np.flatnonzero(self.active & (a >= 0))
        u[idx] = self.w[idx] * P[idx] - self.p.c * self.en_r[idx, a[idx]]
        return u

    def welfare(self, a: np.ndarray) -> float:
        return float(self.utilities(a).sum())

    def welfare_shifted(self, a: np.ndarray) -> float:
        """W + c * (#active players): non-negative because U_i >= -c."""
        return self.welfare(a) + self.p.c * int(self.active.sum())

    def energy_per_packet_j(self, a: np.ndarray, v: float = 3.3, i_tx: float = 0.028) -> np.ndarray:
        idx = np.flatnonzero(self.active & (a >= 0))
        e = np.zeros(self.N)
        e[idx] = v * i_tx * self.tau_r[idx, a[idx]]
        return e

    def capacity_overload(self, a: np.ndarray) -> float:
        """Fraction of resources whose offered load exceeds the capacity."""
        G, _ = self.loads(a)
        used = G > 0
        return float(((G > self.p.cap_G) & used).sum() / max(used.sum(), 1))

    # ---------------------------------------------------------------- decisions
    def _utility_row(self, i: int, a_i: int, G: np.ndarray, B: np.ndarray) -> np.ndarray:
        """Utility of player i on every resource, given (possibly estimated) loads."""
        own = np.zeros(self.R)
        ownB = np.zeros(self.R)
        if a_i >= 0:
            own[a_i] = self.g[i, a_i]
            ownB[a_i] = self.lam[i]
        Go = np.maximum(G - own, 0.0)
        Bo = np.maximum(B - ownB, 0.0)
        x = self.kappa_c * (self.tau_r[i] * Bo + Go)
        return self.w[i] * np.exp(-x) - self.p.c * self.en_r[i], Go

    def allowed(self, i: int, Go: np.ndarray) -> np.ndarray:
        ok = self.feas[i]
        if self.p.enforce_capacity:
            cap_ok = ok & (Go + self.g[i] <= self.p.cap_G)
            if cap_ok.any():
                return cap_ok
        return ok

    def best_response(self, i: int, a_i: int, G: np.ndarray, B: np.ndarray, tol: float = 1e-9) -> int:
        """argmax_a U_i(a, loads of the others). Keeps the current action unless the gain exceeds `tol`
        (tol = 1e-9: exact best response; larger tol: epsilon-best response, used with noisy load estimates)."""
        u, Go = self._utility_row(i, a_i, G, B)
        ok = self.allowed(i, Go)
        masked = np.where(ok, u, -np.inf)
        best = int(np.argmax(masked))
        if a_i >= 0 and ok[a_i] and masked[a_i] >= masked[best] - tol:
            return a_i
        return best

    def regret(self, a: np.ndarray) -> np.ndarray:
        """Utility gain of each player's best unilateral deviation (0 at a Nash equilibrium)."""
        G, B = self.loads(a)
        reg = np.zeros(self.N)
        for i in np.flatnonzero(self.active):
            u, Go = self._utility_row(i, int(a[i]), G, B)
            ok = self.allowed(i, Go)
            reg[i] = max(0.0, float(np.max(np.where(ok, u, -np.inf)) - u[a[i]]))
        return reg

    def is_nash(self, a: np.ndarray, tol: float = 1e-7) -> bool:
        return bool(self.regret(a).max() <= tol)

    # ---------------------------------------------------------------- profiles
    def selfish_profile(self, rng: np.random.Generator) -> np.ndarray:
        """Myopic selfish agents ignoring contention: lowest-energy feasible SF, random channel."""
        a = np.full(self.N, -1, dtype=int)
        for i in np.flatnonzero(self.active):
            cand = np.flatnonzero(self.feas[i])
            emin = self.en_r[i, cand].min()
            best = cand[self.en_r[i, cand] <= emin + 1e-12]
            a[i] = int(rng.choice(best))
        return a

    def random_profile(self, rng: np.random.Generator) -> np.ndarray:
        a = np.full(self.N, -1, dtype=int)
        for i in np.flatnonzero(self.active):
            a[i] = int(rng.choice(np.flatnonzero(self.feas[i])))
        return a

    # ---------------------------------------------------------------- Nash dynamics
    def nash_dynamics(self, a0: np.ndarray, rng: np.random.Generator, max_sweeps: int = 500) -> NashResult:
        """Sequential best-response dynamics in random order until nobody gains."""
        a = a0.copy()
        G, B = self.loads(a)
        players = np.flatnonzero(self.active)
        trace = [self.welfare(a)]
        moves = 0
        for sweep in range(1, max_sweeps + 1):
            changed = 0
            for i in rng.permutation(players):
                cur = int(a[i])
                new = self.best_response(i, cur, G, B)
                if new != cur:
                    G[cur] -= self.g[i, cur]; B[cur] -= self.lam[i]
                    G[new] += self.g[i, new]; B[new] += self.lam[i]
                    a[i] = new
                    changed += 1
            moves += changed
            trace.append(self.welfare(a))
            if changed == 0:
                return NashResult(a, True, sweep, moves, trace)
        return NashResult(a, False, max_sweeps, moves, trace)

    # ---------------------------------------------------------------- social optimum
    def _resource_welfare(self, members: np.ndarray, r: int) -> float:
        if members.size == 0:
            return 0.0
        g = self.g[members, r]
        lam = self.lam[members]
        Gm, Bm = g.sum(), lam.sum()
        x = self.kappa_c * (self.tau_r[members, r] * (Bm - lam) + (Gm - g))
        return float((self.w[members] * np.exp(-np.maximum(x, 0.0))).sum() - self.p.c * self.en_r[members, r].sum())

    def local_optimum(self, a0: np.ndarray, rng: np.random.Generator, max_sweeps: int = 100) -> np.ndarray:
        """Coordinate ascent on the social welfare (single-player moves)."""
        a = a0.copy()
        players = np.flatnonzero(self.active)
        members = [np.flatnonzero(a == r) for r in range(self.R)]
        wr = np.array([self._resource_welfare(members[r], r) for r in range(self.R)])
        Gc, _ = self.loads(a)
        for _ in range(max_sweeps):
            improved = False
            for i in rng.permutation(players):
                r0 = int(a[i])
                without = members[r0][members[r0] != i]
                w0_without = self._resource_welfare(without, r0)
                loss = wr[r0] - w0_without
                best_gain, best_r, best_w = 1e-10, r0, None
                for r in np.flatnonzero(self.feas[i]):
                    if r == r0:
                        continue
                    if self.p.enforce_capacity and Gc[r] + self.g[i, r] > self.p.cap_G:
                        continue
                    withi = np.append(members[r], i)
                    wnew = self._resource_welfare(withi, r)
                    gain = (wnew - wr[r]) - loss
                    if gain > best_gain:
                        best_gain, best_r, best_w = gain, int(r), wnew
                if best_r != r0:
                    members[r0] = without
                    wr[r0] = w0_without
                    members[best_r] = np.append(members[best_r], i)
                    wr[best_r] = best_w
                    Gc[r0] -= self.g[i, r0]; Gc[best_r] += self.g[i, best_r]
                    a[i] = best_r
                    improved = True
            if not improved:
                break
        return a

    def central_optimum(self, rng: np.random.Generator, restarts: int = 4, seeds: Optional[list[np.ndarray]] = None) -> np.ndarray:
        """Best social welfare found by multi-start coordinate ascent (a lower bound on the optimum)."""
        starts = list(seeds or [])
        starts.append(self.selfish_profile(rng))
        for _ in range(max(restarts - len(starts), 0)):
            starts.append(self.random_profile(rng))
        best, best_w = None, -np.inf
        for s in starts:
            cand = self.local_optimum(s, rng)
            w = self.welfare(cand)
            if w > best_w:
                best, best_w = cand, w
        return best

    def exact_optimum(self, max_profiles: int = 3_000_000) -> tuple[np.ndarray, float]:
        """Brute-force optimum for tiny instances (validation of the heuristic)."""
        players = np.flatnonzero(self.active)
        lists = [np.flatnonzero(self.feas[i]) for i in players]
        total = math.prod(len(l) for l in lists)
        if total > max_profiles:
            raise ValueError(f"{total} profiles exceed max_profiles")
        best, best_w = None, -np.inf
        a = np.full(self.N, -1, dtype=int)
        for combo in itertools.product(*lists):
            a[players] = combo
            if self.p.enforce_capacity:
                G, _ = self.loads(a)
                if (G > self.p.cap_G + 1e-12).any():
                    continue
            w = self.welfare(a)
            if w > best_w:
                best, best_w = a.copy(), w
        return best, float(best_w)

    # ---------------------------------------------------------------- potential
    def is_homogeneous(self) -> bool:
        act = np.flatnonzero(self.active)
        if act.size == 0:
            return True
        return (np.ptp(self.w[act]) < EPS and np.ptp(self.lam[act]) < EPS
                and np.ptp(self.pop.payload[act]) == 0)

    def potential_homogeneous(self, a: np.ndarray) -> float:
        """Rosenthal potential, valid when all active players share (w, lam, payload)."""
        if not self.is_homogeneous():
            raise ValueError("potential_homogeneous requires identical (w, lambda, payload)")
        act = np.flatnonzero(self.active)
        i0 = act[0]
        n_r = np.bincount(a[act], minlength=self.R)
        phi = 0.0
        for r in range(self.R):
            m = np.arange(1, n_r[r] + 1)
            u_r = self.w[i0] * np.exp(-self.kappa_c * 2.0 * self.g[i0, r] * (m - 1)) - self.p.c * self.en_r[i0, r]
            phi += float(u_r.sum())
        return phi


# -------------------------------------------------------------------- efficiency measures
@dataclass
class EfficiencyReport:
    poa: float            # max W' / min_NE W'  (shifted, >= 1)
    pos: float            # max W' / max_NE W'  (price of stability)
    additive_gap: float   # W_opt - W_worst_NE (original, unshifted welfare)
    w_opt: float
    w_ne_worst: float
    w_ne_best: float


def efficiency(game: CongestionGame, a_opt: np.ndarray, nash_profiles: list[np.ndarray]) -> EfficiencyReport:
    """Price of anarchy with the welfare-maximisation convention.

    Welfare is shifted by c * (#active) so that every term is non-negative;
    the additive gap is also reported because ratios hide absolute differences.
    """
    w_opt = game.welfare(a_opt)
    w_ne = np.array([game.welfare(p) for p in nash_profiles])
    shift = game.p.c * int(game.active.sum())
    num = w_opt + shift
    worst, best = float(w_ne.min()), float(w_ne.max())
    return EfficiencyReport(
        poa=num / max(worst + shift, EPS),
        pos=num / max(best + shift, EPS),
        additive_gap=w_opt - worst,
        w_opt=w_opt, w_ne_worst=worst, w_ne_best=best,
    )


def jain_index(x: np.ndarray) -> float:
    x = np.asarray(x, dtype=float)
    s2 = float((x ** 2).sum())
    if s2 == 0.0:
        return 1.0
    return float(x.sum() ** 2 / (len(x) * s2))
