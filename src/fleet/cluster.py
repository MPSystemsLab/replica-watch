"""Run a router and several replicas as ordinary processes on this computer.

Like Kubernetes, it starts a replica again when one dies. Unlike Kubernetes, it is short
enough to read.

Run it with:  uv run python -m fleet.cluster --replicas 3
"""

import argparse
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from fleet.fault import slow_down

ROUTER_JAR = Path("router/target/router.jar")
ROUTER_PORT = 8080
FIRST_REPLICA_PORT = 8001
LOGS = Path("logs")


class LocalFleet:
    url = f"http://127.0.0.1:{ROUTER_PORT}"

    def __init__(self, replicas: int, router_settings: dict[str, str] | None = None):
        self.ports = [FIRST_REPLICA_PORT + n for n in range(replicas)]
        self.router_settings = router_settings or {}
        self.processes: list[subprocess.Popen] = []
        self.closing = threading.Event()

    def __enter__(self) -> "LocalFleet":
        if not ROUTER_JAR.exists():
            raise SystemExit("No router yet. Run: mvn -f router/pom.xml package")
        LOGS.mkdir(exist_ok=True)
        self.processes = [self.start_replica(port) for port in self.ports]
        addresses = ",".join(f"127.0.0.1:{port}" for port in self.ports)
        self.router = self.launch(
            ["java", "-jar", str(ROUTER_JAR)],
            "router",
            {"REPLICAS": addresses, "PORT": str(ROUTER_PORT), **self.router_settings},
        )
        self.supervisor = threading.Thread(target=self.restart_the_dead, daemon=True)
        self.supervisor.start()
        self.wait_until_ready(len(self.ports))
        return self

    def __exit__(self, *_) -> None:
        self.closing.set()
        self.supervisor.join()
        for process in [self.router, *self.processes]:
            process.kill()
            process.wait()

    def launch(self, command: list[str], name: str, settings: dict | None = None):
        with (LOGS / f"{name}.log").open("a") as log:
            return subprocess.Popen(
                command, env=os.environ | (settings or {}), stdout=log, stderr=log
            )

    def start_replica(self, port: int) -> subprocess.Popen:
        name = f"replica-{port - FIRST_REPLICA_PORT + 1}"
        command = [sys.executable, "-m", "fleet.replica", "--port", str(port), "--name", name]
        return self.launch(command, name, {"ALLOW_FAULTS": "1"})

    def restart_the_dead(self) -> None:
        while not self.closing.wait(0.1):
            for i, process in enumerate(self.processes):
                if process.poll() is not None:
                    self.processes[i] = self.start_replica(self.ports[i])

    def wait_until_ready(self, count: int, timeout_s: float = 60) -> None:
        give_up = time.monotonic() + timeout_s
        while ready_replicas(self.url) < count:
            if time.monotonic() > give_up:
                raise SystemExit(f"The fleet did not start. Look in {LOGS}/")
            time.sleep(0.1)

    # The ways to hurt replica 1. The drills call these.

    def kill(self) -> None:
        """End it instantly, as if the machine lost power."""
        self.processes[0].kill()

    def stop(self) -> None:
        """Ask it to stop, as a new release would. It may finish its work first."""
        self.processes[0].terminate()

    def freeze(self) -> None:
        """Suspend it. The connections stay open, but nothing answers."""
        self.processes[0].send_signal(signal.SIGSTOP)

    def slow(self) -> None:
        """Make every prediction take 200 ms longer. It still works, and still says "ready"."""
        slow_down(self.ports[0], 200)

    def undo(self, how: str) -> None:
        if how == "freeze":
            self.processes[0].send_signal(signal.SIGCONT)
        elif how == "slow":
            slow_down(self.ports[0], 0)


def ready_replicas(url: str) -> int:
    """Ask the router how many replicas it is using."""
    try:
        with urllib.request.urlopen(f"{url}/readyz", timeout=2) as reply:
            return int(reply.read().split()[0])
    except urllib.error.HTTPError:  # 503: none ready
        return 0
    except OSError:  # the router itself is not up yet
        return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a router and replicas on this computer")
    parser.add_argument("--replicas", type=int, default=3)
    args = parser.parse_args()
    with LocalFleet(args.replicas) as fleet:
        print(f"{args.replicas} replicas behind {fleet.url}. Press Ctrl+C to stop.")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            print("stopped")


if __name__ == "__main__":
    main()
