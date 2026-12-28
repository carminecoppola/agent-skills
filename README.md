# Agent Skills

Open-source skills for coding agents, with reproducible experiments and documented limits.

| Skill | Purpose | Status | Guide |
|---|---|---|---|
| task-budget | Allocate a share of remaining Codex plan quota to a task | Experimental | [Install and run](skills/task-budget/README.md) · [Results and protocol](skills/task-budget/evals/README.md) |

**First pilot.** A verified fix took 52,710 tokens. Four account notifications showed the same quota throughout the turn. No threshold was reached. The experiment measures what the client can observe, including when that evidence is insufficient to evaluate an interruption.

See [contributing](CONTRIBUTING.md) for offline tests and privacy guidance. Licensed under [Apache 2.0](LICENSE).
