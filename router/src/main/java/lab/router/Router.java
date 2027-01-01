package lab.router;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import io.opentelemetry.api.trace.Span;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.http.HttpClient;
import java.security.Security;
import java.time.Duration;
import java.util.concurrent.Executors;
import lab.router.Forwarder.Answer;

/**
 * The one address callers know. It spreads requests over the replicas behind it.
 *
 * <pre>
 *   POST /v1/predict   passed on to a replica
 *   GET  /livez        is the process running?
 *   GET  /readyz       is at least one replica ready?
 *   GET  /metrics      numbers for Prometheus
 * </pre>
 */
public final class Router {
  private static final int MAX_BODY_BYTES = 4096;

  private final HttpServer server;

  Router(Settings settings, String traceCollector) throws IOException {
    // Virtual threads are cheap enough to give every request its own, even when it only waits.
    var threads = Executors.newVirtualThreadPerTaskExecutor();
    var http =
        HttpClient.newBuilder()
            .version(HttpClient.Version.HTTP_1_1)
            .connectTimeout(Duration.ofMillis(200))
            .executor(threads)
            .build();
    var pool = new ReplicaPool(settings.inFlightPerReplica(), settings.queuePerReplica());
    var telemetry = new Telemetry(pool, traceCollector);
    var budget = new RetryBudget(settings.retryBudget());
    var forwarder = new Forwarder(http, pool, budget, settings, telemetry);
    new HealthCheck(http, pool, settings).start();

    server = HttpServer.create(new InetSocketAddress(settings.host(), settings.port()), 1024);
    server.setExecutor(threads);
    server.createContext("/v1/predict", exchange -> predict(exchange, forwarder, telemetry));
    server.createContext("/livez", exchange -> reply(exchange, 200, "alive"));
    server.createContext(
        "/readyz",
        exchange -> {
          int ready = pool.readyCount();
          reply(exchange, ready > 0 ? 200 : 503, ready + " replicas ready");
        });
    server.createContext("/metrics", exchange -> reply(exchange, 200, telemetry.scrape()));
  }

  private static void predict(HttpExchange exchange, Forwarder forwarder, Telemetry telemetry)
      throws IOException {
    long started = System.nanoTime();
    Answer answer;
    Span span = telemetry.span("request");
    try (var inside = span.makeCurrent()) {
      answer = answer(exchange, forwarder);
      span.setAttribute("status", answer.status());
    } catch (InterruptedException stopping) {
      answer = Answer.error(503, "the router is stopping", 0);
    } finally {
      span.end();
    }
    telemetry.requestFinished(answer.status(), System.nanoTime() - started);

    var headers = exchange.getResponseHeaders();
    headers.set("Content-Type", "application/json");
    headers.set("X-Replica", answer.replica());
    headers.set("X-Attempts", String.valueOf(answer.attempts()));
    if (answer.status() == 503) {
      headers.set("Retry-After", "1");
    }
    send(exchange, answer.status(), answer.body());
  }

  private static Answer answer(HttpExchange exchange, Forwarder forwarder)
      throws IOException, InterruptedException {
    if (!exchange.getRequestMethod().equals("POST")) {
      return Answer.error(405, "use POST", 0);
    }
    byte[] body = exchange.getRequestBody().readNBytes(MAX_BODY_BYTES + 1);
    if (body.length > MAX_BODY_BYTES) {
      return Answer.error(413, "send a body of at most " + MAX_BODY_BYTES + " bytes", 0);
    }
    return forwarder.forward(body);
  }

  private static void reply(HttpExchange exchange, int status, String text) throws IOException {
    // The version is part of Prometheus's text format. It ignores a page that has no type.
    exchange.getResponseHeaders().set("Content-Type", "text/plain; version=0.0.4; charset=utf-8");
    send(exchange, status, text.getBytes());
  }

  private static void send(HttpExchange exchange, int status, byte[] body) throws IOException {
    try (exchange) {
      exchange.sendResponseHeaders(status, body.length);
      exchange.getResponseBody().write(body);
    }
  }

  void start() {
    server.start();
  }

  int port() {
    return server.getAddress().getPort();
  }

  /** Finish the requests in progress, but take no new ones. */
  void stop() {
    server.stop(2);
  }

  public static void main(String[] args) throws IOException {
    // Java remembers name lookups for 30 seconds, which would hide new replicas from us.
    Security.setProperty("networkaddress.cache.ttl", "1");
    Security.setProperty("networkaddress.cache.negative.ttl", "0");
    // Send small replies immediately instead of waiting to fill a packet.
    System.setProperty("sun.net.httpserver.nodelay", "true");

    Settings settings = Settings.fromEnvironment();
    Router router = new Router(settings, System.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"));
    Runtime.getRuntime().addShutdownHook(new Thread(router::stop));
    router.start();
    System.out.println("Router on port " + router.port() + " for " + settings.replicas());
  }
}
