package lab.router;

import java.time.Duration;
import java.util.List;

/**
 * Every number that decides how the router behaves, read from environment variables.
 *
 * <p>The defaults follow from two facts. A prediction takes about 13 ms on a quiet machine, and we
 * promise an answer within 250 ms.
 */
record Settings(
    String host,
    int port,
    List<String> replicas,
    int inFlightPerReplica,
    int queuePerReplica,
    Duration deadline,
    Duration attemptTimeout,
    int maxAttempts,
    double retryBudget,
    boolean sendTimeLeft,
    Duration checkEvery) {

  static Settings fromEnvironment() {
    return new Settings(
        env("HOST", "127.0.0.1"), // only this computer can connect
        Integer.parseInt(env("PORT", "8080")),
        // host:port, separated by commas. A name that stands for several addresses, as in
        // Docker Compose or Kubernetes, counts as one replica per address.
        List.of(env("REPLICAS", "127.0.0.1:8001").split(",")),
        // One request being predicted and one ready to start, so the replica never sits idle.
        Integer.parseInt(env("IN_FLIGHT_PER_REPLICA", "2")),
        // With all three replicas busy a prediction takes nearer 20 ms, so the last of eight in
        // line gets an answer after about 200 ms. Anyone further back would get theirs too late,
        // so they are told "no" immediately.
        Integer.parseInt(env("QUEUE_PER_REPLICA", "8")),
        // The most a caller ever waits, with all queueing and retries included.
        millis("DEADLINE_MS", "1000"),
        // The most one replica gets before we try another.
        millis("ATTEMPT_TIMEOUT_MS", "300"),
        Integer.parseInt(env("MAX_ATTEMPTS", "2")),
        // Retries may add at most this share of extra work: 0.1 is one retry per ten requests.
        Double.parseDouble(env("RETRY_BUDGET", "0.1")),
        Boolean.parseBoolean(env("SEND_TIME_LEFT", "true")),
        millis("CHECK_EVERY_MS", "250"));
  }

  private static Duration millis(String name, String fallback) {
    return Duration.ofMillis(Long.parseLong(env(name, fallback)));
  }

  private static String env(String name, String fallback) {
    String value = System.getenv(name);
    return value == null || value.isBlank() ? fallback : value;
  }
}
