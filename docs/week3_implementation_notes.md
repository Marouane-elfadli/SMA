# Week 3 - implementation notes
- Package `src/lorawan_ma`: radio, utility, game, consensus, strategies (Strategy pattern), agents, mqtt_client, live (MQTT protocol), radio_sim.
- Live protocol: loads published per round; Nash agents best-respond after K load messages; consensus uses two-phase start (prepare/ready), estimate/choice topics with acks; centralised: NS computes and sends downlinks; confirmations via state topic; retained messages cleared between runs.
- Failure: killing an agent's socket triggers its Last Will; survivors restart consensus with the new membership.
- Tests: `PYTHONPATH=src python -m pytest tests -q` (31 pass, real Mosquitto on free ports).
- Live validation: `experiments/run_live_validation.py --n 30 --seeds 3` -> experiments/results/live_validation.csv.
