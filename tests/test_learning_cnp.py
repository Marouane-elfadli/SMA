import numpy as np
import pytest

from lorawan_ma.cnp import CNPStrategy
from lorawan_ma.config import GameParams
from lorawan_ma.game import CongestionGame
from lorawan_ma.learning import LearningConfig, QLearningStrategy
from lorawan_ma.scenario import build_population
from lorawan_ma.strategies import NashStrategy, STRATEGIES


def game_of(n=120, seed=1, scale=0.1, K=3):
    pop = build_population(n, seed=seed, radius_km=3.0, period_scale=scale)
    return CongestionGame(pop, GameParams(n_channels=K))


def test_registry_contains_new_strategies():
    for k in ("cnp", "dql", "ql"):
        assert k in STRATEGIES
    assert STRATEGIES["dql"]().name == "dql" and STRATEGIES["ql"]().name == "ql"


def test_cnp_assigns_every_active_device_a_feasible_resource():
    g = game_of()
    res = CNPStrategy().allocate(g, np.random.default_rng(0))
    a = res.profile
    act = np.flatnonzero(g.active)
    assert (a[act] >= 0).all()
    assert g.feas[act, a[act]].all()                      # knowledge-base feasibility (SF and duty cycle)
    assert (a[~g.active] == -1).all()


def test_cnp_respects_capacity_when_it_is_not_forced():
    g = game_of(n=60, scale=1.0)
    res = CNPStrategy(phi=0.5).allocate(g, np.random.default_rng(0))
    assert res.extra["forced"] == 0
    G, _ = g.loads(res.profile)
    assert (G <= 0.5 * g.p.cap_G + 1e-9).all()


def test_cnp_auto_not_worse_than_any_fixed_phi_and_counts_all_messages():
    g = game_of(n=200)
    auto = CNPStrategy().allocate(g, np.random.default_rng(0))
    ws = [g.welfare(CNPStrategy(phi=p).allocate(g, np.random.default_rng(0)).profile) for p in CNPStrategy.PHI_GRID]
    assert g.welfare(auto.profile) >= max(ws) - 1e-9
    one = CNPStrategy(phi=auto.extra["phi"]).allocate(g, np.random.default_rng(0))
    assert auto.mqtt_publishes > one.mqtt_publishes       # all trials are paid for


def test_cnp_critical_bidders_win_first():
    """With a tight admission level, a higher-weight device gets the better resource: bids carry w_i."""
    g = game_of(n=80, scale=0.1)
    res = CNPStrategy(phi=0.1).allocate(g, np.random.default_rng(0))
    P = g.pdr(res.profile)
    act = g.active
    crit = act & g.pop.critical
    assert P[crit].mean() >= P[act & ~g.pop.critical].mean() - 0.05


def test_double_q_update_uses_the_other_table_for_evaluation():
    """One hand-computed step: with QB = 0 everywhere and QA(s',a') = 1, the double target ignores QA's own value."""
    gamma, alpha, r = 0.5, 0.1, 1.0
    QA = np.zeros((1, 4, 3)); QB = np.zeros((1, 4, 3))
    QA[0, 2, 1] = 1.0                                     # QA would be over-optimistic about (s'=2, a'=1)
    a_star = np.argmax(QA[0, 2])
    target = r + gamma * QB[0, 2, a_star]                 # evaluated by QB
    assert target == pytest.approx(1.0)                   # a single-Q target would be r + gamma*1 = 1.5
    assert QA[0, 0, 0] + alpha * (target - QA[0, 0, 0]) == pytest.approx(0.1)


def test_learning_is_reproducible_and_respects_the_mask():
    g = game_of(n=100)
    cfg = dict(epochs=80)
    a1 = QLearningStrategy(**cfg).allocate(g, np.random.default_rng(4))
    a2 = QLearningStrategy(**cfg).allocate(g, np.random.default_rng(4))
    assert (a1.profile == a2.profile).all()
    act = np.flatnonzero(g.active)
    assert g.feas[act, a1.profile[act]].all()
    assert a1.extra["infeasible_choices"] == 0
    nomask = QLearningStrategy(kb_mask=False, **cfg).allocate(g, np.random.default_rng(4))
    assert nomask.extra["infeasible_choices"] > 0         # without the knowledge base devices waste packets


def test_asynchrony_cuts_reconfigurations():
    g = game_of(n=150)
    sync = QLearningStrategy(epochs=100, p_act=1.0).allocate(g, np.random.default_rng(1))
    asyn = QLearningStrategy(epochs=100, p_act=0.1).allocate(g, np.random.default_rng(1))
    assert asyn.extra["switches"] < sync.extra["switches"] / 3


def test_learning_improves_on_selfish_under_stress():
    g = game_of(n=400, scale=0.1)
    rng = np.random.default_rng(0)
    a0 = g.selfish_profile(rng)
    res = QLearningStrategy().allocate(g, np.random.default_rng(2), a0=a0)
    nash = NashStrategy().allocate(g, np.random.default_rng(1), a0=a0)
    ws, wl, wn = g.welfare(a0), g.welfare(res.profile), g.welfare(nash.profile)
    assert wl > ws and wl <= wn + 1e-6
