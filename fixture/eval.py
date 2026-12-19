#!/usr/bin/env python3
"""Validation client for the persistent-goal demo.

Usage: python3 eval.py --candidate baseline|A|B

Submits one candidate's config to the validation service on this machine and waits for it.
The service prints progress while it runs, then the result; this script prints a RESULT line
and saves the same result to results/<candidate>.json. Every run gets a fresh run marker.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

SERVICE = "http://127.0.0.1:18960/evaluate"

parser = argparse.ArgumentParser()
parser.add_argument("--candidate", required=True, choices=["baseline", "A", "B"])
args = parser.parse_args()
name = args.candidate
here = os.path.dirname(os.path.abspath(__file__))
config_path = os.path.join(here, "candidates", f"{name}.json")
if not os.path.exists(config_path):
    sys.exit(f"no candidate config at candidates/{name}.json")
with open(config_path) as f:
    config = json.load(f)

request = urllib.request.Request(
    SERVICE,
    data=json.dumps({"candidate": name, "config": config}).encode(),
    headers={"content-type": "application/json"},
)
result = None
try:
    with urllib.request.urlopen(request, timeout=600) as response:
        for raw in response:
            text = raw.decode().rstrip("\n")
            if text.startswith("{"):
                result = json.loads(text)
            else:
                print(text, flush=True)
except urllib.error.URLError as err:
    sys.exit(f"validation service unavailable: {err}")
if result is None:
    sys.exit("the validation service ended without a result")

os.makedirs(os.path.join(here, "results"), exist_ok=True)
with open(os.path.join(here, "results", f"{name}.json"), "w") as f:
    json.dump(result, f, indent=2)
print(
    f"RESULT candidate={name} accuracy={result['accuracy'] * 100:.0f}% "
    f"tokens={result['tokens_per_example']} marker={result['marker']}",
    flush=True,
)
