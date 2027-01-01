"""Regenerate the portable demo from this project's measured results."""

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / "results"
data = {}


def read(file):
    with file.open(newline="", encoding="utf8") as handle:
        return list(csv.DictReader(handle))


sys.path.insert(0, str(ROOT.parent / "src"))
from llmserve.notes import make_notes  # noqa: E402

rows = read(ROOT / "wsl-overload" / "requests.csv")
for setup in ("limited line", "endless line"):
    data[setup] = {}
    for phase in ("overload", "normal again"):
        group = [r for r in rows if r["setup"] == setup and r["phase"] == phase]
        assert all(r["outcome"] in ("answered", "refused", "gave up") for r in group)
        data[setup][phase] = dict(
            sent=len(group),
            refused=sum(r["outcome"] == "refused" for r in group),
            abandoned=sum(r["outcome"] == "gave up" for r in group),
            waits=sorted(float(r["first_token_s"]) for r in group if r["outcome"] == "answered"),
        )
notes = make_notes(100, seed=11)
answers = read(ROOT / "wsl-quality" / "answers.csv")
data["examples"] = {}
for number in (58, 2):
    row = next(r for r in answers if r["item"] == f"note-{number}" and r["model"] == "1.5b-q4")
    text, answer = notes[number - 1]
    data["examples"][str(number)] = dict(text=text, expected=answer, reply=json.loads(row["reply"]))
assert data["examples"]["58"]["expected"]["minutes_down"] == 30
payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
(HERE / "data.js").write_text("const DATA = " + payload + ";\n", encoding="utf8")
print("Wrote", len(payload), "characters")
