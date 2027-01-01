import threading
import time

import pytest

from tests.conftest import PUMP, ask


def test_a_prediction_matches_the_model(replica, model):
    assert ask(replica, "/v1/predict", PUMP) == (200, model.predict(PUMP))


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"[]",
        {},
        {**PUMP, "extra": 1},
        {**PUMP, "age_hours": "4000"},
        {**PUMP, "age_hours": True},
        {**PUMP, "temperature_c": 500},
        b'{"temperature_c": NaN, "vibration_mm_s": 5, "pressure_bar": 5, "age_hours": 1}',
    ],
)
def test_bad_input_is_the_callers_mistake(replica, body):
    assert ask(replica, "/v1/predict", body)[0] == 400
    assert ask(replica, "/v1/predict", PUMP)[0] == 200  # and the replica is still fine


def test_alive_is_not_the_same_as_ready(replica):
    model, replica.model = replica.model, None
    assert ask(replica, "/livez")[0] == 200
    assert ask(replica, "/readyz") == (503, {"status": "loading the model"})
    assert ask(replica, "/v1/predict", PUMP)[0] == 503

    replica.model = model
    assert ask(replica, "/readyz")[0] == 200


def test_a_draining_replica_says_not_ready_but_still_answers(replica):
    replica.draining = True
    assert ask(replica, "/readyz") == (503, {"status": "stopping"})
    assert ask(replica, "/v1/predict", PUMP)[0] == 200


def test_work_nobody_waits_for_is_skipped(replica):
    """The second request's time runs out while the first is still using the model."""
    replica.slow_s = 0.3
    first = threading.Thread(target=ask, args=(replica, "/v1/predict", PUMP))
    first.start()
    time.sleep(0.1)
    started = time.monotonic()
    status, _ = ask(replica, "/v1/predict", PUMP, {"X-Time-Left-Ms": "50"})
    assert status == 504
    # It waited for the first (0.2 s more) but did not spend another 0.3 s predicting.
    assert time.monotonic() - started < 0.4
    first.join()


def test_faults_need_permission(replica, monkeypatch):
    monkeypatch.delenv("ALLOW_FAULTS", raising=False)
    assert ask(replica, "/fault", {"slow_ms": 100})[0] == 404
    monkeypatch.setenv("ALLOW_FAULTS", "1")
    assert ask(replica, "/fault", {"slow_ms": 100})[0] == 200
    assert replica.slow_s == 0.1
