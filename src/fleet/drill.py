"""Hurt one replica while callers keep asking, and record what they notice.

  kill     the process is gone at once, as in a crash or power cut
  freeze   the process hangs: connections stay open, but nothing answers for 8 seconds
  slow     every prediction takes 200 ms longer for 8 seconds, but nothing looks broken
  stop     a polite request to stop, as when a new release replaces a replica

Run it with:  uv run python -m fleet.drill kill results/kill
Or against Kubernetes (see k8s/):  ... kill results/kubernetes-kill --kubernetes
"""

import argparse
import json
import threading
import time
from pathlib import Path

from fleet.cluster import LocalFleet, ready_replicas
from fleet.kubernetes import KubernetesFleet
from fleet.loadgen import run, save, warm_up
from fleet.report import describe_machine, write_drill_report

HURT_AT_S = 8
FAULT_LASTS_S = 8  # for freeze and slow
SECONDS = 30
RUNS = 3


class Watcher:
    """Notes every change in how many replicas the router is using."""

    def __init__(self, url: str):
        self.url = url
        self.changes: list[tuple[float, int]] = []  # (seconds since the start, replicas)
        self.done = threading.Event()
        self.began = time.monotonic()
        self.thread = threading.Thread(target=self.watch)
        self.thread.start()

    def watch(self) -> None:
        while not self.done.wait(0.05):
            count = ready_replicas(self.url)
            if not self.changes or self.changes[-1][1] != count:
                self.changes.append((round(time.monotonic() - self.began, 2), count))

    def stop(self) -> list[tuple[float, int]]:
        self.done.set()
        self.thread.join()
        return self.changes


def hurt_later(fleet, how: str) -> threading.Thread:
    def hurt() -> None:
        time.sleep(HURT_AT_S)
        getattr(fleet, how)()
        if how in ("freeze", "slow"):
            time.sleep(FAULT_LASTS_S)
            fleet.undo(how)

    thread = threading.Thread(target=hurt)
    thread.start()
    return thread


def main() -> None:
    parser = argparse.ArgumentParser(description="Hurt one replica under load")
    parser.add_argument("how", choices=["kill", "freeze", "slow", "stop"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--replicas", type=int, default=3)
    parser.add_argument("--rate", type=int, default=90, help="requests per second")
    parser.add_argument("--kubernetes", action="store_true")
    args = parser.parse_args()
    if args.kubernetes and args.how in ("freeze", "slow"):
        parser.error(f"the {args.how} drill only works with local processes")

    rows, changes = [], {}
    for number in range(1, RUNS + 1):
        fleet = KubernetesFleet() if args.kubernetes else LocalFleet(args.replicas)
        with fleet:
            warm_up(fleet.url)
            test = f"run {number}"
            watcher = Watcher(fleet.url)
            hurting = hurt_later(fleet, args.how)
            rows += run(fleet.url, [(args.rate, SECONDS)], test, seed=number)
            hurting.join()
            changes[test] = watcher.stop()
        print(f"{args.how}, {test} done", flush=True)

    save(rows, args.output / "requests.csv")
    about = {
        "how": args.how,
        "where": "Kubernetes" if args.kubernetes else "local processes",
        "replicas": args.replicas,
        "rate": args.rate,
        "hurt_at_s": HURT_AT_S,
        "replicas_in_use": changes,
    }
    (args.output / "drill.json").write_text(json.dumps(about, indent=2) + "\n")
    describe_machine(args.output)
    write_drill_report(args.output)


if __name__ == "__main__":
    main()
