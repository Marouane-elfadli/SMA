import os

import pytest

from lorawan_ma.kb import KnowledgeBase
from lorawan_ma.scenario import default_gateways


@pytest.fixture(scope="module")
def kb():
    return KnowledgeBase(gateways=[tuple(g) for g in default_gateways(3)])


def test_duty_cycle_comes_from_subbands(kb):
    assert kb.duty_cycle_limit(0) == 0.01   # 868.1 MHz (sub-band M)
    assert kb.duty_cycle_limit(3) == 0.01   # 867.1 MHz (sub-band L)


def test_criticality_order_alarm_first(kb):
    assert kb.priority_order() == ["alarm", "alert", "telemetry"]
    assert kb.criticality("alarm") > kb.criticality("telemetry")


def test_capacity_and_sf_parameters(kb):
    assert kb.capacity(2, 9) == pytest.approx(0.5)
    assert kb.sensitivity_dbm(12) < kb.sensitivity_dbm(7)
    assert kb.max_range_km(12) > kb.max_range_km(7)


def test_allowed_actions_respect_duty_cycle(kb):
    # alert class, nominal period 120 s: SF12 airtime exceeds 1 % of the period, SF7 does not
    acts = kb.allowed_actions("alert", 7, 3)
    assert (0, 7) in acts and (0, 12) not in acts
    assert all(sf >= 9 for _, sf in kb.allowed_actions("alert", 9, 3))


def test_gateway_failure_changes_coverage(kb):
    before = kb.sf_min_at(2.5, 0.0)
    kb.set_gateway_status(0, False)
    after = kb.sf_min_at(2.5, 0.0)
    kb.set_gateway_status(0, True)
    assert before is not None and (after is None or after >= before)


def test_owl_and_prolog_export(kb, tmp_path):
    owl = tmp_path / "kb.owl"; pl = tmp_path / "kb.pl"
    kb.save(str(owl)); kb.export_prolog(str(pl))
    assert owl.stat().st_size > 1000
    text = pl.read_text()
    assert "duty_ok(" in text and "subband(m" in text
