package lab.router;

import io.opentelemetry.api.trace.Span;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpRequest.BodyPublishers;
import java.net.http.HttpResponse;
import java.net.http.HttpResponse.BodyHandlers;
import java.time.Duration;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/** Gets one request answered: waits for a replica, sends it, and tries again if that can help. */
final class Forwarder {
  /** What the caller gets back. */
  record Answer(int status, byte[] body, String replica, int attempts) {
    static Answer error(int status, String message, int attempts) {
      return new Answer(status, ("{\"error\": \"" + message + "\"}").getBytes(), "", attempts);
    }
  }

  /** How one attempt ended. The answer is what the caller gets if we do not try again. */
  private record Outcome(String result, boolean tryAgain, int status, byte[] body, String replica) {
    static Outcome failed(String result, int status, String message) {
      Answer error = Answer.error(status, message, 0);
      return new Outcome(result, true, status, error.body, "");
    }
  }

  private final HttpClient http;
  private final ReplicaPool pool;
  private final RetryBudget budget;
  private final Settings settings;
  private final Telemetry telemetry;

  Forwarder(
      HttpClient http,
      ReplicaPool pool,
      RetryBudget budget,
      Settings settings,
      Telemetry telemetry) {
    this.http = http;
    this.pool = pool;
    this.budget = budget;
    this.settings = settings;
    this.telemetry = telemetry;
  }

  Answer forward(byte[] body) throws InterruptedException {
    // One deadline covers everything below. Every wait gets only what is left of it.
    long deadline = System.nanoTime() + settings.deadline().toNanos();
    budget.requestArrived();
    Replica failed = null;

    for (int attempt = 1; ; attempt++) {
      Replica replica;
      Span waiting = telemetry.span("wait for a replica");
      try {
        replica = pool.acquire(timeLeft(deadline), failed);
      } catch (ReplicaPool.Refused refused) {
        return Answer.error(503, refused.getMessage(), attempt - 1);
      } catch (TimeoutException tooLong) {
        return Answer.error(504, "no replica was free in time", attempt - 1);
      } finally {
        waiting.end();
      }

      Outcome outcome;
      try {
        outcome = send(replica, body, attempt, timeLeft(deadline));
      } finally {
        pool.release(replica);
      }
      telemetry.attemptFinished(outcome.result);

      boolean another =
          outcome.tryAgain
              && attempt < settings.maxAttempts()
              && timeLeft(deadline).isPositive()
              && spendRetry();
      if (!another) {
        return new Answer(outcome.status, outcome.body, outcome.replica, attempt);
      }
      failed = replica;
    }
  }

  private Outcome send(Replica replica, byte[] body, int attempt, Duration timeLeft)
      throws InterruptedException {
    Duration limit = min(settings.attemptTimeout(), timeLeft);
    Span span =
        telemetry
            .span("attempt " + attempt)
            .setAttribute("replica.address", replica.address);
    CompletableFuture<HttpResponse<byte[]>> reply = null;
    try (var inside = span.makeCurrent()) {
      var request =
          HttpRequest.newBuilder(URI.create("http://" + replica.address + "/v1/predict"))
              .header("Content-Type", "application/json")
              .POST(BodyPublishers.ofByteArray(body));
      if (settings.sendTimeLeft()) {
        request.header("X-Time-Left-Ms", String.valueOf(limit.toMillis()));
      }
      telemetry.addTraceHeaders(request);
      reply = http.sendAsync(request.build(), BodyHandlers.ofByteArray());
      // Waiting here, not with the request's own timeout, also covers a reply that stalls halfway.
      Outcome outcome = judge(reply.get(limit.toNanos(), TimeUnit.NANOSECONDS));
      span.setAttribute("status", outcome.status);
      return outcome;
    } catch (TimeoutException slow) {
      reply.cancel(true);
      span.setAttribute("error", "timeout");
      return Outcome.failed("timeout", 504, "the replica did not answer in time");
    } catch (ExecutionException broken) {
      // The connection was refused or cut. The next request would meet the same fate, so this
      // replica gets no more work until it passes a health check.
      pool.connectionFailed(replica);
      span.setAttribute("error", String.valueOf(broken.getCause()));
      return Outcome.failed("connection_failed", 502, "the replica could not be reached");
    } finally {
      span.end();
    }
  }

  private static Outcome judge(HttpResponse<byte[]> reply) {
    int status = reply.statusCode();
    // 503: this replica is starting or stopping, so another may do. A 400 would be just as wrong
    // elsewhere, and a 500 is probably a bug that every replica shares.
    boolean tryAgain = status == 503;
    String replica = reply.headers().firstValue("X-Replica").orElse("");
    return new Outcome("status_" + status, tryAgain, status, reply.body(), replica);
  }

  private boolean spendRetry() {
    boolean allowed = budget.trySpend();
    telemetry.retry(allowed);
    return allowed;
  }

  private static Duration timeLeft(long deadline) {
    return Duration.ofNanos(Math.max(0, deadline - System.nanoTime()));
  }

  private static Duration min(Duration a, Duration b) {
    return a.compareTo(b) < 0 ? a : b;
  }
}
