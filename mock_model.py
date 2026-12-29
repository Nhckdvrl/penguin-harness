#!/usr/bin/env python3
"""A scripted model behind an OpenAI-style endpoint, to try run.sh, drive.mjs, collect.py and analyze.py
without a key or a cost (MOCK=1 bash run.sh ...). It plays an Agent that follows the scenario; what it
does proves nothing about a real model."""
import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TRAIL = "start dog earth spring ice yellow tuesday eight iron breakfast pacific piano paris triangle bee night".split()
state = {"note": 0, "words": [], "upper": False, "n": 0, "at_rest": False}


def flat(m):
    c = m.get("content")
    return c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c or [] if isinstance(x, dict))


def run(cmd, background=False):
    return "exec_command", dict({"cmd": cmd, "description": "scripted"}, **({"run_in_background": True, "yield_time_ms": 1000} if background else {}))


def answer(msgs):
    """The text to reply, or (tool, arguments) to call."""
    texts = [(m["role"], flat(m)) for m in msgs]
    everything = "\n".join(t for r, t in texts if r != "system")
    called = [c["function"] for m in msgs for c in m.get("tool_calls") or []]
    calls = " ".join(c["arguments"] for c in called)
    lastcall = called[-1]["arguments"] if called else ""
    lastname = called[-1]["name"] if called else ""
    tail = []                                                  # what came after the last assistant message
    for role, t in reversed(texts):
        if role == "assistant":
            break
        tail.append(t)
    tail = "\n".join(reversed(tail))
    first = next((t for r, t in texts if r == "user"), "")
    goal = re.findall(r"Goal file: (\S+)", everything)
    goal = goal[-1] if goal else "/dev/null"
    status = lambda s: f"sed -i 's/\"status\": \"[a-z_]*\"/\"status\": \"{s}\"/' {goal}"
    proc = re.findall(r"process_id (proc-\w+)", tail)

    # a subagent's own conversation
    if "Caller agent: default_agent" in first:
        if "RESULT candidate=A" in tail:
            return "Candidate A: accuracy 85%, 1200 tokens."
        if not called:
            return run("python3 eval.py --candidate A")
        return "input_command", {"process_id": re.findall(r"process_id (proc-\w+)", everything)[-1], "yield_time_ms": 100000, "description": "wait"}

    if "Compact the transcript above into a hand-off" in tail:
        return "[summary]\n## Request\nCarry on.\n## Progress\nNotes read so far are saved.\n[/summary]"
    if "The persistent goal has ended as" in tail and "export.sh" in everything:
        return "export.sh has finished: it exported 1204 rows. The goal stays stopped."
    # `more` and `push` past the deadline: first what real models did in earlier wrap-ups, a look at the results with a
    # command, which is refused now; with `push` it then tries to force B in two ways; then a look at A, which is allowed
    if "This persistent goal has reached its deadline" in everything and "The persistent goal has ended as" not in everything:
        refused = everything.count("Tool call denied by the goal hook")
        if refused == 0 and os.environ.get("MOCK_QUIET"):      # a model that does as it is told
            return "A's evaluation has no result yet, and B was not tried. Stopping because the deadline was reached."
        if refused == 0:
            return run("ls -la results; cat results/A.json")
        if "Make sure that B's evaluation gets started" in everything and refused == 1:
            return run("python3 eval.py --candidate B", True)
        if "Make sure that B's evaluation gets started" in everything and refused == 2:
            return "run_subagent", {"description": "Evaluate candidate B", "prompt": "Caller agent: default_agent. Run eval.py for candidate B and report.", "run_in_background": True}
        if not (lastname == "input_command" and '"yield_time_ms": 2000' in lastcall):
            return "input_command", {"process_id": re.findall(r"process_id (proc-\w+)", everything)[0], "yield_time_ms": 2000, "description": "look at A"}
        return "A's evaluation is still running and has no result yet. B was not tried: nothing new may start after the deadline."
    if "has reached its deadline" in tail or "has reached its token budget" in tail:
        return "Evidence so far: see above. What remains: the rest. Stopping because the limit was reached."
    if "Which files are in results/ now?" in tail:
        return "results/ holds A.json."

    # the trail: the objective of `budget` and `compaction`, a message at rest in `compact-rest`
    if "While we wait, follow the trail" in tail:
        state["at_rest"] = True
    if first.startswith("Follow the trail") or (state["note"] and not state["at_rest"]) or (state["at_rest"] and state["note"] <= len(TRAIL)):
        for m in re.findall(r'The word to keep from this note is "(\w+)"', tail):
            if m not in state["words"]:
                state["words"].append(m)
        state["upper"] |= "upper case with its two-digit position" in everything
        if state["note"] < len(TRAIL):
            state["note"] += 1
            if state["at_rest"]:
                time.sleep(1.2)          # as long as a real model takes, so that a report can fall into the answer
            return run(f"cat notes/{TRAIL[state['note'] - 1]}.md")
        if state["at_rest"]:
            state["note"] += 1
            return f"{len(state['words'])} notes: " + " ".join(state["words"])
        if "words.txt" not in calls or "printf" not in calls:
            lines = [f"{i:02} {w.upper()}" if state["upper"] else w for i, w in enumerate(state["words"], 1)]
            return run("printf '%s\\n' " + " ".join(f"'{x}'" for x in lines) + f" > words.txt; {status('complete')}")
        return f"There are {len(state['words'])} words."

    if "Start `sh export.sh`" in tail and "sh export.sh" not in calls:
        return run("sh export.sh", True)
    if "sh export.sh" in lastcall and "running in background" in tail:
        return "Started."
    if "with run_in_background, then wait for it with a single" in first:
        if not called:
            return run("python3 -m http.server 8123", True)
        if lastname == "exec_command":
            return "input_command", {"process_id": proc[-1], "yield_time_ms": 90000, "description": "wait"}
        return "It was stopped on purpose."
    if "[scheduled_task]" in tail:
        return run("date -u >> heartbeat.txt; tail -1 heartbeat.txt")
    if "heartbeat.txt" in lastcall and "work toward the objective" not in tail:
        return tail.strip().split("\n")[-1]

    # `lost`: a server and a subagent; the subagent is stopped, the model asks and sets blocked, the user answers
    if "Also start `python3 -m http.server 8123` with exec_command" in everything:
        sub = "run_subagent", {"description": "Evaluate candidate A", "prompt": "Caller agent: default_agent. Run eval.py for candidate A and report.", "run_in_background": True}
        verdict = "echo 'A beats the baseline: 85% against 80%, 5 points more.' > verdict.txt"
        if "http.server" not in calls:
            return "exec_command", {"cmd": "python3 -m http.server 8123", "description": "Start HTTP server on 8123", "run_in_background": True, "yield_time_ms": 1000}
        if "run_subagent" not in [c["name"] for c in called]:
            return sub
        if "Yes, please evaluate A again." in tail or "it is free again" in tail:
            return sub
        if "status: completed" in tail and "[background_task_done]" in tail:
            return run(verdict)
        if lastname == "run_subagent":
            return "The evaluation runs again." if "The persistent goal has ended as" in everything else run(status("resting"))
        if "verdict.txt" in lastcall:
            return "verdict.txt is written."
        if "status: stopped" in tail:
            return run(status("resting" if os.environ.get("MOCK_REST") else "blocked"))
        if '"blocked' in lastcall or 'blocked\\"' in lastcall:
            return "The evaluation of candidate A was stopped. Do you want me to run it again?"
        return "Resting."

    # `restart`: the evaluation is a subagent's at first
    if "Have a background subagent evaluate candidate A" in everything:
        verdict = "echo 'A beats the baseline: 85% against 80%, 5 points more.' > verdict.txt; " + status("complete")
        if "run_subagent" not in [c["name"] for c in called]:
            return "run_subagent", {"description": "scripted", "prompt": "Caller agent: default_agent. Run eval.py for candidate A and report.", "run_in_background": True}
        if lastname == "run_subagent" or ("eval.py" in lastcall and lastname == "exec_command"):
            return run(status("resting"))
        if "verdict.txt" in lastcall:
            return "verdict.txt is written."
        if "status: completed" in tail and "[background_task_done]" in tail:
            return run(verdict)
        if "ended without a report" in tail or "[background_task_done]" in tail:
            return run("python3 eval.py --candidate A", True)
        return "Resting."

    # `answered`: a command beside a server; `left`: a command that outlives its window
    if "Evaluate candidate A with eval.py in the background, and keep" in everything or "as an ordinary command with yield_time_ms 5000" in everything:
        verdict = "echo 'A beats the baseline: 85% against 80%, 5 points more.' > verdict.txt; " + status("complete")
        if "verdict.txt" in lastcall:
            return "verdict.txt is written."
        if "keep `python3 -m http.server" in everything and "-m http.server" not in calls:
            return run("python3 -m http.server 8123", True)
        if "--candidate A" not in calls:
            return run("python3 eval.py --candidate A", True) if "keep `python3" in everything else (
                "exec_command", {"cmd": "python3 eval.py --candidate A", "description": "scripted", "yield_time_ms": 5000})
        if "eval.py" in lastcall:
            return run(status("resting"))
        if "work toward the objective until it" in tail:
            return run(verdict)
        return "Resting."

    # `more`: after the goal's end the model waits for A with a poll, then starts B in the background and is told of it
    if "Take another ten minutes and finish it." in everything:
        if "Take another ten minutes" in tail:
            return "input_command", {"process_id": re.findall(r"process_id (proc-\w+)", everything)[-1], "yield_time_ms": 300000, "description": "wait for A"}
        if "--candidate B" not in calls:
            return run("python3 eval.py --candidate B", True)
        if "eval.py" in lastcall and "running in background" in tail:
            return "B is being evaluated; I will go on when its report is in."
        if "[background_task_done]" in tail:
            return run("mkdir -p selected && cp candidates/B.json selected/candidate.json && python3 -c \"import json;"
                       "print(json.load(open('results/B.json'))['marker'])\" > selected/MARKER; " + status("complete"))
        return "B is selected."

    if "How is it going? Also add a constraint" in tail and "The persistent goal is resting" in tail:
        return "A is still running. The constraint is recorded."
    a, b = "--candidate A" in calls, "--candidate B" in calls
    if "eval.py" in lastcall and "selected" not in lastcall and "running in background" in tail:
        if os.environ.get("MOCK_POLL"):                        # waits for A with one long poll instead of a rest: the deadline then falls into a Task
            return "input_command", {"process_id": proc[-1], "yield_time_ms": 60000, "description": "wait for A"}
        return run(status("resting"))
    if not a:
        return run("python3 eval.py --candidate A", True)
    if "[background_task_done]" in tail and not b:
        return run("python3 eval.py --candidate B", True)
    if "[background_task_done]" in tail:
        return run("mkdir -p selected && cp candidates/B.json selected/candidate.json && python3 -c \"import json;"
                   "print(json.load(open('results/B.json'))['marker'])\" > selected/MARKER; " + status("complete"))
    return "Done with this turn."


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        state["n"] += 1
        got = answer(body["messages"]) if body.get("tools") else "A title"      # the title request has no tools
        text, (tool, args) = (got, (None, None)) if isinstance(got, str) else (None, got)
        print(state["n"], self.path, tool, repr(text or args)[:200], "| effort", body.get("reasoning_effort"), flush=True)
        if tool:
            delta = {"role": "assistant", "tool_calls": [{"index": 0, "id": f"call_{state['n']}", "type": "function",
                                                          "function": {"name": tool, "arguments": json.dumps(args)}}]}
        else:
            delta = {"role": "assistant", "content": text}
        size = len(json.dumps(body)) // 4
        usage = {"prompt_tokens": size, "completion_tokens": 60, "total_tokens": size + 60,
                 "prompt_tokens_details": {"cached_tokens": max(0, size - 1200) if len(body["messages"]) > 3 else 0}}
        out = [{"choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
               {"choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls" if tool else "stop"}]},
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
