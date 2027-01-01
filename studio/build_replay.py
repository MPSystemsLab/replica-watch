"""Pack the local fleet recordings for the static viewer. No requests are sent."""

import base64
import csv
import json
import math
import struct
from collections import Counter
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCENARIOS = ("slow", "kill", "freeze", "kill-single")


def ticks(value, unit):
    exact = Decimal(value) * unit
    if not exact.is_finite() or exact != int(exact) or not 0 <= exact <= 65535 * unit:
        raise ValueError("Invalid timing precision or range")
    return int(exact)


def trial(rows, meta, summary):
    """Each row is a planned time delta (100 µs), latency (10 µs), then replica and attempts."""
    binary = bytearray()
    last = 0
    histogram = Counter()
    retries = 0
    for row in rows:
        start = ticks(row["planned_s"], 10000)
        duration = ticks(row["latency_ms"], 100)
        attempts = int(row["attempts"])
        if row["outcome"] == "200":
            replica = ["", "replica-1", "replica-2", "replica-3"].index(row["replica"])
            if not 1 <= replica <= meta["replicas"] or attempts not in (1, 2):
                raise ValueError("Unrecognized successful request")
            histogram[str(math.ceil(duration / 100))] += 1
        elif row["outcome"] == "503" and not row["replica"] and attempts in (0, 1):
            replica = 0
        else:
            raise ValueError("Unrecognized outcome")
        if not 0 <= start - last <= 65535 or start > 300000 or duration > 65535:
            raise ValueError("Recording no longer fits the replay format")
        binary.extend(struct.pack("<HHB", start - last, duration, replica * 4 + attempts))
        last = start
        retries += attempts > 1
    if (len(rows), retries, dict(histogram)) != (
        summary["sent"],
        summary["retried"],
        summary["histogram"],
    ):
        raise ValueError("Request log and dashboard disagree")
    changes = meta["replicas_in_use"][summary["trial"]]
    if [n for _, n in changes] != (
        [3] if meta["how"] == "slow" else [meta["replicas"], meta["replicas"] - 1, meta["replicas"]]
    ) or changes != sorted(changes):
        raise ValueError("Unexpected router history")
    return {"pool": changes, "records": base64.b64encode(binary).decode("ascii")}


def build(root, dashboard):
    recordings = {}
    for name in SCENARIOS:
        folder = root / name
        meta = json.loads((folder / "drill.json").read_text(encoding="utf8"))
        size = 1 if name == "kill-single" else 3
        if (meta["hurt_at_s"], meta["rate"], meta["replicas"], meta["how"]) != (
            8,
            30 * size,
            size,
            name.split("-")[0],
        ):
            raise ValueError("Check the incident setup")
        with (folder / "requests.csv").open(encoding="utf8", newline="") as source:
            rows = list(csv.DictReader(source))
        if len(rows) != sum(s["sent"] for s in dashboard[name]) or len(dashboard[name]) != 3:
            raise ValueError("Unexpected trial count")
        recordings[name] = {
            "size": size,
            "rate": meta["rate"],
            "fault": meta["hurt_at_s"],
            "trials": [
                trial([r for r in rows if r["test"] == summary["trial"]], meta, summary)
                for summary in dashboard[name]
            ],
        }
    return recordings


if __name__ == "__main__":
    data = (HERE / "data.js").read_text(encoding="utf8").strip()
    runs = build(
        HERE.parent / "results", json.loads(data.removeprefix("const DATA = ").rstrip(";"))
    )
    payload = json.dumps(runs, separators=(",", ":"), allow_nan=False)
    (HERE / "recordings.js").write_text(
        "// Generated from the fleet drills by build_replay.py.\nconst FLEET_RUNS = "
        + payload
        + ";\n",
        encoding="utf8",
    )
