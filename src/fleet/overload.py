"""Send twice the load the fleet can handle for ten seconds, with and without protection.

The question is not only what happens during the overload. It is also whether the service
gets better by itself once the load is normal again.

Run it with:  uv run python -m fleet.overload results/overload      (about 4 minutes)
"""

import sys
from pathlib import Path

from fleet.cluster import LocalFleet
from fleet.loadgen import run, save, warm_up
from fleet.report import describe_machine, write_overload_report

PHASES = [(90, 10), (350, 10), (90, 20)]  # (requests per second, seconds)
NO_LIMITS = {"IN_FLIGHT_PER_REPLICA": "100000", "QUEUE_PER_REPLICA": "100000"}
EAGER_RETRIES = {"MAX_ATTEMPTS": "3", "RETRY_BUDGET": "3"}
SETTINGS = {
    "protected": {},  # the router's normal settings
    "no limits": NO_LIMITS,  # accept everything, never say no
    "eager retries": EAGER_RETRIES,  # try three times, without a budget
    # All of it at once, and replicas are not told when the caller has stopped waiting.
    "unprotected": NO_LIMITS | EAGER_RETRIES | {"SEND_TIME_LEFT": "false"},
}


def main() -> None:
    folder = Path(sys.argv[1])
    rows = []
    for name, settings in SETTINGS.items():
        with LocalFleet(3, settings) as fleet:
            warm_up(fleet.url)
            rows += run(fleet.url, PHASES, name)
            print(name, "done", flush=True)
    save(rows, folder / "requests.csv")
    describe_machine(folder)
    write_overload_report(folder)


if __name__ == "__main__":
    main()
