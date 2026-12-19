"""Numerical check of the game structure on tiny instances (exhaustive over strategy profiles).

For each random instance we build the full improvement graph and test:
  * exact potential (Monderer-Shapley 4-cycle condition, sampled),
  * existence of a pure Nash equilibrium (sink of the improvement graph),
  * finite improvement property (improvement graph acyclic).
Three families: homogeneous, weights-only heterogeneous, fully heterogeneous.
"""
import itertools, json, sys, os
import numpy as np
import networkx as nx

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from lorawan_ma.config import GameParams, AppClass
from lorawan_ma.game import CongestionGame
from lorawan_ma.scenario import build_population

FAMILIES = {
    "homogeneous": dict(mix=(0, 0, 1)),
    "weights_only": "weights_only",
    "heterogeneous": dict(mix=(0.3, 0.3, 0.4)),
}


def make_game(family, n, k, seed):
    if family == "weights_only":
        # same payload and period for everybody, different criticality weights
        classes = (AppClass("a", 3.0, 20, 60.0, True), AppClass("b", 2.0, 20, 60.0, False), AppClass("c", 1.0, 20, 60.0, False))
        pop = build_population(n, seed=seed, mix=(1/3, 1/3, 1/3), radius_km=1.2, classes=classes)
    else:
        pop = build_population(n, seed=seed, radius_km=1.2, period_scale=0.05, **FAMILIES[family])
    return CongestionGame(pop, GameParams(n_channels=k, enforce_capacity=False))


def analyse(game, rng, n_cycles=300):
    act = np.flatnonzero(game.active)
    lists = [np.flatnonzero(game.feas[i]) for i in act]
    profiles = list(itertools.product(*lists))
    index = {p: n for n, p in enumerate(profiles)}
    U = np.zeros((len(profiles), len(act)))
    a = np.full(game.N, -1, dtype=int)
    for n, p in enumerate(profiles):
        a[act] = p
        U[n] = game.utilities(a)[act]
    g = nx.DiGraph(); g.add_nodes_from(range(len(profiles)))
    for n, p in enumerate(profiles):
        for pos in range(len(act)):
            for r in lists[pos]:
                if r == p[pos]:
                    continue
                q = p[:pos] + (r,) + p[pos+1:]
                m = index[q]
                if U[m, pos] > U[n, pos] + 1e-12:
                    g.add_edge(n, m)
    n_pne = sum(1 for n in g.nodes if g.out_degree(n) == 0)
    fip = nx.is_directed_acyclic_graph(g)
    # sampled 4-cycle test for exact potential
    viol = 0; tested = 0
    for _ in range(n_cycles):
        if len(act) < 2: break
        i, j = rng.choice(len(act), 2, replace=False)
        p = [int(rng.choice(l)) for l in lists]
        xi, yj = int(rng.choice(lists[i])), int(rng.choice(lists[j]))
        def u(prof, pl):
            return U[index[tuple(prof)], pl]
        base = list(p)
        def prof(ai, aj):
            q = list(base); q[i] = ai; q[j] = aj; return q
        a0, b0 = base[i], base[j]
        s = (u(prof(xi, b0), i) - u(prof(a0, b0), i)) + (u(prof(xi, yj), j) - u(prof(xi, b0), j)) \
            + (u(prof(a0, yj), i) - u(prof(xi, yj), i)) + (u(prof(a0, b0), j) - u(prof(a0, yj), j))
        tested += 1
        viol += abs(s) > 1e-9
    return dict(n_profiles=len(profiles), pne=n_pne, fip=bool(fip), cycles_tested=tested, cycles_violating=int(viol))


def main(n_inst=60):
    rng = np.random.default_rng(0)
    out = {}
    for fam in FAMILIES:
        rows = []
        for s in range(n_inst):
            k, n = (1, 5) if s % 2 == 0 else (2, 4)
            game = make_game(fam, n, k, seed=1000 + s)
            if game.active.sum() < 2: continue
            rows.append(analyse(game, rng))
        n = len(rows)
        out[fam] = dict(
            instances=n,
            all_have_pne=all(r["pne"] > 0 for r in rows),
            share_fip=sum(r["fip"] for r in rows) / n,
            share_exact_potential=sum(r["cycles_violating"] == 0 for r in rows) / n,
            mean_violating_4cycles=float(np.mean([r["cycles_violating"] / max(r["cycles_tested"], 1) for r in rows])),
        )
        print(fam, out[fam], flush=True)
    path = os.path.join(os.path.dirname(__file__), "..", "docs", "design", "potential_check_results.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(out, open(path, "w"), indent=2)

if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 60)
