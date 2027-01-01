# Drill: freeze

3 replicas as local processes, 90 requests a second. The freeze came 8 seconds in. Times are counted from there.

![Each request over time, and the replicas in use](chart.png)

|  | Sent | Failed | Retried | Answered within 250 ms | p99 ms | Slowest answer ms | Replica out of use after | All in use after |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| run 1 | 2699 | 0 | 5 | 99.8% | 46 | 325 | 0.7 s | 8.1 s |
| run 2 | 2687 | 0 | 4 | 99.9% | 39 | 317 | 0.5 s | 8.1 s |
| run 3 | 2693 | 0 | 4 | 99.9% | 46 | 326 | 0.6 s | 8.1 s |

## Setup

- CPU: Intel(R) Xeon(R) Processor @ 2.30GHz (4 threads)
- RAM: 15.7 GB
- OS: Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39
- Code revision: 3e1c6e7
- 99% of requests left the load generator within 2.4 ms of their planned moment. Latency is counted from the planned moment.
- Callers, router and replicas shared this one machine.
