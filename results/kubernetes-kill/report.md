# Drill: kill

3 replicas as Kubernetes, 90 requests a second. The kill came 8 seconds in. Times are counted from there.

![Each request over time, and the replicas in use](chart.png)

|  | Sent | Failed | Retried | Answered within 250 ms | p99 ms | Slowest answer ms | Replica out of use after | All in use after |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| run 1 | 2699 | 0 | 2 | 100.0% | 55 | 79 | 0.3 s | 3.9 s |
| run 2 | 2687 | 0 | 1 | 100.0% | 59 | 111 | 0.3 s | 3.9 s |
| run 3 | 2693 | 0 | 1 | 100.0% | 47 | 88 | 0.2 s | 3.9 s |

## Setup

- CPU: Intel(R) Xeon(R) Processor @ 2.30GHz (4 threads)
- RAM: 15.7 GB
- OS: Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39
- Code revision: 5b7b9d7-dirty
- 99% of requests left the load generator within 2.3 ms of their planned moment. Latency is counted from the planned moment.
- Callers, router and replicas shared this one machine.
