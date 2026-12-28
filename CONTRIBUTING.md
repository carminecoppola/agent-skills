# Contributing

Fork the repository, create a branch and open a pull request with one reproducible change. Include the agent version, expected behavior, observed behavior and the command you used to verify it.

Run the offline suite from the repository root.

```sh
python3 -B -m unittest discover -s skills/task-budget/evals -v
```

Use synthetic events for regression tests. Cover threshold equality, partial updates, delayed readings and interruption races where relevant. CI runs without model credentials. Live runs are voluntary and consume quota.

For research contributions, follow the [protocol](skills/task-budget/evals/README.md). Review every field before sharing a trace. Keep local recovery notes, prompts, command output, source files from private projects, account identifiers and credentials out of pull requests.
