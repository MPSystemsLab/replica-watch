import pytest

from fleet.loadgen import Sent, load, plan, save
from fleet.report import percentile, recovery, summarize


def sent(latency_ms: float, outcome: str = "200", attempts: int = 1) -> Sent:
    return Sent("a test", 0.0, 0.0, latency_ms, outcome, "replica-1", attempts)


def test_the_same_seed_gives_the_same_moments():
    assert plan([(50, 10)], seed=1) == plan([(50, 10)], seed=1)
    assert plan([(50, 10)], seed=1) != plan([(50, 10)], seed=2)


def test_the_plan_follows_the_rate_of_each_phase():
    moments = plan([(100, 10), (10, 10)], seed=1)
    assert moments == sorted(moments)
    assert sum(m < 10 for m in moments) == pytest.approx(1000, rel=0.1)
    assert sum(m >= 10 for m in moments) == pytest.approx(100, rel=0.3)


def test_late_refused_and_failed_requests_all_break_the_promise():
    rows = [sent(20), sent(251), sent(1, "503"), sent(1000, "504")]
    numbers = summarize(rows)
    assert numbers["good_share"] == 0.25
    assert (numbers["refused"], numbers["other_failures"]) == (1, 1)
    assert numbers["slowest_ms"] == 251  # percentiles cover answered requests only


def test_percentile():
    assert percentile([4, 1, 3, 2], 50) == 2
    assert percentile([4, 1, 3, 2], 99) == 4


def test_recovery_times_count_from_the_moment_of_the_fault():
    changes = [[0.1, 3], [8.2, 2], [8.5, 3], [8.7, 2], [11.0, 3]]
    assert recovery(changes, hurt_at=8) == ("0.2 s", "3.0 s")
    assert recovery([[0.1, 3], [8.2, 2]], hurt_at=8) == ("0.2 s", "not in this run")
    assert recovery([[0.1, 3]], hurt_at=8) == ("never", "always")


def test_records_survive_a_round_trip(tmp_path):
    rows = [sent(20.5), sent(3, "timeout", 0)]
    save(rows, tmp_path / "requests.csv")
    assert load(tmp_path / "requests.csv") == rows
