# One replica against three

The promise: 99% of requests answered within 250 ms. Highest tested rate that keeps it: **60/s with 1**, **150/s with 3**.

Each cell is the middle of the runs, with the lowest and highest in brackets.

![Share of good answers and p99 by request rate](chart.png)

## 1 replica

| Requests/s | Answered within 250 ms | p50 ms | p95 ms | p99 ms | Refused, queue full | Other failures |
| --- | --- | --- | --- | --- | --- | --- |
| 20 | 100.0% (100.0% to 100.0%) | 19 (18 to 20) | 37 (35 to 38) | 51 (45 to 54) | 0 of 596 | 0 |
| 40 | 100.0% (100.0% to 100.0%) | 23 (23 to 23) | 62 (50 to 65) | 91 (65 to 91) | 0 of 1199 | 0 |
| 60 | 99.2% (96.2% to 99.3%) | 44 (40 to 51) | 125 (123 to 142) | 143 (142 to 152) | 33 of 1818 | 0 |
| 90 | 77.0% (73.5% to 80.6%) | 129 (121 to 133) | 152 (142 to 153) | 160 (154 to 162) | 619 of 2687 | 0 |
| 120 | 56.9% (56.2% to 60.5%) | 140 (132 to 142) | 152 (145 to 159) | 162 (147 to 170) | 1507 of 3577 | 0 |
| 150 | 46.0% (45.2% to 48.2%) | 142 (138 to 142) | 155 (150 to 158) | 165 (155 to 166) | 2396 of 4473 | 0 |
| 180 | 38.7% (37.4% to 38.8%) | 142 (141 to 144) | 152 (151 to 157) | 158 (156 to 165) | 3338 of 5411 | 0 |
| 210 | 32.2% (31.7% to 32.4%) | 146 (144 to 148) | 161 (159 to 164) | 171 (168 to 176) | 4285 of 6309 | 0 |

## 3 replicas

| Requests/s | Answered within 250 ms | p50 ms | p95 ms | p99 ms | Refused, queue full | Other failures |
| --- | --- | --- | --- | --- | --- | --- |
| 20 | 100.0% (100.0% to 100.0%) | 18 (18 to 19) | 25 (25 to 26) | 29 (27 to 30) | 0 of 596 | 0 |
| 40 | 100.0% (100.0% to 100.0%) | 17 (17 to 18) | 25 (24 to 25) | 32 (26 to 35) | 0 of 1199 | 0 |
| 60 | 100.0% (100.0% to 100.0%) | 17 (16 to 17) | 25 (24 to 30) | 31 (29 to 41) | 0 of 1818 | 0 |
| 90 | 100.0% (100.0% to 100.0%) | 18 (17 to 19) | 34 (32 to 34) | 47 (45 to 100) | 0 of 2687 | 0 |
| 120 | 100.0% (100.0% to 100.0%) | 21 (17 to 22) | 44 (36 to 51) | 63 (55 to 66) | 0 of 3577 | 0 |
| 150 | 100.0% (100.0% to 100.0%) | 32 (28 to 36) | 77 (71 to 116) | 111 (97 to 149) | 0 of 4473 | 0 |
| 180 | 98.3% (94.5% to 99.3%) | 67 (60 to 132) | 152 (143 to 191) | 184 (170 to 206) | 142 of 5411 | 0 |
| 210 | 85.3% (83.9% to 86.5%) | 154 (147 to 158) | 184 (182 to 185) | 194 (193 to 196) | 933 of 6309 | 0 |


## Setup

- CPU: Intel(R) Xeon(R) Processor @ 2.30GHz (4 threads)
- RAM: 15.7 GB
- OS: Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39
- Code revision: cedf517
- 99% of requests left the load generator within 3.6 ms of their planned moment. Latency is counted from the planned moment.
- Callers, router and replicas shared this one machine.
