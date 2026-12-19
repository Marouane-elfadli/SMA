"""Reproducible experiment campaign (Week 4).

Usage:  PYTHONPATH=src python experiments/run_experiments.py [--quick] [--out experiments/results]

Experiments
  E1  four scenarios x density (100..1000) x load level x 10 seeds  -> PoA/PoS, PDR, energy, Jain, cost
  E2  consensus convergence (rounds to tolerance, outer iterations) and gateway failure
  E3  channel-count sensitivity (K = 3 vs 8)
  E4  criticality: are alarms prioritised?  (weights 1/1/1, 3/2/1, 10/3/1)
All numbers come from these runs; nothing is hand-edited.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from lorawan_ma.config import APP_CLASSES, GameParams
from lorawan_ma.consensus import AverageConsensus, make_overlay, rounds_to_tolerance
from lorawan_ma.game import CongestionGame, efficiency, jain_index
from lorawan_ma.radio_sim import simulate_radio
from lorawan_ma.scenario import build_population
from lorawan_ma.strategies import (CentralizedStrategy, ConsensusStrategy, NashStrategy, SelfishStrategy)

RADIUS = 3.0
SCALES = {"nominal": 1.0, "stress": 0.1}
SIM_SECONDS = 1800.0
# consensus parameters chosen from experiments/tune_consensus.py (see results_summary.md, E2)
CONS = dict(degree=8, rounds_per_iter=150, p_update=0.03, max_iters=150, eps=1e-2)


def class_set(weights):
    return tuple(replace(c, weight=w) for c, w in zip(APP_CLASSES, weights))


def metrics(game: CongestionGame, a: np.ndarray, rng: np.random.Generator, name: str) -> dict:
    act = game.active & (a >= 0)
    P = game.pdr(a)
    U = game.utilities(a)
    crit = act & game.pop.critical
    tele = act & (game.pop.cls == 2)
    rs = simulate_radio(game, a, SIM_SECONDS, rng, mode="periodic")
    return dict(
        scenario=name, welfare=game.welfare(a), welfare_shifted=game.welfare_shifted(a),
        pdr_pkt=float((game.lam * P)[act].sum() / game.lam[act].sum()),   # analytic, weighted by packet rate (comparable to the radio simulation)
        w_pdr=float((game.w * P)[act].sum()),
        pdr=float(P[act].mean()), pdr_crit=float(P[crit].mean()) if crit.any() else np.nan,
        pdr_tele=float(P[tele].mean()) if tele.any() else np.nan,
        pdr_meas=rs.mean_pdr(act), pdr_crit_meas=rs.mean_pdr(crit) if crit.any() else np.nan,
        energy_per_rx_mJ=1e3 * rs.energy_per_received_packet_j(),
        jain_u=jain_index((U + game.p.c)[act]), jain_pdr=jain_index(P[act]),
        overload=game.capacity_overload(a), n_active=int(act.sum()), n_throttled=int(game.throttled.sum()),
    )


def run_instance(args: dict) -> list[dict]:
    n, seed, level, K = args["n"], args["seed"], args["level"], args.get("K", 3)
    weights = args.get("weights", (3.0, 2.0, 1.0))
    pop = build_population(n, seed=seed, radius_km=RADIUS, period_scale=SCALES[level], classes=class_set(weights))
    game = CongestionGame(pop, GameParams(n_channels=K))
    rng = np.random.default_rng(seed + 12345)
    t0 = time.time()
    a_self = game.selfish_profile(rng)
    starts = [a_self] + [game.random_profile(rng) for _ in range(3)]
    nes = [game.nash_dynamics(s, rng) for s in starts]
    ne_profiles = [r.profile for r in nes]
    nash_res = NashStrategy().allocate(game, np.random.default_rng(seed + 1), a0=a_self)
    cons = ConsensusStrategy(seed_graph=seed, **CONS)
    cons_res = cons.allocate(game, np.random.default_rng(seed + 2), a0=a_self) if args.get("consensus", True) else None
    opt = game.central_optimum(rng, restarts=3, seeds=ne_profiles)
    cand = [opt] + ne_profiles
    a_opt = cand[int(np.argmax([game.welfare(c) for c in cand]))]
    cen_dl = int(((a_opt != a_self) & game.active).sum())
    rep = efficiency(game, a_opt, ne_profiles)
    n_distinct = len({tuple(p.tolist()) for p in ne_profiles})
    wp_opt = float((game.w * game.pdr(a_opt))[game.active].sum())
    wp_ne = [float((game.w * game.pdr(p))[game.active].sum()) for p in ne_profiles]

    rows = []
    cost = {"selfish": dict(iterations=0, consensus_rounds=0, publishes=0, downlinks=0, converged=True, max_regret=float(game.regret(a_self).max())),
            "nash": dict(iterations=nash_res.iterations, consensus_rounds=0, publishes=nash_res.mqtt_publishes + nash_res.iterations * int(game.active.sum()),
                         downlinks=nash_res.downlinks, converged=nash_res.converged, max_regret=float(game.regret(nash_res.profile).max())),
            "centralized": dict(iterations=1, consensus_rounds=0, publishes=int(game.active.sum()), downlinks=cen_dl, converged=True,
                                max_regret=float(game.regret(a_opt).max()))}
    profiles = {"selfish": a_self, "nash": nash_res.profile, "centralized": a_opt}
    if cons_res is not None:
        cost["consensus"] = dict(iterations=cons_res.iterations, consensus_rounds=cons_res.consensus_rounds,
                                 publishes=cons_res.mqtt_publishes, downlinks=cons_res.downlinks, converged=cons_res.converged,
                                 max_regret=cons_res.extra["max_regret"])
        profiles["consensus"] = cons_res.profile
    base = dict(n=n, seed=seed, level=level, K=K, weights="/".join(f"{w:g}" for w in weights),
                poa=rep.poa, pos=rep.pos, gap=rep.additive_gap, w_opt=rep.w_opt, w_ne_worst=rep.w_ne_worst,
                w_ne_best=rep.w_ne_best, n_distinct_ne=n_distinct, ne_all_converged=all(r.converged for r in nes),
                poa_wpdr=wp_opt / min(wp_ne), n_ne=len(ne_profiles))
    for name, prof in profiles.items():
        row = dict(base); row.update(metrics(game, prof, np.random.default_rng(seed + 99), name)); row.update(cost[name])
        row["elapsed_s"] = time.time() - t0
        rows.append(row)
    return rows


def run_failure(args: dict) -> dict:
    import itertools
    n, seed, level = args["n"], args["seed"], args["level"]
    pop = build_population(n, seed=seed, radius_km=RADIUS, period_scale=SCALES[level])
    g0 = CongestionGame(pop, GameParams())
    rng = np.random.default_rng(seed + 7)
    ne0 = g0.nash_dynamics(g0.selfish_profile(rng), rng).profile
    out = dict(n=n, seed=seed, level=level, pdr_before=float(g0.pdr(ne0)[g0.active].mean()), active_before=int(g0.active.sum()))
    G = len(pop.gateways)
    cases = [(f"f1_{k}", (k,)) for k in range(G)] + [(f"f2_{a}{b}", (a, b)) for a, b in itertools.combinations(range(G), 2)]
    acc = {}
    for name, failed in cases:
        pop2 = pop
        for gw in failed:
            pop2 = pop2.with_gateway_failure(gw)
        g1 = CongestionGame(pop2, GameParams())
        a0 = g1.selfish_profile(rng)
        for i in np.flatnonzero(g1.active & (ne0 >= 0)):
            if g1.feas[i, ne0[i]]:
                a0[i] = ne0[i]
        nash = NashStrategy().allocate(g1, np.random.default_rng(seed + 3), a0=a0)
        cons = ConsensusStrategy(seed_graph=seed, **CONS).allocate(g1, np.random.default_rng(seed + 4), a0=a0)
        kind = name[:2]
        acc.setdefault(kind, []).append(dict(
            lost_coverage=int(g0.active.sum() - g1.active.sum()),
            sf_increase=float(np.mean((pop2.sf_min - pop.sf_min)[g1.active])) if g1.active.any() else np.nan,
            pdr_stale=float(g1.pdr(a0)[g1.active].mean()), pdr_nash=float(g1.pdr(nash.profile)[g1.active].mean()),
            pdr_cons=float(g1.pdr(cons.profile)[g1.active].mean()), nash_sweeps=nash.iterations, cons_iters=cons.iterations,
            cons_conv=float(cons.converged), nash_dl=nash.downlinks, cons_dl=cons.downlinks))
    for kind, lst in acc.items():
        for key in lst[0]:
            out[f"{kind}_{key}"] = float(np.nanmean([d[key] for d in lst]))
    return out


def run_consensus_rate(args: dict) -> dict:
    n, seed, degree = args["n"], args["seed"], args["degree"]
    graph = make_overlay(n, degree, seed=seed)
    rng = np.random.default_rng(seed)
    x0 = rng.random((n, 36))
    _, trace = AverageConsensus().run(x0, graph, 400)
    W = AverageConsensus().weights(graph)
    import scipy.sparse as sp, scipy.sparse.linalg as sla
    rows, cols, vals = [], [], []
    for i, row in W.items():
        for j, v in row.items():
            rows.append(i); cols.append(j); vals.append(v)
    M = sp.csr_matrix((vals, (rows, cols)), shape=(n, n)).toarray()
    ev = np.sort(np.abs(np.linalg.eigvalsh(M)))[::-1]
    return dict(n=n, seed=seed, degree=degree, lambda2=float(ev[1]),
                rounds_1e1=rounds_to_tolerance(trace, 1e-1 * trace[0]), rounds_1e3=rounds_to_tolerance(trace, 1e-3 * trace[0]),
                rounds_1e6=rounds_to_tolerance(trace, 1e-6 * trace[0]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "results"))
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 0))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    seeds = range(3 if a.quick else 10)
    ns = (100, 500, 1000)
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        # E1: density x level (4 scenarios)
        jobs = [dict(n=n, seed=s, level=lv) for lv in SCALES for n in (100, 250, 500, 750, 1000) for s in seeds]
        rows = [r for rs in ex.map(run_instance, jobs) for r in rs]
        pd.DataFrame(rows).to_csv(os.path.join(a.out, "e1_scenarios.csv"), index=False)
        print(f"E1 done {time.time()-t0:.0f}s", flush=True)
        # E2: consensus rate + gateway failure
        jobs = [dict(n=n, seed=s, degree=d) for n in (50, 100, 250, 500, 1000) for d in (2, 4, 8) for s in seeds]
        pd.DataFrame(list(ex.map(run_consensus_rate, jobs))).to_csv(os.path.join(a.out, "e2_consensus_rate.csv"), index=False)
        jobs = [dict(n=n, seed=s, level="stress") for n in ns for s in seeds]
        pd.DataFrame(list(ex.map(run_failure, jobs))).to_csv(os.path.join(a.out, "e2_gateway_failure.csv"), index=False)
        print(f"E2 done {time.time()-t0:.0f}s", flush=True)
        # E3: channels
        jobs = [dict(n=1000, seed=s, level="stress", K=K, consensus=False) for K in (1, 2, 3, 5, 8) for s in seeds]
        rows = [r for rs in ex.map(run_instance, jobs) for r in rs]
        pd.DataFrame(rows).to_csv(os.path.join(a.out, "e3_channels.csv"), index=False)
        print(f"E3 done {time.time()-t0:.0f}s", flush=True)
        # E4: criticality weights
        jobs = [dict(n=n, seed=s, level="stress", weights=w, consensus=False)
                for n in (500, 1000) for w in ((1.0, 1.0, 1.0), (3.0, 2.0, 1.0), (10.0, 3.0, 1.0)) for s in seeds]
        rows = [r for rs in ex.map(run_instance, jobs) for r in rs]
        pd.DataFrame(rows).to_csv(os.path.join(a.out, "e4_criticality.csv"), index=False)
        print(f"E4 done {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
