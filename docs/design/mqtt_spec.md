# MQTT specification

Protocol: MQTT 3.1.1 (OASIS), broker Mosquitto, client library paho-mqtt. This file is **generated** from `src/lorawan_ma/topics.py`; edit the code, then run `python docs/design/gen_mqtt_spec.py`.

## 1. Topic tree

```
application/{app}/device/{eui}/event/up        uplinks (telemetry, alerts)
application/{app}/device/{eui}/event/alarm     critical uplinks
application/{app}/device/{eui}/command/down    downlink commands
application/{app}/device/{eui}/state           applied configuration (retained)
lora/gateway/{id}/stats                           gateway statistics
lora/channel/{id}/load                            per-channel load vector (retained)
lora/consensus/{cycle}/choice/{eui}             proposed (channel, SF)
lora/consensus/{cycle}/estimate/{eui}           consensus estimate vector
sma/ns/cycle                                       cycle control (retained)
sma/agent/{id}/statut                             online / offline (LWT, retained)
```

The first branch mirrors the usual LoRaWAN application-server convention, `lora/` carries radio-resource information, `sma/` carries multi-agent control and liveness.

## 2. Topics, QoS and retained flag

| Topic | Role | Publisher | Subscribers | QoS | Retained |
|---|---|---|---|---|---|
| `application/{app}/device/{eui}/event/up` | Uplink telemetry / alert measurement | Sensor (via EndDeviceAgent) | GatewayAgent, ApplicationAgent | 0 | no |
| `application/{app}/device/{eui}/event/alarm` | Critical uplink (alarm) | Sensor (via EndDeviceAgent) | GatewayAgent, ApplicationAgent | 1 | no |
| `application/{app}/device/{eui}/command/down` | Downlink command: new (channel, SF) | NetworkServerAgent | EndDeviceAgent (Actuator) | 1 | no |
| `application/{app}/device/{eui}/state` | Real state applied by the actuator | EndDeviceAgent (Actuator) | NetworkServerAgent | 1 | yes |
| `lora/gateway/{id}/stats` | Gateway statistics (received, collisions) | GatewayAgent | NetworkServerAgent | 0 | no |
| `lora/channel/{id}/load` | Estimated load per SF of channel {id} | NetworkServerAgent | EndDeviceAgent, GatewayAgent | 1 | yes |
| `lora/consensus/{cycle}/choice/{eui}` | (channel, SF) proposed at an iteration | EndDeviceAgent | NetworkServerAgent, EndDeviceAgent | 1 | no |
| `lora/consensus/{cycle}/estimate/{eui}` | Consensus estimate vector (round in payload) | EndDeviceAgent | overlay neighbours of {eui} | 1 | no |
| `lora/consensus/{cycle}/ready/{eui}` | Agent confirms its overlay subscriptions are active | EndDeviceAgent | NetworkServerAgent | 1 | no |
| `sma/ns/cycle` | Cycle control: prepare, iter (start), converged, timeout, restart | NetworkServerAgent | all agents | 1 | yes |
| `sma/agent/{id}/statut` | online / offline (offline set by the Last Will) | each agent (and the broker for the LWT) | NetworkServerAgent, peers | 1 | yes |

## 3. Justification of QoS and retained choices

- `application/{app}/device/{eui}/event/up` (QoS 0, not retained): Periodic data: a lost sample is replaced by the next one; QoS 0 avoids broker overhead at 1000 devices.
- `application/{app}/device/{eui}/event/alarm` (QoS 1, not retained): An alarm must not be lost between device agent and broker: at-least-once delivery.
- `application/{app}/device/{eui}/command/down` (QoS 1, not retained): Downlinks are rare and expensive; must arrive. Commands carry a cycle id, so duplicates are idempotent.
- `application/{app}/device/{eui}/state` (QoS 1, retained): Last known configuration is needed by late joiners and by the NS after a restart: retained.
- `lora/gateway/{id}/stats` (QoS 0, not retained): Periodic monitoring data; the next report supersedes a lost one.
- `lora/channel/{id}/load` (QoS 1, retained): Decisions depend on it and newcomers need the latest value immediately: retained, QoS 1.
- `lora/consensus/{cycle}/choice/{eui}` (QoS 1, not retained): Choices define the next loads; loss would bias the equilibrium search. Not retained: valid for one cycle only.
- `lora/consensus/{cycle}/estimate/{eui}` (QoS 1, not retained): Average consensus conserves the sum only if exchanges are not lost: QoS 1.
- `lora/consensus/{cycle}/ready/{eui}` (QoS 1, not retained): Two-phase start (prepare, ready, iter): without it the first estimates are published before the neighbours' subscriptions exist and are lost.
- `sma/ns/cycle` (QoS 1, retained): Late joiners must learn the current cycle: retained.
- `sma/agent/{id}/statut` (QoS 1, retained): Failure detection: the retained value is the agent's liveness; the broker publishes offline on crash.

QoS 2 is not used: the exactly-once handshake roughly doubles the round trips and every command we send is idempotent (cycle identifier), so at-least-once (QoS 1) is sufficient.

## 4. Wildcard subscriptions

| Purpose | Filter |
|---|---|
| all uplinks | `application/+/device/+/event/up` |
| all alarms | `application/+/device/+/event/alarm` |
| all channel loads | `lora/channel/#` |
| all gateway statistics | `lora/gateway/+/stats` |
| one consensus cycle | `lora/consensus/{cycle}/#` |
| liveness of all agents | `sma/agent/+/statut` |

`+` matches exactly one level, `#` matches the remaining levels and must be last. Examples: `application/+/device/+/event/up` does **not** match `.../event/alarm` (verified in `tests/test_mqtt.py`).

## 5. Last Will and Testament

Every agent connects with the will `sma/agent/{id}/statut = "offline"` (QoS 1, retained) and, once connected, publishes `"online"` retained on the same topic. If the TCP connection dies without a DISCONNECT packet (crash, power loss, network loss) the broker publishes the will: immediately when it sees the TCP connection close (the case exercised by our tests, where the socket is closed without DISCONNECT), or after 1.5 x keep-alive (15 s with our 10 s keep-alive) when the link silently disappears. A graceful stop publishes `"offline"` itself and sends DISCONNECT, so no will is fired. The NetworkServerAgent and the overlay neighbours subscribe to `sma/agent/+/statut`; on `offline` they remove the agent from the consensus overlay and restart the cycle (see `uml/sequence_agent_failure.puml`). Verified in `tests/test_mqtt.py` and `tests/test_agents.py`.

## 6. Message format (common JSON schema)

Draft-07 JSON Schema, also in `mqtt/message.schema.json`; `Message.from_json` validates every payload and drops non-conforming ones.

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "LoRaWAN-MAS message",
  "type": "object",
  "required": [
    "ts",
    "source",
    "valeur",
    "unite"
  ],
  "properties": {
    "ts": {
      "type": "string",
      "pattern": "^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(\\.\\d+)?Z$"
    },
    "source": {
      "type": "string",
      "minLength": 1
    },
    "valeur": {
      "oneOf": [
        {
          "type": "number"
        },
        {
          "type": "string"
        },
        {
          "type": "array",
          "items": {
            "type": "number"
          }
        },
        {
          "type": "object"
        }
      ]
    },
    "unite": {
      "type": "string"
    },
    "type": {
      "type": "string"
    },
    "sf": {
      "type": "integer",
      "minimum": 7,
      "maximum": 12
    },
    "channel": {
      "type": "integer",
      "minimum": 0
    },
    "cycle": {
      "type": "integer",
      "minimum": 0
    },
    "round": {
      "type": "integer",
      "minimum": 0
    },
    "critical": {
      "type": "boolean"
    }
  },
  "additionalProperties": false
}
```

Examples

```
uplink      application/eau/device/70b3d57ed0001234/event/up
            {"source":"70b3d57ed0001234","valeur":1523.7,"unite":"m3","ts":"2026-10-09T08:00:00Z","sf":9}
load        lora/channel/0/load        (valeur = [G_SF7..G_SF12, B_SF7..B_SF12])
            {"source":"ns","valeur":[0.012,0.0,0.031,0.0,0.0,0.0,0.00031,0.0,0.00052,0.0,0.0,0.0],"unite":"erlang,hz","ts":"2026-10-09T08:00:05Z","type":"load","channel":0,"cycle":3}
choice      lora/consensus/3/choice/70b3d57ed0001234
            {"source":"70b3d57ed0001234","valeur":8,"unite":"resource","ts":"2026-10-09T08:00:06Z","type":"choice","sf":9,"channel":1,"cycle":3}
last will   sma/agent/70b3d57ed0001234/statut
            {"source":"70b3d57ed0001234","valeur":"offline","unite":"","ts":"2026-10-09T08:00:07Z","type":"status"}
```

## 7. Security (bonus, specified and shipped as configuration)

- Authentication: `mosquitto_passwd` file, one user per role (`ns`, `gw`, `app`, per-device user = EUI).
- Transport: TLS 1.2 listener on 8883 with a lab CA (`mqtt/mosquitto_secure.conf`).
- Authorisation: `mqtt/acl.conf` (role-based plus `%c` patterns so a device agent can only write its own topics and cannot publish load or command topics).
- Status: configuration files are provided; the experiments run on the unsecured local listener (`mqtt/mosquitto.conf`). TLS and ACL were not exercised in the experiments.
