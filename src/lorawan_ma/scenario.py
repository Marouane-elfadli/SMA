"""Synthetic city deployment: device positions, application classes, gateways."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Optional, Sequence

import numpy as np

from .config import APP_CLASSES, DEFAULT_MIX, AppClass
from .radio import LinkBudget, UNREACHABLE


def default_gateways(n_gw: int = 3, ring_km: float = 1.2) -> np.ndarray:
    """Gateways evenly spaced on a ring around the city centre."""
    if n_gw == 1:
        return np.zeros((1, 2))
    ang = 2 * np.pi * np.arange(n_gw) / n_gw
    return np.stack([ring_km * np.cos(ang), ring_km * np.sin(ang)], axis=1)


@dataclass(frozen=True)
class Population:
    pos: np.ndarray            # (N, 2) km
    cls: np.ndarray            # (N,) class index into `classes`
    gateways: np.ndarray       # (G, 2) km
    active_gw: np.ndarray      # (G,) bool
    sf_min: np.ndarray         # (N,) int, UNREACHABLE when out of range
    classes: tuple[AppClass, ...]
    link: LinkBudget
    period_scale: float = 1.0

    @property
    def n(self) -> int:
        return len(self.cls)

    @property
    def weight(self) -> np.ndarray:
        return np.array([c.weight for c in self.classes])[self.cls]

    @property
    def payload(self) -> np.ndarray:
        return np.array([c.payload_bytes for c in self.classes])[self.cls]

    @property
    def period(self) -> np.ndarray:
        return np.array([c.period_s for c in self.classes])[self.cls] * self.period_scale

    @property
    def critical(self) -> np.ndarray:
        return np.array([c.critical for c in self.classes])[self.cls]

    def with_gateway_failure(self, gw_index: int) -> "Population":
        active = self.active_gw.copy()
        active[gw_index] = False
        return replace(self, active_gw=active, sf_min=_sf_min(self.pos, self.gateways, active, self.link))


def _sf_min(pos: np.ndarray, gws: np.ndarray, active: np.ndarray, link: LinkBudget) -> np.ndarray:
    out = np.full(len(pos), UNREACHABLE, dtype=int)
    if not active.any():
        return out
    d = np.linalg.norm(pos[:, None, :] - gws[None, :, :], axis=2)  # (N, G)
    d[:, ~active] = np.inf
    dmin = d.min(axis=1)
    for i, di in enumerate(dmin):
        out[i] = link.sf_min(float(di)) if np.isfinite(di) else UNREACHABLE
    return out


def build_population(
    n: int,
    seed: int = 0,
    mix: Sequence[float] = DEFAULT_MIX,
    radius_km: float = 3.0,
    n_gateways: int = 3,
    link: Optional[LinkBudget] = None,
    period_scale: float = 1.0,
    classes: tuple[AppClass, ...] = APP_CLASSES,
) -> Population:
    """Uniform deployment in a disk; class labels drawn from `mix`."""
    rng = np.random.default_rng(seed)
    link = link or LinkBudget()
    r = radius_km * np.sqrt(rng.random(n))
    th = 2 * np.pi * rng.random(n)
    pos = np.stack([r * np.cos(th), r * np.sin(th)], axis=1)
    p = np.asarray(mix, dtype=float)
    cls = rng.choice(len(classes), size=n, p=p / p.sum())
    gws = default_gateways(n_gateways)
    active = np.ones(len(gws), dtype=bool)
    return Population(pos, cls, gws, active, _sf_min(pos, gws, active, link), classes, link, period_scale)
