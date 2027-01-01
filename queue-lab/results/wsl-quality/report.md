# Answer quality

Every model got the same 100 notes and 300 questions. The last column compares with 1.5b-f16, in percentage points, with a 95% range. If the range includes zero, this test cannot tell the two apart.

## Shift notes to JSON, every field right

| Model | Right | Against f16 |
| --- | --- | --- |
| 1.5b-f16 | 61.0% |  |
| 1.5b-q8 | 60.0% | -1.0 (-3.0 to +0.0) |
| 1.5b-q4 | 53.0% | -8.0 (-15.0 to -2.0) |
| 1.5b-q2 | 18.0% | -43.0 (-54.0 to -31.0) |
| 0.5b-q8 | 14.0% | -47.0 (-57.0 to -37.0) |

## Science questions (guessing gives about 25%)

| Model | Right | Against f16 |
| --- | --- | --- |
| 1.5b-f16 | 91.3% |  |
| 1.5b-q8 | 91.3% | +0.0 (+0.0 to +0.0) |
| 1.5b-q4 | 89.3% | -2.0 (-4.0 to +0.0) |
| 1.5b-q2 | 73.0% | -18.3 (-23.3 to -13.3) |
| 0.5b-q8 | 74.0% | -17.3 (-22.3 to -12.7) |

## What went wrong in the notes

| Model | machine | problem | minutes_down | part_ordered | not JSON |
| --- | --- | --- | --- | --- | --- |
| 1.5b-f16 | 0 | 18 | 25 | 0 | 0 |
| 1.5b-q8 | 0 | 18 | 25 | 1 | 0 |
| 1.5b-q4 | 2 | 24 | 27 | 2 | 0 |
| 1.5b-q2 | 0 | 39 | 56 | 26 | 0 |
| 0.5b-q8 | 6 | 69 | 58 | 3 | 0 |

## Setup

- CPU: Intel(R) Core(TM) Ultra 9 275HX (24 threads)
- RAM: 15.3 GiB visible to Linux
- OS: Linux-6.6.87.2-microsoft-standard-WSL2-x86_64-with-glibc2.39
- Engine: llama.cpp v1.2.0, CPU only
- Engine threads: 16
- Code revision: c853ff3
