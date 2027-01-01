"""A stopped run must never turn into a complete result."""

import asyncio

import httpx
import pytest

from llmserve import engine, quality, speed
from llmserve.report import save


def test_engine_rejects_partial_answer_even_if_http_was_ok():
    def interrupted(request):
        return httpx.Response(200, text='data: {"content": "A", "stop": false}\n\n')

    async def read():
        async with httpx.AsyncClient(transport=httpx.MockTransport(interrupted)) as client:
            return [item async for item in engine.generate(client, "http://test", [1], 2)]

    with pytest.raises(engine.EngineError, match="final event"):
        asyncio.run(read())


def test_quality_report_rejects_unpaired_items(tmp_path, monkeypatch):
    monkeypatch.setattr(quality, "NOTES", 2)
    rows = [
        {"model": model, "test": "notes", "item": item, "right": 1}
        for model in quality.MODELS
        for item in ["note-1", "note-2"]
    ]
    rows[-1]["item"] = "note-1"
    save(rows, tmp_path / "answers.csv")
    with pytest.raises(ValueError, match="notes"):
        quality.report(tmp_path)


def test_speed_report_rejects_an_incomplete_run(tmp_path):
    save([{"round": 1, "model": "1.5b-q4", "case": "long"}], tmp_path / "speed.csv")
    with pytest.raises(ValueError, match="Incomplete"):
        speed.report(tmp_path)
