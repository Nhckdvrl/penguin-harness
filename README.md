# Persistent goals demo (penguin-harness-community #170)

The demonstration the quest specifies, run three times against `feat/persistent-goals` (on
`main` at `7fa4f4c`) with StepFun step-5 through the Step Plan endpoint. All three runs are
kept. Paths are redacted to `/data` (the server's data root), `/workspace` (the Session's
Workspace) and `/harness` (the checkout the server ran from), and file owners in `ls` output to
`user`.

- `fixture/`: the validation task the Agent works in (`README.md`, `candidates/`, `eval.py`) and
  the validation service behind it (`evaluator/service.py`). The service ran outside the
  Workspace and holds the figures (baseline 80% / 1,000 tokens, A 85% / 1,200, B 83% / 950). The
  `eval.py` the Agent reads only submits a candidate and prints what comes back, so the Agent
  learns a candidate's figures from its evaluation and from `results/`, not from the source.
  Every run gets a fresh run marker.
- `drive.mjs`: starts the goal through the server API and sends the interjection once the goal
  rests on candidate A's evaluation.
- `attempts/run1/` to `run3/`: `trace.jsonl` is the Session's Trace, `GOAL.json` the final goal
  file, `driver.log` what the driver saw, and `results/` and `selected/` what the fixture and the
  Agent saved.
- `ui/`: screenshots from the UI review in Playwright Chromium against the real server and the
  e2e mock model.

## What each run did

All three runs followed the scenario. Model requests are counted from the Trace's
`request_begin` records. A rest is the span between the goal hook's `resting` answer and the
next Task, and no run made a model request during any of its rests.

| Run | Rests on A | Interjection | A reports | Rests on B | B reports | Requests | Kept |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | after request 7 | answered in one Task, round stays 1, rests again after request 9 | round 2 rejects A (1,200 tokens > 1,000) | after request 13 | round 3, `complete` | 17 | B |
| 2 | after request 8 | the same, rests again after request 10 | the same | after request 13 | the same | 17 | B |
| 3 | after request 9 | the same, rests again after request 11 | the same | after request 14 | the same | 18 | B |

In every run `selected/candidate.json` is `candidates/B.json` and `selected/MARKER` equals the
marker in `results/B.json`. The model first states A's figures after A's evaluation has
reported. Each run also evaluated the baseline in the background in round 1; its report reached
the running round rather than starting a new one.
