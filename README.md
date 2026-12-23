# Spectrum and Duty-Cycle Sharing in Dense LoRaWAN Networks

[![CI](https://github.com/Marouane-elfadli/SMA/actions/workflows/ci.yml/badge.svg)](https://github.com/Marouane-elfadli/SMA/actions/workflows/ci.yml)

**Utility-Based End Devices and Congestion Games.** Subject No. 22, Master MSID S3, *Multi-Agent Systems applied to IoT*.
Amine Aheddare, Mohamed Wassim Haimoudi, Marouane El Fadli.

This repository contains the code, data and scripts behind our article (`paper_final/`). Every number quoted below comes from the article and can be regenerated from the CSV files in `experiments/results/`.

![Left: packets delivered by each of the seven mechanisms with 1000 devices under stress. Right: the same delivery ratio against the number of control messages](experiments/figures/f8_scenarios.png)

*1000 devices under stress. Left: share of packets delivered, for all traffic and for alarms. Right: what that costs in control messages.*

## 1. The problem

Take a city that deploys a few hundred LoRaWAN sensors: water meters, parking detectors, fire alarms. All of their traffic shares a handful of channels and six spreading factors, SF7 to SF12. LoRaWAN devices transmit without listening first, and a collision on the same channel and SF usually destroys both frames. EU rules also limit how long each device may be on the air: 1 % of the time in the sub-bands we use. As the network gets denser, packet delivery falls.

We give every end device its own decision. Each device is a utility-based agent that picks a (channel, SF) pair to maximise

```
U_i = w_i * PDR_i - c * e_i
```

where `w_i` is the criticality of its application (alarm 3, alert 2, telemetry 1), `e_i` its transmit energy normalised by the SF12 value, and `c = 0.2`. A device may only use pairs that respect its minimum SF (given the gateways it reaches) and the duty-cycle limit; both rules come from an OWL knowledge base. With 3 channels there are 18 resources, and the devices competing for them play a congestion game.

The work answers five questions:

| | Question |
|---|---|
| RQ1 | How much welfare is lost when devices act selfishly (price of anarchy)? |
| RQ2 | Can devices agree on the loads through a peer-to-peer consensus, how many rounds and messages does that take, and what happens when an agent or a gateway fails? |
| RQ3 | How does the packet delivery ratio (PDR) change from 100 to 1000 devices? |
| RQ4 | Are alarms actually served better than routine telemetry? |
| RQ5 | Can Q-learning agents or a Contract Net Protocol reach Nash-level performance with less communication than consensus? |

## 2. Main results

Stress load (all traffic periods divided by 10), 1000 devices, mean over 10 seeds:

| Mechanism | PDR | PDR alarms | Energy per received packet (mJ) | Jain index | Final downlinks | Control publishes |
|---|---|---|---|---|---|---|
| Selfish | 0.510 | 0.543 | 12.2 | 0.939 | 0 | 0 |
| Nash best response | 0.586 | 0.628 | 16.0 | 0.999 | 487 | 7,283 |
| Consensus | 0.586 | 0.629 | 16.1 | 0.999 | 427 | 17,865,809 |
| Centralised optimum | 0.550 | 0.749 | 16.2 | 0.976 | 753 | 1,000 |
| Q-learning | 0.580 | 0.609 | 16.8 | 0.988 | 565 | 7,200 |
| Double-Q | 0.573 | 0.610 | 17.0 | 0.981 | 560 | 7,200 |
| Contract Net (CNP) | 0.586 | 0.611 | 16.1 | 0.999 | 792 | 64,364 |

What we learned:

- **Coordination only pays under load.** At nominal load the selfish rule already delivers 0.933 of packets at N = 1000, against 0.949 for Nash. Under stress the selfish PDR falls from 0.936 at N = 100 to 0.510 at N = 1000, and Nash brings it back to 0.586.
- **Selfishness is cheap in ratio terms, not in absolute terms.** The measured price of anarchy is at most 1.035, but the absolute welfare gap grows with density and reaches 35.6 utility units at N = 1000. We search heuristically for both the worst equilibrium and the optimum, so the true price of anarchy may be higher.
- **The clearest gain is fairness.** Jain's index of per-device PDR goes from 0.939 to 0.999. The price is energy. Coordinated devices climb to larger SFs, which costs about 31 % more energy per received packet.
- **Consensus removes the central observer but floods the control plane.** It reaches the Nash PDR with 17.9 million MQTT publishes, because each move restarts the averaging. Nash with a global load view needs 7,283.
- **Contract Net matches Nash with far fewer messages.** With the admission level picked automatically, it reaches 0.586 using 64,364 messages (every trial of the grid counted). It does need more final downlinks than Nash (792 against 487), and alarms do slightly worse (0.611 against 0.628).
- **Q-learning works only under two conditions.** Agents must change resource asynchronously (10 % of them per epoch) and the knowledge base must mask forbidden actions. With both, they recover 80 to 95 % of the Nash welfare gain. Without the mask, welfare at N = 500 ends up below the selfish level. Double-Q gave no measurable gain over single Q, the learned profiles are not equilibria, and training costs about 5,200 resource changes at N = 1000. In a real network, every one of those changes is a downlink. At nominal load, learning is worse than doing nothing: PDR 0.924 against 0.933, and 26.1 mJ per received packet against 6.8.
- **Criticality weights help alarms, but only a little.** Weights 3/2/1 raise the alarm lead over telemetry from +2.9 to +5.0 points at N = 500, and 10/3/1 adds nothing more. Only the centralised optimum protects alarms strongly (0.749), at the cost of a lower overall PDR. More channels help most: Nash PDR goes from 0.196 with one channel to 0.822 with eight.

No mechanism wins everywhere. Which one to use comes down to the resource you can least afford to spend: downlink slots, control traffic, or a global view of the loads.

**Live runs over a real broker.** With 30 agents and 3 seeds, Nash and the centralised allocation converge every time (about 2,300 and 40 publishes). Consensus reaches an epsilon-Nash profile in every run but needs 38,835 publishes, and our strict stopping rule declared convergence in 2 runs out of 3. When one agent is killed mid-consensus, the broker publishes its Last Will and the survivors restart without it. A separate test runs the CNP live with 24 agents and gets the same allocation as the offline code.

## 3. How it works

### Coordination mechanisms

All mechanisms run inside the same agents; only the `Strategy` object changes.

| Mechanism | Who decides | What a device needs | Control messages | Code |
|---|---|---|---|---|
| Selfish | device | its own link | none | `strategies.py` |
| Nash | devices, one after another | exact loads from the network server | order of the number of moves | `strategies.py`, `game.py` |
| Consensus | devices, with peers | estimates exchanged on an overlay | order of N x rounds x iterations | `consensus.py`, `strategies.py` |
| Centralised | network server | nothing (server sees all devices) | N reports | `strategies.py` |
| Q-learning, Double-Q | devices, independently | success rate of each resource | one report per resource per epoch | `learning.py` |
| Contract Net | network server as manager, devices bid | call for proposals and its own utility | order of N per round | `cnp.py` |

Main settings: consensus uses Metropolis averaging on a Watts-Strogatz overlay of degree 8, 150 rounds per iteration and a move probability of 0.03. Q-learning runs 400 epochs (alpha 0.1, gamma 0.5, exploration decaying from 0.5 to 0.02). The CNP tries admission levels from 0.05 to 1 and the server applies whichever level gave the highest welfare.

### Agents, knowledge base and MQTT

`EndDeviceAgent`, `GatewayAgent`, `NetworkServerAgent` and `ApplicationAgent` all inherit from `UtilityAgent`, own an MQTT client and query the knowledge base. They talk only through a Mosquitto broker.

- **Knowledge base**: an Owlready2 ontology (checked with HermiT) with the EU868 sub-bands and duty-cycle limits, SF characteristics, the three application classes and resource capacities. It is also exported as Prolog rules.
- **QoS**: 0 for periodic telemetry, which the next sample replaces; 1 for alarms, commands, loads, consensus messages and liveness, whose loss would bias a decision or hide an alarm. QoS 2 is unnecessary because each command carries a cycle id and applying it twice changes nothing.
- **Retained messages** for loads, applied states, cycle control and agent status, so a device that joins late, or a server that restarts, reads the current value immediately.
- **Last Will** `offline` on `sma/agent/{id}/statut`: a crashed agent is detected and removed from the consensus.

Real LoRa hardware has no MQTT stack and can only hear the network right after it transmits. The end-device agents are therefore software twins running at the edge; once they agree, each device whose setting changed gets one downlink with its new (channel, SF). The full topic tree is in `docs/design/mqtt_spec.md`.

### Model assumptions

Devices are placed at random over a disc of 3 km radius, with three gateways set 1.2 km from the centre. Application mix: 10 % alarms, 20 % alerts, 70 % telemetry, with nominal periods of 300, 120 and 600 s. Collisions follow pure ALOHA per (channel, SF): different SFs are treated as orthogonal and there is no capture effect. Path loss is log-distance. Resource capacity is the ALOHA throughput peak, 0.5.

## 4. Requirements

- Python 3.10+, `pip install -r requirements.txt`
- Mosquitto broker in `PATH` (`sudo apt install mosquitto` / `brew install mosquitto` / Windows installer from mosquitto.org)
- Java only for the optional HermiT consistency check of the ontology (`python kb/build_kb.py`)
- PlantUML (jar) only to re-render the diagrams; LaTeX (`pdflatex`, `IEEEtran`) only to rebuild the article

A `Dockerfile` (Python 3.12 + Mosquitto) runs the test suite with no local setup.

## 5. Quick start

```bash
pip install -r requirements.txt
export PYTHONPATH=src                      # Windows PowerShell:  $env:PYTHONPATH="src"
python -m pytest tests -q                  # 41 tests; the MQTT tests start their own Mosquitto on free ports
```

The `Makefile` wraps the same steps: `make test`, `make live`, `make experiments`, `make figures`, `make paper`.

Start a broker yourself (optional, the scripts start their own):
```bash
mosquitto -c docs/design/mqtt/mosquitto.conf          # 127.0.0.1:1883, no authentication
# secured variant (TLS 8883 + passwords + ACL): docs/design/mqtt/mosquitto_secure.conf  (configuration only, not tested)
```

Run four strategies live over MQTT, plus the agent-crash case:
```bash
python experiments/run_live_validation.py --n 30 --seeds 3     # selfish / nash / consensus / centralized
pytest tests/test_live.py -k cnp                               # Contract Net live, 24 agents, compared with offline
```

## 6. Reproducing the article

All randomness is seeded. Run times are for two CPU cores; `--quick` gives a 3-seed pass.

```bash
python experiments/run_experiments.py            # E1-E4                         (~15-25 min)
python experiments/tune_consensus.py             # consensus parameter study     (~1-2 min)
python experiments/tracking_variant.py           # tracking consensus, negative  (~1 min)
python experiments/run_live_validation.py        # E5, live over Mosquitto
python experiments/run_experiments_learning.py   # E6-E8                         (~11 min)
python experiments/make_figures.py               # figures f1-f7 and results_summary.md
python experiments/make_tables_final.py          # LaTeX tables, merged CSV, figure f8
```

| Experiment | Script | CSV in `experiments/results/` | In the article |
|---|---|---|---|
| E1 four scenarios x five densities x two loads, PoA | `run_experiments.py` | `e1_scenarios.csv` | Figs. 5, 6, 10; Table VII |
| E2 consensus rate, gateway failure | `run_experiments.py` | `e2_consensus_rate.csv`, `e2_gateway_failure.csv` | Fig. 7; Table VIII |
| E2 consensus tuning | `tune_consensus.py` | `e2_consensus_tuning.csv` | Sec. VI-C |
| E2 tracking variant | `tracking_variant.py` | `e2_tracking_variant.csv` | Sec. VI-C |
| E3 number of channels | `run_experiments.py` | `e3_channels.csv` | Fig. 9 |
| E4 criticality weights | `run_experiments.py` | `e4_criticality.csv` | Fig. 8 |
| E5 live validation | `run_live_validation.py` | `live_validation.csv` | Table VI |
| E6 seven scenarios | `run_experiments_learning.py` | `e6_learning_cnp.csv`, `final_scenarios_merged.csv` | Tables IX, XIII; Fig. 12 |
| E7 Q-learning ablation | `run_experiments_learning.py` | `e7_dql_ablation.csv` | Tables X, XI |
| E8 CNP admission level | `run_experiments_learning.py` | `e8_cnp_phi.csv` | Table XII |

Tables IX to XIII are written as LaTeX by `make_tables_final.py`. The numbers in Tables VI to VIII come from `results_summary.md`, written by `make_figures.py`. Figures f1 to f8 are in `experiments/figures/`. In this snapshot the architecture figure (Fig. 2) and Figs. 11 and 13 to 16 (seven-scenario density plot, training curve, ablation chart, CNP admission-level plot, load map) have no generating script.

`docs/AUDIT_AND_CLAIMS.md` maps each claim of the article to its CSV and command.

## 7. Repository layout

| Path | Content |
|---|---|
| `src/lorawan_ma/radio.py` | time on air (Semtech AN1200.13), energy, link budget |
| `src/lorawan_ma/game.py` | congestion game: loads, PDR, utilities, best response, Nash dynamics, optimum, potential, PoA, Jain |
| `src/lorawan_ma/strategies.py` | Strategy pattern and registry: selfish, Nash, consensus (plus tracking variant), centralised; CNP and Q-learning loaded on demand |
| `src/lorawan_ma/consensus.py` | average consensus with Metropolis weights |
| `src/lorawan_ma/learning.py` | independent Q and Double-Q agents (asynchronous activation, KB action mask) |
| `src/lorawan_ma/cnp.py` | Contract Net Protocol (CFP, BID, AWARD, automatic admission level) |
| `src/lorawan_ma/agents.py`, `live.py` | agent classes and the live MQTT protocol |
| `src/lorawan_ma/mqtt_client.py`, `messages.py`, `topics.py` | paho wrapper (QoS, retained, Last Will), JSON-schema messages, topic tree |
| `src/lorawan_ma/kb.py` | knowledge base (Owlready2 ontology and rules), `.owl` and `.pl` export |
| `src/lorawan_ma/radio_sim.py` | packet-level time-domain ALOHA simulator |
| `kb/` | `lorawan_kb.owl`, `lorawan_rules.pl`, `build_kb.py` |
| `analysis/potential_check.py` | exhaustive check of the potential-game structure on small instances |
| `docs/week1/` | problem statement, questions to the professor, literature matrix |
| `docs/design/` | mathematical model, UML (PlantUML sources and images), MQTT spec and broker configs, knowledge base |
| `experiments/` | experiment scripts, CSV results, figures, `results_summary.md` |
| `paper_final/` | final article (LaTeX sources, bib, generated tables, PDF) |
| `paper/` | earlier 8-page version of the article |
| `slides/` | oral presentation |
| `tests/` | unit and integration tests (maths, radio, KB, learning, CNP, real-broker MQTT, agents, live protocol) |

## 8. Scope and limits

- **The radio is a model.** Pure ALOHA per (channel, SF), log-distance path loss, and neither capture nor interference between SFs. A packet-level simulation agrees with the analytic PDR to within about one point (0.584 against 0.586 for Nash at N = 1000 under stress), which checks the formula, not reality. There is no field measurement.
- **Live scale is small.** Over a real broker we ran 30 agents (24 for the CNP). Results up to 1000 devices come from the offline reference implementation of the same strategies. Q-learning was evaluated offline only.
- **Equilibrium existence is proved only in the homogeneous case** (exact potential, Rosenthal's construction). With different weights, a pure equilibrium was found in all 60 small instances tested, which is evidence, not proof.
- **The price of anarchy is a lower bound.**
- **Consensus is fragile.** Overlay degree, rounds, move probability and threshold must be tuned together, and the tracking variant never converged.
- **Regulatory values** (EU868 duty cycles) were taken from vendor summaries, not from ETSI EN 300 220 itself. The entries marked VERIFY in `docs/design/knowledge_base.md` need checking against the standard before anyone deploys this.
- **Security** (TLS, passwords, per-topic ACL) is provided as broker configuration but was not exercised. We did not simulate devices that cheat or ignore the protocol.

## Licence

MIT (see `LICENSE`).
