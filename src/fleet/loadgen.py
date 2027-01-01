"""Send requests at a planned rate, whether or not the service keeps up, and record each one.

Real callers do not coordinate, so the gaps between requests are random. That matters:
even at a modest average rate, a few requests sometimes land together and have to queue.
The same seed gives the same moments, so two setups can be given identical load.

Try it on a running fleet:  uv run python -m fleet.loadgen --rate 60 --seconds 20
"""

import argparse
import asyncio
import csv
import random
import time
from collections import Counter
from dataclasses import asdict, dataclass, fields
from pathlib import Path

import aiohttp

from fleet.model import FEATURES, make_pumps

CLIENT_TIMEOUT_S = 5


@dataclass
class Sent:
    test: str  # which part of the experiment this belongs to
    planned_s: float  # when it should have been sent, from the start of the test
    late_ms: float  # how far behind that plan the load generator was
    latency_ms: float  # from the PLANNED moment, so our own delays are never hidden
    outcome: str  # the status code, or the kind of failure
    replica: str
    attempts: int


def plan(phases: list[tuple[float, float]], seed: int) -> list[float]:
    """Turn [(requests per second, seconds), ...] into the moments to send at."""
    rng = random.Random(seed)
    moments, start = [], 0.0
    for rate, seconds in phases:
        moment = start + rng.expovariate(rate)
        while moment < start + seconds:
            moments.append(moment)
            moment += rng.expovariate(rate)
        start += seconds
    return moments


async def send_all(url: str, moments: list[float], test: str) -> list[Sent]:
    pumps = [dict(zip(FEATURES, pump, strict=True)) for pump in make_pumps(200, seed=7)[0].tolist()]
    timeout = aiohttp.ClientTimeout(total=CLIENT_TIMEOUT_S)
    connections = aiohttp.TCPConnector(limit=0)  # no limit: never hold a request back
    async with aiohttp.ClientSession(timeout=timeout, connector=connections) as session:
        began = time.perf_counter()

        async def send(number: int, planned: float) -> Sent:
            late = time.perf_counter() - began - planned
            replica, attempts = "", 0
            try:
                async with session.post(
                    f"{url}/v1/predict", json=pumps[number % len(pumps)]
                ) as reply:
                    await reply.read()
                    outcome = str(reply.status)
                    replica = reply.headers.get("X-Replica", "")
                    attempts = int(reply.headers.get("X-Attempts", 0))
            except TimeoutError:
                outcome = "timeout"
            except (aiohttp.ClientError, OSError) as error:
                outcome = type(error).__name__
            latency = time.perf_counter() - began - planned
            return Sent(
                test,
                round(planned, 4),
                round(late * 1000, 2),
                round(latency * 1000, 2),
                outcome,
                replica,
                attempts,
            )

        tasks = []
        for number, planned in enumerate(moments):
            await asyncio.sleep(max(0, began + planned - time.perf_counter()))
            tasks.append(asyncio.create_task(send(number, planned)))
        return await asyncio.gather(*tasks)


def run(url: str, phases: list[tuple[float, float]], test: str, seed: int = 1) -> list[Sent]:
    return asyncio.run(send_all(url, plan(phases, seed), test))


def warm_up(url: str) -> None:
    """The first requests are not typical: Java is still compiling itself. Do not count them."""
    run(url, [(40, 5)], "warm-up", seed=99)


def save(rows: list[Sent], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, [f.name for f in fields(Sent)], lineterminator="\n")
        writer.writeheader()
        writer.writerows(asdict(row) for row in rows)


def load(path: Path) -> list[Sent]:
    kinds = {f.name: f.type for f in fields(Sent)}
    with path.open() as file:
        return [Sent(**{k: kinds[k](v) for k, v in row.items()}) for row in csv.DictReader(file)]


def main() -> None:
    parser = argparse.ArgumentParser(description="Send load to a running fleet")
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    parser.add_argument("--rate", type=float, default=60, help="requests per second")
    parser.add_argument("--seconds", type=float, default=20)
    args = parser.parse_args()
    rows = run(args.url, [(args.rate, args.seconds)], "by hand")
    answered = sorted(row.latency_ms for row in rows if row.outcome == "200")
    print("Outcomes: ", dict(Counter(row.outcome for row in rows)))
    print("Replicas: ", dict(Counter(row.replica for row in rows if row.replica)))
    if answered:
        print(f"Middle:    {answered[len(answered) // 2]:.0f} ms, slowest {answered[-1]:.0f} ms")


if __name__ == "__main__":
    main()
