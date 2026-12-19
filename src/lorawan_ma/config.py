"""Default parameters shared by the knowledge base, the game and the simulator.

Regulatory numbers (sub-bands, duty cycles, default channels) must be
re-checked against ETSI EN 300 220-2 and the LoRaWAN Regional Parameters
before final submission (flagged VERIFY in docs/design/knowledge_base.md).
Application-class parameters and link-budget values are ASSUMPTIONS of this
study (documented in docs/design/mathematical_model.md).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AppClass:
    name: str
    weight: float        # criticality w_i used in the utility
    payload_bytes: int   # application payload used for time on air
    period_s: float      # nominal reporting period T_i
    critical: bool


# Class order is the integer code used in Population.cls
APP_CLASSES: tuple[AppClass, ...] = (
    AppClass("alarm", 3.0, 12, 300.0, True),       # fire / intrusion alarm (+ supervision)
    AppClass("alert", 2.0, 16, 120.0, False),      # e.g. parking occupancy
    AppClass("telemetry", 1.0, 20, 600.0, False),  # e.g. water meters
)
APP_BY_NAME = {a.name: a for a in APP_CLASSES}
DEFAULT_MIX = (0.10, 0.20, 0.70)


@dataclass(frozen=True)
class SubBand:
    name: str
    f_min_mhz: float
    f_max_mhz: float
    duty_cycle: float  # fraction, e.g. 0.01 = 1 %


# EU868 sub-bands (VERIFY against ETSI EN 300 220-2 / LoRaWAN RP).
EU868_SUBBANDS: tuple[SubBand, ...] = (
    SubBand("K", 863.0, 865.0, 0.001),
    SubBand("L", 865.0, 868.0, 0.01),
    SubBand("M", 868.0, 868.6, 0.01),
    SubBand("N", 868.7, 869.2, 0.001),
    SubBand("P", 869.4, 869.65, 0.10),
    SubBand("Q", 869.7, 870.0, 0.01),
)

# (frequency MHz, sub-band) — 3 mandatory join channels + 5 common extra channels (VERIFY).
CHANNEL_PLAN_8: tuple[tuple[float, str], ...] = (
    (868.1, "M"), (868.3, "M"), (868.5, "M"),
    (867.1, "L"), (867.3, "L"), (867.5, "L"), (867.7, "L"), (867.9, "L"),
)


def channel_plan(k: int) -> tuple[tuple[float, str], ...]:
    if not 1 <= k <= len(CHANNEL_PLAN_8):
        raise ValueError("k must be in 1..8")
    return CHANNEL_PLAN_8[:k]


def subband_duty(name: str) -> float:
    for sb in EU868_SUBBANDS:
        if sb.name == name:
            return sb.duty_cycle
    raise KeyError(name)


@dataclass(frozen=True)
class GameParams:
    c: float = 0.2            # energy price in the utility
    kappa: float = 0.0        # capture mitigation of collisions (0 = pure ALOHA)
    cap_G: float = 0.5        # capacity per (channel, SF): offered load (ALOHA peak at G = 1/2)
    n_channels: int = 3
    enforce_capacity: bool = True
