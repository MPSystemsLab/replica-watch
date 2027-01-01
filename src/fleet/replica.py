"""One copy ("replica") of the model service. The router sends work to several of these.

  POST /v1/predict   one pump in, hours left out
  GET  /livez        is the process running?          (if not: restart it)
  GET  /readyz       can it take work right now?      (if not: send work elsewhere)
  GET  /metrics      numbers for Prometheus
  POST /fault        {"slow_ms": 200} makes every prediction slower. Only with ALLOW_FAULTS=1.

Run it with:  uv run python -m fleet.replica --port 8001
"""

import argparse
import json
import logging
import math
import os
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from opentelemetry import propagate
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

from fleet.model import FEATURES, RANGES, Model
from fleet.tracing import tracer

MAX_BODY_BYTES = 4096
# After "stop", keep serving this long while telling the router "not ready". The router
# checks four times a second, so it has moved on before we stop.
DRAIN_S = 1.0
FINISH_S = 5.0  # then wait at most this long for requests still in progress
log = logging.getLogger("replica")

REQUESTS = Counter("replica_requests_total", "Predictions asked for, by status", ["status"])
PREDICT = Histogram(
    "replica_predict_seconds",
    "Time the model itself took",
    buckets=[0.005, 0.01, 0.015, 0.02, 0.03, 0.05, 0.1, 0.25, 0.5, 1],
)
INSIDE = Gauge("replica_requests_inside", "Requests being worked on or waiting for the model")


class BadRequest(Exception):
    """The caller's mistake. The message says what to fix."""


def parse_pump(body: bytes) -> dict[str, float]:
    try:
        pump = json.loads(body)
    except ValueError:
        raise BadRequest("the body is not valid JSON") from None
    if not isinstance(pump, dict) or set(pump) != set(FEATURES):
        raise BadRequest(f"send exactly these fields: {', '.join(FEATURES)}")
    for name, (low, high) in RANGES.items():
        value = pump[name]
        # In Python True counts as a number, so rule it out by name.
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise BadRequest(f"{name} must be a number")
        if not (math.isfinite(value) and low <= value <= high):
            raise BadRequest(f"{name} must be between {low} and {high}")
    return pump


class Replica(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128

    def __init__(self, address: tuple[str, int], name: str):
        super().__init__(address, Handler)
        self.name = name
        self.model: Model | None = None
        self.draining = False
        self.slow_s = 0.0
        # A prediction keeps one processor core busy. Doing two at once would only make
        # both slower, so they take turns.
        self.one_at_a_time = threading.Lock()
        self.inside = 0  # requests that have arrived and not been answered
        self.counting = threading.Lock()

    def count(self, change: int) -> None:
        with self.counting:
            self.inside += change
        INSIDE.set(self.inside)

    def not_ready_because(self) -> str | None:
        if self.model is None:
            return "loading the model"
        return "stopping" if self.draining else None

    def predict(self, pump: dict, give_up_at: float) -> dict | None:
        """Return the prediction, or None if the router has already stopped waiting for it."""
        with tracer.start_as_current_span("wait for the model"):
            self.one_at_a_time.acquire()
        try:
            if time.monotonic() > give_up_at:
                return None  # nobody is listening any more, so do not waste the time
            with tracer.start_as_current_span("predict"), PREDICT.time():
                time.sleep(self.slow_s)  # zero, unless a drill asked for a fault
                return self.model.predict(pump)
        finally:
            self.one_at_a_time.release()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # many requests over one connection
    disable_nagle_algorithm = True
    # Longer than the router keeps an idle connection (30 s). If we closed first, the router
    # could send a request into a connection that is just closing, and see a failure.
    timeout = 60

    server: Replica

    def do_GET(self) -> None:
        if self.path == "/livez":
            self.reply(200, {"status": "alive"})
        elif self.path == "/readyz":
            reason = self.server.not_ready_because()
            self.reply(503 if reason else 200, {"status": reason or "ready"})
        elif self.path == "/metrics":
            self.reply(200, generate_latest(), CONTENT_TYPE_LATEST)
        else:
            self.reply(404, {"error": "no such path"})

    def do_POST(self) -> None:
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or int(length) > MAX_BODY_BYTES:
            self.close_connection = True  # the body was not read, so do not reuse this
            return self.reply(413, {"error": f"send a body of at most {MAX_BODY_BYTES} bytes"})
        body = self.rfile.read(int(length))

        if self.path == "/v1/predict":
            self.server.count(+1)
            try:
                # The router's trace continues here, because its ID travels in a header.
                parent = propagate.extract(self.headers)
                with tracer.start_as_current_span("replica", context=parent) as span:
                    span.set_attribute("replica", self.server.name)
                    status, content = self.predict(body)
                    span.set_attribute("status", status)
                REQUESTS.labels(status).inc()
                self.reply(status, content)
            finally:
                self.server.count(-1)
        elif self.path == "/fault" and os.environ.get("ALLOW_FAULTS") == "1":
            self.server.slow_s = json.loads(body)["slow_ms"] / 1000
            self.reply(200, {"slow_ms": self.server.slow_s * 1000})
        else:
            self.reply(404, {"error": "no such path"})

    def predict(self, body: bytes) -> tuple[int, dict]:
        arrived = time.monotonic()
        # How much longer the router will wait. A duration, not a clock time, because two
        # machines' clocks never agree exactly.
        time_left_ms = float(self.headers.get("X-Time-Left-Ms", "inf"))
        if self.server.model is None:
            return 503, {"error": "loading the model"}
        try:
            answer = self.server.predict(parse_pump(body), arrived + time_left_ms / 1000)
        except BadRequest as error:
            return 400, {"error": str(error)}
        except Exception:
            log.exception("prediction failed")
            return 500, {"error": "internal error"}
        if answer is None:
            return 504, {"error": "too late, the caller has stopped waiting"}
        return 200, answer

    def reply(self, status: int, content: dict | bytes, kind: str = "application/json") -> None:
        body = content if isinstance(content, bytes) else json.dumps(content).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Replica", self.server.name)
        if self.server.draining:
            self.close_connection = True
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def log_request(self, code="-", size="-") -> None:
        pass  # a line per request would slow down what we want to measure


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve one copy of the pump model")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--name", default=os.environ.get("HOSTNAME", "replica"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    # Open the port first and load the model second. While it loads, /livez says "alive" and
    # /readyz says "not yet", which is exactly the difference between the two.
    replica = Replica((args.host, args.port), args.name)
    threading.Thread(target=replica.serve_forever, daemon=True).start()

    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())

    replica.model = Model()
    log.info("%s ready on http://%s:%s", args.name, args.host, args.port)
    stop.wait()

    log.info("%s draining", args.name)
    replica.draining = True
    time.sleep(DRAIN_S)
    replica.shutdown()  # take no new connections
    give_up = time.monotonic() + FINISH_S
    while replica.inside and time.monotonic() < give_up:
        time.sleep(0.02)
    log.info("%s stopped with %d requests unfinished", args.name, replica.inside)


if __name__ == "__main__":
    main()
