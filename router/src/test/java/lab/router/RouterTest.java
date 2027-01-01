package lab.router;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpRequest.BodyPublishers;
import java.net.http.HttpResponse;
import java.net.http.HttpResponse.BodyHandlers;
import java.time.Duration;
import java.util.List;
import java.util.stream.IntStream;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

/** The whole router over real HTTP, in front of replicas that misbehave. */
class RouterTest {
  private final HttpClient http = HttpClient.newHttpClient();
  private FakeReplica one;
  private FakeReplica two;
  private Router router;

  @BeforeEach
  void start() throws Exception {
    one = new FakeReplica();
    two = new FakeReplica();
    startRouter(0.1);
  }

  private void startRouter(double retryBudget) throws Exception {
    var settings =
        new Settings(
            "127.0.0.1",
            0, // any free port
            List.of(one.address(), two.address()),
            2,
            2,
            Duration.ofMillis(1000),
            Duration.ofMillis(200),
            2,
            retryBudget,
            true,
            Duration.ofMillis(50));
    router = new Router(settings, null);
    router.start();
    waitForReady("2 replicas ready");
  }

  @AfterEach
  void stop() {
    router.stop();
    one.close();
    two.close();
  }

  private HttpResponse<String> call(String path, String body) throws Exception {
    var request = HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + router.port() + path));
    if (body != null) {
      request.POST(BodyPublishers.ofString(body));
    }
    return http.send(request.build(), BodyHandlers.ofString());
  }

  private HttpResponse<String> predict() throws Exception {
    return call("/v1/predict", "{}");
  }

  private void waitForReady(String expected) throws Exception {
    for (int i = 0; i < 200 && !call("/readyz", null).body().equals(expected); i++) {
      Thread.sleep(20);
    }
    assertEquals(expected, call("/readyz", null).body());
  }

  private static String attempts(HttpResponse<String> reply) {
    return reply.headers().firstValue("X-Attempts").orElseThrow();
  }

  @Test
  void theReplicasAnswerIsPassedOn() throws Exception {
    var reply = predict();
    assertEquals(200, reply.statusCode());
    assertEquals(reply.headers().firstValue("X-Replica").orElseThrow(), reply.body());
    assertEquals("1", attempts(reply));
  }

  @Test
  void theReplicaIsToldHowLongWeWillWait() throws Exception {
    predict();
    String told = one.timeLeft != null ? one.timeLeft : two.timeLeft;
    assertTrue(Integer.parseInt(told) <= 200, told);
  }

  @Test
  void aDeadReplicaIsHiddenFromCallers() throws Exception {
    one.close();
    for (int i = 0; i < 20; i++) {
      var reply = predict();
      assertEquals(200, reply.statusCode());
      assertEquals(two.address(), reply.body());
    }
    waitForReady("1 replicas ready");
  }

  @Test
  void aHangingReplicaIsGivenUpAndAnotherTried() throws Exception {
    one.delayMs = 2000;
    two.delayMs = 0;
    boolean retried = false;
    for (int i = 0; i < 4; i++) {
      var reply = predict();
      assertEquals(200, reply.statusCode());
      retried |= attempts(reply).equals("2");
    }
    assertTrue(retried);
  }

  @Test
  void aReplicaThatIsStoppingIsTriedElsewhere() throws Exception {
    one.status = 503;
    for (int i = 0; i < 4; i++) {
      assertEquals(200, predict().statusCode());
    }
  }

  @Test
  void theCallersMistakeAndOurBugsAreNotRetried() throws Exception {
    for (int status : new int[] {400, 500}) {
      one.status = status;
      two.status = status;
      var reply = predict();
      assertEquals(status, reply.statusCode());
      assertEquals("1", attempts(reply));
    }
  }

  @Test
  void retriesStopWhenTheBudgetIsSpent() throws Exception {
    router.stop();
    startRouter(0); // the ten saved retries, and nothing earned
    one.status = 503;
    two.status = 503;
    int before = one.predictions.get() + two.predictions.get();
    for (int i = 0; i < 30; i++) {
      assertEquals(503, predict().statusCode());
    }
    assertEquals(before + 30 + 10, one.predictions.get() + two.predictions.get());
  }

  @Test
  void aReplicaThatSaysNotReadyGetsNoWork() throws Exception {
    one.readyStatus = 503;
    waitForReady("1 replicas ready");
    int before = one.predictions.get();
    for (int i = 0; i < 5; i++) {
      predict();
    }
    assertEquals(before, one.predictions.get());
    one.readyStatus = 200;
    waitForReady("2 replicas ready");
  }

  @Test
  void withoutReplicasCallersHearSoImmediately() throws Exception {
    one.close();
    two.close();
    waitForReady("0 replicas ready");
    long started = System.nanoTime();
    var reply = predict();
    assertEquals(503, reply.statusCode());
    assertEquals("1", reply.headers().firstValue("Retry-After").orElseThrow());
    assertTrue(System.nanoTime() - started < 200_000_000);
  }

  @Test
  void aFullRouterTurnsWorkAway() throws Exception {
    one.delayMs = 150;
    two.delayMs = 150;
    // Room for 4 in flight and 4 waiting. The other 12 must be refused.
    var request =
        HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + router.port() + "/v1/predict"))
            .POST(BodyPublishers.ofString("{}"))
            .build();
    var statuses =
        IntStream.range(0, 20)
            .mapToObj(i -> http.sendAsync(request, BodyHandlers.ofString()))
            .toList()
            .stream()
            .map(reply -> reply.join().statusCode())
            .toList();
    assertEquals(8, statuses.stream().filter(status -> status == 200).count());
    assertEquals(12, statuses.stream().filter(status -> status == 503).count());
  }

  @Test
  void anOversizedBodyIsRefusedHere() throws Exception {
    int before = one.predictions.get() + two.predictions.get();
    assertEquals(413, call("/v1/predict", "x".repeat(5000)).statusCode());
    assertNotEquals(200, call("/v1/predict", null).statusCode());
    assertEquals(before, one.predictions.get() + two.predictions.get());
  }

  @Test
  void theMetricsCountWhatHappened() throws Exception {
    predict();
    String metrics = call("/metrics", null).body();
    assertTrue(metrics.contains("router_request_seconds_count{status=\"200\"} 1"), metrics);
    assertTrue(metrics.contains("router_replicas_ready 2.0"), metrics);
  }
}
