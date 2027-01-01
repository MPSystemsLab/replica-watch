# Speed and memory

Middle of 3 rounds, with the lowest and highest in brackets. Every answer is 64 tokens long.

## Size

| Model | Weights | File, GB | Peak memory, GB |
| --- | --- | --- | --- |
| 1.5b-f16 | 16-bit | 3.56 | 3.82 |
| 1.5b-q8 | 8-bit | 1.89 | 2.16 |
| 1.5b-q4 | about 4-bit | 1.12 | 2.01 |
| 1.5b-q2 | about 2-bit | 0.75 | 1.30 |
| 0.5b-q8 | 8-bit | 0.68 | 0.84 |

## Seconds to the first token

| Model | short | long | long, again |
| --- | --- | --- | --- |
| 1.5b-f16 | 2.01 (1.97 to 3.08) | 41.14 (36.99 to 41.18) | 0.14 (0.14 to 0.14) |
| 1.5b-q8 | 2.87 (1.63 to 3.17) | 50.91 (47.62 to 51.80) | 0.13 (0.12 to 0.16) |
| 1.5b-q4 | 1.62 (1.40 to 1.69) | 27.96 (27.12 to 28.88) | 0.10 (0.07 to 0.10) |
| 1.5b-q2 | 1.53 (1.23 to 2.14) | 29.17 (25.30 to 32.18) | 0.09 (0.06 to 0.10) |
| 0.5b-q8 | 0.84 (0.53 to 1.06) | 14.60 (13.87 to 16.86) | 0.05 (0.05 to 0.05) |

## Tokens per second after that

| Model | short | long | long, again |
| --- | --- | --- | --- |
| 1.5b-f16 | 8.8 (8.7 to 9.3) | 7.5 (6.8 to 7.6) | 7.6 (7.2 to 8.6) |
| 1.5b-q8 | 15.2 (12.2 to 15.5) | 9.0 (7.8 to 9.4) | 10.0 (9.3 to 10.7) |
| 1.5b-q4 | 18.9 (18.1 to 19.4) | 13.9 (11.7 to 16.7) | 12.4 (10.8 to 14.8) |
| 1.5b-q2 | 19.4 (18.4 to 22.1) | 16.4 (13.1 to 17.7) | 14.3 (12.5 to 15.5) |
| 0.5b-q8 | 32.2 (31.8 to 45.5) | 23.0 (21.7 to 28.0) | 23.6 (22.7 to 27.4) |

## Prompt sizes

- short: 156 to 192 tokens, of which 24 to 24 already known to the engine
- long: 2299 to 2365 tokens, of which 140 to 176 already known to the engine
- long, again: 2299 to 2365 tokens, of which 2298 to 2364 already known to the engine

## Setup

- CPU: Intel(R) Xeon(R) Processor @ 2.80GHz (4 threads)
- RAM: 15.7 GB
- OS: Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39
- Engine: llama.cpp v1.2.0, CPU only
- Code revision: 394be75
