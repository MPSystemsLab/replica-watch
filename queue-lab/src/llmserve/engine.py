"""Run llama.cpp's server as a child process, and talk to it.

The engine does the heavy work: it turns text into tokens, runs the model and picks the next
token. It listens on this computer only. Callers go through the gateway instead.
"""

import json
import os
import socket
import subprocess
import time
from collections.abc import AsyncIterator
from pathlib import Path

import httpx

from llmserve.models import Model, check

PROGRAM = Path("engine/build/bin/llama-server")
CONTEXT = 4096  # tokens one request may use, prompt and answer together
THREADS = int(os.environ.get("LLMSERVE_THREADS", os.cpu_count() or 1))
if THREADS < 1:
    raise ValueError("LLMSERVE_THREADS must be positive")


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class EngineError(Exception):
    """The engine broke off an answer."""


class Engine:
    """Starts the engine on entering a `with` block and stops it on leaving."""

    def __init__(self, model: Model, slots: int = 1, context: int = CONTEXT):
        self.model, self.slots, self.context = model, slots, context
        self.url = f"http://127.0.0.1:{free_port()}"

    def __enter__(self) -> "Engine":
        command = [
            str(PROGRAM),
            *("--model", str(check(self.model))),
            *("--host", "127.0.0.1", "--port", self.url.rsplit(":", 1)[1]),
            # A slot is one answer in progress. The engine divides its context over the slots.
            *("--parallel", str(self.slots), "--ctx-size", str(self.context * self.slots)),
            "--no-kv-unified",  # a fixed share per slot, so one caller cannot take it all
            *("--threads", str(THREADS)),
            *("--threads-batch", str(THREADS)),
            *("--cache-ram", "0"),  # keep no copies of old prompts, so memory use is predictable
        ]
        Path("logs").mkdir(exist_ok=True)
        with open(f"logs/engine-{self.model.name}.log", "w") as log:
            self.process = subprocess.Popen(command, stdout=log, stderr=log)
        try:
            self._wait_until_ready()
        except BaseException:
            self._stop()
            raise
        return self

    def __exit__(self, *_) -> None:
        self._stop()

    def _wait_until_ready(self, limit_s: float = 120) -> None:
        deadline = time.monotonic() + limit_s
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError(f"The engine stopped. See logs/engine-{self.model.name}.log")
            try:
                if httpx.get(f"{self.url}/health", timeout=2).status_code == 200:
                    return
            except httpx.TransportError:
                pass
            time.sleep(0.1)
        raise TimeoutError("The engine did not get ready in time")

    def _stop(self) -> None:
        self.process.terminate()
        try:
            self.process.wait(10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()

    def peak_memory(self) -> int:
        """The most memory the engine has held so far, in bytes. Linux only."""
        for line in Path(f"/proc/{self.process.pid}/status").read_text().splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1]) * 1024
        raise RuntimeError("No VmHWM line")


# --- Talking to it -------------------------------------------------------------------


async def to_tokens(http: httpx.AsyncClient, url: str, prompt: str, system: str = "") -> list[int]:
    """Wrap the prompt in the model's own chat format, then split it into tokens."""
    messages = [{"role": "user", "content": prompt}]
    if system:
        messages.insert(0, {"role": "system", "content": system})
    reply = await http.post(f"{url}/apply-template", json={"messages": messages})
    reply.raise_for_status()
    text = reply.json()["prompt"]
    reply = await http.post(f"{url}/tokenize", json={"content": text, "parse_special": True})
    reply.raise_for_status()
    return reply.json()["tokens"]


async def generate(
    http: httpx.AsyncClient, url: str, tokens: list[int], max_tokens: int, **options
) -> AsyncIterator[dict]:
    """Yield the engine's events: one for each piece of text, then a last one with totals.

    Leaving this loop early closes the connection, which tells the engine to stop working.
    """
    body = {
        "prompt": tokens,
        "n_predict": max_tokens,
        "stream": True,
        "temperature": 0,  # always take the likeliest token, so runs can be compared
        "repeat_penalty": 1.0,
        **options,
    }
    async with http.stream("POST", f"{url}/completion", json=body) as reply:
        if reply.is_error:
            await reply.aread()
        reply.raise_for_status()
        async for line in reply.aiter_lines():
            if line.startswith("data: "):
                piece = json.loads(line.removeprefix("data: "))
                if "error" in piece:
                    raise EngineError(piece["error"])
                yield piece
                if piece["stop"]:
                    return
    raise EngineError("The engine closed the stream before the final event")
