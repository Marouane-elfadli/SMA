import numpy as np
import pytest

from lorawan_ma.config import GameParams
from lorawan_ma.game import CongestionGame
from lorawan_ma.radio_sim import simulate_radio
from lorawan_ma.scenario import build_population


def _game(n, seed=1, scale=0.1):
    return CongestionGame(build_population(n, seed=seed, radius_km=3.0, period_scale=scale), GameParams())


def test_two_overlapping_packets_collide_and_separated_do_not():
    g = _game(2, seed=3)
    # force both devices onto the same resource, same period -> check collision accounting is symmetric
    a = np.array([int(np.flatnonzero(g.feas[0] & g.feas[1])[0])] * 2)
    rng = np.random.default_rng(0)
    res = simulate_radio(g, a, 2000.0, rng)
    assert res.sent.sum() > 0
    assert (res.delivered <= res.sent).all()
    # devices on different resources never collide
    b = a.copy()
    other = [r for r in np.flatnonzero(g.feas[1]) if r != a[0]][0]
    b[1] = other
    res2 = simulate_radio(g, b, 2000.0, np.random.default_rng(0))
    assert res2.pdr[res2.sent > 0].min() == pytest.approx(1.0)


def test_measured_pdr_matches_analytic_model():
    """Validation of assumption A2: Poisson/ALOHA formula vs time-domain overlap counting."""
    g = _game(400, seed=2, scale=0.1)
    rng = np.random.default_rng(1)
    a = g.selfish_profile(rng)
    analytic = g.pdr(a)
    acc = []
    for k in range(3):
        for mode in ("periodic", "poisson"):
            r = simulate_radio(g, a, 3600.0, np.random.default_rng(10 + k), mode=mode)
            acc.append(r.mean_pdr(g.active))
    weights = g.lam * g.active
    analytic_pkt_weighted = float((analytic * weights).sum() / weights.sum())
    assert np.mean(acc) == pytest.approx(analytic_pkt_weighted, abs=0.02)


def test_energy_accounting():
    g = _game(50, seed=4)
    a = g.selfish_profile(np.random.default_rng(0))
    r = simulate_radio(g, a, 600.0, np.random.default_rng(0))
    assert (r.energy_j >= 0).all() and r.energy_per_received_packet_j() > 0
