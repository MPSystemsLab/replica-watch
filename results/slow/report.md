# Drill: slow

3 replicas as local processes, 90 requests a second. The slow came 8 seconds in. Times are counted from there.

![Each request over time, and the replicas in use](chart.png)

|  | Sent | Failed | Retried | Answered within 250 ms | p99 ms | Slowest answer ms | Replica out of use after | All in use after |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| run 1 | 2699 | 0 | 47 | 98.2% | 317 | 350 | never | always |
| run 2 | 2687 | 0 | 45 | 98.2% | 319 | 387 | never | always |
| run 3 | 2693 | 0 | 44 | 98.2% | 326 | 356 | never | always |

## Setup

- CPU: Intel(R) Xeon(R) Processor @ 2.30GHz (4 threads)
- RAM: 15.7 GB
- OS: Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39
- Code revision: d1e8014
- 99% of requests left the load generator within 3.1 ms of their planned moment. Latency is counted from the planned moment.
- Callers, router and replicas shared this one machine.
