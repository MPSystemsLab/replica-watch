package lab.router;

import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

/** A stand-in for the Python replica that misbehaves on request. */
final class FakeReplica implements AutoCloseable {
  final AtomicInteger predictions = new AtomicInteger();
  volatile int status = 200;
  volatile int readyStatus = 200;
  volatile long delayMs = 0;
  volatile String timeLeft;
  private final HttpServer server;

  FakeReplica() throws IOException {
    server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
    server.setExecutor(Executors.newVirtualThreadPerTaskExecutor());
    server.createContext(
        "/readyz",
        exchange -> {
          exchange.sendResponseHeaders(readyStatus, -1);
          exchange.close();
        });
    server.createContext(
        "/v1/predict",
        exchange -> {
          predictions.incrementAndGet();
          timeLeft = exchange.getRequestHeaders().getFirst("X-Time-Left-Ms");
          exchange.getRequestBody().readAllBytes();
          try {
            Thread.sleep(delayMs);
          } catch (InterruptedException stopped) {
            Thread.currentThread().interrupt();
          }
          byte[] body = address().getBytes();
          exchange.getResponseHeaders().set("X-Replica", address());
          exchange.sendResponseHeaders(status, body.length);
          exchange.getResponseBody().write(body);
          exchange.close();
        });
    server.start();
  }

  String address() {
    return "127.0.0.1:" + server.getAddress().getPort();
  }

  @Override
  public void close() {
    server.stop(0);
  }
}
