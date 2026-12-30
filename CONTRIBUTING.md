# Contributing

Fork the repository, create a branch and open a pull request with one reproducible change. Include the agent version, expected behavior, observed behavior and the command you used to verify it.

Run the offline suite from the repository root.

```sh
python3 -B -m unittest discover -s skills/task-budget/evals -v
```

Use synthetic events for regression tests. Cover threshold equality, partial updates, delayed readings and interruption races where relevant. CI runs without model credentials. Live runs are voluntary and consume quota.

For controller changes, include an offline regression test and explain any new permissions or measurement assumptions. Keep the existing public projections immutable. Archive original traces privately and omit account readings, targets, reset times and paths from shared evidence. Run `python3 -B skills/task-budget/evals/analyze.py --historical` and `python3 -B skills/task-budget/evals/demo.py` before submitting. CI exercises synthetic and frozen cases only.

For external testing, see the [validation plan](RELEASE.md#external-validation). For research contributions, follow the [protocol](skills/task-budget/evals/PROTOCOL.md). Review every field before sharing a trace. Keep local recovery notes, prompts, command output, source files from private projects, account identifiers and credentials out of pull requests. Include the case, arm, order, model, CLI version, effort, guard settings, independent outcome and concurrent activity when sharing approved results. Report failed and interrupted runs alongside successes. Contribute original or license-compatible fixtures under the repository's Apache-2.0 terms.
