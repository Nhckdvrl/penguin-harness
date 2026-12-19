#!/usr/bin/env python3
"""Collects one finished run into an attempt folder for the evidence branch and checks it.

Usage: python3 collect.py <run dir> <attempt dir>

The run's paths are already the container's (/data, /workspace, /harness). This replaces
container addresses on the run's network with <container-ip>, then refuses to finish if the
attempt holds the StepFun key, the host's user or host name, a home path, or a line of JSON that
does not parse. The key is read from the env file and compared, never printed.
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
trace_path = re.search(r"trace: (\S+)", driver).group(1)
assert trace_path.startswith("/data/"), trace_path
trace = run / "data" / trace_path[len("/data/"):]
session = re.search(r"session (session-\S+)", driver).group(1)
goal = next((run / "data").glob(f"projects/*/agents/*/scratchpad/{session}/GOAL.json"))

IP = re.compile(r"\b(?!127\.0\.0\.1\b)(?:\d{1,3}\.){3}\d{1,3}\b")


def clean(text):
    return IP.sub("<container-ip>", text)


(out / "trace.jsonl").write_text(clean(trace.read_text()))
(out / "GOAL.json").write_text(clean(goal.read_text()))
(out / "driver.log").write_text(clean(driver))
(out / "isolation.txt").write_text(clean((run / "out/isolation.txt").read_text()))
for sub in ("results", "selected"):
    if (run / "ws" / sub).exists():
        shutil.copytree(run / "ws" / sub, out / sub)

env = (Path.home() / ".config/stepfun.env").read_text()
key = re.search(r"STEPFUN_API_KEY=(.*)", env).group(1).strip().strip("\"'")
needles = {
    "key": key,
    "user": os.environ.get("USER", ""),
    "host": socket.gethostname(),
    "home": str(Path.home()),
}
problems = []
for f in sorted(p for p in out.rglob("*") if p.is_file()):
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
print(f"{out}: {sum(1 for p in out.rglob('*') if p.is_file())} files; "
      f"{'OK' if not problems else 'PROBLEMS'}")
for p in problems:
    print("  " + p)
sys.exit(1 if problems else 0)
