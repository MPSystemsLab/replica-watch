package lab.router;

import java.time.Duration;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.Deque;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/**
 * Decides which replica gets the next request, and who has to wait or be turned away.
 *
 * <p>There is one line for all replicas, like at a bank: whoever is first in line goes to the first
 * free counter. With a line per replica, you could be stuck behind a slow request while another
 * replica has nothing to do.
 */
final class ReplicaPool {
  /** Nobody can take this request now, and waiting would not help. */
  static final class Refused extends Exception {
    Refused(String reason) {
      super(reason);
    }
  }

  private record Waiter(Replica avoid, CompletableFuture<Replica> turn) {}

  private static final int CHECKS_BEFORE_REMOVAL = 2;

  private final int inFlightPerReplica;
  private final int queuePerReplica;
  private final Map<String, Replica> replicas = new LinkedHashMap<>();
  private final Deque<Waiter> line = new ArrayDeque<>();

  ReplicaPool(int inFlightPerReplica, int queuePerReplica) {
    this.inFlightPerReplica = inFlightPerReplica;
    this.queuePerReplica = queuePerReplica;
  }

  /**
   * Wait for a replica with room. The caller must {@link #release} it afterwards.
   *
   * @param avoid the replica that just failed this request, or null. It is used only if no other
   *     is ready. Waiting a moment for a healthy one beats a second try at a broken one.
   */
  Replica acquire(Duration maxWait, Replica avoid)
      throws Refused, TimeoutException, InterruptedException {
    Waiter me = new Waiter(avoid, new CompletableFuture<>());
    synchronized (this) {
      int ready = readyCount();
      if (ready == 0) {
        throw new Refused("no replica is ready");
      }
      line.addLast(me);
      serveLine();
      // The limit follows the number of replicas, because fewer replicas empty the line slower.
      if (!me.turn.isDone() && line.size() > queuePerReplica * ready) {
        line.remove(me);
        throw new Refused("the queue is full");
      }
    }
    try {
      return me.turn.get(maxWait.toNanos(), TimeUnit.NANOSECONDS);
    } catch (TimeoutException tooLong) {
      synchronized (this) {
        if (line.remove(me)) {
          throw tooLong;
        }
      }
      return me.turn.join(); // our turn came at the very last moment
    } catch (ExecutionException impossible) {
      throw new IllegalStateException(impossible);
    }
  }

  synchronized void release(Replica replica) {
    replica.inFlight--;
    serveLine();
  }

  /** Hand free places to the people in line, front first. */
  private void serveLine() {
    var waiters = line.iterator();
    while (waiters.hasNext()) {
      Waiter next = waiters.next();
      Replica free = leastBusy(next.avoid);
      if (free != null) {
        waiters.remove();
        free.inFlight++;
        next.turn.complete(free);
      } else if (next.avoid == null) {
        return; // everything is busy, so nobody further back can be served either
      }
    }
  }

  /** The replica with the fewest requests in flight. If several are equal, the first one listed. */
  private Replica leastBusy(Replica avoid) {
    boolean onlyChoice = replicas.values().stream().noneMatch(r -> r.ready && r != avoid);
    return replicas.values().stream()
        .filter(replica -> replica.ready && replica.inFlight < inFlightPerReplica)
        .filter(replica -> replica != avoid || onlyChoice)
        .min(Comparator.comparing(replica -> replica.inFlight))
        .orElse(null);
  }

  /** A connection failed. Stop using this replica until a health check succeeds. */
  synchronized void connectionFailed(Replica replica) {
    replica.ready = false;
  }

  /**
   * Record a health check. A replica that says "not ready" is believed at once. One that does not
   * answer gets a second chance, because a busy machine can be slow for a moment.
   */
  synchronized void checked(Replica replica, HealthCheck.Result result) {
    switch (result) {
      case READY -> {
        replica.failedChecks = 0;
        replica.ready = true;
        serveLine();
      }
      case NOT_READY -> replica.ready = false;
      case NO_ANSWER -> {
        if (++replica.failedChecks >= CHECKS_BEFORE_REMOVAL) {
          replica.ready = false;
        }
      }
    }
  }

  /** Match the pool to the addresses that exist now. New ones must pass a health check first. */
  synchronized void setAddresses(Collection<String> addresses) {
    replicas.keySet().retainAll(addresses);
    addresses.forEach(address -> replicas.computeIfAbsent(address, Replica::new));
  }

  synchronized List<Replica> all() {
    return new ArrayList<>(replicas.values());
  }

  synchronized int readyCount() {
    return (int) replicas.values().stream().filter(replica -> replica.ready).count();
  }

  synchronized int waiting() {
    return line.size();
  }

  synchronized int inFlight() {
    return replicas.values().stream().mapToInt(replica -> replica.inFlight).sum();
  }
}
