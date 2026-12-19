"""Knowledge base (OWL ontology built with Owlready2) + a small rule layer.

The ontology stores: EU868 sub-bands and duty-cycle limits, channels, spreading
factors (sensitivity, range), application classes (criticality, payload,
period), resource capacities per (channel, SF) and gateway coverage/status.
Agents query it through the methods of `KnowledgeBase` (see docs/design/knowledge_base.md).
"""
from __future__ import annotations

import math
import os
import tempfile
from functools import lru_cache
from typing import Optional

from owlready2 import (DataProperty, FunctionalProperty, ObjectProperty, Thing, World, destroy_entity)

from .config import APP_CLASSES, CHANNEL_PLAN_8, EU868_SUBBANDS, GameParams
from .radio import LinkBudget, SENSITIVITY_DBM_125, SF_LIST, time_on_air

IRI = "http://msid.um5.ac.ma/ontologies/lorawan-kb.owl"


class KnowledgeBase:
    def __init__(self, params: GameParams | None = None, link: LinkBudget | None = None,
                 gateways: Optional[list[tuple[float, float]]] = None):
        self.params = params or GameParams()
        self.link = link or LinkBudget()
        self.world = World()
        self.onto = self.world.get_ontology(IRI)
        self._define_schema()
        self._populate(gateways or [])

    # ------------------------------------------------------------------ schema
    def _define_schema(self) -> None:
        with self.onto:
            class SubBand(Thing): pass
            class Channel(Thing): pass
            class SpreadingFactor(Thing): pass
            class ApplicationClass(Thing): pass
            class Resource(Thing): pass       # a (channel, SF) pair
            class Gateway(Thing): pass

            class dutyCycleLimit(DataProperty, FunctionalProperty):
                domain = [SubBand]; range = [float]
            class fMinMHz(DataProperty, FunctionalProperty):
                domain = [SubBand]; range = [float]
            class fMaxMHz(DataProperty, FunctionalProperty):
                domain = [SubBand]; range = [float]
            class frequencyMHz(DataProperty, FunctionalProperty):
                domain = [Channel]; range = [float]
            class channelIndex(DataProperty, FunctionalProperty):
                domain = [Channel]; range = [int]
            class inSubBand(ObjectProperty, FunctionalProperty):
                domain = [Channel]; range = [SubBand]
            class sfValue(DataProperty, FunctionalProperty):
                domain = [SpreadingFactor]; range = [int]
            class sensitivityDbm(DataProperty, FunctionalProperty):
                domain = [SpreadingFactor]; range = [float]
            class maxRangeKm(DataProperty, FunctionalProperty):
                domain = [SpreadingFactor]; range = [float]
            class criticalityWeight(DataProperty, FunctionalProperty):
                domain = [ApplicationClass]; range = [float]
            class payloadBytes(DataProperty, FunctionalProperty):
                domain = [ApplicationClass]; range = [int]
            class periodSeconds(DataProperty, FunctionalProperty):
                domain = [ApplicationClass]; range = [float]
            class isCritical(DataProperty, FunctionalProperty):
                domain = [ApplicationClass]; range = [bool]
            class onChannel(ObjectProperty, FunctionalProperty):
                domain = [Resource]; range = [Channel]
            class withSF(ObjectProperty, FunctionalProperty):
                domain = [Resource]; range = [SpreadingFactor]
            class capacityOfferedLoad(DataProperty, FunctionalProperty):
                domain = [Resource]; range = [float]
            class posXkm(DataProperty, FunctionalProperty):
                domain = [Gateway]; range = [float]
            class posYkm(DataProperty, FunctionalProperty):
                domain = [Gateway]; range = [float]
            class online(DataProperty, FunctionalProperty):
                domain = [Gateway]; range = [bool]

    def _populate(self, gateways: list[tuple[float, float]]) -> None:
        o = self.onto
        with o:
            for sb in EU868_SUBBANDS:
                ind = o.SubBand(f"band_{sb.name}")
                ind.dutyCycleLimit = sb.duty_cycle
                ind.fMinMHz, ind.fMaxMHz = sb.f_min_mhz, sb.f_max_mhz
            for k, (f, band) in enumerate(CHANNEL_PLAN_8):
                ch = o.Channel(f"ch{k}")
                ch.frequencyMHz = f
                ch.channelIndex = k
                ch.inSubBand = o[f"band_{band}"]
            for sf in SF_LIST:
                s = o.SpreadingFactor(f"SF{sf}")
                s.sfValue = sf
                s.sensitivityDbm = SENSITIVITY_DBM_125[sf]
                s.maxRangeKm = self.link.max_range_km(sf)
            for app in APP_CLASSES:
                a = o.ApplicationClass(f"app_{app.name}")
                a.criticalityWeight = app.weight
                a.payloadBytes = app.payload_bytes
                a.periodSeconds = app.period_s
                a.isCritical = app.critical
            for k in range(len(CHANNEL_PLAN_8)):
                for sf in SF_LIST:
                    r = o.Resource(f"res_c{k}_s{sf}")
                    r.onChannel = o[f"ch{k}"]
                    r.withSF = o[f"SF{sf}"]
                    r.capacityOfferedLoad = self.params.cap_G
            for g, (x, y) in enumerate(gateways):
                gw = o.Gateway(f"gw{g}")
                gw.posXkm, gw.posYkm, gw.online = float(x), float(y), True

    # ------------------------------------------------------------------ queries used by the agents
    def duty_cycle_limit(self, channel: int) -> float:
        return self.onto[f"ch{channel}"].inSubBand.dutyCycleLimit

    def frequency_mhz(self, channel: int) -> float:
        return self.onto[f"ch{channel}"].frequencyMHz

    def sensitivity_dbm(self, sf: int) -> float:
        return self.onto[f"SF{sf}"].sensitivityDbm

    def max_range_km(self, sf: int) -> float:
        return self.onto[f"SF{sf}"].maxRangeKm

    def app_params(self, app: str) -> dict:
        a = self.onto[f"app_{app}"]
        return {"w": a.criticalityWeight, "payload": a.payloadBytes, "period": a.periodSeconds, "critical": a.isCritical}

    def criticality(self, app: str) -> float:
        return self.onto[f"app_{app}"].criticalityWeight

    def capacity(self, channel: int, sf: int) -> float:
        return self.onto[f"res_c{channel}_s{sf}"].capacityOfferedLoad

    def set_gateway_status(self, gw: int, online: bool) -> None:
        self.onto[f"gw{gw}"].online = bool(online)

    def online_gateways(self) -> list[tuple[float, float]]:
        return [(g.posXkm, g.posYkm) for g in sorted(self.onto.Gateway.instances(), key=lambda g: g.name) if g.online]

    def sf_min_at(self, x_km: float, y_km: float) -> Optional[int]:
        """Smallest SF reaching an online gateway from (x, y), None if uncovered."""
        best = None
        for gx, gy in self.online_gateways():
            d = math.hypot(x_km - gx, y_km - gy)
            for sf in SF_LIST:
                if d <= self.max_range_km(sf):
                    best = sf if best is None else min(best, sf)
                    break
        return best

    # ------------------------------------------------------------------ rule layer
    def duty_cycle_ok(self, app: str, channel: int, sf: int, period_scale: float = 1.0) -> bool:
        p = self.app_params(app)
        toa = time_on_air(sf, p["payload"])
        return toa / (p["period"] * period_scale) <= self.duty_cycle_limit(channel) * (1 + 1e-9)

    def allowed_actions(self, app: str, sf_min: int, n_channels: int, period_scale: float = 1.0) -> list[tuple[int, int]]:
        """Rule: an action (channel, SF) is allowed iff SF >= sf_min and the duty cycle is respected."""
        return [(k, sf) for k in range(n_channels) for sf in SF_LIST
                if sf >= sf_min and self.duty_cycle_ok(app, k, sf, period_scale)]

    def priority_order(self) -> list[str]:
        apps = [(self.onto[f"app_{a.name}"].criticalityWeight, a.name) for a in APP_CLASSES]
        return [n for _, n in sorted(apps, reverse=True)]

    # ------------------------------------------------------------------ persistence / consistency
    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.onto.save(file=path, format="rdfxml")

    def export_prolog(self, path: str) -> None:
        """Documented rule file (.pl) equivalent to the OWL facts and rules above."""
        lines = [
            "% LoRaWAN-MAS knowledge base (Prolog export of the OWL ontology).",
            "% Regulatory values marked VERIFY in docs/design/knowledge_base.md.",
            "",
            "% subband(Name, FminMHz, FmaxMHz, DutyCycle).",
        ]
        for sb in EU868_SUBBANDS:
            lines.append(f"subband({sb.name.lower()}, {sb.f_min_mhz}, {sb.f_max_mhz}, {sb.duty_cycle}).")
        lines += ["", "% channel(Index, FrequencyMHz, SubBand)."]
        for k, (f, b) in enumerate(CHANNEL_PLAN_8):
            lines.append(f"channel({k}, {f}, {b.lower()}).")
        lines += ["", "% sf(Value, SensitivityDbm, MaxRangeKm)."]
        for sf in SF_LIST:
            lines.append(f"sf({sf}, {SENSITIVITY_DBM_125[sf]}, {self.link.max_range_km(sf):.4f}).")
        lines += ["", "% app(Class, Weight, PayloadBytes, PeriodSeconds, Critical)."]
        for a in APP_CLASSES:
            lines.append(f"app({a.name}, {a.weight}, {a.payload_bytes}, {a.period_s}, {str(a.critical).lower()}).")
        lines += [
            "", f"% capacity(Channel, SF, OfferedLoad): uniform {self.params.cap_G}.",
            f"capacity(_, _, {self.params.cap_G}).",
            "",
            "% Rules",
            "duty_limit(Ch, L) :- channel(Ch, _, B), subband(B, _, _, L).",
            "weight(App, W) :- app(App, W, _, _, _).",
            "higher_priority(A, B) :- app(A, WA, _, _, _), app(B, WB, _, _, _), WA > WB.",
            "% toa/3 (Semtech AN1200.13) is provided by the simulator; duty_ok uses it.",
            "duty_ok(App, Ch, SF, Toa) :- app(App, _, _, T, _), duty_limit(Ch, L), Toa / T =< L.",
            "allowed(App, SFmin, Ch, SF, Toa) :- sf(SF, _, _), SF >= SFmin, duty_ok(App, Ch, SF, Toa).",
        ]
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")

    def check_consistency(self) -> bool:
        """Run the HermiT reasoner bundled with Owlready2 (requires Java)."""
        from owlready2 import sync_reasoner_hermit, default_world
        with self.onto:
            sync_reasoner_hermit(self.world, infer_property_values=False)
        return not list(self.world.inconsistent_classes())
