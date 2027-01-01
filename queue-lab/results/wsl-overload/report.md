# More requests than it can handle

![Wait for the first token over time](chart.png)

4.5 requests/s for 60 s, then 0.5 requests/s for 60 s. Both setups got the same planned arrivals in 2 rounds. Good means the first token came within 10 s and the answer finished. Callers hang up after 30 s without a token. Waits are of answered requests.

| Phase | Setup | Sent | Good | Late | Refused | Gave up | Other failures | First token p50, s | p95, s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| overload | limited line | 540 | 267 (49%) | 0 | 273 | 0 | 0 | 1.75 | 2.13 |
| overload | endless line | 540 | 61 (11%) | 252 | 0 | 227 | 0 | 22.21 | 29.92 |
| normal again | limited line | 54 | 54 (100%) | 0 | 0 | 0 | 0 | 0.11 | 0.28 |
| normal again | endless line | 54 | 29 (54%) | 25 | 0 | 0 | 0 | 6.56 | 28.29 |

## Setup

- CPU: Intel(R) Core(TM) Ultra 9 275HX (24 threads)
- RAM: 15.3 GiB visible to Linux
- OS: Linux-6.6.87.2-microsoft-standard-WSL2-x86_64-with-glibc2.39
- Engine: llama.cpp v1.2.0, CPU only
- Engine threads: 16
- Code revision: 9a39ece
- 1.5b-q4, 4 slots, up to 64 tokens per answer.
- Max scheduling delay: 0.012 s.
- Callers, gateway and engine shared this one machine.
