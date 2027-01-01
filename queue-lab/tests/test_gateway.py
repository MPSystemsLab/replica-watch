"""The gateway's rules, checked over real connections against a fake engine."""

import asyncio
import contextlib
import json
import threading
import time

import fake_engine
import httpx
import pytest
import uvicorn

from llmserve.engine import free_port
from llmserve.gateway import create_app


@contextlib.contextmanager
def serve(app):
    server = uvicorn.Server(uvicorn.Config(app, port=free_port(), log_level="warning"))
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    try:
        yield f"http://127.0.0.1:{server.config.port}"
    finally:
        server.should_exit = True
        thread.join()


@pytest.fixture
def setup():
    """2 slots, 1 place in line, half a second of patience, 100 tokens of context."""
    engine = fake_engine.create()
    with serve(engine) as engine_url:
        gateway = create_app(engine_url, "fake@1", 2, 1, 0.5, context=100)
        with serve(gateway) as url:
            yield url, engine, gateway.state.line


def ask(url, prompt="hello", timeout=5):
    body = {"prompt": prompt, "max_tokens": 10}
    return httpx.post(f"{url}/v1/generate", json=body, timeout=timeout)


def events(text):
    found = []
    for block in text.strip().split("\n\n"):
        name, data = block.split("\n")
        found.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return found


def eventually(condition):
    deadline = time.monotonic() + 3
    while not condition():
        assert time.monotonic() < deadline, "It never happened"
        time.sleep(0.01)


@contextlib.contextmanager
def slow_answers(url, line, count):
    """Keep slots or places in line taken until the block ends."""
    stop = threading.Event()

    def hold():
        body = {"prompt": "slow", "max_tokens": 10}
        with httpx.stream("POST", f"{url}/v1/generate", json=body) as reply:
            for _ in reply.iter_lines():
                if stop.is_set():
                    return

    threads = [threading.Thread(target=hold) for _ in range(count)]
    for thread in threads:
        thread.start()
    try:
        eventually(lambda: line.busy == count)
        yield
    finally:
        stop.set()
        for thread in threads:
            thread.join()


def test_answer_arrives_in_pieces_then_a_summary(setup):
    reply = ask(setup[0])
    assert reply.status_code == 200
    *pieces, (last, summary) = events(reply.text)
    assert "".join(data["text"] for _, data in pieces) == "0 1 2 "
    assert last == "done"
    assert summary["finish"] == "stop"
    assert summary["output_tokens"] == 3
    assert summary["model"] == "fake@1"


def test_pieces_are_not_held_back_until_the_end(setup):
    body = {"prompt": "slow", "max_tokens": 10}
    with httpx.stream("POST", f"{setup[0]}/v1/generate", json=body) as reply:
        assert next(reply.iter_lines()) == "event: text"  # this answer would take minutes


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"prompt": ""},
        {"prompt": 5},
        {"prompt": "hello", "max_tokens": 0},
        {"prompt": "hello", "max_tokens": 5000},
        {"prompt": "hello", "max_token": 5},
    ],
)
def test_bad_requests_are_refused(setup, body):
    assert httpx.post(f"{setup[0]}/v1/generate", json=body).status_code == 422


def test_a_prompt_that_does_not_fit_is_refused_before_it_takes_a_slot(setup):
    assert ask(setup[0], "word " * 90).status_code == 200
    reply = ask(setup[0], "word " * 91)
    assert reply.status_code == 400
    assert "91 tokens" in reply.json()["detail"]


def test_a_full_line_is_refused_at_once(setup):
    url, engine, line = setup
    with slow_answers(url, line, 2):
        in_line = threading.Thread(target=ask, args=(url,))
        in_line.start()
        eventually(lambda: line.waiting == 1)
        began = time.monotonic()
        reply = ask(url)
        assert reply.status_code == 503
        assert reply.headers["Retry-After"] == "5"
        assert time.monotonic() - began < 0.3
        in_line.join()
    assert engine.state.most_running == 2


def test_waiting_in_line_has_a_limit(setup):
    url, _, line = setup
    with slow_answers(url, line, 2):
        reply = ask(url)
    assert reply.status_code == 503
    assert "too long" in reply.json()["detail"]


@pytest.mark.parametrize("prompt", ["slow", "silent"])
def test_hanging_up_stops_the_engine_and_frees_the_slot(setup, prompt):
    """`slow` hangs up in the middle of the answer, `silent` before its first token."""
    url, engine, line = setup

    async def hang_up():
        async with httpx.AsyncClient() as http:
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(0.3):
                    body = {"prompt": prompt, "max_tokens": 10}
                    async with http.stream("POST", f"{url}/v1/generate", json=body) as reply:
                        async for _ in reply.aiter_lines():
                            pass

    asyncio.run(hang_up())
    eventually(lambda: engine.state.running == 0 and line.busy == 0)
    assert 'llm_requests_total{outcome="caller_left"} 1.0' in httpx.get(f"{url}/metrics").text


def test_leaving_the_line_gives_the_place_back(setup):
    url, _, line = setup
    with slow_answers(url, line, 2):
        with pytest.raises(httpx.ReadTimeout):
            ask(url, timeout=0.2)
        eventually(lambda: line.waiting == 0)
    eventually(lambda: line.busy == 0)
    assert ask(url).status_code == 200


def test_engine_failure_before_the_first_token_is_a_502(setup):
    url, _, line = setup
    assert ask(url, "refuse").status_code == 502
    assert line.busy == 0


def test_engine_failure_halfway_is_an_error_event(setup):
    url, _, line = setup
    reply = ask(url, "break")
    assert reply.status_code == 200  # already sent when things went wrong
    assert events(reply.text)[-1][0] == "error"
    eventually(lambda: line.busy == 0)


def test_health_follows_the_engine(setup):
    url, *_ = setup
    assert httpx.get(f"{url}/healthz").json() == {"ready": True, "model": "fake@1"}
    with serve(create_app("http://127.0.0.1:1", "fake@1", 1, 1, 1)) as broken:
        assert httpx.get(f"{broken}/healthz").status_code == 503
        assert ask(broken).status_code == 502
