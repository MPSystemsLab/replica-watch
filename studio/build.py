"""Regenerate the portable demo from this project's measured results."""

import csv
import json
import math
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / "results"
data = {}


def read(file):
    with file.open(newline="", encoding="utf8") as handle:
        return list(csv.DictReader(handle))


for name in ("slow", "kill", "freeze", "kill-single"):
    rows = read(ROOT / name / "requests.csv")
    summaries = []
    for trial in sorted({r["test"] for r in rows}):
        group = [r for r in rows if r["test"] == trial]
        histogram = Counter(
            math.ceil(float(r["latency_ms"])) for r in group if r["outcome"] == "200"
        )
        retries = sum(int(r["attempts"]) > 1 for r in group)
        summaries.append(
            dict(
                trial=trial,
                histogram=dict(sorted(histogram.items())),
                sent=len(group),
                retried=retries,
            )
        )
    data[name] = summaries
assert sum(r["sent"] for r in data["slow"]) == 8079
payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
(HERE / "data.js").write_text("const DATA = " + payload + ";\n", encoding="utf8")
print("Wrote", len(payload), "characters")
