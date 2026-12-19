"""Utility function U_i = w_i * PDR_i - c * E_i (E_i normalised to (0, 1])."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class UtilityFunction:
    """Parameters come from the knowledge base (criticality w) and the study (c)."""

    w: float  # application criticality weight
    c: float  # energy price (utility units per unit of normalised energy)

    def __call__(self, pdr: float, energy_norm: float) -> float:
        return self.w * pdr - self.c * energy_norm

    def lower_bound(self) -> float:
        """U >= -c because PDR >= 0 and normalised energy <= 1."""
        return -self.c
