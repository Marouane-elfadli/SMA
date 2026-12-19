"""Negative-result check: dynamic (tracking) consensus variant."""
import os, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from lorawan_ma.config import GameParams
from lorawan_ma.game import CongestionGame
from lorawan_ma.scenario import build_population
from lorawan_ma.strategies import TrackingConsensusStrategy

def job(a):
    n, seed, p = a
    pop = build_population(n, seed=seed, radius_km=3.0, period_scale=0.1)
    g = CongestionGame(pop, GameParams()); rng = np.random.default_rng(seed + 12345)
    a0 = g.selfish_profile(rng); ne = g.nash_dynamics(a0, rng)
    r = TrackingConsensusStrategy(p_update=p, seed_graph=seed, degree=8).allocate(g, np.random.default_rng(seed + 2), a0=a0)
    return dict(n=n, seed=seed, p=p, converged=r.converged, rounds=r.iterations, publishes=r.mqtt_publishes,
                max_regret=r.extra["max_regret"], rel=(g.welfare(r.profile) - g.welfare(a0)) / (g.welfare(ne.profile) - g.welfare(a0)))

if __name__ == "__main__":
    jobs = [(n, s, p) for n in (100, 500, 1000) for s in range(3) for p in (0.02, 0.1)]
    with ProcessPoolExecutor(2) as ex:
        rows = list(ex.map(job, jobs))
    pd.DataFrame(rows).to_csv(os.path.join(os.path.dirname(__file__), "results", "e2_tracking_variant.csv"), index=False)
    print(pd.DataFrame(rows).groupby(["n", "p"]).mean().round(3))
