# Ten seconds of overload

Three replicas, the same requests at the same moments, one run of each. "No limits" accepts every request. "Eager retries" tries three times without a budget. "Unprotected" does both, and does not tell replicas when the caller has stopped waiting.

![Good answers per second, with and without protection](chart.png)

| Router | Phase | Answered within 250 ms | p50 ms | p99 ms | Refused | Other failures | Sent |
| --- | --- | --- | --- | --- | --- | --- | --- |
| protected | Before, 90/s | 100.0% | 24 | 106 | 0 | 0 | 882 |
| protected | Overload, 350/s | 46.7% | 185 | 231 | 1865 | 0 | 3498 |
| protected | After, 90/s | 100.0% | 22 | 92 | 0 | 0 | 1801 |
| no limits | Before, 90/s | 100.0% | 23 | 65 | 0 | 0 | 882 |
| no limits | Overload, 350/s | 5.4% | 48 | 585 | 0 | 3228 | 3498 |
| no limits | After, 90/s | 99.3% | 23 | 201 | 0 | 4 | 1801 |
| eager retries | Before, 90/s | 100.0% | 23 | 68 | 0 | 0 | 882 |
| eager retries | Overload, 350/s | 45.4% | 191 | 228 | 1910 | 0 | 3498 |
| eager retries | After, 90/s | 100.0% | 23 | 96 | 0 | 0 | 1801 |
| unprotected | Before, 90/s | 100.0% | 23 | 67 | 0 | 0 | 882 |
| unprotected | Overload, 350/s | 2.6% | 191 | 889 | 499 | 2851 | 3498 |
| unprotected | After, 90/s | 1.3% | 331 | 643 | 0 | 1743 | 1801 |

## Setup

- CPU: Intel(R) Xeon(R) Processor @ 2.30GHz (4 threads)
- RAM: 15.7 GB
- OS: Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39
- Code revision: cedf517
- 99% of requests left the load generator within 5.0 ms of their planned moment. Latency is counted from the planned moment.
- Callers, router and replicas shared this one machine.
