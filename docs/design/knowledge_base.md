# Knowledge base (Week 2)

Implementation: `src/lorawan_ma/kb.py` (Owlready2). Generated files: `kb/lorawan_kb.owl` (RDF/XML) and `kb/lorawan_rules.pl` (Prolog export); rebuild with `python kb/build_kb.py`. The HermiT reasoner bundled with Owlready2 reports the ontology as **consistent** (needs Java).

## Ontology

| Class | Data / object properties | Content |
|---|---|---|
| `SubBand` | `dutyCycleLimit`, `fMinMHz`, `fMaxMHz` | ETSI sub-bands K, L, M, N, P, Q with 0.1 %, 1 %, 1 %, 0.1 %, 10 %, 1 % |
| `Channel` | `frequencyMHz`, `channelIndex`, `inSubBand` | 3 default channels (868.1, 868.3, 868.5 MHz, sub-band M) plus 5 common extra channels (867.1-867.9 MHz, sub-band L) |
| `SpreadingFactor` | `sfValue`, `sensitivityDbm`, `maxRangeKm` | SF7-SF12 at 125 kHz; range derived from the link budget |
| `ApplicationClass` | `criticalityWeight`, `payloadBytes`, `periodSeconds`, `isCritical` | alarm (3), alert (2), telemetry (1) |
| `Resource` | `onChannel`, `withSF`, `capacityOfferedLoad` | one individual per (channel, SF): 48 resources, capacity 0.5 offered load |
| `Gateway` | `posXkm`, `posYkm`, `online` | positions and liveness (updated on failure) |

## How an agent queries it

`duty_cycle_limit(ch)`, `criticality(app)`, `app_params(app)`, `capacity(ch, sf)`, `sensitivity_dbm(sf)`, `sf_min_at(x, y)` (uses online gateways only), `allowed_actions(app, sf_min, K)` and `priority_order()`.

Rules (also in `lorawan_rules.pl`):

```
allowed(App, SFmin, Ch, SF) :- SF >= SFmin, ToA(App, SF) / Period(App) =< DutyLimit(Ch).
higher_priority(A, B)       :- criticality(A) > criticality(B).    % alarm before telemetry
```

Example: for the alert class (period 120 s), SF12 is **not** allowed (airtime above 1 % of the period) while SF7 is; this is asserted in `tests/test_kb.py`.

## Items to verify before submission (flagged VERIFY)

- Sub-band limits and edges (ETSI EN 300 220-2 and LoRaWAN Regional Parameters): K, L, M are confirmed by vendor summaries of EN 300 220-2 V3.2.1; N, P, Q values come from memory of the regional parameters and must be re-checked. The default experiments use only sub-bands L and M (1 %).
- Default and extra channel frequencies of EU868.
- Receiver sensitivities and transmit current (assumed typical values).
