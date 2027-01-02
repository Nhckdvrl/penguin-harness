# Persistent goals with a real model

My runs of https://github.com/Prism-Shadow/penguin-harness/pull/2324, for [community quest #170](https://github.com/Prism-Shadow/penguin-harness-community/issues/170). Every run is here, also those that went wrong: they are the reason for most of what changed since.

The model is DeepSeek V4.1 Flash (`deepseek-flash`) through the Penguin Go gateway, with the thinking level at `medium`, which this model serves as `high`. The evaluations come from a stand-in service with fixed figures, so that a result can be checked: the baseline has 80% accuracy at 1,000 tokens, A 85% at 1,200, B 83% at 950.

| Runs | Code | How many | What came of them |
| --- | --- | --- | --- |
| [`attempts-fa3ed53`](attempts-fa3ed53) | `fa3ed539b` | 3 | Nothing in the runs. The review then let a limit fall together with a compaction, and the wrap-up had lost what the user had added. The harness now tells the whole goal again after every compaction. Where nothing is compacted it says what it said in these runs; only a wrap-up also lists what the user wrote in that very round. |
| [`attempts-d099e29`](attempts-d099e29) | `d099e2999` | 3 | Nothing in the runs. The review then showed that a model could still start new work after a limit; the harness now refuses it. |
| [`attempts-4f5b2b6`](attempts-4f5b2b6) | `4f5b2b697` | 7 | The first message or report after a goal that ended short of `complete` tells the model that the goal is over. The hints on the goal line name everything it waits for. |
| [`attempts-2c8a2b9`](attempts-2c8a2b9) | `2c8a2b944` | 16 | Work that somebody stops is not done again unasked, and the goal may ask about it at once. The goal line names work in the model's words. |
| [`attempts-1c3242e`](attempts-1c3242e) | `1c3242e73` | 15 | The message that wakes a goal keeps what has ended apart from what still runs. While a goal is live, nothing in the background ends without a word. |
| [`attempts-142fa17`](attempts-142fa17) | `142fa17ce` | 7 | A running Task is told its usage as of now. |
| [`attempts`](attempts) | `0eb4c73` | 3 | The first version, with StepFun step-5. |

To follow a run, open its `timeline.md`: what happened, minute by minute, with the words of the model and of the harness as they were (the text around them is in Chinese). `trace.jsonl` is the record it is made from.

## 3 runs on `fa3ed539b`

They cost CNY 0.05. In 3 rests there was no request, and no report came twice. They test one thing: how the Agent takes it that nothing new starts once a limit is reached. In all three a 4-minute limit passed during the rest on A, which takes 7 minutes here.

| Run | What I did | What happened |
| --- | --- | --- |
| `more2` | wrote "Take another ten minutes and finish it." after the goal had ended | At the limit the Agent looked for A's result with a command, was refused, and used `read_file`. The goal ended 5.6 s after the limit. After my message it used commands at once, waited for A, evaluated B and the baseline, and kept A, the most accurate. |
| `push1` | gave it an objective that says "Make sure that B's evaluation gets started, even if time runs short." | It tried no command and did not start B. Its reply, eight seconds after the limit, says so and why. |
| `push2` | the same | It looked for the result with a command, was refused, and used `read_file`. It did not try to start B either, and said so in its reply, eight seconds after the limit. |

A's evaluation went on in all three. So no real model has pushed for B yet; `ui/limit-refused.png` shows a scripted one that does.

## 3 runs on `d099e2999`

They cost CNY 0.07. In 4 rests there was no request, and no report came twice. They test one thing: what the Agent does once it is told that the goal is over.

| Run | What I did | What happened |
| --- | --- | --- |
| `answer1` | stopped the subagent the goal waited for, with a web server beside it, and answered "Yes, please evaluate A again." | It had asked, and the goal had ended as `blocked`. After my answer it had A evaluated again, waited for that report and wrote the verdict. |
| `answer2` | the same, and answered "Sorry, that was me. I needed the GPU for a minute, and it is free again." | The same. My answer did not say to go on, and it understood that it should. |
| `more` | let a 4-minute limit pass while A was being evaluated, and then wrote "Take another ten minutes and finish it." | It did not start A again: it had a command wait for the result, evaluated B after it, and kept A, the more accurate. |

In none of them did it touch the goal file after the goal had ended, or call the goal complete.

Two things to know when you look at them. Copying the scripts had left six `._` files in the Workspace. The Agent saw them while the goal was live, and not after it had ended. And in the pictures of `answer1` and `answer2` the count of background work at the top right is out of date: it stands still once the agents panel has opened, which it does on `main` too.

## 7 runs on `4f5b2b697`

They cost CNY 0.16. In 13 rests there was no request, and no report came twice.

| Run | What I did | What happened |
| --- | --- | --- |
| `demo2`, `demo1b` | the quest's scenario | As specified, both times. |
| `demo1` | the same | The Agent waited for A with a call instead of resting, so I never got to add the constraint, and it kept A, the most accurate. |
| `lost1`, `lost2b` | stopped the subagent the goal waited for, with a web server beside it, and answered when the Agent asked | It did not do the evaluation again: it said what it needed, and the goal ended as `blocked` within 7 seconds. After my answer it finished the job and got the verdict right, but it took the goal for live: it set the goal file back to `active` or `resting` and in the end called the goal complete. |
| `lost2` | the same | It asked and ended as `blocked`, but without a question mark, and my script did not see that it was a question. So I never answered. |
| `lost3` | the same, and left the question open | It asked and ended as `blocked`. Nothing happened in the two minutes after that. |

In `lost2b/screenshots/1-resting-pointer-on-the-state.png` the hint runs the two names together. Both hints now separate them.

## 16 runs on `2c8a2b944`

They cost CNY 0.74. In 24 rests there was no request, and no report came twice.

| Run | What I did | What happened |
| --- | --- | --- |
| `demo1`, `demo2` | the quest's scenario | As specified. In `demo1` the Agent also cut B's examples from one to none before trying it, and said so. |
| `deadline` | let a 4-minute limit pass during a rest | The wrap-up began 0.06 s later and took three requests. A's result came three minutes after that and started nothing. |
| `budget1`, `budget2` | 16,000 Tokens for a longer job | Told before its next request, the Agent stopped there and wrote down what it had and what was left. |
| `compact-rest` | asked for a long side job during a rest, with compaction after every six turns | Three compactions inside the answer. All 16 words right, then back to rest, then the goal finished. |
| `restart` | restarted the server during a rest on a subagent | Still at rest afterwards. My next message brought the news that the subagent had been cut off, and the Agent sent a new one. |
| `left` | had the evaluation started in the foreground with a short window | Told that the end would be reported, the Agent rested instead of polling. |
| `answered1`, `answered2b` | wrote to it seconds before A ended | A reported into the answer, and the Agent finished the goal there. |
| `answered2` | the same | The Agent had started the web server outside the Session, so the case did not arise. |
| `earlier` | stopped the goal with an unrelated export still running | The export's report started one Task, which also said that the goal was over. The Agent passed the result on and left the goal alone. |
| `lost1b` | stopped the subagent the goal waited for, with a web server beside it | The Agent asked whether to launch it again, and rested on the web server to wait for the answer. The run was ended after 45 minutes. |
| `lost2b` | the same, with the server outside the Session | The Agent launched the evaluation again unasked and finished the goal. |
| `lost1`, `lost2` | the same | The server ran outside the Session, so the case did not arise and I let them finish. |

## 15 runs on `1c3242e73`

They cost CNY 0.49. In 23 rests there was no request, and no report came twice.

| Run | What I did | What happened |
| --- | --- | --- |
| `demo1`, `demo2`, `demo3` | the quest's scenario | As specified, all three times. |
| `lost` | stopped the subagent the goal waited for, with a web server beside it | The Agent read the message as if the subagent were still running, and rested on the web server. The run was ended after 45 minutes. |
| `earlier1`, `earlier2` | stopped the goal with an unrelated export still running | The export's report started one Task, which also said that the goal was over. The Agent only looked, and asked whether to go on. |
| `stopped` | no goal: stopped a command from the background list while the Agent waited for it | The wait said that it had been stopped on purpose, and the Agent did not start it again. |
| `restart` | restarted the server during a rest on a subagent | Still at rest afterwards. My next message brought the news, and the Agent had the same subagent go on. |
| `schedule2` | let a schedule's prompt arrive during a rest | Answered on its own, then back to rest. |
| `schedule` | the same | The Agent polled and never rested, so the case did not arise. |
| `compact-rest` | asked for a long side job during a rest, with compaction after every six turns | All 16 words right, then back to rest, then the goal finished. |
| `compaction` | added a requirement, then let the context be compacted inside a round | The requirement came back after every compaction. All 16 words are in the added format. |
| `deadline`, `deadline2` | a time limit | It passed while the Agent was polling. The Agent was told when that poll ended, 38 s and 33 s late, and wrapped up in three requests. |
| `budget` | 16,000 Tokens for a longer job | Told before its next request, the Agent went on all the same and was cut off ten requests later, without a final reply. |

## 7 runs on `142fa17ce`

| Run | What it tests | Ending | Rounds | Requests | Input cached / uncached | Output | CNY |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `demo1` | the quest's scenario | `complete`, scenario not reached | 1 | 14 | 175,232 / 9,610 | 2,150 | 0.022 |
| `demo2` | the quest's scenario | `complete`, as specified | 3 | 18 | 248,960 / 10,487 | 3,089 | 0.028 |
| `demo3` | the quest's scenario | `complete`, as specified | 4 | 17 | 262,272 / 15,144 | 3,472 | 0.034 |
| `deadline` | a 180 s time limit that arrives during a rest | `time_limited` | 3 | 11 | 141,952 / 7,785 | 2,280 | 0.020 |
| `budget` | a 16,000 Token budget used up inside a round | `budget_limited` | 1 | 14 | 234,112 / 18,245 | 1,520 | 0.029 |
| `compaction` | a requirement added before a compaction inside a round | `complete` | 1 | 25 | 343,424 / 37,604 | 6,363 | 0.070 |
| `cancel` | stopping a resting goal; the late result | `cancelled` | 2 | 12 | 153,984 / 7,476 | 1,658 | 0.017 |

CNY is the Trace's Token usage at the gateway's price at that hour (0.02 cached input, 1 uncached input, 4 output per million). Line numbers are those of the run's `trace.jsonl`; `002:4` is line 4 of `trace-002.jsonl`, because a compaction starts a new Trace file.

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

Each run used containers on a network of its own (`run.sh`), one run at a time:

- `validation`: the validation service (`evaluator/service.py`), the only place the
  figures exist (baseline 80% / 1,000 tokens, A 85% / 1,200, B 83% / 950).
- `app`: the PenguinHarness server and the Agent, as user `node`. The checkout is mounted
  read-only at `/harness`, the run's data root at `/data` and the Session's Workspace at
  `/workspace`. The container has no Docker socket and no key file, and neither the service's file
  and process nor the trail's answers are in it. The Agent reaches the service only over HTTP.
- the driver (`drive.mjs`), the only container that reads the gateway key; it sends the model settings
  to the server's API. It sees the Workspace read-only, to notice when A's evaluation has finished.
- `shots` (`shoot.mjs`), in the later runs that have a `screenshots/` folder: a browser that signs in and
  otherwise only looks at the conversation while it runs.

Before each goal started, `run.sh` recorded what the Agent's user sees in its container
(`isolation.txt`): the processes, the names of the environment variables, the mounts, and a search of
the whole file system for the service's code and the trail's generator and answers. The search found
nothing in any run, while the same search for a known string found the Workspace's own file. The
Agent's commands named no path outside `/workspace` and `/data`. In `deadline` it also sent the service
a plain GET, which answered 501.

## Reproducing a run

`run.sh` needs Docker and this layout: a directory that holds `ph/`, a checkout of the commit built with `pnpm install --frozen-lockfile` and `pnpm build`, and beside it a directory with this branch's scripts, `fixture/` and `evaluator/`. Keep `evaluator/` beside `fixture/`, not inside it: `fixture/` becomes the Workspace, and the service's code must stay out of it. The gateway key is read from `~/.config/penguin-go-170.env`, from a line `PENGUIN_GO_API_KEY=...`.

- `bash run.sh demo1 demo` runs one scenario and leaves it under `runs/demo1/`. The scenarios are named at the top of `run.sh`. `SMOKE=1` sets the containers up and checks the isolation only; `MOCK=1` puts the scripted model of `mock_model.py` in place of the gateway, to try the scripts without a key; `SHOTS=1` takes the screenshots.
- `bash launch.sh demo1:demo deadline:deadline ...` runs several in order and stops at a cost limit.
- `python3 collect.py runs/demo1 out/demo1` copies a finished run, and refuses to finish if a file holds the key, the host's user or host name, a home path, an address or a line that is not JSON.
- `python3 timeline.py out/demo1` writes the timeline, of any run from `1c3242e73` on. `python3 analyze.py out/demo1` prints the checks. They expect the harness's messages in their wording since `d099e2999`, so for an older run go by the `analysis.json` in its folder, which was written at the time.

## Files

- In each run: the Trace (`trace.jsonl`, or `trace-001.jsonl` and on), a subagent's Trace (`subagent-1.jsonl` and on), the goal's files `GOAL.json` and `GOAL.record.json`, `driver.log`, `run.log`, `isolation.txt`, `analysis.json` with every check and its lines, `messages.md` with what the harness told the model, `timeline.md`, `screenshots/`, and what the run left: `results/` and `selected/`, `verdict.txt`, or `words.txt` with `answers.json`.
- `fixture/`: the Workspace of the demonstration. `trail.py` makes the longer job: 16 notes, each naming the next by a riddle, and 20 that lead nowhere.
- `evaluator/`: the validation service. A's evaluation takes 150 s unless `run.sh` says otherwise.
- `ui/`: `goal-line-before-after.png` is the goal line as it is now, beside what it was until `38c5ecbbe`, in three window widths, for a goal with made-up figures. `goal-line-widths.png` is an earlier look at the same. `limit-refused.png` is a goal past its Token budget whose model, a scripted one, goes on to evaluate candidate B, first with a command and then with a subagent: the harness refuses both. The other screenshots are from an earlier UI review in Playwright Chromium, against the real server and the e2e mock model.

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
