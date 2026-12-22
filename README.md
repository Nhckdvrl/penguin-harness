# Persistent goals demo (penguin-harness-community #170)

The demonstration the quest specifies, run three times against `feat/persistent-goals` at
`0eb4c73` (the first version of the pull request, on `main` at `3123998`, code unchanged for the
runs) with StepFun step-5 through the Step Plan endpoint. All three runs are kept. They have not
been repeated on the later commits of the pull request.

## How the runs were isolated

Each run used three containers on a network of its own (`run.sh`):

- `validation`: the validation service (`evaluator/service.py`), the only place the
  figures exist (baseline 80% / 1,000 tokens, A 85% / 1,200, B 83% / 950).
- `app`: the PenguinHarness server and the Agent, as user `node`. The checkout is mounted
  read-only at `/harness`, the run's data root at `/data` and the Session's Workspace at
  `/workspace`. The container has no Docker socket and no key file, and the service's file and
  process are not in it. The Agent reaches the service only through `eval.py`'s HTTP request.
- the driver (`drive.mjs`), the only container that reads the StepFun key; it sends the model
  settings to the server's API.

Before each goal started, `run.sh` recorded what the Agent's user sees in its container
(`attempts/run<n>/isolation.txt`): the processes (only the server), the names of the
environment variables, the mounts, and a search of the whole file system for the service's code.
That search found nothing, while the same search for a string in `eval.py` found
`/workspace/eval.py`.

The Workspace holds `fixture/README.md`, `fixture/candidates/` and `fixture/eval.py`. They are the
previous fixture with one change: `eval.py` reaches the service at `validation:18960` instead of
`127.0.0.1:18960`, and the README no longer says "on this machine".

The three runs ran at the same time, 90 seconds apart, each with its own service.

## Reproducing a run

`run.sh` needs Docker and this layout under `$HOME/work-170`:

- `ph/`: a checkout of `feat/persistent-goals`, built with `pnpm install` and `pnpm build`.
- `demo/fixture/`, `demo/evaluator/` and `demo/drive.mjs`: copies of this branch's `fixture/`,
  `evaluator/` and `drive.mjs`. Keep `evaluator/` beside `fixture/`, not inside it: `fixture/`
  becomes the Workspace, and the service's code must stay out of it.

The StepFun key is read from `~/.config/stepfun.env`, from a line `STEPFUN_API_KEY=...`. Only the
driver's container mounts that file.

`bash run.sh 1` runs the demonstration once and leaves it under `demo/runs/run1/`: the driver's
log and `isolation.txt` in `out/`, the Workspace in `ws/` and the data root in `data/`.
`SMOKE=1 bash run.sh 1` sets the containers up, writes `isolation.txt` and runs one baseline
evaluation without starting a goal. `python3 collect.py demo/runs/run1 attempts/run1` copies a
finished run into an attempt folder and checks it.

## Files

- `fixture/`: what the Workspace holds. `evaluator/`: the validation service, kept outside it.
- `run.sh`: one run, from fresh copies of the fixture and an empty data root.
- `drive.mjs`: starts the goal through the server API and sends the interjection once the goal
  rests on candidate A's evaluation. It is unchanged from the earlier rounds.
- `collect.py`: copies a finished run into `attempts/`, replaces container addresses with
  `<container-ip>`, then checks that no file holds the key, the host's user or host name, a home
  path or a line that is not JSON.
- `analyze.py`: reads an attempt and prints the counts in the table below. To run it, copy
  `fixture/candidates/` into the attempt folder first.
- `attempts/run1/` to `run3/`: `trace.jsonl` is the Session's Trace, `GOAL.json` the final goal
  file, `driver.log` what the driver saw, `isolation.txt` the check above, and `results/` and
  `selected/` what the fixture and the Agent saved.
- `ui/`: screenshots from the UI review in Playwright Chromium against the real server and the
  e2e mock model. `ui/current/` shows the current version of the pull request, the other files its
  first version.

## What each run did

All three runs followed the scenario:

1. The Agent evaluated the baseline, then started A, and the goal rested on A's evaluation.
2. The interjection was answered in one Task: the Agent reported the baseline's figures, said A
   was still running, and added the token constraint. The round was unchanged and the goal
   rested again.
3. A's report woke round 2. The Agent dropped A because it used 1,200 tokens, above the
   baseline's 1,000, then started B without being asked and rested.
4. B's report woke round 3. The Agent kept B and set `complete`.

Model requests are counted from the Trace's `request_begin` records. A rest is the span between
the goal hook's `resting` answer and the next Task. No run made a model request during a rest.

| Run | Rests began after request | Requests in total | A's figures first used | Kept | `tokens_used` |
| --- | --- | --- | --- | --- | --- |
| 1 | 8, 10, 13 | 17 | request 10, right after A's report | B | 30,825 |
| 2 | 11, 13, 17 | 23 | request 13, right after A's report | B | 24,845 |
| 3 | 10, 12, 16 | 21 | request 12, right after A's report | B | 21,168 |

The figures in the table are the Agent's own token use for the whole goal, which is separate
from the per-example token figures the service reports.

In every run:

- the baseline's, A's and B's figures first appear in the output of their own evaluation;
- `selected/candidate.json` is `candidates/B.json`, and `selected/MARKER` equals the marker in
  `results/B.json`;
- the Agent's commands and file reads stay in `/workspace` and the data root `/data`;
- the driver read the goal as `active`, `resting` or `complete` only.

The runs of the earlier rounds are in this branch's history.
