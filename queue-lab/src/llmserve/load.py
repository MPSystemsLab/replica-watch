"""What do callers notice when many ask at once? Everything here goes through the gateway.

batching   1, 4 or 8 callers who each ask again as soon as they have their answer.
           Compares an engine that writes one answer at a time with one that writes four.
overload   a minute with more requests than the service can handle, then a normal minute.
           Compares a line with a limit with one that lets everybody wait.

Run it (about 8 minutes each):
  uv run python -m llmserve.load batching results/my-batching
  uv run python -m llmserve.load overload results/my-overload
Add --report to rebuild only the report.
"""

import argparse
import asyncio
import json
import random
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from statistics import median

import httpx

from llmserve.engine import free_port
from llmserve.notes import make_notes
from llmserve.report import (
    BLUE,
    ORANGE,
    describe_machine,
    load,
    middle,
    percentile,
    save,
    setup,
    table,
    tidy,
)

MODEL = "1.5b-q4"
OUTPUT_TOKENS = 64
NO_LIMIT = 100_000


@contextmanager
def gateway(**options) -> Iterator[str]:
    """Run the real service as its own process."""
    port = free_port()
    flags = [f"--{name}={value}" for name, value in options.items()]
    command = [sys.executable, "-m", "llmserve.gateway", f"--model={MODEL}", f"--port={port}"]
    process = subprocess.Popen([*command, *flags], stdout=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(600):
            if process.poll() is not None:
                raise RuntimeError(f"The gateway exited during startup ({process.returncode})")
            try:
                if httpx.get(f"{url}/healthz").status_code == 200:
                    break
            except httpx.TransportError:
                pass
            time.sleep(0.2)
        else:
            raise TimeoutError("The gateway did not start")
        yield url
    finally:
        process.terminate()
        process.wait()


async def ask(http: httpx.AsyncClient, url: str, number: int, patience_s: float) -> dict:
    """Send one request and note what the caller sees. Every ending is recorded."""
    note = make_notes(1, seed=number)[0][0]
    prompt = f"{note}\n\nWrite a detailed report of at least 200 words about this for the manager."
    body = {"prompt": prompt, "max_tokens": OUTPUT_TOKENS}
    sent = time.perf_counter()
    first = last = None
    tokens, outcome = 0, "cut off"
    try:
        async with asyncio.timeout(patience_s) as patience:
            async with http.stream("POST", f"{url}/v1/generate", json=body) as reply:
                # A 200 only starts a stream. Require text and a complete final event.
                known = {200: "cut off", 503: "refused"}
                outcome = known.get(reply.status_code, f"status {reply.status_code}")
                event = ""
                async for line in reply.aiter_lines():
                    if reply.status_code != 200:
                        break
                    if line.startswith("event: "):
                        event = line.removeprefix("event: ")
                        if event == "error":
                            break
                        continue
                    if not line.startswith("data: "):
                        continue
                    data = json.loads(line.removeprefix("data: "))
                    if event == "text" and data.get("text"):
                        last = time.perf_counter()
                        if first is None:
                            first = last
                        patience.reschedule(asyncio.get_running_loop().time() + 65)
                    elif event == "done" and first is not None:
                        count = data.get("output_tokens")
                        if (
                            type(count) is int
                            and count > 0
                            and data.get("finish") in ("stop", "length")
                        ):
                            tokens, outcome = count, "answered"
                        break
    except TimeoutError:
        outcome = "gave up" if first is None else "cut off"
    except (ValueError, AttributeError):
        outcome = "invalid event"
    except httpx.HTTPError as error:
        outcome = type(error).__name__
    return {
        "outcome": outcome,
        "first_token_s": round(first - sent, 3) if first else "",
        "tokens": tokens,
        "tokens_per_s": round((tokens - 1) / (last - first), 2)
        if tokens > 1 and last > first
        else "",
        "ended_s": round(time.perf_counter() - sent, 3),
    }


# --- Batching ------------------------------------------------------------------------

ROUNDS = 3
CALLERS = [1, 4, 8]
REQUESTS = 8  # per level and round


async def closed_loop(url: str, callers: int, first_number: int) -> tuple[list[dict], float]:
    numbers = iter(range(first_number, first_number + REQUESTS))
    rows = []

    async def caller() -> None:
        for number in numbers:  # shared, so callers take the next one as they get free
            rows.append(await ask(http, url, number, patience_s=600))

    async with httpx.AsyncClient(timeout=None) as http:
        began = time.perf_counter()
        await asyncio.gather(*(caller() for _ in range(callers)))
        return rows, time.perf_counter() - began


def run_batching(folder: Path) -> None:
    rows = []
    for number in range(1, ROUNDS + 1):
        for slots in [1, 4] if number % 2 else [4, 1]:  # take turns going first
            with gateway(slots=slots, waiting=NO_LIMIT, patience=NO_LIMIT) as url:
                asyncio.run(closed_loop(url, 1, 90_000))  # warm-up, not counted
                for callers in CALLERS:
                    found, took = asyncio.run(
                        closed_loop(url, callers, number * 1000 + callers * REQUESTS)
                    )
                    setting = {"round": number, "slots": slots, "callers": callers}
                    rows += [{**setting, **row, "level_took_s": round(took, 2)} for row in found]
                    save(rows, folder / "requests.csv")
                    print(
                        setting,
                        f"{sum(r['tokens'] for r in found) / took:.1f} tokens/s",
                        flush=True,
                    )


def report_batching(folder: Path) -> None:
    rows = load(folder / "requests.csv")
    totals, delays, cells = {}, {}, []
    for slots in (1, 4):
        for callers in CALLERS:
            level = [r for r in rows if (r["slots"], r["callers"]) == (slots, callers)]
            by_round = [[r for r in level if r["round"] == n] for n in range(1, ROUNDS + 1)]
            if any(len(part) != REQUESTS for part in by_round):
                raise ValueError("Incomplete batching run")
            total = [sum(r["tokens"] for r in part) / part[0]["level_took_s"] for part in by_round]
            answered = [r for r in level if r["outcome"] == "answered"]
            waits = [r["first_token_s"] for r in answered]
            rates = [r["tokens_per_s"] for r in answered if r["tokens_per_s"] != ""]
            totals[slots, callers] = median(total)
            delays[slots, callers] = percentile(waits, 50)
            cells.append(
                [
                    slots,
                    callers,
                    middle(total),
                    f"{percentile(rates, 50):.1f}",
                    f"{percentile(waits, 50):.2f}",
                    f"{max(waits):.2f}" if waits else "n/a",
                    len(level) - len(answered),
                ]
            )
    header = ["Slots", "Callers", "Tokens/s, all together", "Tokens/s, each caller"]
    header += ["First token, middle, s", "First token, slowest, s", "Failed"]
    lines = [
        "# One answer at a time, or four together",
        "",
        "![Total speed and wait for first text](chart.png)",
        "",
        f"{MODEL}, {REQUESTS} requests per level in each of {ROUNDS} rounds, up to "
        f"{OUTPUT_TOKENS} tokens each. The total is the middle round, with the lowest and highest "
        "in brackets. The other columns cover all rounds.",
        "",
        *table(header, cells),
        *setup(folder),
        "- Callers, gateway and engine shared this one machine.",
    ]
    (folder / "report.md").write_text("\n".join(lines) + "\n")

    import matplotlib.pyplot as plt

    figure, (left, right) = plt.subplots(1, 2, figsize=(9, 3.4), layout="constrained")
    for offset, slots, color in [(-0.18, 1, ORANGE), (0.18, 4, BLUE)]:
        places = [i + offset for i in range(len(CALLERS))]
        label = "1 at a time" if slots == 1 else "4 together"
        left.bar(places, [totals[slots, c] for c in CALLERS], 0.34, color=color, label=label)
        waits = [delays[slots, c] for c in CALLERS]
        right.bar(places, waits, 0.34, color=color)
    tidy(left, "Tokens per second, all callers together", "Callers", "")
    tidy(right, "Seconds to the first token (middle)", "Callers", "")
    for axes in (left, right):
        axes.set_xticks(range(len(CALLERS)), CALLERS)
    left.legend(frameon=False, loc="upper left", ncols=2)
    left.margins(y=0.22)
    figure.savefig(folder / "chart.png", dpi=160)


# --- Overload ------------------------------------------------------------------------

# Above and below the rate measured with four slots and eight callers on WSL.
PHASES = [("overload", 4.5, 60), ("normal again", 0.5, 60)]  # name, requests/s, seconds
SETUPS = {
    "limited line": {"waiting": 4, "patience": 10},
    "endless line": {"waiting": NO_LIMIT, "patience": NO_LIMIT},
}
PROMISE_S = 10  # a good answer starts within this time and finishes
CALLER_PATIENCE_S = 30  # callers hang up if nothing has come by then


def plan(seed: int) -> list[tuple[float, str]]:
    """The moments to send at. Gaps are random, as with real callers, but the seed fixes them."""
    rng = random.Random(seed)
    moments, start = [], 0.0
    for name, rate, seconds in PHASES:
        moment = start + rng.expovariate(rate)
        while moment < start + seconds:
            moments.append((moment, name))
            moment += rng.expovariate(rate)
        start += seconds
    return moments


async def open_loop(url: str, seed: int) -> list[dict]:
    """Send on time, whether or not the service keeps up."""
    async with httpx.AsyncClient(timeout=None, limits=httpx.Limits(max_connections=None)) as http:
        began = time.perf_counter()

        async def send(number: int, moment: float, phase: str) -> dict:
            await asyncio.sleep(began + moment - time.perf_counter())
            sent = time.perf_counter() - began
            found = await ask(http, url, seed * 1000 + number, CALLER_PATIENCE_S)
            return {
                "phase": phase,
                "scheduled_s": round(moment, 3),
                "sent_s": round(sent, 3),
                **found,
            }

        jobs = [send(i, *planned) for i, planned in enumerate(plan(seed))]
        return await asyncio.gather(*jobs)


def run_overload(folder: Path) -> None:
    rows = []
    for number in (1, 2):
        order = list(SETUPS) if number == 1 else list(reversed(SETUPS))
        for name in order:
            options = SETUPS[name]
            with gateway(slots=4, **options) as url:
                asyncio.run(closed_loop(url, 4, 90_000))  # warm-up, not counted
                found = asyncio.run(open_loop(url, seed=number))
            rows += [{"round": number, "setup": name, **row} for row in found]
            save(rows, folder / "requests.csv")
            print(number, name, sum(map(is_good, found)), "good of", len(found), flush=True)


def is_good(row: dict) -> bool:
    return row["outcome"] == "answered" and row["first_token_s"] <= PROMISE_S


def report_overload(folder: Path) -> None:
    rows = load(folder / "requests.csv")
    for number in (1, 2):
        expected = [(round(t, 3), phase) for t, phase in plan(number)]
        for name in SETUPS:
            actual = [
                (r["scheduled_s"], r["phase"])
                for r in rows
                if (r["round"], r["setup"]) == (number, name)
            ]
            if actual != expected:
                raise ValueError("Incomplete overload run or different arrival schedule")
    cells = []
    for phase, *_ in PHASES:
        for name in SETUPS:
            part = [r for r in rows if (r["phase"], r["setup"]) == (phase, name)]
            answered = [r["first_token_s"] for r in part if r["outcome"] == "answered"]
            refused = [r["ended_s"] for r in part if r["outcome"] == "refused"]
            cells.append(
                [
                    phase,
                    name,
                    len(part),
                    f"{sum(map(is_good, part))} ({sum(map(is_good, part)) / len(part):.0%})",
                    len(answered) - sum(map(is_good, part)),
                    len(refused),
                    sum(r["outcome"] == "gave up" for r in part),
                    sum(r["outcome"] not in ("answered", "refused", "gave up") for r in part),
                    f"{percentile(answered, 50):.2f}" if answered else "n/a",
                    f"{percentile(answered, 95):.2f}" if answered else "n/a",
                ]
            )
    header = ["Phase", "Setup", "Sent", "Good", "Late", "Refused", "Gave up", "Other failures"]
    header += ["First token p50, s", "p95, s"]
    phases = ", then ".join(f"{rate} requests/s for {seconds} s" for _, rate, seconds in PHASES)
    lines = [
        "# More requests than it can handle",
        "",
        "![Wait for the first token over time](chart.png)",
        "",
        f"{phases}. Both setups got the same planned arrivals in 2 rounds. "
        f"Good means the first token came within {PROMISE_S} s and the answer finished. Callers "
        f"hang up after {CALLER_PATIENCE_S} s without a token. Waits are of answered requests.",
        "",
        *table(header, cells),
        *setup(folder),
        f"- {MODEL}, 4 slots, up to {OUTPUT_TOKENS} tokens per answer.",
        f"- Max scheduling delay: {max(r['sent_s'] - r['scheduled_s'] for r in rows):.3f} s.",
        "- Callers, gateway and engine shared this one machine.",
    ]
    (folder / "report.md").write_text("\n".join(lines) + "\n")

    import matplotlib.pyplot as plt

    figure, charts = plt.subplots(1, 2, figsize=(9, 3.4), sharey=True, layout="constrained")
    for axes, name in zip(charts, SETUPS, strict=True):
        part = [r for r in rows if r["setup"] == name]
        for outcome, color, label in [
            ("answered", BLUE, "answered"),
            ("refused", "#b5b5b5", "refused"),
            ("gave up", ORANGE, "caller gave up"),
        ]:
            points = [r for r in part if r["outcome"] == outcome]
            waits = [r["first_token_s"] if outcome == "answered" else r["ended_s"] for r in points]
            axes.scatter([r["sent_s"] for r in points], waits, s=14, color=color, label=label)
        axes.axvspan(0, PHASES[0][2], color=ORANGE, alpha=0.08, linewidth=0)
        axes.axhline(PROMISE_S, color="#666666", linewidth=0.8, linestyle="--")
        tidy(axes, name.capitalize(), "Second it was sent", "Seconds waited")
    charts[0].set_ylim(0, CALLER_PATIENCE_S + 2)
    charts[1].set_ylabel("")
    handles, labels = charts[1].get_legend_handles_labels()
    figure.legend(handles, labels, frameon=False, loc="outside lower center", ncols=3)
    figure.savefig(folder / "chart.png", dpi=160)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Measure the service with many callers")
    parser.add_argument("experiment", choices=["batching", "overload"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--report", action="store_true", help="only rebuild the report")
    args = parser.parse_args()
    if not args.report:
        describe_machine(args.folder)
        {"batching": run_batching, "overload": run_overload}[args.experiment](args.folder)
    {"batching": report_batching, "overload": report_overload}[args.experiment](args.folder)
