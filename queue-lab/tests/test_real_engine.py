"""The same promises, with the real engine and model. Skipped until both are there."""

import json
import os
import signal
import subprocess
import sys
import time

import httpx
import pytest

from llmserve.engine import PROGRAM, Engine, free_port
from llmserve.models import MODELS

MODEL = MODELS["1.5b-q4"]
pytestmark = pytest.mark.skipif(
    not (PROGRAM.exists() and MODEL.path.exists()), reason="needs the engine and the 1.5b-q4 model"
)
LONG = {
    "prompt": "Write a story of at least 800 words about a lighthouse keeper.",
    "max_tokens": 1000,
}


def wait_for(condition, seconds=60):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if condition():
                return
        except httpx.TransportError:
            pass
        time.sleep(0.1)
    raise AssertionError("It never happened")


@pytest.fixture(scope="module")
def gateway():
    port = free_port()
    process = subprocess.Popen([sys.executable, "-m", "llmserve.gateway", f"--port={port}"])
    url = f"http://127.0.0.1:{port}"
    wait_for(lambda: httpx.get(f"{url}/healthz").status_code == 200)
    yield url, process
    process.kill()


def test_a_known_fact_comes_back_with_the_model_version(gateway):
    body = {"prompt": "What is the capital of France? One word.", "max_tokens": 10}
    lines = httpx.post(f"{gateway[0]}/v1/generate", json=body, timeout=60).text.splitlines()
    data = [json.loads(line.removeprefix("data: ")) for line in lines if line.startswith("data: ")]
    assert "Paris" in "".join(piece.get("text", "") for piece in data)
    assert data[-1]["model"] == MODEL.version


def test_hanging_up_frees_the_slot_long_before_the_answer_would_end(gateway):
    url, _ = gateway

    def metrics():
        return httpx.get(f"{url}/metrics").text

    with httpx.stream("POST", f"{url}/v1/generate", json=LONG, timeout=60) as reply:
        lines = reply.iter_lines()  # keep it: httpx hangs up when this is thrown away
        next(lines)
        assert "llm_slots_busy 1.0" in metrics()
    wait_for(lambda: "llm_slots_busy 0.0" in metrics(), seconds=3)
    assert 'llm_requests_total{outcome="caller_left"} 1.0' in metrics()


def test_the_engine_itself_stops_when_we_hang_up():
    with Engine(MODEL) as engine:

        def working():
            return any(slot["is_processing"] for slot in httpx.get(f"{engine.url}/slots").json())

        body = {"prompt": LONG["prompt"], "n_predict": 1000, "stream": True, "ignore_eos": True}
        with httpx.stream("POST", f"{engine.url}/completion", json=body, timeout=60) as reply:
            lines = reply.iter_lines()  # keep it: httpx hangs up when this is thrown away
            next(lines)
            assert working()
        wait_for(lambda: not working(), seconds=3)


def test_stopping_the_gateway_stops_the_engine(gateway):
    _, process = gateway
    children = f"/proc/{process.pid}/task/{process.pid}/children"
    with open(children) as file:
        (child,) = file.read().split()
    process.send_signal(signal.SIGTERM)
    process.wait(15)
    with pytest.raises(ProcessLookupError):
        os.kill(int(child), 0)
