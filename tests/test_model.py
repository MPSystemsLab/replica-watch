import json
import shutil

import pytest

from fleet.model import FOLDER, Model
from tests.conftest import PUMP


def test_the_model_beats_the_baseline_by_far(model):
    record = json.loads((FOLDER / "metadata.json").read_text())
    assert record["test_mae_hours"] < record["baseline_mae_hours"] / 5


def test_a_known_pump_gets_the_known_answer(model):
    answer = model.predict(PUMP)
    # The hidden rule gives 10000 - 0.7 * 4000 - 40 * 5.25**2 = 6097.5 hours.
    assert answer["hours_left"] == pytest.approx(6097.5, abs=300)
    assert answer["likely_low"] < answer["hours_left"] < answer["likely_high"]


def test_a_damaged_model_file_is_refused(model, tmp_path):
    folder = tmp_path / "model"
    shutil.copytree(FOLDER, folder)
    with (folder / "model.joblib").open("ab") as file:
        file.write(b"x")
    with pytest.raises(ValueError, match="fingerprint"):
        Model(folder)
