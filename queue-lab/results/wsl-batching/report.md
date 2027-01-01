# One answer at a time, or four together

![Total speed and wait for first text](chart.png)

1.5b-q4, 8 requests per level in each of 3 rounds, up to 64 tokens each. The total is the middle round, with the lowest and highest in brackets. The other columns cover all rounds.

| Slots | Callers | Tokens/s, all together | Tokens/s, each caller | First token, middle, s | First token, slowest, s | Failed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 1 | 59.6 (47.9 to 59.6) | 63.1 | 0.10 | 0.15 | 0 |
| 1 | 4 | 56.5 (47.4 to 57.9) | 58.7 | 3.32 | 4.68 | 0 |
| 1 | 8 | 56.9 (50.7 to 56.9) | 60.9 | 3.61 | 9.10 | 0 |
| 4 | 1 | 55.4 (53.6 to 56.3) | 59.6 | 0.10 | 0.15 | 0 |
| 4 | 4 | 138.0 (136.9 to 147.6) | 45.6 | 0.41 | 0.58 | 0 |
| 4 | 8 | 143.0 (140.3 to 143.0) | 44.5 | 0.42 | 2.27 | 0 |

## Setup

- CPU: Intel(R) Core(TM) Ultra 9 275HX (24 threads)
- RAM: 15.3 GiB visible to Linux
- OS: Linux-6.6.87.2-microsoft-standard-WSL2-x86_64-with-glibc2.39
- Engine: llama.cpp v1.2.0, CPU only
- Engine threads: 16
- Code revision: 9ff5d06
- Callers, gateway and engine shared this one machine.
