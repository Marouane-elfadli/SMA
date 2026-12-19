"""Live validation over a real Mosquitto broker (Week 3/4).

Runs the four scenarios end to end through MQTT on a small cell (N devices), plus the
agent-crash case (Last Will), and compares the outcome with the offline reference.
Usage: PYTHONPATH=src python experiments/run_live_validation.py [--n 30] [--seeds 3]
"""
import argparse, os, shutil, socket, subprocess, sys, tempfile, time
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from lorawan_ma.config import GameParams
from lorawan_ma.game import CongestionGame
from lorawan_ma.kb import KnowledgeBase
from lorawan_ma.live import LiveRun
from lorawan_ma.scenario import build_population, default_gateways
from lorawan_ma.strategies import NashStrategy, ConsensusStrategy


def start_broker():
    exe = shutil.which("mosquitto")
    if exe is None:
        sys.exit("mosquitto not found: install it (apt install mosquitto) or start your own broker")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    conf = tempfile.NamedTemporaryFile("w", suffix=".conf", delete=False)
    conf.write(f"listener {port} 127.0.0.1\nallow_anonymous true\npersistence false\nmax_queued_messages 100000\n"); conf.close()
    p = subprocess.Popen([exe, "-c", conf.name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close(); break
        except OSError:
            time.sleep(0.1)
    return p, port


def one(port, n, seed, strategy, kill=None):
    pop = build_population(n, seed=seed, radius_km=2.0, period_scale=0.1)
    game = CongestionGame(pop, GameParams())
    kb = KnowledgeBase(gateways=[tuple(map(float, g)) for g in default_gateways(3)])
    init = game.selfish_profile(np.random.default_rng(seed))
    lr = LiveRun(game, kb, port, seed=seed)
    lr.setup(init, strategy, rounds_per_iter=30, p_update=0.3)
    try:
        res = lr.run(strategy, kill=kill, timeout=30.0)
    finally:
        lr.teardown()
    prof = res.result.profile
    return dict(n=n, seed=seed, strategy=strategy, crash=bool(kill), welfare_initial=game.welfare(init),
                welfare_final=game.welfare(prof), pdr_final=float(game.pdr(prof)[game.active & (prof >= 0)].mean()),
                max_regret=float(game.regret(np.where(prof >= 0, prof, init)).max()),
                iterations=res.result.iterations, converged=res.result.converged, publishes=res.total_publishes,
                downlinks=res.downlinks, states_confirmed=res.states_confirmed, restarts=res.restarts,
                removed=len(res.removed), duration_s=res.duration_s)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=30); ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "results", "live_validation.csv"))
    a = ap.parse_args()
    proc, port = start_broker()
    rows = []
    try:
        for seed in range(a.seeds):
            for st in ("selfish", "nash", "consensus", "centralized"):
                rows.append(one(port, a.n, seed, st)); print(rows[-1], flush=True)
            rows.append(one(port, a.n, seed, "consensus", kill={"iter": 1, "agent": 5})); print(rows[-1], flush=True)
    finally:
        proc.terminate()
    pd.DataFrame(rows).to_csv(a.out, index=False)
