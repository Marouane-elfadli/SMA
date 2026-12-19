# Multi-agent architecture (Week 2)

UML sources and renders: `uml/class_diagram.puml` (full), `uml/class_diagram_compact.puml` (for the two-column paper), `uml/sequence_decision_cycle.puml`, `uml/sequence_agent_failure.puml`, `uml/deployment.puml` (PNG and SVG next to each).

## 1. Planes

- **Control plane (always through the real Mosquitto broker)**: agent status and Last Will, channel loads, consensus estimates and choices, cycle control, downlink commands, applied state.
- **Data plane**: sensor measurements are published through the broker in the integration tests and in the demo. For the large experiments the *radio* (who collides with whom) is a numerical ALOHA simulator, because the radio medium is not an MQTT concept; its results are published to the broker as gateway statistics. This split is stated in the paper.

## 2. Components, responsibilities, dependencies

| Component | Responsibility | Depends on |
|---|---|---|
| `Agent` (abstract) | Lifecycle (start, stop, crash), Last Will, subscriptions | `MqttClient`, `KnowledgeBase` |
| `UtilityAgent` (abstract) | Rational decision `a* = argmax_a U(a)` | `UtilityFunction` |
| `EndDeviceAgent` | Digital twin of a sensor: receives observations O_t, updates S_t, queries the KB, computes utilities, applies its `Strategy`, proposes a choice, owns `Sensor` and `Actuator` | `Strategy`, `CongestionGame` (own row only), `KnowledgeBase`, `MqttClient` |
| `GatewayAgent` | Receives uplinks, publishes statistics, can fail (coverage loss) | `MqttClient`, `KnowledgeBase` |
| `NetworkServerAgent` | Aggregates loads (retained), runs cycles, sends downlinks (idempotent by cycle id), detects offline agents via LWT, computes the centralised allocation in scenario 4 | `CongestionGame`, `CentralizedStrategy` |
| `ApplicationAgent` | Business application: counts alarms/telemetry, holds its criticality from the KB | `KnowledgeBase`, `MqttClient` |
| `KnowledgeBase` | OWL ontology (Owlready2): EU868 sub-bands and duty cycles, channels, SF characteristics, application criticality, capacities, gateways and their status; rule layer (`allowed_actions`, `priority_order`); export to `.owl` and `.pl` | Owlready2 |
| `UtilityFunction` | `U = w PDR - c E` with `w` from the KB | - |
| `Sensor` / `Actuator` | Measurement source / (channel, SF) setting with idempotent `apply` | - |
| `MqttClient` | paho wrapper: wildcards, QoS, retained, will, `kill()` to emulate a crash, message counters | paho-mqtt |
| `Message` | Common JSON envelope validated against the schema | jsonschema |
| `Strategy` (abstract) | Pattern Strategy: interchangeable coordination rule | `CongestionGame` |
| `SelfishStrategy`, `NashStrategy`, `ConsensusStrategy`, `CentralizedStrategy` | The four comparison scenarios | `ConsensusAlgorithm` (consensus only) |
| `ConsensusAlgorithm` / `AverageConsensus` | Agreement step (Metropolis average consensus) | networkx, scipy |
| `CongestionGame` (the `Game` class) | Loads, PDR, utilities, welfare, best response, Nash dynamics, optimum, potential, PoA | numpy |

## 3. Interactions

1. A measurement is published on `application/{app}/device/{eui}/event/up` (or `/event/alarm`); the agent receives it through the broker and updates `S_t = Model(S_{t-1}, O_t, A_{t-1})`.
2. The agent queries the KB for the duty-cycle limit, its criticality weight, its coverage (`sf_min`) and the capacity, and derives its allowed actions.
3. It reads the retained loads on `lora/channel/+/load`, computes `U_i(a)` for every allowed action, and applies the active `Strategy`.
4. In the consensus scenario agents publish estimates on `lora/consensus/{cycle}/estimate/{eui}` and apply the Metropolis update with their overlay neighbours; then they publish `choice`.
5. The NS announces `converged` or `timeout` on `sma/ns/cycle` (retained) and sends one downlink per reconfigured device; the actuator applies it (idempotent) and publishes the real state (retained).
6. Failures: a crashed agent's Last Will (`offline`) reaches the NS and its neighbours, which restart the cycle without it. A gateway failure sets it offline in the KB, which raises `sf_min` or removes coverage for the devices it served.

## 4. Design decisions worth defending in the oral

- **Agents are digital twins at the edge/server**, because a LoRa device does not speak MQTT and receives downlinks only after an uplink.
- **Strategy pattern** lets the same agent code run the four scenarios by swapping one object.
- **Consensus among agents**, not over LoRa: agents exchange estimates over the backhaul; only final reconfigurations use downlinks.
- **Idempotent commands** (cycle id) make QoS 1 duplicates harmless.
- **`EndDeviceAgent` reads only its own row of the game model** and the beliefs it receives; it never reads other agents' states.

## 4b. Known simplifications

`GatewayAgent` currently counts forwarded uplinks and publishes statistics supplied by the radio simulator; packet-level collision resolution is done by the simulator (Week 3), not by the gateway agent.
