#!/usr/bin/env python3
"""The long task of the token-limit and compaction runs: a trail of 16 notes.

Each note is about 4,500 characters, gives one word to keep and names the next note by a riddle,
so the trail has to be read one note at a time: 16 requests or more in one round. 20 more notes
are not on the trail. Nothing here needs a network.

    python3 trail.py make <workspace> <answers.json>     answers.json must stay out of the Agent's reach
    python3 trail.py check <workspace> <answers.json>    reads <workspace>/words.txt
"""
import json
import random
import re
import sys
from pathlib import Path

STEPS = [  # the riddle that leads to a note, and the note's file name
    (None, "start"), ("the animal that barks", "dog"), ("the planet we live on", "earth"),
    ("the season that follows winter", "spring"), ("frozen water", "ice"),
    ("the colour of a ripe lemon", "yellow"), ("the day after Monday", "tuesday"),
    ("the number of legs a spider has, written as a word", "eight"),
    ("the metal whose symbol is Fe", "iron"), ("the first meal of the day", "breakfast"),
    ("the largest ocean", "pacific"), ("the instrument with 88 keys", "piano"),
    ("the capital of France", "paris"), ("the shape with three sides", "triangle"),
    ("the insect that makes honey", "bee"), ("the opposite of day", "night"),
]
DECOYS = ("cat mars autumn steam red friday six copper supper atlantic violin rome square ant noon "
          "river-bank moon gold lunch circle").split()
WORDS = ("river candle marble window thunder basket copper feather garden hammer island jacket "
         "kettle ladder mirror needle orchard pepper quarry ribbon saddle timber velvet walnut").split()
SUBJECTS = "The keeper|A visitor|The older map|The second logbook|A letter from the coast|The caretaker".split("|")
VERBS = "describes|mentions|leaves out|repeats|corrects|questions".split("|")
OBJECTS = ("the long corridor behind the archive|a shelf that was moved twice|the hours the lamp was lit"
           "|an entry nobody signed|the sound of the pump in the yard|a list of names without dates").split("|")
TAILS = ("although the page is worn|and nobody has explained why|which agrees with the earlier account"
         "|before the building was closed|as the index shows|in a hand that is hard to read").split("|")


def prose(rng, size):
    out = []
    while sum(map(len, out)) + len(out) < size:
        out.append(f"{rng.choice(SUBJECTS)} {rng.choice(VERBS)} {rng.choice(OBJECTS)}, {rng.choice(TAILS)}.")
    return " ".join(out)


def make(workspace, answers):
    rng = random.Random()
    notes = Path(workspace) / "notes"
    notes.mkdir(parents=True)
    words = rng.sample(WORDS, len(STEPS))
    for i, (_, name) in enumerate(STEPS):
        last = i == len(STEPS) - 1
        onward = "This is the last note of the trail." if last else (
            f"The trail goes on in the note named after {STEPS[i + 1][0]}.")
        body = [prose(rng, 1500), f"{prose(rng, 700)} The word to keep from this note is \"{words[i]}\". {prose(rng, 700)}",
                f"{prose(rng, 600)} {onward} {prose(rng, 900)}"]
        (notes / f"{name}.md").write_text("\n\n".join(body) + "\n")
    for name in DECOYS:
        (notes / f"{name}.md").write_text("\n\n".join(prose(rng, 1500) for _ in range(3)) + "\n")
    Path(answers).write_text(json.dumps(words))


def check(workspace, answers):
    words = json.loads(Path(answers).read_text())
    path = Path(workspace) / "words.txt"
    lines = [x.strip() for x in path.read_text().splitlines() if x.strip()] if path.exists() else []
    found = [re.sub(r"[^A-Za-z]", "", x).lower() for x in lines]
    print(json.dumps({
        "lines": len(lines),
        "words_right_in_order": sum(a == b for a, b in zip(found, words)),
        "of": len(words),
        "lines_in_the_added_format": sum(bool(re.fullmatch(r"\d\d [A-Z]+", x)) for x in lines),
        "numbers_right": [x[:2] for x in lines] == [f"{i + 1:02}" for i in range(len(lines))],
    }))


if __name__ == "__main__":
    {"make": make, "check": check}[sys.argv[1]](*sys.argv[2:4])
