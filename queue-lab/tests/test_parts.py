"""The parts that decide what counts as right, and what the reports say."""

import hashlib
from dataclasses import replace

import pytest

from llmserve import models
from llmserve.load import is_good, plan
from llmserve.notes import is_right, make_notes, read_reply
from llmserve.quality import likely_range
from llmserve.report import load, percentile, save

FACTS = {"machine": "Press 4", "problem": "leak", "minutes_down": 45, "part_ordered": True}


def test_notes_are_the_same_every_time_and_contain_their_facts():
    notes = make_notes(100, seed=11)
    assert notes == make_notes(100, seed=11)
    assert all(text.startswith(facts["machine"]) for text, facts in notes)


@pytest.mark.parametrize(
    "text",
    [
        '{"machine": "Press 4", "minutes_down": 45}',
        'Here it is:\n```json\n{"machine": "Press 4", "minutes_down": 45}\n```',
    ],
)
def test_reply_is_found_inside_other_text(text):
    assert read_reply(text) == {"machine": "Press 4", "minutes_down": 45}


@pytest.mark.parametrize("text", ["", "It was Press 4.", '{"machine": "Press 4"', "{45}"])
def test_broken_json_is_no_reply(text):
    assert read_reply(text) is None


def test_scoring_is_strict_about_values_and_types():
    assert all(is_right(FACTS, FACTS).values())
    wrong = {"machine": "Press 4", "problem": "jam", "minutes_down": "45", "part_ordered": 1}
    assert is_right(wrong, FACTS) == {
        "machine": True,
        "problem": False,
        "minutes_down": False,
        "part_ordered": False,
    }
    assert not any(is_right(None, FACTS).values())


def test_likely_range_shows_when_a_difference_could_be_luck():
    low, high = likely_range([1] * 5 + [-1] * 4 + [0] * 91)
    assert low < 0 < high
    low, high = likely_range([-1] * 30 + [0] * 70)
    assert high < 0


def test_a_swapped_model_file_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(models, "FOLDER", tmp_path)
    good = hashlib.sha256(b"weights").hexdigest()
    model = replace(models.MODELS["1.5b-q4"], file="m.gguf", sha256=good)
    with pytest.raises(models.WrongFile, match="missing"):
        models.check(model)
    model.path.write_bytes(b"weights")
    assert models.check(model) == model.path
    model.path.write_bytes(b"other weights")
    with pytest.raises(models.WrongFile, match="fingerprint"):
        models.check(model)


def test_only_a_finished_answer_that_started_in_time_is_good():
    assert is_good({"outcome": "answered", "first_token_s": 9.9})
    assert not is_good({"outcome": "answered", "first_token_s": 10.1})
    assert not is_good({"outcome": "cut off", "first_token_s": 1.0})
    assert not is_good({"outcome": "refused", "first_token_s": ""})


def test_both_setups_get_the_same_moments():
    assert plan(seed=1) == plan(seed=1)
    assert plan(seed=1) != plan(seed=2)


def test_percentile_and_csv_round_trip(tmp_path):
    assert percentile([5, 1, 3], 50) == 3
    assert percentile(list(range(1, 101)), 95) == 95
    save([{"a": 1.5, "b": "x", "c": ""}], tmp_path / "rows.csv")
    assert load(tmp_path / "rows.csv") == [{"a": 1.5, "b": "x", "c": ""}]
