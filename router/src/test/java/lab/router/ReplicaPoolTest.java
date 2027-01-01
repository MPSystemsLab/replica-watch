package lab.router;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.time.Duration;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.TimeoutException;
import org.junit.jupiter.api.Test;

class ReplicaPoolTest {
  private static final Duration SHORT = Duration.ofMillis(50);
  private static final Duration LONG = Duration.ofSeconds(5);

  private static ReplicaPool poolOf(int replicas, int inFlight, int queue) {
    var pool = new ReplicaPool(inFlight, queue);
    pool.setAddresses(List.of("a:1", "b:1", "c:1").subList(0, replicas));
    pool.all().forEach(replica -> pool.checked(replica, HealthCheck.Result.READY));
    return pool;
  }

  private static CompletableFuture<Replica> waitInLine(ReplicaPool pool) throws Exception {
    int before = pool.waiting();
    var turn = new CompletableFuture<Replica>();
    Thread.ofVirtual().start(() -> {
      try {
        turn.complete(pool.acquire(LONG, null));
      } catch (Exception problem) {
        turn.completeExceptionally(problem);
      }
    });
    while (pool.waiting() == before) {
      Thread.sleep(1);
    }
    return turn;
  }

  @Test
  void workIsSpreadEvenly() throws Exception {
    var pool = poolOf(3, 2, 0);
    for (int i = 0; i < 6; i++) {
      pool.acquire(SHORT, null);
    }
    pool.all().forEach(replica -> assertEquals(2, replica.inFlight));
  }

  @Test
  void aFullQueueRefusesAtOnce() throws Exception {
    var pool = poolOf(1, 1, 1);
    pool.acquire(SHORT, null);
    waitInLine(pool);
    assertThrows(ReplicaPool.Refused.class, () -> pool.acquire(LONG, null));
    assertEquals(1, pool.waiting());
  }

  @Test
  void theLineIsServedInOrder() throws Exception {
    var pool = poolOf(1, 1, 2);
    var busy = pool.acquire(SHORT, null);
    var first = waitInLine(pool);
    var second = waitInLine(pool);
    pool.release(busy);
    first.get();
    assertEquals(false, second.isDone());
    pool.release(busy);
    second.get();
  }

  @Test
  void waitingTooLongGivesUpThePlaceInLine() throws Exception {
    var pool = poolOf(1, 1, 5);
    var busy = pool.acquire(SHORT, null);
    assertThrows(TimeoutException.class, () -> pool.acquire(SHORT, null));
    assertEquals(0, pool.waiting());
    pool.release(busy);
    assertEquals(0, pool.inFlight()); // nobody is holding a place they no longer want
  }

  @Test
  void aRetryWaitsForAnotherReplicaInsteadOfTheOneThatFailed() throws Exception {
    var pool = poolOf(2, 1, 1);
    var failed = pool.acquire(SHORT, null);
    var other = pool.acquire(SHORT, null);
    pool.release(failed);
    // The failed replica has room and the other does not, and still we wait.
    assertThrows(TimeoutException.class, () -> pool.acquire(SHORT, failed));
    pool.release(other);
    assertEquals(other, pool.acquire(SHORT, failed));
  }

  @Test
  void aWaitingRetryDoesNotBlockTheOthersInLine() throws Exception {
    var pool = poolOf(2, 1, 2);
    var failed = pool.acquire(SHORT, null);
    pool.acquire(SHORT, null);
    Thread.ofVirtual().start(() -> {
      try {
        pool.acquire(LONG, failed);
      } catch (Exception neverServed) {
        // The test is over by then.
      }
    });
    while (pool.waiting() == 0) {
      Thread.sleep(1);
    }
    pool.release(failed);
    assertEquals(failed, pool.acquire(SHORT, null));
  }

  @Test
  void aRetryAcceptsTheSameReplicaIfItIsTheOnlyOne() throws Exception {
    var pool = poolOf(1, 1, 0);
    var failed = pool.acquire(SHORT, null);
    pool.release(failed);
    assertEquals(failed, pool.acquire(SHORT, failed));
  }

  @Test
  void oneMissedCheckIsForgivenButTwoAreNot() {
    var pool = poolOf(1, 1, 0);
    var replica = pool.all().getFirst();
    pool.checked(replica, HealthCheck.Result.NO_ANSWER);
    assertEquals(1, pool.readyCount());
    pool.checked(replica, HealthCheck.Result.NO_ANSWER);
    assertEquals(0, pool.readyCount());
    pool.checked(replica, HealthCheck.Result.READY);
    assertEquals(1, pool.readyCount());
  }

  @Test
  void aFailedConnectionRemovesTheReplicaAtOnce() {
    var pool = poolOf(1, 1, 0);
    pool.connectionFailed(pool.all().getFirst());
    assertThrows(ReplicaPool.Refused.class, () -> pool.acquire(LONG, null));
  }
}
