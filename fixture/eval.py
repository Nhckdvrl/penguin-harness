#!/usr/bin/env python3
"""Deterministic validation fixture for the persistent-goal demo.

Usage: python3 eval.py --candidate baseline|A|B

Evaluates one candidate on the validation set. The figures are fixed by the fixture; every
run prints a fresh run marker and saves its result to results/<candidate>.json.
"""
import argparse
import json
import os
import sys
import time
import uuid
from datetime import datetime, timezone

FIXTURE = {
    "baseline": {"accuracy": 0.80, "tokens": 1000, "seconds": 5},
    "A": {"accuracy": 0.85, "tokens": 1200, "seconds": 150},
    "B": {"accuracy": 0.83, "tokens": 950, "seconds": 90},
}

parser = argparse.ArgumentParser()
parser.add_argument("--candidate", required=True, choices=sorted(FIXTURE))
args = parser.parse_args()
name = args.candidate
here = os.path.dirname(os.path.abspath(__file__))
config = os.path.join(here, "candidates", f"{name}.json")
if not os.path.exists(config):
    sys.exit(f"no candidate config at candidates/{name}.json")

spec = FIXTURE[name]
print(f"evaluating candidate {name} on the validation set", flush=True)
for done in range(spec["seconds"]):
    if done % 30 == 0:
        print(f"  ... {done}s elapsed", flush=True)
    time.sleep(1)
marker = f"run-{uuid.uuid4().hex[:12]}"
result = {
    "candidate": name,
    "accuracy": spec["accuracy"],
    "tokens_per_example": spec["tokens"],
    "marker": marker,
    "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
}
os.makedirs(os.path.join(here, "results"), exist_ok=True)
with open(os.path.join(here, "results", f"{name}.json"), "w") as f:
    json.dump(result, f, indent=2)
print(
    f"RESULT candidate={name} accuracy={spec['accuracy'] * 100:.0f}% "
    f"tokens={spec['tokens']} marker={marker}",
    flush=True,
)
