# Week 1 — Research Problem, Objectives, Hypotheses and Gap

Project: *Spectrum and Duty-Cycle Sharing in Dense LoRaWAN Networks: Utility-Based End Devices and Congestion Games* (Subject No. 22, MSID S3, Multi-Agent Systems applied to IoT).

---

## 1. Background the project relies on

**LoRaWAN communication model.** End devices (EDs) transmit uplinks directly to one or more gateways (star-of-stars). Gateways forward frames to a Network Server (NS), which routes application payloads to Application Servers. The MAC is ALOHA-like (no carrier sensing): an ED transmits when it has data, on a channel chosen from the regional channel plan, with a spreading factor (SF7..SF12). Downlinks are scarce: Class A devices only open two short receive windows after an uplink, and gateways are themselves duty-cycle limited [LoRaWAN 1.0.3].

**Why dense networks break.** Bor et al. show that with static parameters and a single sink, LoRa does not scale; scalability improves with dynamic parameter selection and/or multiple sinks [bor2016]. Higher SFs are more robust but occupy the channel much longer (time on air roughly doubles per SF step), so they raise both collision probability and energy per packet. Van den Abeele et al. compare SF assignment strategies in ns-3 and show that the allocation rule has a strong effect on packet delivery [vandenabeele2017].

**SF and channel allocation.** The pair (channel, SF) defines a quasi-independent "logical channel". Same-channel/same-SF overlaps collide (with possible capture of the stronger signal); different-SF overlaps are only *quasi*-orthogonal, and Croce et al. show that inter-SF collisions can still cause losses, mostly hurting high SFs [croce2018, croce2020]. EU868 offers few mandatory channels (3 default join channels plus operator-defined ones), so the strategy space is small and congestion is real.

**Time on air and duty cycle.** Time on air follows the Semtech AN1200.13 formula: `T_sym = 2^SF / BW`, `T_preamble = (n_pre + 4.25) T_sym`, plus a payload symbol count that depends on payload length, SF, coding rate, header and low-data-rate optimisation [semtechan1200]. As an example, a 12-byte payload at SF7/125 kHz lasts about 41 ms (an online calculator implementing the formula; the code in Week 3 recomputes this from the formula and is unit-tested against known values). In EU868, ETSI EN 300 220 restricts duty cycle per sub-band (e.g., 868.0-868.6 MHz: 1 %; 865-868 MHz: 1 %; 863-865 MHz: 0.1 %) [etsi300220]. The assignment's constraint `T_em / T_per <= 1 %` is therefore a *per-device, per-sub-band* simplification that we must state explicitly.

**Utility-based agents.** An agent maps percepts to the action maximising expected utility, `a* = argmax_a U(a)` [russell2020]. Here each ED has an utility `U_i = w_i * PDR_i(SF_i, ch_i) - c * E_i(SF_i)`.

**Congestion games, Nash equilibrium, potential games.** In a congestion game, each player picks a subset of resources and pays/gets a payoff depending on how many players use each resource. Rosenthal proved that every such game has a pure-strategy Nash equilibrium (PNE) through an exact potential function [rosenthal1973], and Monderer and Shapley generalised this to potential games, where best-response dynamics converge (finite improvement property) [monderer1996]. Caveat: Rosenthal's result requires *player-independent* resource payoffs. With player-specific weights (`w_i`) or player-specific airtimes, the game is a weighted/player-specific variant, for which existence of a PNE and of a potential must be proven, not assumed (Week 2).

**Price of anarchy.** Introduced by Koutsoupias and Papadimitriou as the ratio between the worst Nash equilibrium and the social optimum [koutsoupias1999, koutsoupias2009].

**Distributed consensus.** Consensus algorithms let agents agree on a shared quantity (here, channel loads) through local exchanges [olfati2007]; ADMM is a standard distributed optimisation tool [boyd2011].

**Fairness metric.** Jain's index `J = (sum x_i)^2 / (N sum x_i^2)`, in `[1/N, 1]` [jain1984].

---

## 2. Ambiguities and risks found in the assignment

| # | Ambiguity / risk | Why it matters | Our provisional resolution |
|---|---|---|---|
| A1 | **PoA convention.** The assignment defines `PoA = max_a sum U_i(a) / sum U_i(a_Nash)` (welfare maximisation, ratio >= 1). The master prompt says "worst Nash". The classic definition uses the *worst* NE. | Using "a" NE instead of the *worst* NE gives the price of *stability*, not anarchy. | Report both: PoA (worst found NE) and PoS (best NE), with explicit welfare-maximisation convention. |
| A2 | **Utility can be zero or negative** (`w*PDR - c*E`). A ratio of welfares is undefined or misleading when the denominator <= 0. | PoA could be negative or infinite. | Define a shifted non-negative welfare `W' = W + N*c*E_max` for the ratio, and always also report the additive gap `W_opt - W_NE`. |
| A3 | **Is it really a congestion game?** PDR depends on SF through airtime and on load through collisions; `w_i` is player-specific; energy cost is individual. | Exact potential existence is not guaranteed; may be only a player-specific singleton game. | Week 2: prove or refute (exact vs ordinal potential); fall back to bounded-rationality best response with finite-improvement check by simulation. |
| A4 | **Duty-cycle constraint is per device**, but ETSI limits per sub-band, and some LoRaWAN operators add fair-access policies (e.g., daily airtime caps). | Feasible strategy set differs by interpretation. | Use EU868 sub-band limits from the knowledge base; keep device fair-use cap as an optional extra constraint. |
| A5 | **Coupling constraint** `sum traffic_i <= capacity(ch, SF)`: capacity is not defined. | Needed to define feasible set and potential function. | Define capacity as the ALOHA throughput peak (`G = 1/2`, i.e., 18.4 % of channel airtime) or a target PDR threshold; document it. |
| A6 | **Who runs the agent?** A real LoRa ED does not speak MQTT. | Architecture realism. | EndDeviceAgent = software agent / digital twin of the device, running at the NS/edge, communicating through MQTT; the radio link is simulated. |
| A7 | **Downlink scarcity vs consensus.** Consensus needs many message rounds, but LoRaWAN downlinks are rare. | Convergence time must be counted in *downlink-limited* rounds. | Separate (a) fast agent-side consensus over MQTT among agents and (b) one downlink command per ED at the end; count both. |
| A8 | **Collision model fidelity.** Pure ALOHA ignores capture and inter-SF interference; the capture effect is real. | Credibility of results. | Baseline: ALOHA per (ch,SF) with capture threshold; optional inter-SF term from Croce et al. |
| A9 | **"Real Mosquitto broker" at 1000 agents.** | Message volume and CPU in a sandbox. | Aggregate: agents are processes/threads with one MQTT client each; scale tests may batch. To confirm with professor. |
| A10 | **Number of channels/SFs for the game.** EU868 default plan has 3 channels (+ optional); SF7..12. | Strategy space size = channels x 6. | Default 3 channels x 6 SFs = 18 strategies; sensitivity with 8 channels. |
| A11 | **Messages "critical" vs telemetry**: criticality enters only via `w_i`. | Priority may not be effective if `w_i` only scales PDR. | Add an explicit priority mechanism (weights plus reserved capacity), evaluated in RQ4. |

---

## 3. Research problem statement

In a dense LoRaWAN deployment, many battery-powered devices share few (channel, SF) resources under strict duty-cycle regulation. Selfish uncoordinated choices cause collisions and energy waste, whereas centralised optimisation needs global knowledge and downlinks that LoRaWAN cannot afford. **How much efficiency is lost when devices act as selfish utility-based agents, and can a lightweight distributed coordination protocol over MQTT recover most of the centralised optimum while respecting duty-cycle constraints and protecting critical traffic?**

## 4. Research objectives

- **O1.** Formalise the channel/SF selection problem as a (weighted/player-specific) congestion game with explicit duty-cycle and capacity constraints; analyse potential-game properties and Nash equilibria.
- **O2.** Build a reproducible multi-agent simulator (Python + real Mosquitto broker) with EndDevice, Gateway, NetworkServer and Application agents and a knowledge base for regulatory and priority parameters.
- **O3.** Compare four coordination scenarios: uncoordinated selfish, Nash (best-response), distributed consensus, centralised optimum.
- **O4.** Quantify the price of anarchy, fairness (Jain), PDR (global and critical), energy per delivered packet, and convergence cost (iterations, MQTT messages, downlinks).
- **O5.** Assess robustness (gateway failure, agent disconnection via MQTT Last Will) and scalability (100, 500, 1000 devices).

## 5. Research questions

Mandatory (from the assignment):

- **RQ1.** What is the utility gap between the Nash equilibrium (selfish agents) and the social optimum (price of anarchy) in this scenario?
- **RQ2.** How many iterations does the consensus need to converge given scarce downlinks, and what happens when a gateway fails?

Chosen optional questions (both, if time allows; minimum is one):

- **RQ3.** How does PDR evolve with density (100, 500, 1000 devices)?
- **RQ4.** Are critical messages (alarms) effectively prioritised over telemetry?

## 6. Hypotheses

- **H1.** Selfish best-response dynamics converge to a pure Nash equilibrium (finite improvement property holds or is empirically observed) and the PoA is > 1 but bounded, growing with density.
- **H2.** A distributed consensus on channel loads recovers a large part of the gap between Nash and centralised optimum at the cost of extra MQTT messages but only O(1) downlinks per device.
- **H3.** PDR decreases with density for all scenarios; coordinated scenarios degrade more slowly.
- **H4.** Making `w_i` large for alarms raises critical-message PDR, at a bounded cost for telemetry; without a reserved-capacity mechanism the effect saturates.
- **H5.** Losing a gateway reduces coverage and increases effective load per remaining gateway; consensus with LWT-based failure detection re-converges in a bounded number of rounds.

(These are hypotheses to be tested, not findings. Results will only be claimed from our own simulations in Weeks 3-4.)

## 7. Proposed scientific contribution

1. A **unified formulation** that couples utility-based agents, a regulatory knowledge base, a congestion game and a consensus protocol for LoRaWAN resource sharing, with explicit handling of the PoA convention and non-positive utilities.
2. A **reproducible MQTT-based multi-agent testbed** (topic tree, QoS, retained messages, LWT) in which the same agents run four interchangeable coordination strategies (Strategy pattern).
3. An **empirical comparison** of selfish, Nash, consensus and centralised allocations on PDR, energy, fairness, convergence cost, criticality and robustness.

## 8. Research gap

Existing LoRaWAN work covers scalability analysis and SF assignment heuristics [bor2016, vandenabeele2017, tiurlikova2018, hoeller2020], link-level collision/capture modelling [croce2018, croce2020, sorensen2019], and some game-theoretic formulations of SF and channel allocation, mostly in multi-operator settings or Bayesian games [fawaz2021, tolio2020]. In the sources we found, we did not see (to be confirmed in a full systematic search before claiming novelty) a work that simultaneously (i) integrates a regulatory **knowledge base** and application **criticality** into agent utilities, (ii) measures PoA and fairness against a centralised optimum, and (iii) executes the coordination over a **real publish/subscribe MQTT layer** with failure detection. This is the positioning we propose; the novelty claim must stay modest ("integration and empirical comparison") until validated.
