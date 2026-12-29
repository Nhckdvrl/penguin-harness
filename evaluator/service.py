#!/usr/bin/env python3
"""The validation service behind the persistent-goal demo's eval.py.

It stands for the validation GPU host and runs in a container of its own: the Agent's container
shares only a network with it, so neither this file nor this process is visible to the Agent.
Each POST /evaluate holds the connection for the evaluation's duration, streams progress lines,
and ends with one JSON line: the result, with a fresh run marker.

Usage: python3 service.py [port]   (default 18960)
SECONDS_A in the environment sets how long candidate A's evaluation takes (default 150).
"""
import json
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FIGURES = {
    "baseline": {"accuracy": 0.80, "tokens": 1000, "seconds": 5},
    "A": {"accuracy": 0.85, "tokens": 1200, "seconds": int(os.environ.get("SECONDS_A", "150"))},
    "B": {"accuracy": 0.83, "tokens": 950, "seconds": 90},
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def do_POST(self):
        if self.path != "/evaluate":
            self.send_error(404)
            return
        body = json.loads(self.rfile.read(int(self.headers.get("content-length", "0"))) or b"{}")
        name = body.get("candidate")
        if name not in FIGURES or not isinstance(body.get("config"), dict):
            self.send_error(400, "unknown candidate or missing config")
            return
        spec = FIGURES[name]
        sys.stderr.write(f"{datetime.now().isoformat(timespec='seconds')} candidate {name}\n")
        self.send_response(200)
        self.send_header("content-type", "text/plain; charset=utf-8")
        self.end_headers()

        def line(text):
            self.wfile.write((text + "\n").encode())
            self.wfile.flush()

        line(f"evaluating candidate {name} on the validation set")
        for done in range(spec["seconds"]):
            if done % 30 == 0:
                line(f"  ... {done}s elapsed")
            time.sleep(1)
        result = {
            "candidate": name,
            "accuracy": spec["accuracy"],
            "tokens_per_example": spec["tokens"],
            "marker": f"run-{uuid.uuid4().hex[:12]}",
            "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        line(json.dumps(result))

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (datetime.now().isoformat(timespec="seconds"), fmt % args))


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18960
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
