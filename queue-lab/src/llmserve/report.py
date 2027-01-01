"""What every experiment's report shares: raw data in, numbers and tables out."""

import csv
import json
import math
import os
import platform
import subprocess
from pathlib import Path
from statistics import median

from llmserve.engine import THREADS

INK, QUIET, GRID = "#191919", "#666666", "#e5e5e5"
BLUE, ORANGE, GREEN = "#257de0", "#f47230", "#2a9d6f"


def percentile(values: list[float], percent: float) -> float:
    """The smallest value that at least `percent` of the values do not exceed."""
    if not values:
        return math.nan
    rank = math.ceil(len(values) * percent / 100)
    return sorted(values)[max(rank, 1) - 1]


def middle(values: list[float], digits: int = 1) -> str:
    """The middle run, with the lowest and highest in brackets."""
    return f"{median(values):.{digits}f} ({min(values):.{digits}f} to {max(values):.{digits}f})"


def table(header: list[str], rows: list[list]) -> list[str]:
    lines = [header, ["---"] * len(header), *rows]
    return ["| " + " | ".join(map(str, line)) + " |" for line in lines]


def save(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def load(path: Path) -> list[dict]:
    """Numbers come back as numbers, everything else as text."""

    def value(text: str):
        try:
            return float(text)
        except ValueError:
            return text

    with path.open() as file:
        return [{key: value(text) for key, text in row.items()} for row in csv.DictReader(file)]


def describe_machine(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    cpu = next(
        line.split(":", 1)[1].strip()
        for line in Path("/proc/cpuinfo").read_text().splitlines()
        if line.startswith("model name")
    )
    memory_kb = int(Path("/proc/meminfo").read_text().split()[1])
    revision = subprocess.run(
        ["git", "describe", "--always", "--dirty", "--exclude=*"], capture_output=True, text=True
    ).stdout.strip()
    machine = {
        "CPU": f"{cpu} ({os.cpu_count()} threads)",
        "RAM": f"{memory_kb / 1024**2:.1f} GiB visible to Linux",
        "OS": platform.platform(),
        "Engine": "llama.cpp v1.2.0, CPU only",
        "Engine threads": THREADS,
        "Code revision": revision or "unknown",
    }
    (folder / "machine.json").write_text(json.dumps(machine, indent=2) + "\n")


def setup(folder: Path) -> list[str]:
    machine = json.loads((folder / "machine.json").read_text())
    return ["", "## Setup", "", *(f"- {name}: {value}" for name, value in machine.items())]


def tidy(axes, title: str, x: str, y: str) -> None:
    """One plain look for every chart."""
    axes.set_title(title, loc="left", color=INK, fontsize=11)
    axes.set_xlabel(x, color=QUIET)
    axes.set_ylabel(y, color=QUIET)
    axes.tick_params(colors=QUIET, length=0)
    axes.grid(axis="y", color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)
    axes.spines[:].set_visible(False)
