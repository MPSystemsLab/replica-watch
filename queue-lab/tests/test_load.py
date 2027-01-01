"""Exercise the benchmark client, not just the service under test."""

import asyncio

import httpx
import pytest

from llmserve import load
from llmserve.report import save

TEXT = 'event: text\ndata: {"text": "hello"}\n\n'
DONE = 'event: done\ndata: {"output_tokens": 2, "finish": "length"}\n\n'


@pytest.mark.parametrize(
    "status, stream, outcome",
    [
        (200, TEXT + TEXT + DONE, "answered"),
        (200, TEXT, "cut off"),
        (200, DONE, "cut off"),
        (200, TEXT + "event: error\ndata: {}\n\n", "cut off"),
        (200, TEXT + 'event: text\ndata: {"text": "output_tokens"}\n\n', "cut off"),
        (200, TEXT + "event: done\ndata: broken\n\n", "invalid event"),
        (503, "", "refused"),
        (502, "", "status 502"),
    ],
)
def test_only_a_finished_stream_counts(status, stream, outcome):
    async def run():
        transport = httpx.MockTransport(lambda req: httpx.Response(status, text=stream))
        async with httpx.AsyncClient(transport=transport) as client:
            return await load.ask(client, "http://test", number=1, patience_s=1)

    row = asyncio.run(run())
    assert row["outcome"] == outcome
    assert load.is_good(row) == (outcome == "answered")
    assert row["tokens"] == (2 if outcome == "answered" else 0)


def test_partial_batching_cannot_be_reported(tmp_path):
    save([{"round": 1, "slots": 1, "callers": 1}], tmp_path / "requests.csv")
    with pytest.raises(ValueError, match="Incomplete"):
        load.report_batching(tmp_path)


def test_overload_requires_the_full_matched_schedule(tmp_path):
    rows = [
        {"round": n, "setup": name, "scheduled_s": round(t, 3), "phase": phase}
        for n in (1, 2)
        for name in load.SETUPS
        for t, phase in load.plan(n)
    ]
    rows[-1]["scheduled_s"] += 1
    save(rows, tmp_path / "requests.csv")
    with pytest.raises(ValueError, match="schedule"):
        load.report_overload(tmp_path)
