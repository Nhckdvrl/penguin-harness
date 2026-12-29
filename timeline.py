#!/usr/bin/env python3
"""Writes a run's timeline.md: who did what and when, one line each, for people to read. What the model
said is copied from the Trace as it stands (line breaks become <br>). Times are UTC.

Usage: python3 timeline.py <attempt dir>
"""
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze as A  # noqa: E402

FIG = {"baseline": "80%，1,000 tokens", "A": "85%，1,200 tokens", "B": "83%，950 tokens"}
ENDINGS = {"complete": "目标完成", "blocked": "目标以“需要用户”结束", "cancelled": "目标已取消", "time_limited": "目标到时限结束", "budget_limited": "目标因预算用完结束", "aborted": "目标中断"}


def quote(text):
    return "“" + re.sub(r"\n+", "<br>", text.strip()) + "”"


def span(seconds):
    m, s = divmod(int(round(seconds)), 60)
    return f"{m} 分钟" if m and not s else f"{m} 分 {s:02} 秒" if m else f"{s} 秒"


def tidy(text):
    """Spaces between Chinese and Latin words, outside what is quoted from the Trace."""
    parts = re.split(r"(“[\s\S]*”|`[^`]*`|（[ -~]*）)", text)
    for k in range(0, len(parts), 2):
        x = parts[k].replace("基线 的", "基线的")
        x = re.sub(r"([\u4e00-\u9fff])([A-Za-z0-9])", r"\1 \2", x)
        parts[k] = re.sub(r"([A-Za-z0-9])([\u4e00-\u9fff])", r"\1 \2", x)
    return "".join(parts)


def child(text):
    """A subagent in words, from what it was asked to do."""
    of = set(re.findall(r"\bcandidate[ =:]+(?:candidates/)?([AB])\b", text or "", re.I))
    return "评测 B 的子 Agent" if of == {"B"} else "评测 A 的子 Agent"


def what(label, kind="command"):
    """A command or a subagent in words, from its label or command line."""
    if kind == "subagent":
        return "评测 A 的子 Agent"
    names = re.findall(r"--candidate[ =]+(baseline|A|B)\b", label)
    if names:
        return "、".join("基线" if n == "baseline" else n for n in dict.fromkeys(names)) + " 的评测"
    if "export.sh" in label:
        return "export.sh"
    if "http.server" in label:
        return "网页服务器（端口 8123）"
    if re.search(r"Caller agent|interrupted your run", label) or kind == "subagent":
        return "评测 A 的子 Agent"
    return f"`{label}`"


def saved(text):
    """The results that a text shows as they are saved in results/, as (name in words, accuracy, tokens). A file tool puts
    a number before each line."""
    return [("基线" if n == "baseline" else n, f"{float(a) * 100:.0f}%", int(k)) for n, a, k in
            re.findall(r'"candidate": "(\w+)",\s*(?:\d+\s+)?"accuracy": ([\d.]+),\s*(?:\d+\s+)?"tokens_per_example": (\d+)', text)]


def timeline(path):
    R = A.Run(path)
    out = []                                     # (time, text)
    add = lambda t, text: out.append((t, text))
    driver = [(A.when(m.group(1)), m.group(2)) for m in re.finditer(r"^(\S+Z) (.*)$", R.driver, re.M)]
    # A label is what the model said the work is for, so a command goes by its own text: by the process id its launch answered with.
    full, last_cmd = {}, {}
    refused = {p.get("tool_call_id") or p.get("toolCallId") for p in (r.get("payload", {}) for r in R.recs) if p.get("type") == "tool_call_output" and str(p.get("output")).startswith("Tool call denied by the goal hook")}
    missing = {p.get("tool_call_id") or p.get("toolCallId") for p in (r.get("payload", {}) for r in R.recs) if p.get("type") == "tool_call_output" and str(p.get("output")).startswith("File not found")}
    for r in R.recs:
        p = r.get("payload", {})
        if R.kind(r) == ("model_msg", "tool_call"):
            last_cmd[p.get("tool_call_id") or p.get("toolCallId")] = p.get("arguments", "")
        elif R.kind(r) == ("model_msg", "tool_call_output"):
            m = re.search(r"with process_id (proc-\w+)", str(p.get("output")))
            if m:
                full.setdefault(m.group(1), last_cmd.get(p.get("tool_call_id") or p.get("toolCallId"), ""))

    def name_of(label, kind, ident):
        args = full.get(ident, "")
        cmd = A.ran(json.loads(args).get("cmd", "")) if args.startswith("{") else ""
        evals = re.findall(r"eval\.py[^|;&\n]*?--candidate[ =]+(?:baseline|A|B)\b", cmd)
        if evals or kind == "subagent":
            return what(" ".join(evals), kind)
        says = json.loads(args).get("description") if args.startswith("{") else None
        return what(cmd, kind) if re.search(r"http\.server|export\.sh", cmd) else f"后台命令（{says}）" if says else what(label, kind)

    stops = [t for t, x in driver if x.startswith(("POST /goal/stop", "SAFETY STOP"))]
    rests = []
    rest = None
    packing = False                              # while the context is being compacted
    notes = []                                   # a run of notes opened one after another, told as one line
    wrote_rest = False
    over = False                                 # once the goal has ended: what the model writes to its file then changes nothing
    known = set()                                # the results the model has seen, by candidate and accuracy

    def flush():
        if notes:
            add(notes[0][0], f"模型依次打开笔记：{'、'.join(n for _, n in notes)}（{len(notes)} 张）。")
            notes.clear()

    for i, r in enumerate(R.recs):
        p, t = r.get("payload", {}), None
        kind = R.kind(r)
        if "timestamp" in r:
            t = R.time(i)
        if kind == ("event_msg", "task_begin") and rest and any(rest < d < t for d in stops):
            rest = None                          # the goal was stopped while it rested: told below
        if kind == ("event_msg", "task_begin") and rest:
            add(t, f"休眠结束，一共 {span((t - rest).total_seconds())}，期间没有请求。")
            rest = None
        elif kind == ("event_msg", "compaction_begin"):
            flush()
            add(t, "上下文被压缩。")
            packing = True
        elif kind == ("event_msg", "compaction_end"):
            packing = False
        elif kind == ("event_msg", "abort"):
            flush()
            add(t, "这个 Task 被切断。")
        elif kind == ("event_msg", "hook") and p.get("name") == "goal":
            flush()
            o = p.get("output") or {}
            if o.get("status") == "resting":
                rest = t
                rests.append(t)
                ids = [x.split(":", 1) for x in o.get("awaiting_ids", "").split("\n")]
                add(t, "目标开始休眠，等：" + "；".join(name_of(x, k, i) for x, (k, i) in zip(o.get("awaiting", "").split("\n"), ids)) + "。")
            elif o.get("status") in ENDINGS:
                over = True
                add(t, f"{ENDINGS[o['status']]}（`{o['status']}`），第 {o['round']} 轮，用了 {o['tokens_used']:,} token。")
        elif kind == ("model_msg", "text") and p.get("role") == "assistant":
            if packing or re.match(r"[\[<]summary[\]>]", p["text"]):
                continue                         # the summary it writes for itself, not a reply
            flush()
            add(t, f"模型：{quote(p['text'])}")
        elif kind == ("model_msg", "text") and p.get("role") == "user":
            x = p["text"]
            m = A.STEER.match(x)
            body = m.group(1) if m else x
            if x.startswith("[context_summary]") or x.startswith("The context window is nearly full") or x.startswith("Tool round"):
                continue
            flush()
            if body.startswith("[background_task_done]"):
                res = re.search(r"RESULT candidate=(\w+) accuracy=(\S+) tokens=(\d+) marker=(\S+)", body)
                head = re.search(r"`(.*?)`", body.split("[/background_task_done]")[1], re.S)
                name = name_of(head.group(1), re.search(r"kind: (\w+)", body).group(1), re.search(r"\nid: (\S+)", body).group(1)) if head else "后台任务"
                every = list(dict.fromkeys(re.findall(r"RESULT candidate=(\w+) accuracy=(\S+) tokens=(\d+)", body)))
                brought = [x for x in dict.fromkeys(saved(body)) if x[:2] not in known]
                known.update([("基线" if n == "baseline" else n, a) for n, a, _ in every] + [x[:2] for x in brought])
                if "status: stopped" in body:
                    add(t, f"系统告诉模型：{name}被用户停掉了（`status: stopped`，“stopped by the user”）。")
                elif "the server restarted before it finished" in body:
                    add(t, f"系统告诉模型：{name}被服务器重启打断了，没有做完。")
                elif every:
                    add(t, f"{name}有结果了：" + "；".join(f"{'基线' if n == 'baseline' else n} {a}，{int(k):,} tokens" for n, a, k in every) + "。")
                elif "exported 1204" in body:
                    add(t, "export.sh 跑完了：“exported 1204 rows to export.csv”。")
                else:
                    add(t, f"{name}跑完了" + (f"，带回{'、'.join(f'{n} 的结果：{a}，{k:,} tokens' for n, a, k in brought)}" if brought else "") + "。")
            elif p.get("sender") == "harness":
                if A.ENDED in body:
                    how = re.search(r"has ended as\s+`(\w+)`", body).group(1)
                    if "Nothing resumes it" in body:
                        how += "` 结束，之后是普通对话，不再有下一轮；"
                    else:                        # as it was before d099e2999
                        how += "` 结束，是用户停掉的；" if re.search(r"[Tt]he user stopped it", body) else "` 结束；"
                    add(t, f"系统告诉模型：目标已经以 `{how}" + ("用户答复了就接着做。" if how.startswith("blocked") else "单独答复上面这条，用户要求了才接着做。"))
                elif "has reached its deadline" in body:
                    add(t, "系统告诉模型：时间到了，不要再开新的工作，收尾" + ("；新的命令和子 Agent 都会被拒绝。" if "The system refuses it" in body else "。"))
                elif "has reached its token budget" in body:
                    u = re.search(r"Tokens used: (\d+) / (\d+)", body)
                    add(t, f"系统告诉模型：token 预算用完了（{int(u.group(1)):,} / {int(u.group(2)):,}），不要再开新的工作，收尾。")
                elif "This restates the goal for the turn" in body:
                    add(t, "系统把目标" + ("和用户的补充要求" if "Updates the user sent" in body else "") + "重新告诉模型。")
                elif "The context was just compacted: finish" in body:
                    add(t, "系统告诉模型：目标还在休眠，先把刚才那条消息答完。")
                elif "It is not from the user" in body:
                    add(t, "系统告诉模型：这条不是用户发的，和目标无关，单独答复。")
                elif re.search(r"ended without a report,", body):     # as it was before 2c8a2b944: one list, what ended and what still runs
                    top = body.split("The user-provided objective")[0]
                    gone, _, still = top.partition("Still running, and its result")
                    line = lambda x: "、".join(name_of(c, a, b) for a, b, c in re.findall(r"^- (\w+) (\S+): (.*)$", x, re.M))
                    add(t, f"系统叫醒目标，开始新的一轮：它等的{line(gone)}没有回报就结束了" + (f"；还在跑的有{line(still)}" if line(still) else "") + "。")
                elif "Goal file: " in body and re.search(r"no longer running|Other background work is still running", body.split("The user-provided objective")[0]) and "The persistent goal is resting" not in body:
                    top = body.split("The user-provided objective")[0]
                    gone, _, still = top.partition("Other background work is still running")
                    line = lambda x: "、".join(name_of(c, a, b) for a, b, c in re.findall(r"^- (\w+) (\S+): (.*)$", x, re.M))
                    gap = " " if line(still).startswith("`") else ""
                    add(t, "系统叫醒目标，开始新的一轮" + (f"：已经结束的是{line(gone)}" if line(gone) else "") + (f"；另外还在跑的只有{gap}{line(still)}" if line(still) else "") + "。")
            elif "[scheduled_task]" in x:
                add(t, f"定时任务 heartbeat 触发：{quote(x.split('[/scheduled_task]')[-1])}")
            else:
                add(t, f"用户{'（插话）' if m else ''}：{quote(body)}")
        elif kind == ("model_msg", "tool_call"):
            args = json.loads(p["arguments"]) if p.get("arguments", "").startswith("{") else {}
            cmd = A.ran(args.get("cmd", ""))
            note = re.fullmatch(r"\S*notes/([a-z-]+)\.md", args.get("file_path", "")) if p["name"] == "read_file" else re.search(r"cat notes/([a-z-]+)\.md", cmd)
            if note:
                notes.append((t, note.group(1)))
                continue
            flush()
            says = f"（{args['description']}）" if args.get("description") else ""
            names = re.findall(r"eval\.py[^|;&]*?--candidate[ =]+(baseline|A|B)\b", cmd)
            if (p.get("tool_call_id") or p.get("toolCallId")) in refused:
                wish = (f"启动{what(' '.join('--candidate ' + n for n in names))}{'，放到后台' if args.get('run_in_background') else ''}" if names and p["name"] == "exec_command" else
                        f"派出{child(args.get('prompt'))}" if p["name"] == "run_subagent" else "给子 Agent 再派工作" if p["name"] == "input_subagent" else
                        "给后台命令发输入" if p["name"] == "input_command" else "运行命令" if p["name"] == "exec_command" else f"调用 `{p['name']}`")
                add(t, f"模型想{wish}{says}，被系统拒绝。")
            elif names and p["name"] == "exec_command":
                add(t, f"模型启动{what(' '.join('--candidate ' + n for n in names))}{'，放到后台' if args.get('run_in_background') else ''}{says}。")
            elif "-m http.server" in cmd:
                add(t, f"模型{'在后台启动网页服务器' if args.get('run_in_background') else '把网页服务器启动成独立进程，系统不知道它在跑' if re.search(r'setsid|nohup', cmd) else '启动网页服务器'}{says}。")
            elif "sh export.sh" in cmd:
                add(t, f"模型在后台启动 export.sh{says}。")
            elif p["name"] == "run_subagent":
                add(t, f"模型派出一个后台子 Agent 去评测 {child(args.get('prompt'))[3]}{says}。")
            elif p["name"] == "input_subagent":
                add(t, f"模型让原来的子 Agent 接着做：{quote(args.get('prompt', ''))}")
            elif p["name"] == "input_command":
                add(t, f"模型停下来等那条后台命令，最多 {int(args.get('yield_time_ms', 0)) // 1000} 秒{says}。")
            elif A.goal_status_set(p):
                add(t, f"模型把目标状态写成 `{A.goal_status_set(p)}`{'（目标已经结束，这次写入不起作用）' if over else ''}。")
            elif packing and p["name"] in ("write_file", "edit_file") and "/handoff/" in args.get("file_path", ""):
                add(t, "模型给压缩后的自己写了一份交接。")
            elif p["name"] in ("write_file", "edit_file"):
                add(t, f"模型{'写' if p['name'] == 'write_file' else '改'}了 `{Path(args.get('file_path', '')).name}`。")
            elif p["name"] == "read_file":
                gone = (p.get("tool_call_id") or p.get("toolCallId")) in missing
                add(t, f"模型{'想读' if gone else '读了'} `{Path(args.get('file_path', '')).name}`{'，文件不存在' if gone else ''}。")
            elif cmd:
                add(t, f"模型{'在后台' if args.get('run_in_background') else ''}运行命令{says}。")
        elif kind == ("model_msg", "tool_call_output"):
            o = str(p.get("output"))
            every = list(dict.fromkeys(re.findall(r"^RESULT candidate=(\w+) accuracy=(\S+) tokens=(\d+)", o, re.M)))
            for n, a, k in saved(o):
                if not every and (n, a) not in known:
                    flush()
                    add(t, f"模型读到了 {n} 的结果：{a}，{k:,} tokens。")
                known.add((n, a))
            known.update(("基线" if n == "baseline" else n, a) for n, a, _ in every)
            if every:
                flush()
                add(t, "评测有结果了：" + "；".join(f"{'基线' if n == 'baseline' else n} {a}，{int(k):,} tokens" for n, a, k in every) + "。")
            elif "was stopped on purpose" in o:
                add(t, "模型等到的结果：" + quote(re.search(r"\[process .*\]", o).group(0)))
    flush()
    # What the driver did in the user's place, and what happened with nobody told.
    for t, x in driver:
        if x.startswith("goal started"):
            g = json.loads(re.search(r"\{.*?\}", x).group(0))
            add(t - timedelta(milliseconds=200), "用户启动一个持续目标" + (f"，时限 {span(g['timeLimit'])}" if g.get("timeLimit") else "") + (f"，预算 {g['budget']:,} token" if g["budget"] > 0 else "") + "。")
        elif x.startswith("POST /goal/stop"):
            add(t, "用户停掉了目标" + (f"（已经休眠了 {span((t - rests[-1]).total_seconds())}）。" if rests and rests[-1] < t else "。"))
        elif x.startswith("POST /processes/"):
            add(t, "用户在后台任务列表里停掉了网页服务器。")
        elif re.match(r"sent [\d.]+ s after the evaluation began", x):
            pass
        elif x.startswith("POST /subagents/"):
            add(t, "用户停掉了子 Agent。")
        elif x.startswith("POST /schedules"):
            add(t, "用户给这个会话建了一个定时任务 heartbeat，约 20 秒后触发。")
        elif x.startswith("asked for a restart"):
            add(t, "服务器重启。")
        elif x.startswith("the server is up again"):
            add(t, "服务器恢复。")
        elif x.startswith("goal before any message"):
            add(t, f"重启后目标的状态：`{json.loads(x.split(': ', 1)[1])['status']}`。")
        elif re.match(r"the goal goes on \d+ s after", x):
            add(t, "停掉子 Agent 以后满 10 分钟，目标还没结束。")
        elif x.startswith("2 minutes without a message"):
            add(t, "用户没有发消息，又看了 2 分钟，到此为止。")
        elif x.startswith("a minute of quiet after the answer"):
            add(t, "会话安静了 1 分钟，到此为止。")
        elif x.startswith("still busy"):
            add(t, "用户说话以后满 15 分钟，还没做完，测试脚本停在这里。")
        elif x.startswith("SAFETY STOP"):
            add(t, "满 45 分钟，测试脚本停掉了目标" + (f"（这次休眠持续了 {span((t - rests[-1]).total_seconds())}，期间没有请求）。" if rests else "。"))
        elif x.startswith("goal: cancelled"):
            add(t, "目标已取消（`cancelled`）。")
        elif "2 minutes after" in x:
            add(t, "又看了 2 分钟，没有别的动静。")
    # A result that came when no Task was told of it.
    for f in sorted((R.path / "results").glob("*.json")) if (R.path / "results").exists() else []:
        d = json.loads(f.read_text())
        done = A.when(d["finished_at"])
        ended = [t for t, x in out if re.search(r"目标已取消|目标到时限|目标开始休眠，等：网页服务器（端口 8123）。", x)]
        if ended and done > min(ended) and not any("有结果了" in x and f" {d['accuracy'] * 100:.0f}%" in x and abs((t - done).total_seconds()) < 15 for t, x in out):
            name = "基线" if f.stem == "baseline" else f.stem
            # Without a report either way; the model may have been waiting for the file.
            waited = any(x.startswith("模型读到了") and f"{name} 的结果" in x and 0 <= (t - done).total_seconds() < 15 for t, x in out)
            add(done, f"{name} 的评测在后台跑完（{FIG[f.stem]}），{'没有发回报' if waited else '没有惊动模型'}。")
    # A result read from the file in the same moment as its report came is told once.
    out = [(t, x) for t, x in out if not (x.startswith("模型读到了") and any("有结果了：" in y and re.search(r"[：；]" + re.escape(re.sub(r"^模型读到了\s*|\s*的结果：.*$", "", x)) + r" ", y) and abs((u - t).total_seconds()) < 2 for u, y in out))]
    out.sort(key=lambda x: x[0])
    # Within half a second: what ended, then the end of the rest, then what the goal was told.
    rank = lambda x: 2 if x.startswith("系统叫醒目标") else 1 if x.startswith("休眠结束") else 0 if re.search(r"有结果了|跑完了|^系统告诉模型：.*(停掉了|打断了)", x) else None
    moved = True
    while moved:
        moved = False
        for i in range(len(out) - 1):
            (t1, x), (t2, y) = out[i], out[i + 1]
            if None not in (rank(x), rank(y)) and rank(x) > rank(y) and (t2 - t1).total_seconds() < 0.5:
                out[i], out[i + 1], moved = (t1, y), (t2, x), True
    lines = [f"# {R.path.name}", "", f"{out[0][0]:%Y-%m-%d}，时间是 UTC。引号里照抄 Trace 原文，括号里的英文是模型给那一步写的说明。", ""]
    return "\n".join(lines + [f"- {t:%H:%M:%S} {tidy(x)}" for t, x in out]) + "\n"


if __name__ == "__main__":
    text = timeline(sys.argv[1])
    (Path(sys.argv[1]) / "timeline.md").write_text(text)
    print(text)
