# Serving a small language model on a CPU

**[Queue lab](studio/JOURNAL.md)** — Open `studio/index.html` locally to explore the recorded results, change settings and export a comparison.

This lab asks two questions. Which file would you serve for a short text extraction task? And when requests arrive faster than the model can answer, should every caller be allowed to wait?

**For short drafts that a person checks, I would use 1.5B Q8.** It matched 60 notes out of 100, one fewer than F16, with a 2.15 GB peak versus 3.82 GB. After the first token it decoded about 63% faster on short prompts. There is a cost up front. The first token took 0.50 s versus 0.35 s. Even the highest-scoring file missed 39 notes, so none of these results justifies automatic entry into a maintenance record.

**For demonstrating streaming and queue behavior, the default is 1.5B Q4.** It needs one 1.12 GB download, starts quickly and is the model tested through the gateway under load. The Q4 capacity numbers below should not be used to size a Q8 service.

## Try one request

Use Ubuntu or Ubuntu on WSL 2 with Git, [uv](https://docs.astral.sh/uv/), CMake, a C++ compiler, Make or Ninja and curl. Start in the repository root. The first build compiles for the current CPU. Rebuild on another machine. No API key or GPU is required.

```bash
cd queue-lab
uv sync --locked
uv run --frozen pytest -q
BUILD_JOBS=10 bash ./build_engine.sh
uv run --frozen python -m llmserve.models 1.5b-q4
export LLMSERVE_THREADS=16
uv run --frozen pytest -q
uv run --frozen python -m llmserve.gateway --port 8000
```

Without both the engine and the 1.5B Q4 weights, four integration tests skip. Set the thread count to fit your CPU. The local measurements below used 16 for both prompt processing and generation. Build jobs only affect compilation.

In a second terminal, send a prompt and watch the events arrive.

```bash
curl -fsS http://127.0.0.1:8000/healthz
curl -NsS http://127.0.0.1:8000/v1/generate \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"What is the capital of France? One word.","max_tokens":10}'
curl -fsS http://127.0.0.1:8000/metrics | grep '^llm_'
```

A successful stream contains `text` events followed by `done`. Check the model fingerprint, the token counts and the finish reason. A `length` finish reached the output cap. A stream can start with HTTP 200 and still break, so the benchmark requires text and a valid final event before counting an answer. Stop the gateway with Ctrl+C before measuring.

## How a request moves

```mermaid
flowchart LR
    A[Caller] -->|JSON| B[FastAPI gateway]
    B -->|Format and tokenize| C[llama.cpp on localhost]
    B -->|Within context| D[Up to 4 waiting]
    D -->|Free slot| E[4 active slots]
    E --> C
    C -->|Token pieces| B
    B -->|Events| A
    B -->|Busy or timed out| F[503 and Retry-After]
    B --> G[Prometheus metrics]
```

The [gateway](src/llmserve/gateway.py) checks prompt plus requested output against **4,096 tokens per slot**. Waiting is limited to four requests and ten seconds by default. A disconnect cancels work and releases the slot. The [engine wrapper](src/llmserve/engine.py) checks the model digest before loading and binds a child process to loopback. Tokenization precedes admission, so the queue does not bound preprocessing. The wait limit is separate from the end-to-end time to first text.

## Choosing weights

Local CPU measurements on an Intel Core Ultra 9 275HX under Ubuntu on WSL 2. The time and rate columns show the median for short prompts. Memory is the maximum over the three runs.

| Qwen2.5 file | Exact notes / 100 | ARC / 300 | First text, s | Tokens/s after first | Peak GB |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1.5B F16 | 61 | 274 | 0.35 | 23.5 | 3.82 |
| 1.5B Q8 | 60 | 274 | 0.50 | 38.4 | 2.15 |
| 1.5B Q4 | 53 | 268 | 0.18 | 62.5 | 2.01 |
| 1.5B Q2 | 18 | 219 | 0.31 | 79.2 | 1.03 |
| 0.5B Q8 | 14 | 222 | 0.15 | 114.9 | 0.84 |

The [quality run](results/wsl-quality/report.md) used the same **100 fictional shift notes** and **300 ARC-Easy questions** for every file. A note passes when all four required values and their JSON types match. The parser allows extra prose around an object. This measures field extraction, not strict JSON-only compliance. ARC answers are constrained to a single choice letter. The report uses a paired item bootstrap with 5,000 draws. Small score differences here do not establish equivalence.

**An error worth tracing.** In synthetic note 58, Press 6 was down for half an hour. The note also mentions that Lathe 6 was down for three hours last week. Q4 returned the correct machine and a valid integer, but assigned it 180 minutes. Q8 and F16 returned 30. A schema check alone would have accepted the error. Downtime was wrong on 25 of 100 notes even for F16.

The [speed run](results/wsl-speed/report.md) used one active slot, a warm-up and three rounds of 64 newly generated tokens. It times the first visible text after submitting pre-tokenized input, then reports subsequent decoding speed separately. A long prompt follows a short one with a shared prefix. Repeating the long prompt immediately lets the same slot reuse most of its work. Peak memory is the engine process high-water RSS on Linux in decimal GB. Quality used four 1,024-token slots, so its timing is excluded.

**Why the second request looked unusually fast.** For Q4, the median time to first text fell from 3.64 s to 0.02 s when the same long input was repeated. The engine already knew all but one of the 2,299 to 2,365 tokens on the repeat. This is prompt reuse. A new long input cannot be assumed to get that latency.

To try the draft model after the quick start, stop the gateway and run the following commands in the same directory.

```bash
uv run --frozen python -m llmserve.models 1.5b-q8
LLMSERVE_THREADS=16 uv run --frozen python -m llmserve.gateway --model 1.5b-q8
```

[Individual answers](results/wsl-quality/answers.csv) · [Per-run timings](results/wsl-speed/speed.csv) · [Evaluation code](src/llmserve/quality.py) · [Timing code](src/llmserve/speed.py)

## Several callers at once

With eight callers, moving from one slot to four raised median total throughput from **56.9 to 143.0 tokens/s**. Median time to first text fell from 3.61 s to 0.42 s. Once the text started, each caller's median rate fell from 60.9 to 44.5 tokens/s. No requests failed in the 144 measured attempts. At this sample size, also look at the maximum wait. It fell from 9.10 to 2.27 s.

With four slots and eight callers, the measured rounds handled 2.19 to 2.23 requests/s. The initial guess of 1.2 requests/s would not have exercised overload. The next test offers 4.5 requests/s for one minute, then 0.5 for one minute.

![Throughput and time to first text by concurrent callers](results/wsl-batching/chart.png)

In the [batching experiment](results/wsl-batching/report.md), each caller sends its next request after finishing the last. Each setting has eight measured requests per round across three rounds. One slot and four slots see the same generated notes for a given round and caller count. Total output rate and per-caller speed answer different questions. A group can finish more work while each caller receives text more slowly.

## Too many arrivals

**The short queue traded total completions for timeliness.** During the surge, the four-place queue delivered 267 of 540 responses on time and refused 273. The effectively unbounded queue completed 313, but only 61 met the ten-second target. Another 227 callers gave up.

Once arrivals slowed, 54 of 54 requests met the target with the limited queue, compared with 29 of 54 for the longer queue. Across both phases, the two rounds favored the limited queue by 164 vs 51 timely completions and 157 vs 39. No client retried a refusal. A retry policy could change this result.

![Waits and refusals in both overload rounds](results/wsl-overload/chart.png)

In the [overload experiment](results/wsl-overload/report.md), requests arrive on a fixed random schedule independent of the previous reply. Two rounds use different seeds. Each setup receives the same schedule within a round, with the order swapped between rounds. Four slots stay active. The comparison queue allows 100,000 waiters with a 100,000-second queue deadline, effectively unbounded here. Clients give up after 30 seconds without text.

A good outcome means text within ten seconds **and** a completed stream. The fixed workload allows 64 output tokens. Completion here tests transport, not whether a short response satisfies the prompt. All scheduled requests count, including refusals and timeouts. Wait percentiles cover completed answers only. Read them beside the counts.

[Batching requests](results/wsl-batching/requests.csv) · [Overload requests](results/wsl-overload/requests.csv) · [Load generator](src/llmserve/load.py)

## Reproduce the comparisons

Run from `queue-lab/` after the quick start. The five model files occupy about 8 GB in total. The first quality run also downloads the pinned ARC test split. Use a new results directory for each attempt. Keep other heavy work off the machine and run the experiments one at a time.

```bash
export LLMSERVE_THREADS=16 MPLBACKEND=Agg
uv run --frozen python -m llmserve.models
uv run --frozen python -m llmserve.quality results/repeat-quality
uv run --frozen python -m llmserve.speed results/repeat-speed
uv run --frozen python -m llmserve.load batching results/repeat-batching
uv run --frozen python -m llmserve.load overload results/repeat-overload
```

Add `--report` to any experiment command to rebuild its report from the corresponding CSV and machine file. Before interpreting overload on a new CPU, check whether the first arrival rate exceeds measured four-slot capacity and the second is comfortably below it. If you change rates, record the new revision before rerunning.

## Scope and sources

- Local CPU experiments under WSL 2 share the processor with the HTTP clients and the host OS. They measure loopback behavior and do not establish production capacity or GPU performance. The [older cloud run](results/cloud-speed-older-cpu/report.md) is a separate historical result.
- The service is unauthenticated and intended for localhost. A normal termination stops its child process. A forced kill can leave the engine behind. Process supervision and external deployment are outside this lab.
- Engine source is [llama.cpp at 7b923e6](https://github.com/ggml-org/llama.cpp/tree/7b923e60af99239b876f33c192b736623ab573cf), tag v1.2.0. The build identifies itself as 1.2.0-dev at that commit.
- The [1.5B](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) and [0.5B](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) Qwen2.5 Instruct model cards list Apache 2.0. [The manifest](src/llmserve/models.py) pins revisions `91cad51170dc346986eccefdc2dd33a9da36ead9` and `9217f5db79a29953eb74d5343926648285ec7e67` respectively, with individual GGUF filenames, byte lengths and SHA-256 digests.
- ARC-Easy comes from the Allen Institute for AI, [AI2 Reasoning Challenge](https://huggingface.co/datasets/allenai/ai2_arc), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The evaluation samples the test split at `210d026faf9955653af8916fad021475a3f00453`, seed 5, and relabels options by position. Its CSV records IDs, responses and scores. [Synthetic notes](src/llmserve/notes.py) use seed 11. The dataset file, weights and engine build are excluded from Git.
