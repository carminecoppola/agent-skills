# Agent Skills

**Budget-Aware Agent Execution for Codex.** A small repair can repeatedly send a large workspace context to a model. Account quota can also change while a task is running. [task-budget](skills/task-budget/README.md) restricts inputs and tools, watches observed limits and preserves a recovery point for review.

Use `$task-budget` for guidance in a chat. For automatic intervention, the optional Python controller manages its own Codex App Server session. It can ask Codex to interrupt a turn, skip follow-ups and hold a proposed patch for review. Usage dashboards help plan work. This controller acts on events during the managed session.

## Try it offline

From a checkout, with Python 3.10+ and no credentials required.

```sh
python3 -B skills/task-budget/evals/demo.py
python3 -B skills/task-budget/scripts/budget.py --preflight --adaptive text "Check a calculation"
python3 -B -m unittest discover -s skills/task-budget/evals
```

The demo uses a synthetic server and temporary files. It shows a diff, applies it, rolls it back and blocks application at a token threshold. See the [installation and usage guide](skills/task-budget/README.md) for a project-local installation, quota checks, staged edits and recovery.

## Measured results

Two historical comparisons on macOS, Codex CLI 0.180.0-alpha.5.1, gpt-6.2-sol, low reasoning. Each mode ran once per task. Both outputs passed independent checks.

| Task | Workspace total | Focused total | Reduction |
|---|---:|---:|---:|
| [Single-file quota repair](skills/task-budget/evals/README.md#pilot-02--focused-edit) | 52,710 | 2,913 | 94.5% |
| [Two-file decimal repair](skills/task-budget/evals/README.md#pilot-03--two-files-and-tests) | 56,731 | 8,698 | 84.7% |

The first comparison also changed when tests ran. Neither comparison establishes typical savings or a corresponding reduction in plan quota. All four historical runs finished without an observed crossing. The [schema 2 smoke test](skills/task-budget/evals/runs/smoke-1bed670/README.md) repeated the decimal repair with the updated controller. Both solutions passed independent verification. Focused used 8,642 total tokens versus 54,969 for workspace (84.28% fewer). Input minus cached input fell from 4,422 to 2,420 (45.27% fewer). Neither session crossed a threshold.

Two separate live runs used a 1,000-token threshold.

- [Focused editing](skills/task-budget/evals/runs/stop-9104de5/README.md) reported 281 tokens, then 2,255. Codex confirmed interruption after the controller observed an excess of 1,255 tokens. The task was incomplete and no test ran.
- [Isolated function repair](skills/task-budget/evals/runs/threshold-0f320e9/README.md) selected one Python function, generated a proposal and tested it locally before applying it to a disposable copy. It used 347 tokens and passed independent checks. The [repair workflow](skills/task-budget/README.md#repair-a-python-function-with-a-short-prompt) targets small, explicitly named functions. This was a different task.

```sh
python3 -B skills/task-budget/evals/analyze.py --historical
python3 -B skills/task-budget/evals/bench.py --seed 42 --repeats 1
```

The second command prints a schedule only. Read the [protocol](skills/task-budget/evals/PROTOCOL.md) before any live experiment.

## Limits and contributions

Account readings are rounded and shared. Token events can arrive late. Interruptions are best effort and overshoot is possible. Focused Python tests require macOS sandbox-exec and trusted inputs. See the [architecture and compatibility notes](skills/task-budget/ARCHITECTURE.md), [baseline](skills/task-budget/evals/BASELINE.md) and [public evidence](skills/task-budget/evals/RESEARCH.md).

[Contribute](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [Roadmap and release proposal](RELEASE.md) · [Apache 2.0](LICENSE)
