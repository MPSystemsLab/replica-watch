# Drill: kill

1 replica as local processes, 30 requests a second. The kill came 8 seconds in. Times are counted from there.

![Each request over time, and the replicas in use](chart.png)

|  | Sent | Failed | Retried | Answered within 250 ms | p99 ms | Slowest answer ms | Replica out of use after | All in use after |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| run 1 | 882 | 29 | 0 | 96.7% | 47 | 63 | 0.0 s | 1.0 s |
| run 2 | 882 | 22 | 0 | 97.5% | 47 | 65 | 0.0 s | 0.9 s |
| run 3 | 923 | 36 | 0 | 96.1% | 60 | 81 | 0.0 s | 1.0 s |

## Setup

- CPU: Intel(R) Xeon(R) Processor @ 2.30GHz (4 threads)
- RAM: 15.7 GB
- OS: Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39
- Code revision: cedf517
- 99% of requests left the load generator within 2.1 ms of their planned moment. Latency is counted from the planned moment.
- Callers, router and replicas shared this one machine.
