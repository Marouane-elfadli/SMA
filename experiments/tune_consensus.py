"""Sensitivity of the distributed consensus scenario to (rounds per iteration M, activation probability p, epsilon)."""
import os, sys, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from lorawan_ma.config import GameParams
from lorawan_ma.game import CongestionGame
from lorawan_ma.scenario import build_population
from lorawan_ma.strategies import ConsensusStrategy

def job(a):
    n, seed, M, p, eps, deg = a
    pop = build_population(n, seed=seed, radius_km=3.0, period_scale=0.1)
    g = CongestionGame(pop, GameParams())
    rng = np.random.default_rng(seed + 12345)
    a0 = g.selfish_profile(rng)
    ne = g.nash_dynamics(a0, rng)
    r = ConsensusStrategy(rounds_per_iter=M, p_update=p, max_iters=60, seed_graph=seed, eps=eps, degree=deg).allocate(g, np.random.default_rng(seed + 2), a0=a0)
    return dict(n=n, seed=seed, M=M, p=p, eps=eps, degree=deg, converged=r.converged, iterations=r.iterations,
                publishes=r.mqtt_publishes, downlinks=r.downlinks, max_regret=r.extra["max_regret"],
                w_final=g.welfare(r.profile), w_nash=g.welfare(ne.profile), w_start=g.welfare(a0),
                pdr=float(g.pdr(r.profile)[g.active].mean()), pdr_nash=float(g.pdr(ne.profile)[g.active].mean()))

if __name__ == "__main__":
    jobs = [(n, s, M, p, e, 4) for n in (100, 500) for s in range(3) for M in (20, 60, 150) for p in (0.02, 0.05, 0.2) for e in (2e-3, 1e-2)]
    jobs += [(n, s, M, p, 1e-2, d) for n in (500, 1000) for s in range(2) for (d, M) in ((8, 150), (16, 100)) for p in (0.02, 0.05)]
    t = time.time()
    with ProcessPoolExecutor(2) as ex:
        rows = list(ex.map(job, jobs))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(os.path.dirname(__file__), "results", "e2_consensus_tuning.csv"), index=False)
    s = df.groupby(["n", "degree", "M", "p", "eps"]).agg(conv=("converged", "mean"), it=("iterations", "mean"), pub=("publishes", "mean"),
            dl=("downlinks", "mean"), regret=("max_regret", "mean"), gap_to_nash=("w_final", lambda x: 0)).reset_index()
    df["rel_to_nash"] = (df.w_final - df.w_start) / (df.w_nash - df.w_start)
    s = df.groupby(["n", "degree", "M", "p", "eps"]).agg(conv=("converged", "mean"), it=("iterations", "mean"), pub=("publishes", "mean"),
            dl=("downlinks", "mean"), regret=("max_regret", "mean"), gain_vs_nash=("rel_to_nash", "mean")).reset_index()
    pd.set_option("display.width", 200); pd.set_option("display.max_rows", 200)
    print(s.round(3).to_string(index=False)); print(f"{time.time()-t:.0f}s")
