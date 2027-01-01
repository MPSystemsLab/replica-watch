# Ten seconds of overload

Three replicas, the same requests at the same moments, one run of each. "No limits" accepts every request. "Eager retries" tries three times without a budget. "Unprotected" does both, and does not tell replicas when the caller has stopped waiting.

![Good answers per second, with and without protection](chart.png)

| Router | Phase | Answered within 250 ms | p50 ms | p99 ms | Refused | Other failures | Sent |
| --- | --- | --- | --- | --- | --- | --- | --- |
| protected | Before, 90/s | 100.0% | 24 | 77 | 0 | 0 | 882 |
| protected | Overload, 350/s | 35.4% | 236 | 273 | 1953 | 0 | 3498 |
| protected | After, 90/s | 99.9% | 22 | 149 | 1 | 0 | 1801 |
| no limits | Before, 90/s | 100.0% | 23 | 50 | 0 | 0 | 882 |
| no limits | Overload, 350/s | 5.7% | 48 | 392 | 0 | 3247 | 3498 |
| no limits | After, 90/s | 99.2% | 23 | 149 | 0 | 7 | 1801 |
| eager retries | Before, 90/s | 100.0% | 23 | 63 | 0 | 0 | 882 |
| eager retries | Overload, 350/s | 34.0% | 237 | 274 | 1962 | 0 | 3498 |
| eager retries | After, 90/s | 100.0% | 23 | 140 | 0 | 0 | 1801 |
| unprotected | Before, 90/s | 100.0% | 24 | 83 | 0 | 0 | 882 |
| unprotected | Overload, 350/s | 2.7% | 182 | 874 | 1117 | 2246 | 3498 |
| unprotected | After, 90/s | 0.6% | 334 | 645 | 0 | 1759 | 1801 |

## Setup

- CPU: Intel(R) Xeon(R) Processor @ 2.30GHz (4 threads)
- RAM: 15.7 GB
- OS: Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39
- Code revision: a9cb1a8
- 99% of requests left the load generator within 5.5 ms of their planned moment. Latency is counted from the planned moment.
- Callers, router and replicas shared this one machine.
