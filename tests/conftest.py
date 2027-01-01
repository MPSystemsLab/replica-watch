import json
import threading
import urllib.error
import urllib.request

import pytest

from fleet.model import FOLDER, Model, train
from fleet.replica import Replica

PUMP = {"temperature_c": 70, "vibration_mm_s": 5.25, "pressure_bar": 5, "age_hours": 4000}


@pytest.fixture(scope="session")
def model() -> Model:
    if not (FOLDER / "metadata.json").exists():
        train()
    return Model()


@pytest.fixture
def replica(model):
    """A real replica on a free port."""
    server = Replica(("127.0.0.1", 0), "test-replica")
    server.model = model
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def ask(server: Replica, path: str, body=None, headers=None) -> tuple[int, dict]:
    """Send one request. A body makes it a POST."""
    data = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
    url = f"http://127.0.0.1:{server.server_port}{path}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers or {})) as reply:
            return reply.status, json.loads(reply.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())
