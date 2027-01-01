package lab.router;

/**
 * Allows a few retries, but never a flood of them.
 *
 * <p>If one replica dies, retrying its requests elsewhere hides the problem. If every replica is
 * too slow, retrying doubles the work exactly when there is too much already. So each request earns
 * a fraction of a retry, and a retry costs a whole one.
 */
final class RetryBudget {
  private static final double MOST_SAVED = 10;

  private final double earnedPerRequest;
  private double saved = MOST_SAVED;

  RetryBudget(double earnedPerRequest) {
    this.earnedPerRequest = earnedPerRequest;
  }

  synchronized void requestArrived() {
    saved = Math.min(MOST_SAVED, saved + earnedPerRequest);
  }

  synchronized boolean trySpend() {
    if (saved < 1) {
      return false;
    }
    saved--;
    return true;
  }
}
