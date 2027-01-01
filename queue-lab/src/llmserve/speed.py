"""How fast is each model file, and how much memory does it take?

One request at a time, straight to the engine:
  short         a prompt of about 160 tokens
  long          a prompt of about 2,000 tokens
  long, again   the same long prompt once more, which the engine still remembers

Run it (about 15 minutes):  uv run python -m llmserve.speed results/my-speed
Rebuild only the report:    uv run python -m llmserve.speed results/my-speed --report
"""

import argparse
import asyncio
import time
from pathlib import Path

import httpx

from llmserve.engine import Engine, generate, to_tokens
from llmserve.models import MODELS
from llmserve.notes import shift_log
from llmserve.report import describe_machine, load, middle, save, setup, table

ROUNDS = 3
OUTPUT_TOKENS = 64  # every answer has the same length, or the speeds could not be compared
CASES = ["short", "long", "long, again"]


async def measure(url: str, prompt: str) -> dict:
    async with httpx.AsyncClient(timeout=300) as http:
        tokens = await to_tokens(http, url, prompt)
        sent = time.perf_counter()
        first = None
        async for piece in generate(http, url, tokens, OUTPUT_TOKENS, ignore_eos=True):
            if first is None and piece["content"]:
                first = time.perf_counter()
            if piece["stop"]:
                last, timings = time.perf_counter(), piece["timings"]
    return {
        "prompt_tokens": len(tokens),
        "remembered_tokens": timings["cache_n"],
        "first_token_ms": round((first - sent) * 1000, 1),
        # The first token belongs to the wait above, so it is not counted here.
        "tokens_per_s": round((timings["predicted_n"] - 1) / (last - first), 2),
    }


def run(folder: Path) -> None:
    describe_machine(folder)
    names, rows = list(MODELS), []
    for number in range(1, ROUNDS + 1):
        # Start each round with another model, so a slow spell of the machine hits no favourite.
        for name in names[number - 1 :] + names[: number - 1]:
            with Engine(MODELS[name]) as engine:
                asyncio.run(measure(engine.url, "Say hello."))  # warm-up, not counted
                long = shift_log(56, seed=number)
                for case, prompt in zip(
                    CASES, [shift_log(3, seed=number), long, long], strict=True
                ):
                    result = asyncio.run(measure(engine.url, prompt))
                    rows.append({"round": number, "model": name, "case": case, **result})
                    print(rows[-1], flush=True)
                memory = engine.peak_memory()
            for row in rows[-len(CASES) :]:
                row["peak_memory_mb"] = round(memory / 1e6)
            save(rows, folder / "speed.csv")


def report(folder: Path) -> None:
    rows = load(folder / "speed.csv")
    expected = {
        (number, model, case)
        for number in range(1, ROUNDS + 1)
        for model in MODELS
        for case in CASES
    }
    if (
        len(rows) != len(expected)
        or {(r["round"], r["model"], r["case"]) for r in rows} != expected
    ):
        raise ValueError("Incomplete speed run. Each model needs every case in every round.")

    def numbers(name: str, case: str, field: str) -> list[float]:
        return [r[field] for r in rows if r["model"] == name and r["case"] == case]

    names = list(MODELS)
    lines = [
        "# Speed and memory",
        "",
        f"Middle of {ROUNDS} rounds, with the lowest and highest in brackets. "
        f"Every answer is {OUTPUT_TOKENS} tokens long.",
        "",
        "## Size",
        "",
        *table(
            ["Model", "Weights", "File, GB", "Peak memory, GB"],
            [
                [
                    name,
                    MODELS[name].bits,
                    f"{MODELS[name].size / 1e9:.2f}",
                    f"{max(numbers(name, 'long', 'peak_memory_mb')) / 1000:.2f}",
                ]
                for name in names
            ],
        ),
    ]
    for title, field, scale, digits in [
        ("Seconds to the first token", "first_token_ms", 1000, 2),
        ("Tokens per second after that", "tokens_per_s", 1, 1),
    ]:
        cells = [
            [name]
            + [middle([v / scale for v in numbers(name, case, field)], digits) for case in CASES]
            for name in names
        ]
        lines += ["", f"## {title}", "", *table(["Model", *CASES], cells)]
    lines += ["", "## Prompt sizes", ""]
    for case in CASES:
        sizes = [r["prompt_tokens"] for r in rows if r["case"] == case]
        known = [r["remembered_tokens"] for r in rows if r["case"] == case]
        lines.append(
            f"- {case}: {min(sizes):.0f} to {max(sizes):.0f} tokens, "
            f"of which {min(known):.0f} to {max(known):.0f} already known to the engine"
        )
    (folder / "report.md").write_text("\n".join([*lines, *setup(folder)]) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Measure speed and memory of each model file")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--report", action="store_true", help="only rebuild the report")
    args = parser.parse_args()
    if not args.report:
        run(args.folder)
    report(args.folder)
