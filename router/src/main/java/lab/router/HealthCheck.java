package lab.router;

import java.net.InetAddress;
import java.net.URI;
import java.net.UnknownHostException;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse.BodyHandlers;
import java.time.Duration;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/** Asks every replica, a few times a second, whether it can take work. */
final class HealthCheck {
  enum Result {
    READY,
    NOT_READY,
    NO_ANSWER
  }

  private static final Duration TIMEOUT = Duration.ofMillis(200);

  private final HttpClient http;
  private final ReplicaPool pool;
  private final List<String> names;
  private final Duration every;

  HealthCheck(HttpClient http, ReplicaPool pool, Settings settings) {
    this.http = http;
    this.pool = pool;
    this.names = settings.replicas();
    this.every = settings.checkEvery();
  }

  void start() {
    Thread.ofVirtual().name("find-replicas").start(() -> {
      while (true) {
        findReplicas();
        // A thread per check, so one replica that hangs does not delay the others.
        pool.all().forEach(replica -> Thread.ofVirtual().start(() -> check(replica)));
        try {
          Thread.sleep(every);
        } catch (InterruptedException stop) {
          return;
        }
      }
    });
  }

  /** Look the names up again each time, because replicas come and go. */
  private void findReplicas() {
    Set<String> addresses = new LinkedHashSet<>();
    for (String name : names) {
      String host = name.substring(0, name.lastIndexOf(':'));
      String port = name.substring(name.lastIndexOf(':'));
      try {
        for (InetAddress address : InetAddress.getAllByName(host)) {
          addresses.add(address.getHostAddress() + port);
        }
      } catch (UnknownHostException nobodyThere) {
        // Not an error: with no replica running, the name may not exist at the moment.
      }
    }
    pool.setAddresses(addresses);
  }

  private void check(Replica replica) {
    Result result;
    try {
      var request =
          HttpRequest.newBuilder(URI.create("http://" + replica.address + "/readyz"))
              .timeout(TIMEOUT)
              .build();
      int status = http.send(request, BodyHandlers.discarding()).statusCode();
      result = status == 200 ? Result.READY : Result.NOT_READY;
    } catch (Exception noAnswer) {
      result = Result.NO_ANSWER;
    }
    pool.checked(replica, result);
  }
}
