"""Give 1 replica and then 3 replicas exactly the same load, at rising rates.

Run it with:  uv run python -m fleet.capacity results/capacity      (about 10 minutes)
"""

import sys
from pathlib import Path

from fleet.cluster import LocalFleet
from fleet.loadgen import run, save, warm_up
from fleet.report import describe_machine, write_capacity_report

FLEETS = [1, 3]
RATES = [20, 40, 60, 90, 120, 150, 180, 210]  # requests per second
SECONDS = 10
RUNS = 3


def main() -> None:
    folder = Path(sys.argv[1])
    rows = []
    # Take turns, so that a slow moment on this computer does not hit only one of the two.
    for number in range(1, RUNS + 1):
        for replicas in FLEETS:
            with LocalFleet(replicas) as fleet:
                warm_up(fleet.url)
                for rate in RATES:
                    test = f"{replicas} replicas, {rate}/s, run {number}"
                    # Same seed, same moments: both fleets see identical traffic.
                    rows += run(fleet.url, [(rate, SECONDS)], test, seed=number)
                    print(test, flush=True)
    save(rows, folder / "requests.csv")
    describe_machine(folder)
    write_capacity_report(folder)


if __name__ == "__main__":
    main()
