"""A stand-in for llama.cpp that answers at once and can be told to misbehave.

The prompt says what to do: "hello" gives a normal answer, "silent" never starts, "slow" keeps
going until someone hangs up, "break" stops halfway and "refuse" fails before the first token.
"""

import asyncio
import json

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse


def create() -> FastAPI:
    app = FastAPI()
    app.state.running = 0  # answers in progress
    app.state.most_running = 0

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.post("/apply-template")
    async def template(request: Request):
        return {"prompt": " ".join(m["content"] for m in (await request.json())["messages"])}

    @app.post("/tokenize")
    async def tokenize(request: Request):
        return {"tokens": (await request.json())["content"].split()}

    @app.post("/completion")
    async def complete(request: Request):
        order = (await request.json())["prompt"][0]
        if order == "refuse":
            return JSONResponse({"error": "no"}, 500)

        async def stream():
            app.state.running += 1
            app.state.most_running = max(app.state.most_running, app.state.running)
            try:
                if order == "silent":
                    await asyncio.sleep(60)
                for number in range(10_000 if order == "slow" else 3):
                    await asyncio.sleep(0.02)
                    yield f"data: {json.dumps({'content': f'{number} ', 'stop': False})}\n\n"
                if order != "break":
                    last = {
                        "content": "",
                        "stop": True,
                        "stop_type": "eos",
                        "timings": {"predicted_n": 3},
                    }
                    yield f"data: {json.dumps(last)}\n\n"
            finally:
                app.state.running -= 1

        return StreamingResponse(stream(), media_type="text/event-stream")

    return app
