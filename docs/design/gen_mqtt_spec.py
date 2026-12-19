"""Generate docs/design/mqtt_spec.md from src/lorawan_ma/topics.py (single source of truth)."""
import os, sys, json
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, "..", "..", "src"))
from lorawan_ma.topics import TOPIC_SPEC, SUBSCRIPTIONS
from lorawan_ma.messages import Message

rows = "\n".join(f"| `{t.pattern}` | {t.role} | {t.publisher} | {t.subscribers} | {t.qos} | {'yes' if t.retained else 'no'} |" for t in TOPIC_SPEC)
just = "\n".join(f"- `{t.pattern}` (QoS {t.qos}, {'retained' if t.retained else 'not retained'}): {t.justification}" for t in TOPIC_SPEC)
subs = "\n".join(f"| {k} | `{v}` |" for k, v in SUBSCRIPTIONS.items())
ex_up = Message("70b3d57ed0001234", 1523.7, "m3", ts="2026-10-09T08:00:00Z", sf=9).to_json()
ex_load = Message("ns", [0.012, 0.0, 0.031, 0.0, 0.0, 0.0, 0.00031, 0.0, 0.00052, 0.0, 0.0, 0.0], "erlang,hz", ts="2026-10-09T08:00:05Z", type="load", cycle=3, channel=0).to_json()
ex_choice = Message("70b3d57ed0001234", 8, "resource", ts="2026-10-09T08:00:06Z", type="choice", cycle=3, channel=1, sf=9).to_json()
ex_will = Message("70b3d57ed0001234", "offline", "", ts="2026-10-09T08:00:07Z", type="status").to_json()
schema = open(os.path.join(here, "mqtt", "message.schema.json")).read()

doc = f"""# MQTT specification

Protocol: MQTT 3.1.1 (OASIS), broker Mosquitto, client library paho-mqtt. This file is **generated** from `src/lorawan_ma/topics.py`; edit the code, then run `python docs/design/gen_mqtt_spec.py`.

## 1. Topic tree

```
application/{{app}}/device/{{eui}}/event/up        uplinks (telemetry, alerts)
application/{{app}}/device/{{eui}}/event/alarm     critical uplinks
application/{{app}}/device/{{eui}}/command/down    downlink commands
application/{{app}}/device/{{eui}}/state           applied configuration (retained)
lora/gateway/{{id}}/stats                           gateway statistics
lora/channel/{{id}}/load                            per-channel load vector (retained)
lora/consensus/{{cycle}}/choice/{{eui}}             proposed (channel, SF)
lora/consensus/{{cycle}}/estimate/{{eui}}           consensus estimate vector
sma/ns/cycle                                       cycle control (retained)
sma/agent/{{id}}/statut                             online / offline (LWT, retained)
```

The first branch mirrors the usual LoRaWAN application-server convention, `lora/` carries radio-resource information, `sma/` carries multi-agent control and liveness.

## 2. Topics, QoS and retained flag

| Topic | Role | Publisher | Subscribers | QoS | Retained |
|---|---|---|---|---|---|
{rows}

## 3. Justification of QoS and retained choices

{just}

QoS 2 is not used: the exactly-once handshake roughly doubles the round trips and every command we send is idempotent (cycle identifier), so at-least-once (QoS 1) is sufficient.

## 4. Wildcard subscriptions

| Purpose | Filter |
|---|---|
{subs}

`+` matches exactly one level, `#` matches the remaining levels and must be last. Examples: `application/+/device/+/event/up` does **not** match `.../event/alarm` (verified in `tests/test_mqtt.py`).

## 5. Last Will and Testament

Every agent connects with the will `sma/agent/{{id}}/statut = "offline"` (QoS 1, retained) and, once connected, publishes `"online"` retained on the same topic. If the TCP connection dies without a DISCONNECT packet (crash, power loss, network loss) the broker publishes the will: immediately when it sees the TCP connection close (the case exercised by our tests, where the socket is closed without DISCONNECT), or after 1.5 x keep-alive (15 s with our 10 s keep-alive) when the link silently disappears. A graceful stop publishes `"offline"` itself and sends DISCONNECT, so no will is fired. The NetworkServerAgent and the overlay neighbours subscribe to `sma/agent/+/statut`; on `offline` they remove the agent from the consensus overlay and restart the cycle (see `uml/sequence_agent_failure.puml`). Verified in `tests/test_mqtt.py` and `tests/test_agents.py`.

## 6. Message format (common JSON schema)

Draft-07 JSON Schema, also in `mqtt/message.schema.json`; `Message.from_json` validates every payload and drops non-conforming ones.

```json
{schema}
```

Examples

```
uplink      application/eau/device/70b3d57ed0001234/event/up
            {ex_up}
load        lora/channel/0/load        (valeur = [G_SF7..G_SF12, B_SF7..B_SF12])
            {ex_load}
choice      lora/consensus/3/choice/70b3d57ed0001234
            {ex_choice}
last will   sma/agent/70b3d57ed0001234/statut
            {ex_will}
```

## 7. Security (bonus, specified and shipped as configuration)

- Authentication: `mosquitto_passwd` file, one user per role (`ns`, `gw`, `app`, per-device user = EUI).
- Transport: TLS 1.2 listener on 8883 with a lab CA (`mqtt/mosquitto_secure.conf`).
- Authorisation: `mqtt/acl.conf` (role-based plus `%c` patterns so a device agent can only write its own topics and cannot publish load or command topics).
- Status: configuration files are provided; the experiments run on the unsecured local listener (`mqtt/mosquitto.conf`). TLS and ACL were not exercised in the experiments.
"""
open(os.path.join(here, "mqtt_spec.md"), "w").write(doc)
print("mqtt_spec.md written", len(doc))
