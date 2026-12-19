import time

import numpy as np

from lorawan_ma.agents import (Actuator, ApplicationAgent, EndDeviceAgent, GatewayAgent, NetworkServerAgent, Sensor)
from lorawan_ma.config import GameParams
from lorawan_ma.game import CongestionGame
from lorawan_ma.kb import KnowledgeBase
from lorawan_ma.mqtt_client import MqttClient
from lorawan_ma.scenario import build_population, default_gateways
from lorawan_ma.strategies import NashStrategy


def wait_for(cond, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(0.05)
    return False


def test_decision_cycle_over_real_broker(broker):
    pop = build_population(3, seed=11, mix=(1, 0, 0), radius_km=1.0)   # three alarm devices
    game = CongestionGame(pop, GameParams())
    kb = KnowledgeBase(gateways=[tuple(g) for g in default_gateways(3)])
    rng = np.random.default_rng(0)

    mk = lambda n: MqttClient(n, port=broker)
    ns = NetworkServerAgent("ns", game, kb, mk("ns"))
    gw = GatewayAgent("gw0", (0.0, 0.0), kb, mk("gw0"))
    app = ApplicationAgent("alarm", kb, mk("app-alarm"))
    devs = [EndDeviceAgent(i, f"70b3d57ed000{i:04d}", "alarm", game, kb, mk(f"dev{i}"), NashStrategy(),
                           Sensor("fire", "bool", rng, alarm_prob=1.0), Actuator(0, 12), rng) for i in range(3)]
    agents = [ns, gw, app, *devs]
    for a in agents:
        a.start()
    time.sleep(0.3)

    # 1. measurement reaches the application and the gateway through the broker (critical -> alarm topic)
    devs[0].publish_measurement()
    assert wait_for(lambda: app.n_alarm == 1 and gw.received >= 1)
    # the agent itself receives its observation O_t through the broker and updates S_t
    assert wait_for(lambda: devs[0].state["n_obs"] == 1 and devs[0].state["alarm_seen"])

    # 2. NS publishes channel loads (retained); the device agent updates its belief and decides
    G, B = game.loads(np.array([d.action_index for d in devs]))
    ns.publish_loads(G, B)
    assert wait_for(lambda: devs[0].G_belief is not None)
    r = devs[0].decide(devs[0].G_belief, devs[0].B_belief)
    assert 0 <= r < game.R and game.feas[0, r]

    # 3. NS sends a downlink; the actuator applies it and the real state comes back (retained)
    ns.cycle = 1
    ns.send_downlink("alarm", devs[0].eui, r)
    assert wait_for(lambda: ns.states.get(devs[0].eui) == r)
    assert devs[0].actuator.last_cycle == 1
    # idempotence: a duplicate with the same cycle is ignored
    assert devs[0].actuator.apply(0, 12, 1) is False

    # 4. LWT: crash of a device agent is detected by the NS through the retained status
    devs[1].stop(crash=True)
    assert wait_for(lambda: devs[1].id in ns.offline, timeout=8.0)
    devs[2].stop(crash=False)

    for a in agents:
        if a.alive:
            a.stop()
