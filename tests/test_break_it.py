"""Break-it tests: push the replica's input checks and the report's promise math to their edges.

They add no behaviour. Each one pins what the existing code does at a boundary, and the
one marked xfail records a gap found while writing them. The pump data is invented.
"""

import json
import math

import pytest

from fleet.loadgen import Sent
from fleet.model import RANGES
from fleet.replica import BadRequest, parse_pump
from fleet.report import PROMISE_MS, percentile, summarize
from tests.conftest import PUMP, ask


def body(**changes) -> bytes:
    return json.dumps({**PUMP, **changes}).encode()


@pytest.mark.parametrize("name", list(RANGES))
def test_each_sensor_accepts_exactly_its_lowest_and_highest_value(name):
    low, high = RANGES[name]
    assert parse_pump(body(**{name: low}))[name] == low
    assert parse_pump(body(**{name: high}))[name] == high


@pytest.mark.parametrize("name", list(RANGES))
def test_each_sensor_refuses_a_value_just_outside_its_range(name):
    low, high = RANGES[name]
    for value in (low - 0.001, high + 0.001):
        with pytest.raises(BadRequest):
            parse_pump(body(**{name: value}))


@pytest.mark.parametrize("raw", [b"NaN", b"Infinity", b"-Infinity"])
def test_not_a_number_and_infinity_are_refused(raw):
    text = json.dumps(PUMP).replace("70", raw.decode(), 1).encode()
    with pytest.raises(BadRequest):
        parse_pump(text)


@pytest.mark.parametrize(
    "raw",
    [b"", b"[]", b"null", b'"pump"', b"{}", b"\xff\xfe", b'{"temperature_c": {"nested": 1}}'],
)
def test_malformed_bodies_are_refused_with_a_reason(raw):
    with pytest.raises(BadRequest):
        parse_pump(raw)


def test_a_missing_field_and_an_extra_field_are_both_refused():
    missing = {k: v for k, v in PUMP.items() if k != "age_hours"}
    with pytest.raises(BadRequest):
        parse_pump(json.dumps(missing).encode())
    with pytest.raises(BadRequest):
        parse_pump(body(extra=1))


def test_an_oversized_body_gets_413_and_the_replica_keeps_serving(replica):
    status, reply = ask(replica, "/v1/predict", b"{" + b" " * 5000 + b"}")
    assert status == 413 and "at most" in reply["error"]
    assert ask(replica, "/v1/predict", PUMP)[0] == 200


def sent(latency_ms, outcome="200"):
    return Sent("edge", 0.0, 0.0, latency_ms, outcome, "replica-1", 1)


def test_an_answer_at_exactly_the_promise_counts_as_on_time():
    assert summarize([sent(PROMISE_MS)])["good_share"] == 1.0
    assert summarize([sent(PROMISE_MS + 0.001)])["good_share"] == 0.0


def test_a_fast_refusal_never_counts_as_a_good_answer():
    numbers = summarize([sent(1, "503"), sent(1, "504"), sent(1, "500")])
    assert numbers["good_share"] == 0.0
    assert math.isnan(numbers["p99_ms"])  # no answered requests, so no latency to report


def test_percentile_of_one_value_and_of_no_values():
    assert percentile([7.0], 99) == 7.0
    assert math.isnan(percentile([], 50))


@pytest.mark.xfail(raises=ZeroDivisionError, strict=True,
                   reason="Known gap: summarize() divides by zero for a run with no requests.")
def test_summarizing_an_empty_run():
    summarize([])
