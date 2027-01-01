"""Turn raw records into tables and charts. Every number comes from requests.csv.

Rebuild a report with:  uv run python -m fleet.report results/kill
"""

import json
import math
import os
import platform
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

from fleet.loadgen import Sent, load

# The promise (our "service level objective", SLO): 99% of requests get an answer
# within 250 ms. A refusal, an error and a late answer all count against it.
PROMISE_MS = 250
PROMISE_SHARE = 0.99

INK, QUIET, GRID = "#191919", "#666666", "#e5e5e5"
BLUE, ORANGE, RED = "#257de0", "#f47230", "#ec4647"


# --- Numbers -------------------------------------------------------------------------


def percentile(values: list[float], percent: float) -> float:
    """The smallest value that at least `percent` of the values do not exceed."""
    if not values:
        return math.nan
    rank = math.ceil(len(values) * percent / 100)
    return sorted(values)[max(rank, 1) - 1]


def is_good(row: Sent) -> bool:
    return row.outcome == "200" and row.latency_ms <= PROMISE_MS


def summarize(rows: list[Sent]) -> dict:
    answered = [row.latency_ms for row in rows if row.outcome == "200"]
    return {
        "sent": len(rows),
        "good_share": sum(map(is_good, rows)) / len(rows),
        "refused": sum(row.outcome == "503" for row in rows),
        "other_failures": sum(row.outcome not in ("200", "503") for row in rows),
        "retried": sum(row.attempts > 1 for row in rows),
        # Percentiles of answered requests only. Read them next to the failures.
        "p50_ms": percentile(answered, 50),
        "p95_ms": percentile(answered, 95),
        "p99_ms": percentile(answered, 99),
        "slowest_ms": max(answered, default=math.nan),
    }


def by_test(rows: list[Sent]) -> dict[str, list[Sent]]:
    groups = defaultdict(list)
    for row in rows:
        groups[row.test].append(row)
    return groups


def share(value: float) -> str:
    return f"{value * 100:.1f}%"


def middle(values: list[float], show=lambda v: f"{v:.0f}") -> str:
    """The middle run, with the lowest and highest in brackets."""
    return f"{show(median(values))} ({show(min(values))} to {show(max(values))})"


def table(header: list[str], rows: list[list]) -> list[str]:
    lines = [header, ["---"] * len(header), *rows]
    return ["| " + " | ".join(map(str, line)) + " |" for line in lines]


# --- The machine ---------------------------------------------------------------------


def describe_machine(folder: Path) -> None:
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
        "RAM": f"{memory_kb / 1024**2:.1f} GB",
        "OS": platform.platform(),
        "Code revision": revision or "unknown",
    }
    (folder / "machine.json").write_text(json.dumps(machine, indent=2) + "\n")


def setup(folder: Path, rows: list[Sent]) -> list[str]:
    machine = json.loads((folder / "machine.json").read_text())
    late = percentile([row.late_ms for row in rows], 99)
    return [
        "",
        "## Setup",
        "",
        *(f"- {name}: {value}" for name, value in machine.items()),
        f"- 99% of requests left the load generator within {late:.1f} ms of their planned moment. "
        "Latency is counted from the planned moment.",
        "- Callers, router and replicas shared this one machine.",
        "",
    ]


# --- Charts --------------------------------------------------------------------------


def new_chart(rows: int, columns: int, size: tuple[float, float], **options):
    import matplotlib

    matplotlib.use("Agg")  # draw to a file, no screen needed
    import matplotlib.pyplot as plt

    figure, axes = plt.subplots(rows, columns, figsize=size, dpi=150, **options)
    for ax in axes.flat if hasattr(axes, "flat") else [axes]:
        ax.tick_params(colors=QUIET, length=0)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color("#cccccc")
    return figure, axes


def title(ax, text: str) -> None:
    ax.set_title(text, loc="left", color=INK, fontsize=11)


def reference_line(ax, value: float, name: str) -> None:
    ax.axhline(value, color=QUIET, linewidth=1.5, dashes=(4, 2.7), zorder=1.5)
    ax.annotate(
        name,
        (1, value),
        xycoords=("axes fraction", "data"),
        xytext=(0, 4),
        textcoords="offset points",
        ha="right",
        color=QUIET,
        fontsize=9,
    )


# --- Capacity: 1 replica against 3 ----------------------------------------------------


def write_capacity_report(folder: Path) -> None:
    rows = load(folder / "requests.csv")
    runs = defaultdict(list)  # (replicas, rate) -> one summary per run
    for test, group in by_test(rows).items():
        replicas, rate = test.split(" replicas, ")
        runs[int(replicas), int(rate.split("/")[0])].append(summarize(group))
    fleets = sorted({replicas for replicas, _ in runs})
    rates = sorted({rate for _, rate in runs})

    def middle_share(replicas: int, rate: int) -> float:
        return median(run["good_share"] for run in runs[replicas, rate])

    capacity = {}
    for replicas in fleets:
        capacity[replicas] = 0
        for rate in rates:
            if middle_share(replicas, rate) < PROMISE_SHARE:
                break
            capacity[replicas] = rate

    lines = [
        "# One replica against three",
        "",
        f"The promise: {PROMISE_SHARE:.0%} of requests answered within {PROMISE_MS} ms. "
        "Highest tested rate that keeps it: "
        + ", ".join(f"**{capacity[n]}/s with {n}**" for n in fleets)
        + ".",
        "",
        "Each cell is the middle of the runs, with the lowest and highest in brackets.",
        "",
        "![Share of good answers and p99 by request rate](chart.png)",
        "",
    ]
    for replicas in fleets:
        lines += [f"## {replicas} replica{'s' if replicas > 1 else ''}", ""]
        body = []
        for rate in rates:
            group = runs[replicas, rate]

            def column(name: str, group=group) -> list[float]:
                return [run[name] for run in group]

            body.append(
                [
                    rate,
                    middle(column("good_share"), share),
                    middle(column("p50_ms")),
                    middle(column("p95_ms")),
                    middle(column("p99_ms")),
                    f"{sum(column('refused'))} of {sum(column('sent'))}",
                    sum(column("other_failures")),
                ]
            )
        lines += table(
            [
                "Requests/s",
                f"Answered within {PROMISE_MS} ms",
                "p50 ms",
                "p95 ms",
                "p99 ms",
                "Refused, queue full",
                "Other failures",
            ],
            body,
        )
        lines.append("")
    (folder / "report.md").write_text("\n".join(lines + setup(folder, rows)))

    figure, (left, right) = new_chart(1, 2, (10.5, 4.2))
    for replicas, color in zip(fleets, [ORANGE, BLUE], strict=True):
        name = f"{replicas} replica{'s' if replicas > 1 else ''}"
        style = {"color": color, "linewidth": 2, "marker": "o", "markersize": 6, "label": name}
        left.plot(rates, [middle_share(replicas, r) * 100 for r in rates], **style)
        right.plot(rates, [median(x["p99_ms"] for x in runs[replicas, r]) for r in rates], **style)
    title(left, f"Requests answered within {PROMISE_MS} ms (%)")
    left.set_ylim(0, 108)
    reference_line(left, PROMISE_SHARE * 100, "")
    left.annotate("promise: 99%", (rates[0], 91), color=QUIET, fontsize=9)
    title(right, "p99 of answered requests (ms)")
    right.set_ylim(0, 300)
    reference_line(right, PROMISE_MS, f"promise: {PROMISE_MS} ms")
    for ax in (left, right):
        ax.set_xlabel("Requests per second", color=QUIET)
    left.legend(frameon=False, loc="lower left", labelcolor=INK)
    figure.tight_layout(w_pad=3)
    figure.savefig(folder / "chart.png")


# --- Overload: with and without protection --------------------------------------------


def write_overload_report(folder: Path) -> None:
    from fleet.overload import PHASES

    rows = load(folder / "requests.csv")
    phases, start = [], 0
    for (rate, seconds), name in zip(PHASES, ["Before", "Overload", "After"], strict=True):
        phases.append((name, rate, start, start + seconds))
        start += seconds

    body = []
    for test, group in by_test(rows).items():
        for name, rate, begin, end in phases:
            part = summarize([row for row in group if begin <= row.planned_s < end])
            body.append(
                [
                    test,
                    f"{name}, {rate}/s",
                    share(part["good_share"]),
                    f"{part['p50_ms']:.0f}",
                    f"{part['p99_ms']:.0f}",
                    part["refused"],
                    part["other_failures"],
                    part["sent"],
                ]
            )
    lines = [
        "# Ten seconds of overload",
        "",
        "Three replicas, the same requests at the same moments, one run of each. "
        '"No limits" accepts every request. "Eager retries" tries three times without a budget. '
        '"Unprotected" does both, and does not tell replicas when the caller has stopped waiting.',
        "",
        "![Good answers per second, with and without protection](chart.png)",
        "",
        *table(
            [
                "Router",
                "Phase",
                f"Answered within {PROMISE_MS} ms",
                "p50 ms",
                "p99 ms",
                "Refused",
                "Other failures",
                "Sent",
            ],
            body,
        ),
        *setup(folder, rows),
    ]
    (folder / "report.md").write_text("\n".join(lines))

    figure, ax = new_chart(1, 1, (10, 4.2))
    _, _, begin, end = phases[1]
    ax.axvspan(begin, end, color="#f0f0f0", zorder=0)
    ax.annotate(f"{phases[1][1]} requests/s", (begin + 0.2, 197), color=QUIET, fontsize=9, va="top")
    ax.annotate(f"{phases[2][1]} requests/s", (end + 0.2, 197), color=QUIET, fontsize=9, va="top")
    ax.annotate(f"{phases[0][1]} requests/s", (0.2, 197), color=QUIET, fontsize=9, va="top")
    groups = by_test(rows)
    for test, color in [("protected", BLUE), ("unprotected", ORANGE)]:
        good = [0] * start
        for row in groups[test]:
            good[int(row.planned_s)] += is_good(row)
        middles = [second + 0.5 for second in range(start)]
        ax.plot(middles, good, color=color, linewidth=2, label=test)
    title(ax, f"Requests answered within {PROMISE_MS} ms, per second of sending")
    ax.set_ylim(0, 200)
    ax.set_xlim(0, start)
    ax.set_xlabel("Seconds", color=QUIET)
    ax.legend(frameon=False, loc="center right", bbox_to_anchor=(1, 0.25), labelcolor=INK)
    figure.tight_layout()
    figure.savefig(folder / "chart.png")


# --- Drills: hurting a replica --------------------------------------------------------


def recovery(changes: list, hurt_at: float) -> tuple[str, str]:
    """When the router dropped the replica, and when the whole fleet was in use again."""
    full = changes[0][1]
    dropped = next((at for at, count in changes if at >= hurt_at and count < full), None)
    if dropped is None:
        return "never", "always"
    lows = [i for i, (_, count) in enumerate(changes) if count < full]
    back = changes[lows[-1] + 1][0] if lows[-1] + 1 < len(changes) else None
    return f"{dropped - hurt_at:.1f} s", f"{back - hurt_at:.1f} s" if back else "not in this run"


def write_drill_report(folder: Path) -> None:
    about = json.loads((folder / "drill.json").read_text())
    rows = load(folder / "requests.csv")
    hurt_at, tests = about["hurt_at_s"], by_test(rows)

    body = []
    for test, group in tests.items():
        numbers = summarize(group)
        dropped, back = recovery(about["replicas_in_use"][test], hurt_at)
        body.append(
            [
                test,
                numbers["sent"],
                numbers["refused"] + numbers["other_failures"],
                numbers["retried"],
                share(numbers["good_share"]),
                f"{numbers['p99_ms']:.0f}",
                f"{numbers['slowest_ms']:.0f}",
                dropped,
                back,
            ]
        )
    count = about["replicas"]
    lines = [
        f"# Drill: {about['how']}",
        "",
        f"{count} replica{'s' if count > 1 else ''} as {about['where']}, {about['rate']} requests "
        f"a second. The {about['how']} came {hurt_at} seconds in. Times are counted from there.",
        "",
        "![Each request over time, and the replicas in use](chart.png)",
        "",
        *table(
            [
                "",
                "Sent",
                "Failed",
                "Retried",
                f"Answered within {PROMISE_MS} ms",
                "p99 ms",
                "Slowest answer ms",
                "Replica out of use after",
                "All in use after",
            ],
            body,
        ),
        *setup(folder, rows),
    ]
    (folder / "report.md").write_text("\n".join(lines))

    test, group = next(iter(tests.items()))
    changes = about["replicas_in_use"][test]
    end = max(row.planned_s for row in group)
    figure, (top, bottom) = new_chart(
        2, 1, (10, 5.2), sharex=True, gridspec_kw={"height_ratios": [3, 1]}
    )
    for name, color, size, wanted in [("answered", BLUE, 9, True), ("failed", RED, 22, False)]:
        chosen = [row for row in group if (row.outcome == "200") == wanted]
        if chosen:
            top.scatter(
                [row.planned_s for row in chosen],
                [row.latency_ms for row in chosen],
                s=size,
                color=color,
                linewidth=0,
                label=f"{name} ({len(chosen):,})",
                marker="o" if wanted else "X",
            )
    title(top, f"Each request: how long it took (ms), {test}")
    top.set_ylim(0, max(300, max(row.latency_ms for row in group) * 1.1))
    reference_line(top, PROMISE_MS, f"promise: {PROMISE_MS} ms")
    top.legend(frameon=False, loc="upper left", labelcolor=INK)
    times = [max(at, 0) for at, _ in changes] + [end]
    counts = [n for _, n in changes] + [changes[-1][1]]
    bottom.step(times, counts, where="post", color=BLUE, linewidth=2)
    title(bottom, "Replicas the router is using")
    bottom.set_ylim(0, count + 0.5)
    bottom.set_yticks(range(count + 1))
    bottom.set_xlabel(f"Seconds. The {about['how']} comes at {hurt_at}.", color=QUIET)
    for ax in (top, bottom):
        ax.axvline(hurt_at, color=QUIET, linewidth=1)
    top.set_xlim(0, end)
    figure.tight_layout()
    figure.savefig(folder / "chart.png")


def main() -> None:
    folder = Path(sys.argv[1])
    if (folder / "drill.json").exists():
        write_drill_report(folder)
    elif "overload" in folder.name:
        write_overload_report(folder)
    else:
        write_capacity_report(folder)
    print(f"Wrote {folder}/report.md")


if __name__ == "__main__":
    main()
