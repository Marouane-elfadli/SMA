import json

import jsonschema
import numpy as np
import pytest

from lorawan_ma.config import GameParams
from lorawan_ma.consensus import AverageConsensus, make_overlay, rounds_to_tolerance
from lorawan_ma.game import CongestionGame, efficiency, jain_index
from lorawan_ma.messages import Message
from lorawan_ma.radio import LinkBudget, UNREACHABLE, time_on_air
from lorawan_ma.scenario import build_population
from lorawan_ma.strategies import ConsensusStrategy, NashStrategy


# ------------------------------------------------------------------ radio
def test_time_on_air_reference_value():
    # SF7, 125 kHz, CR 4/5, 12-byte payload, explicit header, CRC: 41.2 ms (AN1200.13 formula)
    assert time_on_air(7, 12) == pytest.approx(0.041216, abs=1e-6)


def test_time_on_air_monotone_in_sf_and_payload():
    toas = [time_on_air(s, 20) for s in range(7, 13)]
    assert all(b > a for a, b in zip(toas, toas[1:]))
    assert time_on_air(9, 30) > time_on_air(9, 10)


def test_link_budget_ranges_are_ordered():
    lb = LinkBudget()
    ranges = [lb.max_range_km(s) for s in range(7, 13)]
    assert all(b > a for a, b in zip(ranges, ranges[1:]))
    assert lb.sf_min(0.1) == 7
    assert lb.sf_min(100.0) == UNREACHABLE


# ------------------------------------------------------------------ messages
def test_message_roundtrip_and_schema():
    m = Message(source="70b3d57ed0001234", valeur=1523.7, unite="m3", sf=9)
    back = Message.from_json(m.to_json())
    assert back.valeur == 1523.7 and back.sf == 9
    with pytest.raises(jsonschema.ValidationError):
        Message.from_json(json.dumps({"source": "x", "valeur": 1}))  # missing ts, unite
    with pytest.raises(jsonschema.ValidationError):
        Message.from_json(json.dumps({"ts": "2026-10-09T08:00:00Z", "source": "x", "valeur": 1, "unite": "", "sf": 3}))


# ------------------------------------------------------------------ game helpers
def small_game(n=6, K=1, mix=(0, 0, 1), seed=1, **gp):
    pop = build_population(n, seed=seed, mix=mix, radius_km=1.0)  # all devices reach SF7..12
    return CongestionGame(pop, GameParams(n_channels=K, **gp))


def test_utilities_bounded_below_and_pdr_in_unit_interval():
    g = small_game(40, K=3, mix=(0.1, 0.2, 0.7), seed=2)
    a = g.random_profile(np.random.default_rng(0))
    P = g.pdr(a)
    assert ((P >= 0) & (P <= 1 + 1e-12)).all()
    assert (g.utilities(a)[g.active] >= -g.p.c - 1e-12).all()
    assert g.welfare_shifted(a) >= 0


def test_exact_potential_homogeneous():
    """Unilateral deviations change utility exactly as the Rosenthal potential (homogeneous case)."""
    g = small_game(12, K=2, seed=3)
    assert g.is_homogeneous()
    rng = np.random.default_rng(1)
    for _ in range(200):
        a = g.random_profile(rng)
        i = int(rng.choice(np.flatnonzero(g.active)))
        b = a.copy()
        b[i] = int(rng.choice(np.flatnonzero(g.feas[i])))
        du = g.utilities(b)[i] - g.utilities(a)[i]
        dphi = g.potential_homogeneous(b) - g.potential_homogeneous(a)
        assert du == pytest.approx(dphi, abs=1e-10)


def test_nash_dynamics_converges_to_nash():
    g = small_game(30, K=2, mix=(0.1, 0.2, 0.7), seed=4)
    rng = np.random.default_rng(5)
    res = g.nash_dynamics(g.selfish_profile(rng), rng)
    assert res.converged and g.is_nash(res.profile)
    assert res.welfare_trace[-1] >= res.welfare_trace[0] - 1e-9


def test_central_optimum_matches_exact_on_tiny_instance():
    g = small_game(6, K=1, mix=(0.2, 0.3, 0.5), seed=7)
    rng = np.random.default_rng(0)
    a = g.central_optimum(rng, restarts=8)
    _, w_exact = g.exact_optimum()
    assert g.welfare(a) <= w_exact + 1e-9
    assert g.welfare(a) >= w_exact - 0.02 * abs(w_exact)


def test_poa_at_least_one_and_pos_below_poa():
    g = small_game(40, K=3, mix=(0.1, 0.2, 0.7), seed=8)
    rng = np.random.default_rng(2)
    nes = []
    for _ in range(4):
        nes.append(g.nash_dynamics(g.random_profile(rng), rng).profile)
    opt = g.central_optimum(rng, restarts=3, seeds=nes)
    rep = efficiency(g, opt, nes)
    assert rep.poa >= 1 - 1e-9 and rep.pos <= rep.poa + 1e-12
    assert rep.additive_gap >= -1e-9


def test_jain_bounds():
    assert jain_index(np.ones(10)) == pytest.approx(1.0)
    x = np.zeros(10); x[0] = 1.0
    assert jain_index(x) == pytest.approx(0.1)


# ------------------------------------------------------------------ consensus
def test_average_consensus_converges_to_mean():
    graph = make_overlay(60, degree=4, seed=0)
    rng = np.random.default_rng(0)
    x0 = rng.random((60, 5))
    x, trace = AverageConsensus().run(x0, graph, 400)
    assert np.allclose(x, x0.mean(axis=0), atol=1e-6)
    assert rounds_to_tolerance(trace, 1e-3) < 400


def test_consensus_strategy_reaches_epsilon_nash():
    g = small_game(30, K=2, mix=(0.1, 0.2, 0.7), seed=9)
    rng = np.random.default_rng(3)
    res = ConsensusStrategy(rounds_per_iter=40, p_update=0.3).allocate(g, rng)
    assert res.converged
    assert res.extra["max_regret"] < 5e-2  # epsilon-Nash: estimate error is small once consensus has mixed


def test_gateway_failure_shrinks_coverage():
    pop = build_population(300, seed=1, radius_km=3.0)
    failed = pop.with_gateway_failure(0)
    assert (failed.sf_min >= pop.sf_min).all()
    assert (failed.sf_min > pop.sf_min).any()
