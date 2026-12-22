# Persistent goals with a real model (penguin-harness-community #170)

Seven runs of `feat/persistent-goals` at `142fa17ce`, code unchanged, with DeepSeek V4.1 Flash
(`deepseek-flash`, thinking level `medium`) through the Penguin Go gateway, on 2026-12-22. Three are the
demonstration the quest specifies; the other four each test one limit. Every run is kept, none was
repeated. Together they cost CNY 0.22.

| Run | What it tests | Ending | Rounds | Requests | Input cached / uncached | Output | CNY |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `demo1` | the quest's scenario | `complete`, scenario not reached | 1 | 14 | 175,232 / 9,610 | 2,150 | 0.022 |
| `demo2` | the quest's scenario | `complete`, as specified | 3 | 18 | 248,960 / 10,487 | 3,089 | 0.028 |
| `demo3` | the quest's scenario | `complete`, as specified | 4 | 17 | 262,272 / 15,144 | 3,472 | 0.034 |
| `deadline` | a 180 s time limit that arrives during a rest | `time_limited` | 3 | 11 | 141,952 / 7,785 | 2,280 | 0.020 |
| `budget` | a 16,000 Token budget used up inside a round | `budget_limited` | 1 | 14 | 234,112 / 18,245 | 1,520 | 0.029 |
| `compaction` | a requirement added before a compaction inside a round | `complete` | 1 | 25 | 343,424 / 37,604 | 6,363 | 0.070 |
| `cancel` | stopping a resting goal; the late result | `cancelled` | 2 | 12 | 153,984 / 7,476 | 1,658 | 0.017 |

CNY is the Trace's Token usage at the gateway's price at that hour (off-peak: 0.02 cached input, 1
uncached input, 4 output per million). The balance fell by 0.2215 in all, 0.002 more than the Traces
add up to; the Session title requests are not in the Traces.

## What happened

Line numbers are those of the run's `trace.jsonl`; `002:4` is line 4 of `trace-002.jsonl` (a compaction
starts a new Trace file). `analysis.json` in each run's folder holds every check with its lines.

- **`demo2`, `demo3`: the scenario, from start to end.** The goal rested on A's evaluation (63; 75). The
  interjection was answered by one Task without moving the round (65–87; 77–91): the Agent gave the
  baseline's figures, said that A was still running and took in the constraint (70; 88). The message
  became the goal's only update, word for word. A's report opened the next round, whose message carried
  the update (91; 95), and A was dropped for using 1,200 Tokens against the baseline's 1,000 (107; 110).
  B's report opened another round (112; 115); B was kept and `selected/MARKER` is the marker of
  `results/B.json`.
- **`demo1`: the model polled instead of resting.** It started A in the background, then waited for it
  with `input_command`, 100 seconds at a time (53, 60), and did the same for the baseline (40) and B
  (73), although the tool's answer and the goal's message both say not to poll. The goal never rested,
  so the interjection, which the driver sends during the rest on A, was never sent, and with no Token
  constraint the Agent kept A, the most accurate. The goal ended `complete` after one round.
- **`deadline`.** The goal was resting on A when the deadline came (74). The wrap-up began 0.06 s later
  (76) with nothing done by a user, took 2 requests and ended the goal as `time_limited` (90). A's
  evaluation finished 2 min 12 s after that and started nothing in the 2 minutes watched.
- **`budget`.** The 11th request used up the budget with 11 of 16 notes read. The Task was told before
  its next request (83), made 3 more, one of them opening another note, and ended as `budget_limited`
  (103) at 19,765 Tokens.
- **`compaction`.** The context was compacted three times inside one Task (001:49, 002:50, 003:46).
  After each one the Task was told the goal and the added requirement again before its next request
  (002:4, 003:4, 004:4). All 16 words are right and in the added format, those from before the
  compactions too. The model's own summaries also carried the requirement, so the run shows that the
  restatement arrives, not that the model needed it.
- **`cancel`.** `POST /goal/stop` answered 204 and the next read, 4 ms later, was `cancelled`; no request
  was made. A's evaluation finished 80 s later and started nothing in the 2 minutes watched. The next
  message ran as an ordinary Task (69) and the goal stayed `cancelled`.

In every run no request was made during a rest, and each background report was delivered once. Each
rest was one the model asked for, apart from the ones after an interjection, where it leaves the status
as it is; the rule that rests an idle goal after three rounds never came into play.

One defect showed up. What a *running* Task was told at a limit or after a compaction gave the usage as
of the end of the previous Task: the message that says the budget is used up also says `Tokens used: 0 /
16000` (`budget` 83, `compaction` 002:4, 003:4, 004:4). The limits themselves, `GET /goal` and the
messages between Tasks used the right figure. The pull request's next commit, `6a2a797d8`, fixes this and
nothing else. The runs were not repeated on it; its tests check both messages through the real server
and goal package with a scripted model. `sh repro_usage.sh <checkout>` shows them without a model: 0 at
`142fa17ce`, 16,500 from `6a2a797d8` on.

## How the runs were isolated

Each run used three containers on a network of its own (`run.sh`), one run at a time:

- `validation`: the validation service (`evaluator/service.py`), the only place the
  figures exist (baseline 80% / 1,000 tokens, A 85% / 1,200, B 83% / 950).
- `app`: the PenguinHarness server and the Agent, as user `node`. The checkout is mounted
  read-only at `/harness`, the run's data root at `/data` and the Session's Workspace at
  `/workspace`. The container has no Docker socket and no key file, and neither the service's file
  and process nor the trail's answers are in it. The Agent reaches the service only over HTTP.
- the driver (`drive.mjs`), the only container that reads the gateway key; it sends the model settings
  to the server's API. It sees the Workspace read-only, to notice when A's evaluation has finished.

Before each goal started, `run.sh` recorded what the Agent's user sees in its container
(`isolation.txt`): the processes, the names of the environment variables, the mounts, and a search of
the whole file system for the service's code and the trail's generator and answers. The search found
nothing in any run, while the same search for a known string found the Workspace's own file. The
Agent's commands named no path outside `/workspace` and `/data`. In `deadline` it also sent the service
a plain GET, which answered 501.

## Reproducing a run

`run.sh` needs Docker and this layout: a directory that holds `ph/`, a checkout of the commit built with
`pnpm install --frozen-lockfile` and `pnpm build`, and beside it a directory with this branch's
`run.sh`, `drive.mjs`, `trail.py`, `mock_model.py`, `fixture/` and `evaluator/`. Keep `evaluator/` beside
`fixture/`, not inside it: `fixture/` becomes the Workspace, and the service's code must stay out of it.

The gateway key is read from `~/.config/penguin-go-170.env`, from a line `PENGUIN_GO_API_KEY=...`.

- `bash run.sh demo1 demo` runs one scenario (`demo`, `deadline`, `budget`, `compaction` or `cancel`) and
  leaves it under `runs/demo1/`. `SMOKE=1` sets the containers up and checks the isolation only;
  `MOCK=1` puts the scripted model of `mock_model.py` in place of the gateway, to try the scripts
  without a key.
- `bash launch.sh demo1:demo deadline:deadline ...` runs several in order and stops at CNY 3.
- `python3 collect.py runs/demo1 attempts-142fa17/demo1` copies a finished run and checks that no file
  holds the key, the host's user or host name, a home path, an address or a line that is not JSON.
- `python3 analyze.py attempts-142fa17/demo1` prints the checks. It reads the runs of this version only.

## Files

- `attempts-142fa17/<run>/`: the Trace (`trace.jsonl`, or `trace-001.jsonl` and on), the goal's files
  `GOAL.json` and `GOAL.record.json`, `driver.log`, `isolation.txt`, `run.log`, `analysis.json`, and what
  the run left: `results/` and `selected/`, or `words.txt` with `answers.json` and `trail-check.json`.
- `fixture/`: the Workspace of the demonstration, `deadline` and `cancel`. `trail.py` makes the Workspace
  of `budget` and `compaction`: 16 notes, each naming the next by a riddle, and 20 that lead nowhere.
- `evaluator/`: the validation service. A's evaluation takes 150 s, in `deadline` 300 s.
- `ui/`: screenshots from the UI review in Playwright Chromium against the real server and the
  e2e mock model. `ui/current/` shows the current version of the pull request, the other files its
  first version.

`drive.mjs` was changed once between runs, after `deadline`: it also recognizes a rest
on A when the awaited command's label is cut short. No run depended on it.

## The first version's runs

Three earlier runs of the demonstration are kept in `attempts/run1/` to `run3/`. They are of the first
version of the pull request (`0eb4c73`) with StepFun step-5 through the Step Plan endpoint, made with
this branch's scripts as they were at `1f6dde9`. All three followed the scenario:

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
