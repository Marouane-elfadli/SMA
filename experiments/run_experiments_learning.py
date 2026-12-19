"""E6-E8: learning and Contract-Net scenarios (final version).

E6  seven scenarios (selfish, Nash, centralised reference, Q-Learning, Double Q-Learning, CNP) x density x load x 10 seeds
E7  ablation of the Double Q-Learning agent (double vs single, knowledge-base action mask, state, epochs)
E8  CNP admission level phi (fixed grid vs automatic)
Usage: PYTHONPATH=src python experiments/run_experiments_learning.py [--quick]
"""
from __future__ import annotations

import argparse, os, sys, time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))
from run_experiments import RADIUS, SCALES, class_set, metrics            # noqa: E402
from lorawan_ma.cnp import CNPStrategy                                      # noqa: E402
from lorawan_ma.config import GameParams                                    # noqa: E402
from lorawan_ma.game import CongestionGame, efficiency                      # noqa: E402
from lorawan_ma.learning import LearningConfig, QLearningStrategy           # noqa: E402
from lorawan_ma.scenario import build_population                            # noqa: E402
from lorawan_ma.strategies import NashStrategy                              # noqa: E402


def _game(n, seed, level, K=3):
    pop = build_population(n, seed=seed, radius_km=RADIUS, period_scale=SCALES[level], classes=class_set((3.0, 2.0, 1.0)))
    return CongestionGame(pop, GameParams(n_channels=K))


def _row(game, name, prof, res, seed, w_opt_shift, base):
    row = dict(base)
    row.update(metrics(game, prof, np.random.default_rng(seed + 99), name))
    ws = game.welfare_shifted(prof)
    row["eff_ratio"] = w_opt_shift / ws                      # >= 1 when below the heuristic optimum
    reg = game.regret(prof)
    row["max_regret"] = float(reg.max()); row["mean_regret"] = float(reg[game.active].mean())
    row["frac_regret_gt_0.01"] = float((reg[game.active] > 0.01).mean())
    if res is not None:
        row.update(iterations=res.iterations, publishes=res.mqtt_publishes, downlinks=res.downlinks,
                   switches=res.extra.get("switches", 0), phi=res.extra.get("phi", np.nan), forced=res.extra.get("forced", np.nan))
    return row


def run_e6(args):
    n, seed, level = args["n"], args["seed"], args["level"]
    game = _game(n, seed, level)
    rng = np.random.default_rng(seed + 12345)
    a_self = game.selfish_profile(rng)                       # same start as E1
    starts = [a_self] + [game.random_profile(rng) for _ in range(3)]
    nes = [game.nash_dynamics(s, rng).profile for s in starts]
    opt = game.central_optimum(rng, restarts=3, seeds=nes)
    cand = [opt] + nes
    a_opt = cand[int(np.argmax([game.welfare(c) for c in cand]))]
    w_opt = game.welfare_shifted(a_opt)
    base = dict(n=n, seed=seed, level=level)
    nash = NashStrategy().allocate(game, np.random.default_rng(seed + 1), a0=a_self)
    rows = [_row(game, "selfish", a_self, None, seed, w_opt, base),
            _row(game, "nash", nash.profile, nash, seed, w_opt, base),
            _row(game, "centralized", a_opt, None, seed, w_opt, base)]
    t = time.time()
    r = QLearningStrategy(double=False).allocate(game, np.random.default_rng(seed + 5), a0=a_self); rows.append(_row(game, "ql", r.profile, r, seed, w_opt, base)); rows[-1]["elapsed_s"] = time.time() - t
    t = time.time()
    r = QLearningStrategy(double=True).allocate(game, np.random.default_rng(seed + 6), a0=a_self); rows.append(_row(game, "dql", r.profile, r, seed, w_opt, base)); rows[-1]["elapsed_s"] = time.time() - t
    t = time.time()
    r = CNPStrategy().allocate(game, np.random.default_rng(seed + 7), a0=a_self); rows.append(_row(game, "cnp", r.profile, r, seed, w_opt, base)); rows[-1]["elapsed_s"] = time.time() - t
    return rows


ABL = {
    "dql (default)": dict(),
    "synchronous (p_act=1)": dict(p_act=1.0),
    "p_act=0.05": dict(p_act=0.05),
    "p_act=0.2": dict(p_act=0.2),
    "single Q": dict(double=False),
    "no KB mask": dict(kb_mask=False),
    "state success+load": dict(state_mode="success+load"),
    "epochs 200": dict(epochs=200),
    "epochs 800": dict(epochs=800),
    "alpha decay": dict(alpha_decay=0.99),
    "gamma 0.9": dict(gamma=0.9),
}


def run_e7(args):
    n, seed = args["n"], args["seed"]
    game = _game(n, seed, "stress")
    a_self = game.selfish_profile(np.random.default_rng(seed + 12345))
    nash = NashStrategy().allocate(game, np.random.default_rng(seed + 1), a0=a_self)
    rows = []
    for name, kw in ABL.items():
        r = QLearningStrategy(**kw).allocate(game, np.random.default_rng(seed + 6), a0=a_self)
        P = game.pdr(r.profile); act = game.active
        rows.append(dict(n=n, seed=seed, variant=name, welfare=game.welfare(r.profile), welfare_nash=game.welfare(nash.profile),
                         welfare_selfish=game.welfare(a_self),
                         pdr_pkt=float((game.lam * P)[act].sum() / game.lam[act].sum()),
                         max_regret=r.extra["max_regret"], switches=r.extra["switches"], infeasible=r.extra["infeasible_choices"]))
    return rows


def run_e8(args):
    n, seed, level = args["n"], args["seed"], args["level"]
    game = _game(n, seed, level)
    a_self = game.selfish_profile(np.random.default_rng(seed + 12345))
    nash = NashStrategy().allocate(game, np.random.default_rng(seed + 1), a0=a_self)
    rows = []
    for phi in list(CNPStrategy.PHI_GRID) + ["auto"]:
        r = CNPStrategy(phi=phi).allocate(game, np.random.default_rng(seed + 7), a0=a_self)
        rows.append(dict(n=n, seed=seed, level=level, phi=str(phi), chosen_phi=r.extra.get("phi"), welfare=game.welfare(r.profile),
                         welfare_nash=game.welfare(nash.profile), rounds=r.iterations, msgs=r.mqtt_publishes, forced=r.extra["forced"]))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "results"))
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    a = ap.parse_args()
    seeds = range(3 if a.quick else 10)
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        jobs = [dict(n=n, seed=s, level=lv) for lv in SCALES for n in (100, 250, 500, 750, 1000) for s in seeds]
        pd.DataFrame([r for rs in ex.map(run_e6, jobs) for r in rs]).to_csv(os.path.join(a.out, "e6_learning_cnp.csv"), index=False)
        print(f"E6 done {time.time()-t0:.0f}s", flush=True)
        jobs = [dict(n=n, seed=s) for n in (500, 1000) for s in seeds]
        pd.DataFrame([r for rs in ex.map(run_e7, jobs) for r in rs]).to_csv(os.path.join(a.out, "e7_dql_ablation.csv"), index=False)
        print(f"E7 done {time.time()-t0:.0f}s", flush=True)
        jobs = [dict(n=n, seed=s, level=lv) for n in (100, 500, 1000) for lv in SCALES for s in seeds]
        pd.DataFrame([r for rs in ex.map(run_e8, jobs) for r in rs]).to_csv(os.path.join(a.out, "e8_cnp_phi.csv"), index=False)
        print(f"E8 done {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
