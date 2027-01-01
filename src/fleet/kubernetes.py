"""Let the drills hurt a replica that runs in the local Kubernetes cluster from k8s/."""

import subprocess
import time

from fleet.cluster import ready_replicas

REPLICAS = 3


def output_of(*command: str) -> str:
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def kubectl(*arguments: str) -> str:
    return output_of("kubectl", "--context", "kind-fleet", *arguments)


def on_the_node(*command: str) -> str:
    """Run something on the cluster's one machine, which is itself a Docker container."""
    return output_of("docker", "exec", "fleet-control-plane", *command)


class KubernetesFleet:
    url = "http://127.0.0.1:8088"  # the port that k8s/cluster.yaml opens on this computer

    def __enter__(self) -> "KubernetesFleet":
        kubectl("rollout", "status", "deployment/replica", "--timeout=60s")
        give_up = time.monotonic() + 60
        while ready_replicas(self.url) != REPLICAS:
            if time.monotonic() > give_up:
                raise SystemExit("The router does not see three ready replicas")
            time.sleep(0.2)
        return self

    def __exit__(self, *_) -> None:
        pass  # Kubernetes itself brings the replica back

    def kill(self) -> None:
        """Kill the process itself. "kubectl delete pod --force" would be too kind: the replica
        still gets a signal first, and stops politely."""
        # The oldest one, because Kubernetes makes a container that keeps crashing wait.
        container = on_the_node("crictl", "ps", "--name", "replica", "--quiet").split()[-1]
        find_process = ["crictl", "inspect", "--output", "go-template", "--template"]
        process = on_the_node(*find_process, "{{.info.pid}}", container).strip()
        on_the_node("kill", "-9", process)

    def stop(self) -> None:
        """Replace every replica, one at a time, as a new release would."""
        kubectl("rollout", "restart", "deployment/replica")
