"""Invented shift notes, with the facts each one contains.

Because the notes are built from the facts, we know the right answer to every one of them.
No real machine, person or company is described.
"""

import json
import random

INSTRUCTIONS = """Read the shift note and reply with one JSON object and nothing else:
- "machine": the machine that stopped, as written
- "problem": one of "leak", "overheating", "jam", "noise", "sensor"
- "minutes_down": how long it was stopped, in minutes, as a whole number
- "part_ordered": true if a part was ordered, otherwise false

Example note: Mill 3 kept tripping on heat. Off for 2 hours. Cleaned the fan, no parts needed.
Example reply: {"machine": "Mill 3", "problem": "overheating", "minutes_down": 120, \
"part_ordered": false}"""

_MACHINES = ["Press", "Lathe", "Mill", "Conveyor", "Grinder", "Packer"]

_PROBLEMS = {
    "leak": ["had oil all over the floor under it", "was dripping coolant from a cracked hose"],
    "overheating": ["ran far too hot and tripped", "cut out when the motor temperature spiked"],
    "jam": ["seized with a part stuck in the feed", "blocked up and would not feed"],
    "noise": ["started grinding loudly", "made a bad squeal from the bearing side"],
    "sensor": ["showed a guard switch fault with the guard shut", "gave a dead pressure reading"],
}

_DOWN = [
    ("Down 25 minutes.", 25),
    ("Down for half an hour.", 30),
    ("Lost 45 min.", 45),
    ("Lost an hour and a half.", 90),
    ("It was off for 2 hours.", 120),
    ("Stopped at 9:10, running again at 9:50.", 40),
    ("Stopped at 13:30, running again at 14:45.", 75),
    ("Out for an hour and ten minutes.", 70),
]

_PARTS = [
    ("New one is on order.", True),
    ("Ordered a replacement from stores.", True),
    ("Fixed with what we had.", False),
    ("Thought about ordering a spare, but it was not needed.", False),
]

# True, but not what was asked. A careless reader picks these up instead.
_DISTRACTIONS = [
    "{other} was fine all shift.",
    "Same thing happened to {other} last week for 3 hours.",
    "Next service is due in 10 days.",
    "",
]


def make_notes(count: int, seed: int) -> list[tuple[str, dict]]:
    rng = random.Random(seed)
    notes = []
    for _ in range(count):
        machine, other = (f"{kind} {rng.randint(1, 20)}" for kind in rng.sample(_MACHINES, 2))
        problem = rng.choice(list(_PROBLEMS))
        down, minutes = rng.choice(_DOWN)
        part, ordered = rng.choice(_PARTS)
        extra = rng.choice(_DISTRACTIONS).format(other=other)
        text = f"{machine} {rng.choice(_PROBLEMS[problem])}. {extra} {down} {part}"
        facts = {
            "machine": machine,
            "problem": problem,
            "minutes_down": minutes,
            "part_ordered": ordered,
        }
        notes.append((" ".join(text.split()), facts))
    return notes


def read_reply(text: str) -> dict | None:
    """Find the JSON object in a reply. Extra words around it are forgiven, broken JSON is not."""
    start = text.find("{")
    if start < 0:
        return None
    try:
        found, _ = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError:
        return None
    return found


def is_right(found: dict | None, facts: dict) -> dict[str, bool]:
    """Compare field by field. The type counts too: "45" is not 45, and 1 is not true."""
    found = found or {}
    return {
        field: type(found.get(field)) is type(value) and found[field] == value
        for field, value in facts.items()
    }


def shift_log(count: int, seed: int) -> str:
    """A longer text to read, for timing."""
    lines = (f"{i}. {text}" for i, (text, _) in enumerate(make_notes(count, seed), 1))
    return "Shift log:\n" + "\n".join(lines) + "\n\nSummarize this log for the next shift."
