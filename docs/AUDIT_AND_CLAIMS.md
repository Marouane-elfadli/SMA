# Audit, claim-to-evidence table and reviewer FAQ (LoRaWAN project, scope: this project only)

## Stage 0 - Intake
Project: utility-based LoRaWAN agents, congestion game, 7 coordination mechanisms over real MQTT. Target: Master MSID course article (IEEE format, deadline 21 Dec 2026). Assumptions: no new dependencies; English article; no external publication. [DECISION NEEDED] licence (MIT proposed); [DECISION NEEDED] whether to re-run the literature search on IEEE Xplore/Scopus.

## Stage 1 - Self-audit (honest, 0-10)
| Dimension | Score | Evidence | Biggest risk |
|---|---|---|---|
| Novelty | 6 | comparison of 7 mechanisms on one model; async KB-masked Q-learning; CNP w/ auto admission | each ingredient known; claim limited to the studies read |
| Related work | 7 | 12 studies, comparison table, gap | web index, not Scopus; some preprints |
| Methodology | 7 | model, potential analysis, PoA convention | PNE proved only homogeneous; PoA lower bound |
| Experiments | 7 | 10 seeds, CIs, ablation, negative results | simulated radio, no real testbed |
| Reproducibility | 8 | scripts + CSV -> tables, 41 tests, Docker, CI | ETSI values from vendor summaries |
| Learning rigour | 5 | tabular Q only | no DQN/MARL baseline, regret high |
| Repo hygiene | 7 | README, LICENSE, CI, Docker, CHANGELOG | CI not yet run on GitHub |

## Stage 3 - Roadmap
P0: verify bib entries and ETSI values manually; per-member git history. P1: run a literature search on IEEE Xplore/Scopus; real-testbed or at least ns-3 cross-check. P2: DQN/MAPPO baselines, capture effect, gossip estimation.

## Stage 7 - Claim -> Evidence -> Command
| Claim (article) | Evidence | Command |
|---|---|---|
| PoA <= 1.035 (stress) | results/e1_scenarios.csv | `python experiments/run_experiments.py` |
| Nash/consensus PDR 0.586 vs selfish 0.510 (N=1000) | results/final_scenarios_merged.csv | `python experiments/make_tables_final.py` |
| Consensus 17.9 M publishes | e1_scenarios.csv | run_experiments.py |
| CNP 64,364 msgs, PDR 0.586 | e6_learning_cnp.csv | `python experiments/run_experiments_learning.py` |
| Q-learning recovers 0.80-0.95 of Nash gain; Double-Q no gain; no mask hurts | e7_dql_ablation.csv | same |
| CNP phi sweep | e8_cnp_phi.csv | same |
| Live CNP == offline | tests/test_live.py | `pytest tests/test_live.py -k cnp` |
| Live N=30, LWT crash handling | live_validation.csv | `python experiments/run_live_validation.py --n 30 --seeds 3` |
Not reproducible by command: literature search counts (web search, manual); ETSI duty-cycle values (external).

## Reviewer FAQ (hardest questions)
1. *Is it novel?* Individually no; the contribution is a like-for-like comparison with message/downlink cost, plus negative results.
2. *Radio is simulated?* Yes: log-distance, pure ALOHA, no capture; packet simulator agrees within ~0.002-0.004 with the analytic PDR; no field data.
3. *Why not DQN/MARL?* State is 4 bins, 18 actions; tabular suffices; deep methods are future work, not claimed.
4. *Why is Double-Q not better?* Reward is a bounded average; overestimation small; reported as negative result.
5. *Does a Nash equilibrium exist?* Proved for the homogeneous case (Rosenthal); empirical (60/60 small instances) otherwise.
6. *Is the PoA meaningful?* Lower bound (heuristic worst NE and optimum); shifted welfare convention.
7. *Why does learning hurt at nominal load?* Exploration moves devices to high SF; enable only under congestion.
8. *Is CNP fair to baselines?* Message count includes all phi trials; CNP still needs a manager and more downlinks than Nash.
9. *Scalability of consensus?* 18 M messages at N=1000: reported as a negative result.
10. *Live validation scale?* N=24-30 only; larger N is offline.
