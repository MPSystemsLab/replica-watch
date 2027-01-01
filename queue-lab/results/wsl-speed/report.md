# Speed and memory

Middle of 3 rounds, with the lowest and highest in brackets. Every answer is 64 tokens long.

## Size

| Model | Weights | File, GB | Peak memory, GB |
| --- | --- | --- | --- |
| 1.5b-f16 | 16-bit | 3.56 | 3.82 |
| 1.5b-q8 | 8-bit | 1.89 | 2.15 |
| 1.5b-q4 | about 4-bit | 1.12 | 2.01 |
| 1.5b-q2 | about 2-bit | 0.75 | 1.03 |
| 0.5b-q8 | 8-bit | 0.68 | 0.84 |

## Seconds to the first token

| Model | short | long | long, again |
| --- | --- | --- | --- |
| 1.5b-f16 | 0.35 (0.33 to 0.43) | 6.29 (6.27 to 6.39) | 0.05 (0.04 to 0.05) |
| 1.5b-q8 | 0.50 (0.47 to 0.62) | 8.53 (7.98 to 8.77) | 0.03 (0.03 to 0.03) |
| 1.5b-q4 | 0.18 (0.18 to 0.23) | 3.64 (3.50 to 3.64) | 0.02 (0.02 to 0.02) |
| 1.5b-q2 | 0.31 (0.26 to 0.39) | 5.15 (4.96 to 5.52) | 0.02 (0.02 to 0.02) |
| 0.5b-q8 | 0.15 (0.13 to 0.21) | 2.60 (2.51 to 2.67) | 0.01 (0.01 to 0.01) |

## Tokens per second after that

| Model | short | long | long, again |
| --- | --- | --- | --- |
| 1.5b-f16 | 23.5 (23.0 to 25.0) | 22.6 (20.6 to 22.6) | 22.6 (20.9 to 23.0) |
| 1.5b-q8 | 38.4 (35.7 to 43.5) | 35.8 (30.4 to 36.8) | 35.9 (31.5 to 36.8) |
| 1.5b-q4 | 62.5 (61.8 to 67.6) | 50.7 (47.5 to 51.0) | 48.6 (48.4 to 51.5) |
| 1.5b-q2 | 79.2 (77.1 to 94.4) | 61.3 (56.5 to 63.4) | 59.6 (57.4 to 62.1) |
| 0.5b-q8 | 114.9 (105.5 to 116.5) | 102.2 (91.9 to 111.9) | 103.5 (99.0 to 113.1) |

## Prompt sizes

- short: 156 to 192 tokens, of which 24 to 24 already known to the engine
- long: 2299 to 2365 tokens, of which 140 to 176 already known to the engine
- long, again: 2299 to 2365 tokens, of which 2298 to 2364 already known to the engine

## Setup

- CPU: Intel(R) Core(TM) Ultra 9 275HX (24 threads)
- RAM: 15.3 GiB visible to Linux
- OS: Linux-6.6.87.2-microsoft-standard-WSL2-x86_64-with-glibc2.39
- Engine: llama.cpp v1.2.0, CPU only
- Engine threads: 16
- Code revision: c853ff3
