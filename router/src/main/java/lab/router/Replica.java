package lab.router;

/** What the router knows about one replica. Only {@link ReplicaPool} changes it, under its lock. */
final class Replica {
  final String address; // "10.0.0.7:8000"
  boolean ready;
  int inFlight;
  int failedChecks;

  Replica(String address) {
    this.address = address;
  }

  @Override
  public String toString() {
    return address;
  }
}
