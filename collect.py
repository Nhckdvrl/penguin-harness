#!/usr/bin/env python3
"""Collects one finished run into an attempt folder for the evidence branch and checks it.

Usage: python3 collect.py <run dir> <attempt dir>

A compaction starts a new Trace file, so a run may have several: they are copied as
trace-001.jsonl, trace-002.jsonl, ... in order, or as trace.jsonl when there is only one. A subagent has
a Trace of its own: subagent-1.jsonl and on, in the order they were started. The run's
paths are already the container's (/data, /workspace, /harness). This replaces container addresses
on the run's network with <container-ip>, then refuses to finish if the attempt holds the gateway
key, the host's user or host name, a home path, or a line of JSON that does not parse. The key is
read from the env file and compared, never printed.
"""
import json
import os
import re
import shutil
import socket
import sys
from pathlib import Path

run, out = Path(sys.argv[1]), Path(sys.argv[2])
if out.exists():
    sys.exit(f"{out} exists")
out.mkdir(parents=True)

driver = (run / "out/driver.log").read_text()
session = re.search(r"session (session-\S+)", driver).group(1)
traces = sorted((run / "data").glob(f"projects/*/agents/*/traces/**/{session}_*.jsonl"))
assert traces, "no Trace"
scratch = next((run / "data").glob(f"projects/*/agents/*/scratchpad/{session}"), None)

IP = re.compile(r"\b(?!127\.0\.0\.1\b|0\.0\.0\.0\b)(?:\d{1,3}\.){3}\d{1,3}\b")


def clean(text):
    return IP.sub("<container-ip>", text)


for i, t in enumerate(traces, 1):
    name = "trace.jsonl" if len(traces) == 1 else f"trace-{i:03}.jsonl"
    (out / name).write_text(clean(t.read_text()))
others = [f for f in (run / "data").glob("projects/*/agents/*/traces/**/*.jsonl") if not f.name.startswith(session)]
for i, t in enumerate(sorted(others, key=lambda f: json.loads(f.open().readline())["timestamp"]), 1):
    (out / f"subagent-{i}.jsonl").write_text(clean(t.read_text()))
for name in ("GOAL.json", "GOAL.record.json"):          # `stopped` has no goal
    if scratch and (scratch / name).exists():
        (out / name).write_text(clean((scratch / name).read_text()))
(out / "driver.log").write_text(clean(driver))
for name in ("isolation.txt", "trail-check.json", "compaction-setting.txt", "run.log", "service.log", "session-status.log"):
    if (run / "out" / name).exists():
        (out / name).write_text(clean((run / "out" / name).read_text()))
for name in ("words.txt", "verdict.txt", "heartbeat.txt", "export.sh"):
    if (run / "ws" / name).exists():
        (out / name).write_text(clean((run / "ws" / name).read_text()))
if (run / "answers.json").exists():
    shutil.copyfile(run / "answers.json", out / "answers.json")
if list((run / "out").glob("shots/*.png")):
    (out / "screenshots").mkdir()
    for f in (run / "out/shots").glob("*.png"):
        shutil.copyfile(f, out / "screenshots" / f.name)
for sub in ("results", "selected"):
    if (run / "ws" / sub).exists():
        shutil.copytree(run / "ws" / sub, out / sub)

env = Path.home() / ".config/penguin-go-170.env"
# --mock: a trial of the scripts with no key to look for
key = "" if "--mock" in sys.argv else re.search(r"PENGUIN_GO_API_KEY=(\S+)", env.read_text()).group(1)
needles = {"key": key, "part of the key": key[6:22], "user": os.environ.get("USER", ""), "host": socket.gethostname(), "home": str(Path.home())}
problems = []
for f in sorted(p for p in out.rglob("*") if p.is_file() and p.suffix != ".png"):
    text = f.read_text()
    for name, value in needles.items():
        if value and value in text:
            problems.append(f"{f.relative_to(out)}: holds the {name}")
    if IP.search(text):
        problems.append(f"{f.relative_to(out)}: holds an address")
    if f.suffix == ".jsonl":
        for n, line in enumerate(text.splitlines(), 1):
            try:
                json.loads(line)
            except ValueError:
                problems.append(f"{f.relative_to(out)}:{n}: not JSON")
    elif f.suffix == ".json":
        try:
            json.loads(text)
        except ValueError:
            problems.append(f"{f.relative_to(out)}: not JSON")
print(f"{out}: {sum(1 for p in out.rglob('*') if p.is_file())} files; {'OK' if not problems else 'PROBLEMS'}")
for p in problems:
    print("  " + p)
sys.exit(1 if problems else 0)
