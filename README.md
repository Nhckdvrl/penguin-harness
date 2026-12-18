# Persistent goals demo (penguin-harness-community #170)

The demonstration the quest specifies, run against `feat/persistent-goals` with StepFun step-5
through the Step Plan endpoint. Paths are redacted to `/data` (the server's data root) and
`/workspace` (the Session's Workspace).

- `fixture/`: the deterministic evaluation (`eval.py`: baseline 80% / 1,000 tokens, A 85% /
  1,200, B 83% / 950; every run prints and saves a fresh run marker) and its README.
- `drive.mjs`: starts the goal through the server API and sends the interjection once the goal
  rests on candidate A's evaluation.
- `attempts/run3/`: the run that follows the quest's scenario. `trace.jsonl` is the Session's
  Trace; `GOAL.json` the final goal file; `results/` and `selected/` what the fixture and the
  Agent saved.
- `attempts/run1/`, `attempts/run2/`: the two earlier attempts, kept as they happened (see the
  implementation PR's description for what each did).
- `ui/`: screenshots from the UI review in Playwright Chromium against the real server and the
  e2e mock model: the goal chip's editor (with an invalid time limit and the "?" open), the goal
  line at rest (hover and keyboard focus on its stop, 360 px), a working round, and the six
  endings, in zh and en, across the `github`, `modern` and `geek` packs, light and dark.
