# Status

| Week | Content | State |
|---|---|---|
| 1 | Requirements, literature matrix, model scope | done |
| 2 | Model, UML (PlantUML), MQTT spec, KB | done |
| 3 | Simulator + real Mosquitto, 4 scenarios, tests (31 pass), live validation | done |
| 4 | Experiments E1-E4, figures, results summary | done |
| 5 | Paper (8 pages IEEEtran), slides, README | done |

## To do by the team (cannot be done by the assistant)
- GitHub: push with 3 members' own commits (see docs/team_workflow.md).
- Put real names in paper/main.tex and slides/build_slides.py (title slide, speaker labels).
- Re-check EU868 duty-cycle values (N, P, Q sub-bands) and the ETSI/LoRaWAN revisions in refs/references.bib.
- Re-read the paper; check page count with your own LaTeX install (8 pages here).

## Known limits (stated in the paper)
Radio is simulated; live MQTT runs use N=30; consensus is message-expensive and tuning-sensitive; PNE existence proved only for homogeneous case; PoA is a lower bound; TLS/ACL are configuration only.

## Final session (Dec 2026)
- Added learning.py (async KB-masked Q/Double-Q), cnp.py (Contract Net), live CNP over MQTT; 41 tests pass.
- Experiments E6-E8 (10 seeds); final article in paper_final/ (compiled, 14 pages).
- Open for the team: per-member git history, check ETSI EN 300 220 values, preprint status, Smith CNP year (1980 vs 1981), literature search re-run on IEEE Xplore/Scopus if required.
