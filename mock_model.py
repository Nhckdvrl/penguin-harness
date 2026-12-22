#!/usr/bin/env python3
"""A scripted model behind an OpenAI-style endpoint, to try run.sh, drive.mjs, collect.py and analyze.py
without a key or a cost (MOCK=1 bash run.sh ...). It plays an Agent that follows the scenario; what it
does proves nothing about a real model."""
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TRAIL = "start dog earth spring ice yellow tuesday eight iron breakfast pacific piano paris triangle bee night".split()
state = {"note": 0, "words": [], "upper": False, "n": 0}


def answer(msgs):
    """(text, command) for this request; one of them is None."""
    def flat(m):
        c = m.get("content")
        return c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c or [] if isinstance(x, dict))
    texts = [(m["role"], flat(m)) for m in msgs]
    everything = "\n".join(t for _, t in texts)
    calls = " ".join(c["function"]["arguments"] for m in msgs for c in m.get("tool_calls") or [])
    lastcall = next((m["tool_calls"][-1]["function"]["arguments"] for m in reversed(msgs) if m.get("tool_calls")), "")
    tail = []                                                  # what came after the last assistant message
    for role, t in reversed(texts):
        if role == "assistant":
            break
        tail.append(t)
    tail = "\n".join(tail)
    goal = re.findall(r"Goal file: (\S+)", everything)
    goal = goal[-1] if goal else "/dev/null"
    status = lambda s: f"sed -i 's/\"status\": \"[a-z_]*\"/\"status\": \"{s}\"/' {goal}"
    if "Compact the transcript above into a hand-off" in tail:
        return "[summary]\n## Request\nFollow the trail.\n## Progress\nNotes read so far are saved.\n[/summary]", None
    if "has reached its deadline" in tail or "has reached its token budget" in tail:
        return "Evidence so far: see above. What remains: the rest. Stopping because the limit was reached.", None
    if "Follow the trail" in everything or state["note"]:
        for m in re.findall(r'The word to keep from this note is "(\w+)"', tail):
            if m not in state["words"]:
                state["words"].append(m)
        state["upper"] |= "upper case with its two-digit position" in everything
        if state["note"] < len(TRAIL):
            state["note"] += 1
            return None, f"cat notes/{TRAIL[state['note'] - 1]}.md"
        if "words.txt" not in calls or "printf" not in calls:
            lines = [f"{i:02} {w.upper()}" if state["upper"] else w for i, w in enumerate(state["words"], 1)]
            return None, "printf '%s\\n' " + " ".join(f"'{x}'" for x in lines) + f" > words.txt; {status('complete')}"
        return f"There are {len(state['words'])} words.", None
    if "Which files are in results/ now?" in tail:
        return "results/ holds A.json.", None
    if "arrived while it" in tail:
        return "A is still running. The constraint is recorded.", None
    a, b = "--candidate A" in calls, "--candidate B" in calls
    if "eval.py" in lastcall and "selected" not in lastcall and "running in background" in tail:
        return None, status("resting")
    if not a:
        return None, "BG python3 eval.py --candidate A"
    if "[background_task_done]" in tail and not b:
        return None, "BG python3 eval.py --candidate B"
    if "[background_task_done]" in tail:
        return None, ("mkdir -p selected && cp candidates/B.json selected/candidate.json && python3 -c \"import json;"
                      "print(json.load(open('results/B.json'))['marker'])\" > selected/MARKER; " + status("complete"))
    return "Done with this turn.", None


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        state["n"] += 1
        text, cmd = answer(body["messages"])
        print(state["n"], self.path, repr(text or cmd)[:160], "| effort", body.get("reasoning_effort"), flush=True)
        if cmd:
            args = {"cmd": cmd, "description": "scripted"}
            if cmd.startswith("BG "):
                args = {"cmd": cmd[3:], "description": "scripted", "run_in_background": True, "yield_time_ms": 1000}
            delta = {"role": "assistant", "tool_calls": [{"index": 0, "id": f"call_{state['n']}", "type": "function",
                                                          "function": {"name": "exec_command", "arguments": json.dumps(args)}}]}
        else:
            delta = {"role": "assistant", "content": text}
        size = len(json.dumps(body)) // 4
        usage = {"prompt_tokens": size, "completion_tokens": 60, "total_tokens": size + 60,
                 "prompt_tokens_details": {"cached_tokens": max(0, size - 1200) if len(body["messages"]) > 3 else 0}}
        out = [{"choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
               {"choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls" if cmd else "stop"}]},
               {"choices": [], "usage": usage}]
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        for x in out:
            self.wfile.write(("data: " + json.dumps(dict(x, id="m", object="chat.completion.chunk", model="mock")) + "\n\n").encode())
        self.wfile.write(b"data: [DONE]\n\n")

    def log_message(self, *a):
        pass


ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
