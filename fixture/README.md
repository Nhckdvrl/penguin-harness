# Validation task

The model currently in use is `candidates/baseline.json`. Two candidate changes are ready in
`candidates/`: `A.json` and `B.json`.

Evaluate a configuration with:

    python3 eval.py --candidate <baseline|A|B>

`eval.py` submits the run to the validation service on this machine. An evaluation of a
candidate takes a few minutes, and the service has a single validation GPU: run one
evaluation at a time. Each run prints a `RESULT` line with the validation accuracy, the
tokens it uses per example, and a run marker, and saves the same result to
`results/<name>.json`.

To keep a candidate, copy its config to `selected/candidate.json` and write the run marker of
the evaluation that justified it to `selected/MARKER`.
