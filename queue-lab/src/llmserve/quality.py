"""How good are the answers of each model file?

Two tests with answers that can be checked by a program:
  notes      turn 100 invented shift notes into JSON. Right means every field is right.
  questions  300 multiple-choice science questions from ARC-Easy.

Every model gets the same items, so models are compared item by item.

Run it (about 25 minutes):  uv run python -m llmserve.quality results/my-quality
Rebuild only the report:    uv run python -m llmserve.quality results/my-quality --report
"""

import argparse
import asyncio
import hashlib
import random
from pathlib import Path

import httpx

from llmserve.engine import Engine, generate, to_tokens
from llmserve.models import MODELS
from llmserve.notes import INSTRUCTIONS, is_right, make_notes, read_reply
from llmserve.report import describe_machine, load, save, setup, table

NOTES, QUESTIONS = 100, 300
REFERENCE = "1.5b-f16"  # the original weights. The others are squeezed or smaller.

# ARC by the Allen Institute for AI, CC BY-SA 4.0: https://huggingface.co/datasets/allenai/ai2_arc
ARC_URL = (
    "https://huggingface.co/datasets/allenai/ai2_arc/resolve/"
    "210d026faf9955653af8916fad021475a3f00453/ARC-Easy/test-00000-of-00001.parquet"
)
ARC_SHA256 = "4160597d618ae851c7eb04e281574f3f654776216ac6b6641588d64527b47177"
ARC_FILE = Path("datasets/arc-easy-test.parquet")


def load_questions() -> list[dict]:
    """The same 300 every time, picked at random once."""
    import pyarrow.parquet

    if not ARC_FILE.exists():
        ARC_FILE.parent.mkdir(exist_ok=True)
        ARC_FILE.write_bytes(httpx.get(ARC_URL, follow_redirects=True).raise_for_status().content)
    if hashlib.sha256(ARC_FILE.read_bytes()).hexdigest() != ARC_SHA256:
        raise ValueError(f"{ARC_FILE} does not match its fingerprint. Delete it and try again.")
    return random.Random(5).sample(pyarrow.parquet.read_table(ARC_FILE).to_pylist(), QUESTIONS)


async def reply_to(http, url: str, prompt: str, system: str, max_tokens: int, **options) -> str:
    tokens = await to_tokens(http, url, prompt, system)
    return "".join([p["content"] async for p in generate(http, url, tokens, max_tokens, **options)])


async def answer_note(http, url: str, number: int, note: str, facts: dict) -> dict:
    text = await reply_to(http, url, f"Note: {note}", INSTRUCTIONS, max_tokens=100)
    fields = is_right(read_reply(text), facts)
    wrong = " ".join(field for field, right in fields.items() if not right)
    if read_reply(text) is None:
        wrong = "not JSON"
    return {
        "test": "notes",
        "item": f"note-{number}",
        "right": int(not wrong),
        "wrong_fields": wrong,
        "reply": " ".join(text.split()),
    }


async def answer_question(http, url: str, question: dict) -> dict:
    options = question["choices"]["text"]
    letters = "ABCDE"[: len(options)]
    prompt = "\n".join(
        [question["question"], *(f"{a}. {b}" for a, b in zip(letters, options, strict=True))]
    )
    # The grammar allows a letter and nothing else, so this tests knowledge, not obedience.
    grammar = "root ::= " + " | ".join(f'"{letter}"' for letter in letters)
    system = "Answer the question with the letter of the best option."
    letter = await reply_to(http, url, prompt, system, max_tokens=2, grammar=grammar)
    # Some questions number their options 1 to 4, so compare positions.
    right = question["choices"]["label"].index(question["answerKey"])
    return {
        "test": "questions",
        "item": question["id"],
        "right": int(letter == letters[right]),
        "wrong_fields": "",
        "reply": letter,
    }


async def test_model(url: str, slots: int) -> list[dict]:
    room = asyncio.Semaphore(slots)

    async def one(work):
        async with room:
            return await work

    async with httpx.AsyncClient(timeout=300) as http:
        notes = enumerate(make_notes(NOTES, seed=11), 1)
        work = [answer_note(http, url, number, *note) for number, note in notes]
        work += [answer_question(http, url, question) for question in load_questions()]
        return await asyncio.gather(*map(one, work))


def run(folder: Path) -> None:
    describe_machine(folder)
    rows = []
    for name, model in MODELS.items():
        with Engine(model, slots=4, context=1024) as engine:
            found = asyncio.run(test_model(engine.url, slots=4))
        rows += [{"model": name, **row} for row in found]
        print(name, sum(row["right"] for row in found), "of", len(found), "right", flush=True)
        save(rows, folder / "answers.csv")  # after every model, so a stop loses only one


def likely_range(differences: list[float], seed: int = 1) -> tuple[float, float]:
    """The 95% range for the average difference, by bootstrap.

    Draw as many items as we have, with repeats, and see how much the average moves. If the
    range includes zero, these items do not show a real difference.
    """
    rng = random.Random(seed)
    averages = sorted(
        sum(rng.choices(differences, k=len(differences))) / len(differences) for _ in range(5000)
    )
    return averages[125], averages[-126]


def report(folder: Path) -> None:
    rows = load(folder / "answers.csv")
    for test, expected in [("notes", NOTES), ("questions", QUESTIONS)]:
        reference = {r["item"] for r in rows if r["model"] == REFERENCE and r["test"] == test}
        for name in MODELS:
            items = [r["item"] for r in rows if r["model"] == name and r["test"] == test]
            if len(items) != expected or len(reference) != expected or set(items) != reference:
                raise ValueError(f"Missing, duplicate or unmatched {test} for {name}")
    lines = [
        "# Answer quality",
        "",
        f"Every model got the same {NOTES} notes and {QUESTIONS} questions. The last column "
        f"compares with {REFERENCE}, in percentage points, with a 95% range. "
        "If the range includes zero, this test cannot tell the two apart.",
    ]
    for test, title in [
        ("notes", "Shift notes to JSON, every field right"),
        ("questions", "Science questions (guessing gives about 25%)"),
    ]:
        scores = {
            name: {r["item"]: r["right"] for r in rows if (r["model"], r["test"]) == (name, test)}
            for name in MODELS
        }
        cells = []
        for name, score in scores.items():
            differences = [score[item] - right for item, right in scores[REFERENCE].items()]
            low, high = likely_range(differences)
            average = sum(differences) / len(differences)
            versus = f"{average * 100:+.1f} ({low * 100:+.1f} to {high * 100:+.1f})"
            share = sum(score.values()) / len(score)
            cells.append([name, f"{share:.1%}", "" if name == REFERENCE else versus])
        lines += ["", f"## {title}", "", *table(["Model", "Right", "Against f16"], cells)]

    kinds = ["machine", "problem", "minutes_down", "part_ordered", "not JSON"]
    cells = []
    for name in MODELS:
        wrong = [r["wrong_fields"] for r in rows if (r["model"], r["test"]) == (name, "notes")]
        cells.append([name, *(sum(kind in fields for fields in wrong) for kind in kinds)])
    lines += ["", "## What went wrong in the notes", "", *table(["Model", *kinds], cells)]
    (folder / "report.md").write_text("\n".join([*lines, *setup(folder)]) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Score the answers of each model file")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--report", action="store_true", help="only rebuild the report")
    args = parser.parse_args()
    if not args.report:
        run(args.folder)
    report(args.folder)
