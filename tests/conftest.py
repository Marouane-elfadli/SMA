import os
import shutil
import socket
import subprocess
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture()
def broker():
    """Fresh real Mosquitto broker per test (no retained-message leakage between tests)."""
    exe = shutil.which("mosquitto")
    if exe is None:
        pytest.skip("mosquitto not installed")
    port = _free_port()
    # Without a config file, Mosquitto 2 listens on localhost only, accepts anonymous clients and keeps nothing on
    # disk. A config file in /tmp cannot be used everywhere: on the GitHub runners the broker did not start with one.
    proc = subprocess.Popen([exe, "-p", str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    else:
        proc.kill()
        pytest.fail("mosquitto did not start")
    yield port
    proc.terminate()
    proc.wait(timeout=5)
