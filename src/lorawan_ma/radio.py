"""Radio-level helpers: LoRa time on air, energy, path loss and coverage.

All formulas are documented in docs/design/mathematical_model.md.
Time on air follows the Semtech AN1200.13 formula.
Link-budget numbers (path loss, sensitivities) are *assumptions* of this
study, not measurements; they are exposed as parameters.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

SF_LIST = (7, 8, 9, 10, 11, 12)
N_SF = len(SF_LIST)

# Typical 125 kHz sensitivities of a SX127x-class receiver (dBm).
# ASSUMPTION: values to be re-checked against the transceiver datasheet.
SENSITIVITY_DBM_125 = {7: -123.0, 8: -126.0, 9: -129.0, 10: -132.0, 11: -134.5, 12: -137.0}

UNREACHABLE = 13  # sentinel "sf_min" for a device out of range of every gateway


def sf_index(sf: int) -> int:
    return sf - 7


def time_on_air(
    sf: int,
    payload_bytes: int,
    bw_hz: float = 125_000.0,
    cr: int = 1,
    n_preamble: int = 8,
    explicit_header: bool = True,
    crc: bool = True,
    ldro: bool | None = None,
) -> float:
    """Packet time on air in seconds (Semtech AN1200.13).

    cr is the coding-rate index (1 -> 4/5, ..., 4 -> 4/8).
    ldro (low data rate optimisation) defaults to on when T_sym > 16 ms.
    """
    t_sym = (2 ** sf) / bw_hz
    if ldro is None:
        ldro = t_sym > 0.016
    de = 1 if ldro else 0
    ih = 0 if explicit_header else 1
    num = 8 * payload_bytes - 4 * sf + 28 + 16 * (1 if crc else 0) - 20 * ih
    den = 4 * (sf - 2 * de)
    n_payload = 8 + max(math.ceil(num / den) * (cr + 4), 0)
    return (n_preamble + 4.25) * t_sym + n_payload * t_sym


def tx_energy_joule(toa_s: float, v_supply: float = 3.3, i_tx_a: float = 0.028) -> float:
    """Transmit energy. Supply and current are ASSUMED (typical 13 dBm RFO)."""
    return v_supply * i_tx_a * toa_s


@dataclass(frozen=True)
class LinkBudget:
    """Log-distance path loss with a fixed transmit power (assumed values)."""

    tx_power_dbm: float = 14.0
    pl_1km_db: float = 130.0
    gamma: float = 3.0
    margin_db: float = 0.0

    def path_loss_db(self, d_km: float) -> float:
        d = max(d_km, 1e-3)
        return self.pl_1km_db + 10.0 * self.gamma * math.log10(d)

    def sf_min(self, d_km: float) -> int:
        """Smallest SF whose sensitivity is met at distance d, else UNREACHABLE."""
        rx = self.tx_power_dbm - self.path_loss_db(d_km) - self.margin_db
        for sf in SF_LIST:
            if rx >= SENSITIVITY_DBM_125[sf]:
                return sf
        return UNREACHABLE

    def max_range_km(self, sf: int) -> float:
        pl_max = self.tx_power_dbm - self.margin_db - SENSITIVITY_DBM_125[sf]
        return 10 ** ((pl_max - self.pl_1km_db) / (10.0 * self.gamma))
