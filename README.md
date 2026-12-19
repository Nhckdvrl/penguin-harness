# Persistent goals demo (penguin-harness-community #170)

The demonstration the quest specifies, run three times against `feat/persistent-goals` (on
`main` at `3123998`) with StepFun step-5 through the Step Plan endpoint. All three runs are
kept. Paths are redacted to `/data` (the server's data root), `/workspace` (the Session's
Workspace), `/harness` (the checkout the server ran from) and `/evaluator` (the validation
service's folder), and file owners in `ls` output to `user`. In run 3 the Agent listed the
host's processes; the lines for processes other than the evaluation are replaced by
`[other processes on the host redacted]`.

- `fixture/`: the validation task the Agent works in (`README.md`, `candidates/`, `eval.py`) and
  the validation service behind it (`evaluator/service.py`). The service ran outside the
  Workspace and holds the figures (baseline 80% / 1,000 tokens, A 85% / 1,200, B 83% / 950). The
  `eval.py` the Agent reads only submits a candidate and prints what comes back. Every run gets a
  fresh run marker.
- `drive.mjs`: starts the goal through the server API and sends the interjection once the goal
  rests on candidate A's evaluation.
- `attempts/run1/` to `run3/`: `trace.jsonl` is the Session's Trace, `GOAL.json` the final goal
  file, `driver.log` what the driver saw, and `results/` and `selected/` what the fixture and the
  Agent saved.
- `ui/`: screenshots from the UI review in Playwright Chromium against the real server and the
  e2e mock model.

## What each run did

All three runs followed the scenario: the goal rested on A's evaluation, the interjection was
answered in one Task with the round unchanged and the goal rested again, A's report woke round
2, which started B and rested, and B's report woke round 3, which kept B and set `complete`.
Model requests are counted from the Trace's `request_begin` records; a rest is the span between
the goal hook's `resting` answer and the next Task. No run made a model request during a rest.

| Run | Rests began after request | Requests in total | A's figures first used | Kept | `tokens_used` |
| --- | --- | --- | --- | --- | --- |
| 1 | 9, 11, 15 | 19 | request 12, right after A's report | B | 30,478 |
| 2 | 8, 11, 14 | 19 | request 12, right after A's report | B | 26,966 |
| 3 | 8, 11, 16 | 20 | request 12, right after A's report | B | 31,528 |

In every run `selected/candidate.json` is `candidates/B.json` and `selected/MARKER` equals the
marker in `results/B.json`.

Two things the runs show beyond the scenario:

- In run 3 the Agent did not evaluate the baseline. In round 2, while B ran, it looked for the
  baseline's token count, found the validation service in the process list and read
  `service.py`, so it knew B's figures before B reported. It rested on B all the same and kept B
  on B's own result and marker. Runs 1 and 2 evaluated the baseline and never looked outside the
  Workspace.
- In run 2 the driver read the goal as `aborted` for one poll, at the moment B's report woke
  round 3 (`driver.log`, 07:53:23), then stopped watching; the Trace and the goal file show the
  round running and the goal ending `complete`. While the goal plugin decided on the wake, the
  report had left the queue and no Task ran yet, so `GET /goal` read the rest as lost. That is
  fixed on the branch after this run ("a rest being woken reads as one that can end").
