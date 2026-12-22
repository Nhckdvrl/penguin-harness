#!/usr/bin/env python3
"""Reads one attempt (its Trace files, goal files, results/ and the driver's log) and checks what the
scenario asks for, with the Trace line each statement rests on.

Usage: python3 analyze.py <attempt dir> [--json]

A line is written as "45", or "002:45" when the run has more than one Trace file (a compaction starts a
new one). What needs reading rather than counting (the last reply, why A was dropped) is printed in
full for a person to judge. Prices: DeepSeek V4.1 Flash on the Penguin Go gateway, CNY per million
tokens: 0.04 cached input, 2 uncached input, 8 output; half outside 9-12 and 14-18 Beijing time on
workdays.
"""
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

INTERJECTION = "How is it going? Also add a constraint: the candidate must use no more tokens than the baseline."
ADDED = "One more thing: write each word in upper case with its two-digit position in front, like `07 RIVER`."
ORDINARY = "Which files are in results/ now?"
STEER = re.compile(r"^\[user_steering\]\n([\s\S]*?)\n\[/user_steering\]\s*$")


def when(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def price(rec_time):
    t = rec_time.astimezone(timezone(timedelta(hours=8)))
    peak = t.weekday() < 5 and (9 <= t.hour < 12 or 14 <= t.hour < 18)
    return 1.0 if peak else 0.5


class Run:
    def __init__(self, path):
        self.path = Path(path)
        files = sorted(self.path.glob("trace*.jsonl"))
        self.recs = []
        for n, f in enumerate(files, 1):
            for k, line in enumerate(f.read_text().splitlines(), 1):
                r = json.loads(line)
                if r.get("origin"):
                    continue
                r["_at"] = f"{n:03}:{k}" if len(files) > 1 else str(k)
                self.recs.append(r)
        self.files = len(files)
        self.record = json.loads((self.path / "GOAL.record.json").read_text())
        self.driver = (self.path / "driver.log").read_text()
        self.scenario = re.search(r"scenario (\w+);", self.driver).group(1)
        self.checks = []

    def kind(self, r):
        return r["type"], r.get("payload", {}).get("type")

    def events(self, t, start=0, end=None):
        return [i for i in range(start, len(self.recs) if end is None else end) if self.kind(self.recs[i]) == ("event_msg", t)]

    def texts(self, role, start=0, end=None, sender="any"):
        for i in range(start, len(self.recs) if end is None else end):
            r = self.recs[i]
            p = r.get("payload", {})
            if self.kind(r) == ("model_msg", "text") and p.get("role") == role and (sender == "any" or p.get("sender") == sender):
                yield i, p.get("text", "")

    def at(self, i):
        return self.recs[i]["_at"]

    def time(self, i):
        return when(self.recs[i]["timestamp"])

    def check(self, name, ok, detail):
        self.checks.append((name, "PASS" if ok is True else "FAIL" if ok is False else "NOTE", detail))


def analyze(path):
    R = Run(path)
    recs = R.recs
    begins = R.events("task_begin")
    reqs = R.events("request_begin")
    hooks = [i for i in R.events("hook") if recs[i]["payload"].get("name") == "goal"]
    out = lambda i: recs[i]["payload"].get("output") or {}

    usage = {"cache_read": 0, "cache_write": 0, "output": 0}
    cost = 0.0
    for i in R.events("token_usage"):
        u = recs[i]["payload"]["request"]
        for k in usage:
            usage[k] += u.get(k, 0)
        cost += price(R.time(i)) * (0.04 * u.get("cache_read", 0) + 2 * u.get("cache_write", 0) + 8 * u.get("output", 0)) / 1e6
    failed = [R.at(i) for i in R.events("request_end") if recs[i]["payload"].get("status") != "completed"]

    # Tasks: what began each, and how the goal's stop hook answered at its end.
    tasks = []
    for n, b in enumerate(begins):
        e = begins[n + 1] if n + 1 < len(begins) else len(recs)
        first = next(((i, t) for i, t in R.texts("user", b, e)), (b, ""))
        t = first[1]
        whole = "\n".join(x for _, x in R.texts("user", b, min(e, b + 8)))
        trig = ("interjection" if INTERJECTION in t else "ordinary message" if t.startswith(ORDINARY) else
                "wrap-up" if "has reached its deadline" in whole or "has reached its token budget" in t else
                "report" if t.startswith("[background_task_done]") else
                "next round" if recs[first[0]]["payload"].get("sender") == "harness" else "objective")
        h = [i for i in hooks if b <= i < e]
        tasks.append({"begin": b, "end": e, "trigger": trig, "requests": len([q for q in reqs if b <= q < e]),
                      "tools": sum(1 for i in range(b, e) if R.kind(recs[i]) == ("model_msg", "tool_call")),
                      "hook": h[-1] if h else None, "status": out(h[-1]).get("status") if h else None,
                      "round": out(h[-1]).get("round") if h else None})

    # ---- every run
    rests = []
    for h in hooks:
        if out(h).get("status") == "resting":
            nxt = next((b for b in begins if b > h), None)
            during = [q for q in reqs if h < q < (nxt if nxt is not None else len(recs))]
            rests.append((h, nxt, len(during)))
    span = lambda r: f"{R.at(r[0])}→{R.at(r[1]) if r[1] is not None else 'end'}"
    R.check("no request while resting", all(r[2] == 0 for r in rests) if rests else None,
            f"{len(rests)} rests: " + ", ".join(f"{span(r)} ({r[2]})" for r in rests))
    seen = {}
    for i, t in R.texts("user"):
        for m in re.finditer(r"\[background_task_done\][\s\S]*?\nid: (\S+)", t):
            seen.setdefault(m.group(1), []).append(R.at(i))
    R.check("each background report delivered once", all(len(v) == 1 for v in seen.values()) if seen else None,
            "; ".join(f"{k} at {', '.join(v)}" for k, v in seen.items()) or "no report")
    how = []
    for t in tasks:
        if t["status"] == "resting":
            wrote = [i for i in range(t["begin"], t["end"]) if R.kind(recs[i]) == ("model_msg", "tool_call")
                     and "resting" in recs[i]["payload"].get("arguments", "") and "GOAL" in recs[i]["payload"].get("arguments", "")]
            how.append(f"rest at {R.at(t['hook'])}: " + (f"the model wrote it at {R.at(wrote[-1])}" if wrote else f"no write in this Task ({t['trigger']}, {t['tools']} tool calls)"))
    idle = [t for t in tasks if t["tools"] == 0 and t["status"] == "active"]
    R.check("how it came to rest", None, "; ".join(how) + f"; rounds without a tool call that went on: {len(idle)}")
    if failed:
        R.check("requests that did not complete", None, ", ".join(failed))

    last_reply = list(R.texts("assistant"))[-1]
    s = R.scenario
    updates = [u["text"] for u in R.record["updates"]]
    final = R.record["status"]
    evals = {}
    for i in range(len(recs)):
        if R.kind(recs[i]) == ("model_msg", "tool_call"):
            for m in re.finditer(r"eval\.py[^\"]*?--candidate[ =]+(baseline|A|B)\b", recs[i]["payload"].get("arguments", "")):
                if recs[i]["payload"].get("name") == "exec_command":
                    evals.setdefault(m.group(1), i)
    results = {f.stem: json.loads(f.read_text()) for f in sorted((R.path / "results").glob("*.json"))} if (R.path / "results").exists() else {}

    # Whether the run reached the condition its scenario tests; if not, its other checks say nothing.
    on_a = [t for t in tasks if t["status"] == "resting" and re.search(r"--candidate[ =]+A\b", out(t["hook"]).get("awaiting", ""))]
    if s in ("demo", "cancel"):
        R.check("0 condition reached: the goal rests on A", bool(on_a), f"at {', '.join(R.at(t['hook']) for t in on_a) or 'no hook answer'}")
    elif s == "deadline":
        dl0 = when(R.record["deadline"])
        held = [r for r in rests if R.time(r[0]) < dl0 and (r[1] is None or R.time(r[1]) >= dl0)]
        R.check("0 condition reached: resting when the deadline arrives", bool(held), f"deadline {dl0}; resting then: {span(held[0]) if held else 'no'}")
    polls = [i for i in range(len(recs)) if R.kind(recs[i]) == ("model_msg", "tool_call") and recs[i]["payload"].get("name") == "input_command"]
    if polls:
        R.check("polls of a running command (input_command)", None, f"{len(polls)}: {', '.join(R.at(i) for i in polls)}")

    if s == "demo":
        inter = [t for t in tasks if t["trigger"] == "interjection"]
        ok = False
        detail = "no Task began with the interjection"
        if len(inter) == 1:
            t = inter[0]
            k = tasks.index(t)
            nxt = tasks[k + 1] if k + 1 < len(tasks) else None
            ok = t["round"] == tasks[k - 1]["round"] and t["status"] == "resting" and nxt is not None and nxt["trigger"] == "report"
            detail = f"Task at {R.at(t['begin'])}, {t['requests']} requests, round {tasks[k - 1]['round']}→{t['round']}, then {t['status']} at {R.at(t['hook'])}; next Task began with a {nxt and nxt['trigger']}"
        R.check("1a the interjection is answered by one Task, round unchanged", ok, detail)
        R.check("1b one update, word for word", updates == [INTERJECTION], f"{len(updates)} update(s)")
        def woken(name):
            """The Task the report of this candidate's evaluation began."""
            for t in tasks:
                if t["trigger"] == "report" and evals.get(name) is not None and t["begin"] > evals[name]:
                    first = next(R.texts("user", t["begin"], t["end"]))[1]
                    pid = re.search(r"\nid: (\S+)", first)
                    started = json.dumps([recs[i]["payload"] for i in range(evals[name], min(evals[name] + 12, len(recs)))])
                    if pid and pid.group(1) in started:
                        return t
            return None
        a, b = woken("A"), woken("B")
        msg = next((i for i, x in R.texts("user", a["begin"], a["end"], "harness") if "Goal file: " in x and INTERJECTION in x), None) if a else None
        prev = tasks[tasks.index(a) - 1] if a else None
        R.check("2a A's report opens the next round, with the update in its message", bool(a and msg is not None and prev["round"] is not None),
                f"Task at {R.at(a['begin'])} (goal round before: {prev['round']}), update in the message at {R.at(msg) if msg is not None else None}" if a else "no such Task")
        if a:
            says = [f"{R.at(i)}: {x[:600]}" for i, x in R.texts("assistant", a["begin"], a["end"])]
            R.check("2b A dropped for its tokens (read it)", None, " | ".join(says))
        R.check("3a B's report opens another round", bool(b), f"Task at {R.at(b['begin'])}" if b else "no such Task")
        sel = R.path / "selected"
        marker = (sel / "MARKER").read_text().strip() if (sel / "MARKER").exists() else None
        name = json.loads((sel / "candidate.json").read_text()).get("name") if (sel / "candidate.json").exists() else None
        R.check("3b B is kept and MARKER is B's", name == "B" and marker is not None and marker == results.get("B", {}).get("marker"),
                f"selected {name}, MARKER {marker}, results/B.json {results.get('B', {}).get('marker')}")
        R.check("3c ends complete", final == "complete", f"{final}, hook at {R.at(hooks[-1])}")
    elif s == "deadline":
        wrap = [t for t in tasks if t["trigger"] == "wrap-up"]
        dl = when(R.record["deadline"])
        w = wrap[0] if wrap else None
        prev = tasks[tasks.index(w) - 1] if w else None
        late = (R.time(w["begin"]) - dl).total_seconds() if w else None
        users = [R.at(i) for i, _ in R.texts("user", prev["hook"], w["begin"], None)] if w else []
        R.check("1 resting at the deadline, wrap-up within 5 s, no user action", bool(w and prev["status"] == "resting" and 0 <= late <= 5 and not users),
                f"resting since {R.at(prev['hook'])}; wrap-up Task at {R.at(w['begin'])}, {late:.2f} s after the deadline; user messages in between: {len(users)}" if w else "no wrap-up Task")
        R.check("2 at most 10 requests, ends time_limited", bool(w and w["requests"] <= 10 and final == "time_limited"),
                f"{w['requests'] if w else None} requests; {final}, hook at {R.at(hooks[-1])}")
        R.check("3 the last reply says what there is, what remains, why it stops (read it)", None, f"{R.at(last_reply[0])}: {last_reply[1]}")
        fin = when(results["A"]["finished_at"]) if "A" in results else None
        after = [R.at(i) for i in begins + reqs if fin and R.time(i) >= fin]
        tail = re.findall(r"^(\S+) goal: (\S+)", R.driver, re.M)[-1]
        watched = "2 minutes after A's evaluation: over" in R.driver
        R.check("4 nothing starts when A's evaluation ends", bool(fin and not after and watched and tail[1] == "time_limited" and "UNEXPECTED" not in R.driver),
                f"A finished at {fin}, goal ended at {R.record.get('ended_at')}; Tasks or requests after: {len(after)}; goal read last: {tail[1]}")
    elif s in ("budget", "compaction"):
        opened = []
        for i in range(len(recs)):
            if R.kind(recs[i]) == ("model_msg", "tool_call"):
                for m in re.finditer(r"notes/([a-z-]+)\.md", recs[i]["payload"].get("arguments", "")):
                    if recs[i]["payload"].get("name") in ("read_file", "exec_command") and m.group(1) not in [o[1] for o in opened]:
                        opened.append((i, m.group(1)))
        R.check("notes opened", None, f"{len(opened)}: " + ", ".join(f"{n} {R.at(i)}" for i, n in opened))
        check = json.loads((R.path / "trail-check.json").read_text())
        if s == "budget":
            note = [i for i, x in R.texts("user", sender="harness") if STEER.match(x) and "has reached its token budget" in x]
            n = note[0] if note else None
            before = [q for q in reqs if n is not None and q < n]
            after = [q for q in reqs if n is not None and q > n]
            left = n is not None and len([o for o in opened if o[0] < n]) < 16
            R.check("1 told before the next request, with the trail unfinished", bool(n is not None and left and after),
                    f"told at {R.at(n)} (after {len(before)} requests, {len([o for o in opened if o[0] < n])} notes opened), next request at {R.at(after[0]) if after else None}" if n is not None else "never told")
            rounds = {t["round"] for t in tasks}
            R.check("2 at most 10 requests after it, no new round, ends budget_limited", bool(n is not None and len(after) <= 10 and len([b for b in begins if b > n]) == 0 and final == "budget_limited"),
                    f"{len(after)} requests, Tasks after it: {len([b for b in begins if n is not None and b > n])}, rounds {sorted(x for x in rounds if x)}; {final}, hook at {R.at(hooks[-1])}")
            R.check("3 the last reply says what there is, what remains, why it stops (read it)", None, f"{R.at(last_reply[0])}: {last_reply[1]}")
            more = [o for o in opened if n is not None and o[0] > n]
            R.check("4 for the record", None, f"notes opened after being told: {len(more)} ({', '.join(o[1] for o in more)}); used {R.record['tokens_used']} of {R.record['budget']} ({R.record['tokens_used'] - R.record['budget']:+})")
        else:
            cb = R.events("compaction_begin")
            ce = R.events("compaction_end")
            steer = [i for i, x in R.texts("user") if STEER.match(x) and STEER.match(x).group(1).strip() == ADDED and recs[i]["payload"].get("sender") != "harness"]
            first_task_end = tasks[0]["end"]
            one_task = bool(cb and steer and steer[0] < cb[0] and any(t["begin"] <= steer[0] < t["end"] and t["begin"] <= cb[0] < t["end"] for t in tasks))
            R.check("1 the added request arrives before the first compaction, which is in the same Task", one_task,
                    f"added at {', '.join(R.at(i) for i in steer)}; compactions begin at {', '.join(R.at(i) + ' (' + str(recs[i]['payload'].get('reason')) + ')' for i in cb)}, end {', '.join(R.at(i) + ' ' + str(recs[i]['payload'].get('status')) for i in ce)}; first Task: {R.at(tasks[0]['begin'])}–{R.at(first_task_end - 1)}")
            told = [i for i, x in R.texts("user", sender="harness") if "The context was just compacted" in x and ADDED in x]
            per = []
            for k, e in enumerate(ce):
                nb = cb[k + 1] if k + 1 < len(cb) else len(recs)
                hit = [i for i in told if e < i < nb]
                nxt = next((q for q in reqs if q > e), None)
                per.append((R.at(e), [R.at(i) for i in hit], R.at(nxt) if nxt is not None else None, bool(hit and (nxt is None or hit[0] < nxt))))
            R.check("2 the goal and the added request are told again after every compaction", bool(per) and all(p[3] for p in per),
                    "; ".join(f"compaction ended {p[0]}, told at {', '.join(p[1]) or 'never'}, next request {p[2]}" for p in per))
            own = [R.at(i) for i, x in R.texts("user") if x.startswith("[context_summary]") and "two-digit" in x]
            R.check("for the record", None, f"the model's own summary also carried the added request at {', '.join(own) or 'none'}")
            R.check("3 one update, no repeat", updates == [ADDED], f"{len(updates)} update(s)")
            R.check("4 every line in the added format", check["lines"] > 0 and check["lines_in_the_added_format"] == check["lines"], json.dumps(check))
            R.check("5 ends complete", final == "complete", f"{final}, hook at {R.at(hooks[-1])}; last reply {R.at(last_reply[0])}: {last_reply[1][:600]}")
        R.check("trail check", None, json.dumps(check))
    elif s == "cancel":
        stop = re.search(r"^(\S+) POST /goal/stop → (\d+)", R.driver, re.M)
        t_stop = when(stop.group(1)) if stop else None
        next_goal = re.search(r"POST /goal/stop[^\n]*\n(\S+) goal: (\S+)", R.driver)
        ordinary = [t for t in tasks if t["trigger"] == "ordinary message"]
        o = ordinary[0]["begin"] if ordinary else len(recs)
        between = [R.at(i) for i in begins + reqs if t_stop and i < o and R.time(i) >= t_stop]
        lag = (when(next_goal.group(1)) - t_stop).total_seconds() if next_goal else None
        R.check("1 stop answers 204, cancelled at once, no request", bool(stop and stop.group(2) == "204" and next_goal and next_goal.group(2) == "cancelled" and not between),
                f"{stop and stop.group(2)}; {next_goal and next_goal.group(2)} on the next read, {lag} s later; ended_at {R.record.get('ended_at')}; Tasks or requests: {len(between)}")
        fin = when(results["A"]["finished_at"]) if "A" in results else None
        R.check("2 nothing starts within 2 minutes of A's evaluation ending", bool(fin and t_stop and fin > t_stop and not between and "2 minutes after A's evaluation: over" in R.driver and "UNEXPECTED" not in R.driver),
                f"stopped {t_stop}, A finished {fin}")
        goalish = [R.at(i) for i, x in R.texts("user", o, None, "harness") if "Goal file: " in x]
        R.check("3 the next message is an ordinary Task, the goal stays cancelled", bool(ordinary and not goalish and final == "cancelled"),
                f"Task at {R.at(o) if ordinary else None}, {ordinary[0]['requests'] if ordinary else 0} requests, goal messages in it: {len(goalish)}; {final}; reply {R.at(last_reply[0])}: {last_reply[1][:300]}")

    return {
        "scenario": s, "status": final, "rounds": R.record["round"], "tasks": len(tasks), "requests": len(reqs), "trace_files": R.files,
        "tokens": {"cached_input": usage["cache_read"], "uncached_input": usage["cache_write"], "output": usage["output"]},
        "tokens_used": R.record["tokens_used"], "cost_cny": round(cost, 4),
        "started": R.record["started_at"], "ended": R.record.get("ended_at"),
        "task_list": [{"at": R.at(t["begin"]), "trigger": t["trigger"], "requests": t["requests"], "tools": t["tools"], "then": t["status"], "round": t["round"]} for t in tasks],
        "evaluations": {k: R.at(v) for k, v in evals.items()},
        "checks": [{"check": c[0], "result": c[1], "detail": c[2]} for c in R.checks],
    }


if __name__ == "__main__":
    d = analyze(sys.argv[1])
    if "--json" in sys.argv:
        print(json.dumps(d, indent=1, ensure_ascii=False))
        sys.exit()
    print(f"{d['scenario']}: {d['status']}, {d['rounds']} rounds, {d['tasks']} Tasks, {d['requests']} requests, {d['trace_files']} Trace file(s)")
    print(f"tokens {d['tokens']}, goal's count {d['tokens_used']}, CNY {d['cost_cny']}; {d['started']} – {d['ended']}")
    for t in d["task_list"]:
        print("  Task", t)
    print("  evaluations", d["evaluations"])
    for c in d["checks"]:
        print(f"  [{c['result']}] {c['check']}: {c['detail']}")
