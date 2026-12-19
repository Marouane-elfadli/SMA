# Mathematical model (Week 2)

Everything here is implemented in `src/lorawan_ma/` (`radio.py`, `game.py`, `consensus.py`, `strategies.py`) and checked by `tests/` and `analysis/potential_check.py`. Assumptions are numbered **A1-A9** and each one is reported again in the paper's limitations.

## 1. Setting and assumptions

- **A1 Single logical cell.** Collisions happen per resource `r = (k, s)` (channel `k`, SF `s`) over the whole city. Gateways determine *coverage* (which SF a device needs) but not separate collision domains. Reason: the assignment states collisions occur when sensors share channel and SF.
- **A2 Pure ALOHA with Poisson arrivals.** Real sensors are periodic with random phase; Poisson is an approximation (validated against a packet-level simulation in Week 3/4).
- **A3 Quasi-orthogonal SFs treated as orthogonal by default.** Inter-SF interference and capture are absent in the baseline; `kappa` (capture mitigation) is a parameter; inter-SF interference is left as an extension (Croce et al. show it matters for high SFs).
- **A4 Fixed 125 kHz, CR 4/5, explicit header, CRC, 8-symbol preamble.** Time on air follows Semtech AN1200.13.
- **A5 Link budget is deterministic**: log-distance path loss with `PL(d) = 130 dB + 30 log10(d/1 km)`, 14 dBm transmit power, SX127x-class sensitivities (-123...-137 dBm). These are study assumptions, not measurements.
- **A6 Three application classes** (alarm, alert, telemetry) with weights 3, 2, 1, payloads 12/16/20 bytes and nominal periods 300/120/600 s, scaled by `period_scale` (stress tests use 0.1).
- **A7 Energy** is transmit energy only, normalised by the SF12 energy of the same payload.
- **A8 Duty cycle** `ToA(s)/T_i <= delta(k)` per device, with `delta(k)` taken from the ETSI sub-band of channel `k` (1 % in the default plan). A device that cannot satisfy it even at its minimum SF is *throttled*: its rate is reduced to `delta / ToA(sf_min)`.
- **A9 Capacity** is expressed as offered load `G_r <= 0.5` (the ALOHA throughput peak `1/(2e) ≈ 18.4 %` is reached at offered load 1/2).

## 2. Players, actions, constraints

- Players `i in {1..N}`. A device is *active* if it has at least one feasible action; otherwise it is out of range (utility 0, no load).
- Resources `R = K x 6`, resource index `r = 6k + (s - 7)`.
- Device parameters: weight `w_i`, rate `lambda_i = 1/T_i` (after throttling), airtime `tau_i(s) = ToA(s, L_i)`, load contribution `g_i(r) = lambda_i tau_i(s_r)`, minimum SF `sf_min_i` from the link budget and the **online** gateways.
- **Action set** `A_i = { r = (k, s) : s >= sf_min_i  and  g_i(r) <= delta(k) }`. Duty cycle and coverage are therefore *private* constraints.
- **Coupling constraint** `G_r(a) = sum_{j : a_j = r} g_j(r) <= Gamma` (capacity). When it is enforced, each player's feasible set depends on the others (generalised Nash equilibrium); in the default regime it is never binding (`capacity_overload` is reported as a metric).

## 3. Collision, PDR, energy, utility

Loads: `G_r = sum_{j on r} lambda_j tau_j`, `B_r = sum_{j on r} lambda_j`.

A packet of `i` on `r` is lost if another packet overlaps it in time. With Poisson arrivals and vulnerable window `tau_i + tau_j` for each interferer `j`:

```
PDR_i(a) = exp( -(1 - kappa) * sum_{j != i, a_j = a_i} lambda_j (tau_i + tau_j) )
         = exp( -(1 - kappa) * [ tau_i (B_r - lambda_i) + (G_r - g_i) ] ),   r = a_i
```

Energy `E_i(s) = V I_tx ToA_i(s)`; normalised `e_i(s) = ToA_i(s) / ToA_i(12) in (0, 1]`.

**Utility** `U_i(a) = w_i PDR_i(a) - c e_i(s_{a_i})`, with `c = 0.2`. Since `PDR >= 0` and `e <= 1`, `U_i >= -c`.

## 4. Social welfare and optimum

`W(a) = sum_i U_i(a)`. **Centralised optimum** `a^opt in argmax W(a)` subject to private and coupling constraints. The problem is combinatorial; we use multi-start coordinate ascent on `W` with a per-resource O(n_r) update, and validate the heuristic against brute force on tiny instances (`tests/test_core.py::test_central_optimum_matches_exact_on_tiny_instance`, within 2 %). The value found is a **lower bound of the true optimum**, so the estimated PoA is a lower bound of the true ratio.

## 5. Potential-game analysis

**Proposition 1 (exact potential, homogeneous case).** If all active devices share `(w, lambda, L)` (hence the same `tau(s)` and `e(s)`), the game is a congestion game with player-specific strategy sets and resource payoffs
`u_r(m) = w exp(-2 (1-kappa) lambda tau_r (m - 1)) - c e_r`, where `m` is the number of users of `r`. Then
`Phi(a) = sum_r sum_{m=1}^{n_r(a)} u_r(m)` is an exact potential.

*Proof.* In this case the interferer sum equals `(m-1)` times `2 lambda tau_r`, so the payoff of a user of `r` depends only on `m = n_r(a)`. If player `i` moves from `r` to `s`, only `n_r` and `n_s` change: `Phi(a') - Phi(a) = u_s(n_s + 1) - u_r(n_r) = U_i(a') - U_i(a)` (the terms `u_r(1..n_r - 1)` and `u_s(1..n_s)` cancel). Rosenthal (1973) gives the same conclusion for any congestion game. ∎

*Consequences.* A pure Nash equilibrium (PNE) exists; every sequence of strict unilateral improvements is finite (finite improvement property, FIP) since `Phi` strictly increases on a finite set; every local maximiser of `Phi` is a PNE. Verified numerically: the identity `Delta U_i = Delta Phi` holds to 1e-10 on random deviations (`test_exact_potential_homogeneous`).

**Proposition 2 (own-action terms).** Adding any term depending only on the player's own action (such as the energy cost) to the payoffs of an exact potential game keeps it an exact potential game, with the potential increased by the sum of those terms. (Used above: the energy cost is inside `u_r`.)

**Heterogeneous case (the realistic scenario).** With different weights, rates or payloads, the payoff of `i` on `r` is `w_i exp(-(1-kappa) [tau_i (B_r - lambda_i) + (G_r - g_i)]) - c e_i(s)`, where the exponent mixes the interferers' own rates and airtimes: a *player-specific, weighted* singleton game. Rosenthal's theorem does not apply. Exhaustive checks on random tiny instances (`analysis/potential_check.py`, results in `potential_check_results.json`; N = 4 or 5 players, 1 or 2 channels, 60 instances per family):

| Family | PNE exists | Improvement graph acyclic (FIP) | Exact potential (4-cycle test passes) |
|---|---|---|---|
| homogeneous | 60 / 60 | 60 / 60 | 60 / 60 |
| weights only differ | 60 / 60 | 60 / 60 | 2 / 60 |
| fully heterogeneous | 60 / 60 | 60 / 60 | 5 / 60 |

So the heterogeneous game is **not** an exact potential game in general, but on all tested instances it still has a PNE and no improvement cycle, which is what an *ordinal (generalised) potential* implies. This is **empirical evidence on tiny instances, not a proof**. Literature pointer to verify before citing: Milchtaich (1996) on congestion games with player-specific payoffs reports existence of pure equilibria for the unweighted singleton case. In the simulator, `NashResult.converged` and the number of sweeps are reported for every run so that any cycling would be visible.

## 6. Reaching a Nash equilibrium

- **Offline reference**: sequential best-response dynamics in random order; each player moves to `argmax_a U_i(a, a_{-i})` only if the gain exceeds `1e-9`; stops when a full sweep has no move. At stopping, `max_i regret_i = 0`, i.e. a PNE (`is_nash`).
- **Distributed (MQTT) version**: the NetworkServerAgent publishes exact loads; each agent updates with probability `p` per round (asynchronous activation). Simultaneous updates by all agents are avoided because they cause herding (everyone jumps to the currently emptiest resource). Fixed points are the same PNEs.
- Several PNEs may exist, so we start from `M` different initial profiles (selfish profile plus random profiles) and keep all equilibria reached.

## 7. Price of anarchy: convention, zero and negative utilities

The assignment writes `PoA = max_a sum U_i(a) / sum U_i(a_Nash)`; the classical definition (Koutsoupias-Papadimitriou) uses the **worst** equilibrium. We therefore define, with welfare maximisation and `a^opt` the best allocation found:

```
W'(a)        = W(a) + c * N_active            (>= 0 because U_i >= -c)
PoA          = W'(a^opt) / min_{a in NE} W'(a)       >= 1
PoS (stability) = W'(a^opt) / max_{a in NE} W'(a)    <= PoA
gap_additive = W(a^opt) - min_{a in NE} W(a)          (original utility units)
```

- The numerator and denominator are the same quantity `W'`, so the ratio is >= 1 and well defined even when `W` itself is zero or negative.
- The shift compresses the ratio (it adds the same constant to both terms); this is why the **additive gap** and the **weighted-PDR welfare** `sum_i w_i PDR_i` are also reported.
- `min over NE` is taken over the equilibria actually reached from `M` starts: it is a **lower bound of the true worst case** (finding the worst equilibrium is hard in general).

## 8. Distributed consensus

Overlay graph among the agents: connected small-world graph (Watts-Strogatz, degree 4, rewiring 0.1). Each agent `i` holds `x_i in R^{2R}` initialised to `N * (g_i(a_i) e_{a_i}, lambda_i e_{a_i})`, so that the network average is the load pair `(G, B)`. Metropolis weights `w_ij = 1/(1 + max(d_i, d_j))` make the mixing matrix `W` symmetric and doubly stochastic. After `k` rounds `|| x^k - mean ||_2 <= |lambda_2(W)|^k || x^0 - mean ||_2` (Olfati-Saber et al., 2007), so the rounds needed for tolerance `epsilon` are about `ln(1/epsilon)/ln(1/|lambda_2|)`.

One **outer iteration** = `M` consensus rounds, then each agent computes its best response against its own estimate (own contribution removed). A random subset (probability `p`) of the agents that want to change actually changes. Convergence = no agent wants to change given its estimate. The final profile is tested against the **exact** loads (`max_regret`, `is_nash`) to measure the damage done by estimation error. If `max_iters` is reached, the cycle ends with a `timeout` and the previous configuration is kept.

**Communication cost.** MQTT publishes per outer iteration = `N M` (estimates) + movers (choices). LoRa downlinks = number of devices whose final resource differs from the initial one; **only** these devices consume scarce downlink capacity, while the consensus itself runs between agents on the backhaul. Under LoRaWAN Class A a downlink can only be delivered after an uplink, so the reconfiguration latency of device `i` is at most `T_i`.

## 9. Metrics

- PDR global and for critical devices: `(1/N_act) sum PDR_i`, and the same over alarm devices.
- Energy per *received* packet: `(sum_i lambda_i E_i) / (sum_i lambda_i PDR_i)` (J per delivered packet).
- Iterations to convergence (outer iterations, consensus rounds, MQTT publishes, downlinks).
- PoA, PoS, additive gap, regret of the final profile.
- Jain index `J = (sum x_i)^2 / (N sum x_i^2)` with `x_i = U_i + c` (non-negative shifted utility) and, separately, with `x_i = PDR_i`.
- Capacity overload fraction and duty-cycle throttled fraction.

## 10. Known limits of the model

Poisson and single-cell assumptions (A1, A2); no capture or inter-SF interference in the baseline (A3); deterministic path loss without shadowing (A5); uniform capacity (A9); the worst equilibrium and the social optimum are estimated, not certified; the heterogeneous potential property is empirical.
