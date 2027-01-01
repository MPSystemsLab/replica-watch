"""Make a replica slower on purpose, to have something to find.

For a replica in Docker Compose, run it inside the container, and undo it with 0:
  docker compose exec --index 1 replica .venv/bin/python -m fleet.fault 200
"""

import json
import sys
import urllib.request


def slow_down(port: int, slow_ms: float) -> str:
    body = json.dumps({"slow_ms": slow_ms}).encode()
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/fault", body) as reply:
        return reply.read().decode()


if __name__ == "__main__":
    print(slow_down(port=8000, slow_ms=float(sys.argv[1])))
