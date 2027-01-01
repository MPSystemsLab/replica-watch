"""The service callers talk to. It protects the engine and streams answers token by token.

Run it:  uv run python -m llmserve.gateway

What happens to one request:
  1. Count its tokens. Too long for the model: refuse with 400.
  2. No free slot and the line is full: refuse at once with 503.
  3. Wait in line for a slot, but not forever.
  4. Pass on each piece of the answer as soon as the engine makes it.
  5. However it ends, even if the caller hangs up, give the slot back.
"""

import argparse
import asyncio
import contextlib
import json
import signal
import sys
import time
from collections.abc import AsyncGenerator

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from pydantic import BaseModel, ConfigDict, Field
from starlette.responses import Response

from llmserve import engine
from llmserve.models import MODELS

SILENCE_LIMIT_S = 60  # the engine is stuck if it sends nothing for this long


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelled field is an error, not ignored

    prompt: str = Field(min_length=1, max_length=50_000)
    system: str = Field(default="", max_length=50_000)
    max_tokens: int = Field(default=256, ge=1, le=1024)


class Busy(Exception):
    """No room for this request now."""


class Line:
    """A fixed number of slots, and a limited line of requests waiting for one."""

    def __init__(self, slots: int, waiting_limit: int, patience_s: float):
        self.free = asyncio.Semaphore(slots)  # hands out slots first come, first served
        self.waiting_limit, self.patience_s = waiting_limit, patience_s
        self.waiting = 0
        self.busy = 0

    async def enter(self) -> None:
        if self.free.locked() and self.waiting >= self.waiting_limit:
            raise Busy("The line is full")
        self.waiting += 1
        try:
            async with asyncio.timeout(self.patience_s):
                await self.free.acquire()
        except TimeoutError:
            raise Busy("Waited too long for a free slot") from None
        finally:
            self.waiting -= 1
        self.busy += 1

    def leave(self) -> None:
        self.busy -= 1
        self.free.release()


class Metrics:
    def __init__(self, line: Line):
        self.registry = CollectorRegistry()
        self.requests = Counter(
            "llm_requests", "Requests, by how they ended", ["outcome"], registry=self.registry
        )
        self.tokens = Counter("llm_output_tokens", "Tokens sent out", registry=self.registry)
        self.first_token = Histogram(
            "llm_first_token_seconds",
            "Arrival to first piece of text, including time in line",
            buckets=[0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 40],
            registry=self.registry,
        )
        waiting = Gauge("llm_requests_waiting", "In line now", registry=self.registry)
        waiting.set_function(lambda: line.waiting)
        busy = Gauge("llm_slots_busy", "Answers in progress now", registry=self.registry)
        busy.set_function(lambda: line.busy)


class Answer(StreamingResponse):
    """Streams events, and always closes their source, even when the caller hangs up."""

    def __init__(self, first: str, rest: AsyncGenerator[str], **options):
        async def everything():
            yield first
            async for event in rest:
                yield event

        super().__init__(everything(), media_type="text/event-stream", **options)
        self.rest = rest

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            await self.body_iterator.aclose()
            await self.rest.aclose()


async def unless_caller_leaves(request: Request, work):
    """Wait for `work`, but drop it as soon as the caller hangs up."""
    job = asyncio.ensure_future(work)
    # The body has been read, so the next message can only be "the caller is gone".
    gone = asyncio.ensure_future(request.receive())
    try:
        await asyncio.wait({job, gone}, return_when=asyncio.FIRST_COMPLETED)
        return await job if job.done() else None
    finally:
        for task in (job, gone):
            task.cancel()
        await asyncio.gather(job, gone, return_exceptions=True)


def event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


def create_app(
    engine_url: str,
    model_version: str,
    slots: int,
    waiting_limit: int,
    patience_s: float,
    context: int = engine.CONTEXT,
) -> FastAPI:
    line = Line(slots, waiting_limit, patience_s)
    metrics = Metrics(line)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        timeout = httpx.Timeout(5, read=SILENCE_LIMIT_S)
        async with httpx.AsyncClient(timeout=timeout) as app.state.http:
            yield

    app = FastAPI(title="LLM gateway", lifespan=lifespan)
    app.state.line = line

    @app.get("/healthz")
    async def health():
        try:
            reply = await app.state.http.get(f"{engine_url}/health", timeout=2)
            ready = reply.status_code == 200
        except httpx.HTTPError:
            ready = False
        return JSONResponse({"ready": ready, "model": model_version}, 200 if ready else 503)

    @app.get("/metrics")
    async def show_metrics():
        return Response(generate_latest(metrics.registry), media_type=CONTENT_TYPE_LATEST)

    @app.post("/v1/generate")
    async def answer(question: Question, request: Request):
        arrived = time.perf_counter()

        async def events() -> AsyncGenerator[str]:
            """The whole life of one accepted request. The slot is given back in `finally`."""
            await line.enter()
            stream = engine.generate(app.state.http, engine_url, tokens, question.max_tokens)
            outcome = "caller_left"  # unless we get to one of the other endings
            first_token_s = None
            try:
                async for piece in stream:
                    if piece["content"]:
                        if first_token_s is None:
                            first_token_s = time.perf_counter() - arrived
                            metrics.first_token.observe(first_token_s)
                        yield event("text", {"text": piece["content"]})
                    if piece["stop"]:
                        outcome = "answered"
                        metrics.tokens.inc(piece["timings"]["predicted_n"])
                        yield event(
                            "done",
                            {
                                # "length" means the answer was cut off at max_tokens
                                "finish": "length" if piece["stop_type"] == "limit" else "stop",
                                "prompt_tokens": len(tokens),
                                "output_tokens": piece["timings"]["predicted_n"],
                                "first_token_ms": round((first_token_s or 0) * 1000),
                                "model": model_version,
                            },
                        )
                        return
                raise engine.EngineError("The engine closed the stream early")
            except (httpx.HTTPError, engine.EngineError):
                outcome = "engine_failed"
                if first_token_s is None:
                    raise  # nothing sent yet, so the caller can still get a proper status code
                yield event("error", {"error": "The model stopped. This answer is incomplete."})
            finally:
                await stream.aclose()  # hang up on the engine first, so the slot is really free
                line.leave()
                metrics.requests.labels(outcome).inc()

        try:
            tokens = await engine.to_tokens(
                app.state.http, engine_url, question.prompt, question.system
            )
            if len(tokens) + question.max_tokens > context:
                metrics.requests.labels("too_long").inc()
                raise HTTPException(
                    400,
                    f"The prompt is {len(tokens)} tokens. With max_tokens it must fit in {context}",
                )
            source = events()
            # Wait for the first piece before replying, so that a failure until then can still
            # be reported with a proper status code.
            first = await unless_caller_leaves(request, anext(source))
        except Busy as busy:
            metrics.requests.labels("refused").inc()
            raise HTTPException(503, str(busy), headers={"Retry-After": "5"}) from None
        except (httpx.HTTPError, engine.EngineError):
            raise HTTPException(502, "The model is not available") from None
        if first is None:
            return Response(status_code=499)  # nobody is left to read it
        return Answer(first, source, headers={"Cache-Control": "no-store"})

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve a language model on this computer")
    parser.add_argument("--model", choices=MODELS, default="1.5b-q4")
    parser.add_argument("--slots", type=int, default=4, help="answers in progress at once")
    parser.add_argument("--waiting", type=int, default=4, help="requests that may wait in line")
    parser.add_argument("--patience", type=float, default=10, help="seconds one may wait")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    model = MODELS[args.model]
    # By default a polite "stop" ends Python on the spot, which would leave the engine running.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    with contextlib.suppress(KeyboardInterrupt), engine.Engine(model, args.slots) as running:
        app = create_app(running.url, model.version, args.slots, args.waiting, args.patience)
        print(f"Serving {model.version} on http://127.0.0.1:{args.port}", flush=True)
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
