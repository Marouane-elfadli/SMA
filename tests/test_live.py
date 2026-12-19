import numpy as np
import pytest

from lorawan_ma.config import GameParams
from lorawan_ma.game import CongestionGame
from lorawan_ma.kb import KnowledgeBase
from lorawan_ma.live import LiveRun
from lorawan_ma.scenario import build_population, default_gateways


def make(n=24, seed=3):
    pop = build_population(n, seed=seed, radius_km=2.0, period_scale=0.1)
    game = CongestionGame(pop, GameParams())
    kb = KnowledgeBase(gateways=[tuple(map(float, g)) for g in default_gateways(3)])
    return game, kb


def run_live(broker, strategy, kill=None, n=24):
    game, kb = make(n)
    init = game.selfish_profile(np.random.default_rng(0))
    lr = LiveRun(game, kb, broker, seed=1)
    lr.setup(init, strategy, rounds_per_iter=30, p_update=0.3)
    try:
        res = lr.run(strategy, kill=kill, timeout=15.0)
        data = lr.data_phase(20)
    finally:
        lr.teardown()
    return game, init, res, data


def test_live_nash_reaches_nash_and_applies_downlinks(broker):
    game, init, res, data = run_live(broker, "nash")
    assert res.result.converged
    assert game.is_nash(res.result.profile)
    assert res.states_confirmed == res.downlinks
    # applied configuration equals the decided profile
    players = np.flatnonzero(game.active)
    assert (res.final_state == res.result.profile[players]).all()
    assert game.welfare(res.result.profile) >= game.welfare(init) - 1e-9
    assert sum(v["up"] + v["alarm"] for v in data.values()) > 0   # data plane through the broker


def test_live_consensus_converges_close_to_nash(broker):
    game, init, res, data = run_live(broker, "consensus")
    assert res.result.converged
    reg = game.regret(res.result.profile)
    assert reg.max() < 5e-2
    assert res.states_confirmed == res.downlinks


def test_live_centralized_beats_selfish(broker):
    game, init, res, _ = run_live(broker, "centralized")
    assert game.welfare(res.result.profile) >= game.welfare(init) - 1e-9
    assert res.states_confirmed == res.downlinks


def test_live_consensus_survives_agent_crash(broker):
    game, init, res, _ = run_live(broker, "consensus", kill={"iter": 1, "agent": 5})
    assert res.removed == [5]
    assert res.restarts >= 1
    assert res.result.converged
    assert res.result.profile[np.flatnonzero(game.active)[5]] == -1   # crashed agent no longer transmits


def test_two_consecutive_runs_on_same_broker_do_not_interfere(broker):
    """Retained messages of run 1 (loads, offline statuses, cycle) must not leak into run 2."""
    for strategy in ("nash", "nash"):
        game, init, res, _ = run_live(broker, strategy)
        assert res.result.converged and game.is_nash(res.result.profile)


def test_live_cnp_matches_offline_protocol(broker):
    """The Contract Net Protocol executed over MQTT produces the same awards as the offline reference."""
    from lorawan_ma.cnp import CNPStrategy
    game, init, res, data = run_live(broker, "cnp", n=24)
    assert res.result.converged
    off = CNPStrategy(phi=0.2)._run(game, init, 0.2)
    live_prof = res.result.profile
    assert (live_prof[game.active] == off.profile[game.active]).all()
    assert res.states_confirmed == res.downlinks
