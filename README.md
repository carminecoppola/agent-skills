# Agent Skills

**Budget-Aware Agent Execution for Codex · v0.3.0 experimental candidate.** A small repair can repeatedly send a large workspace context to a model. Account quota can also change while a task is running. [task-budget](skills/task-budget/README.md) restricts inputs and tools, watches observed limits and preserves a recovery point for review.

Use `$task-budget` for guidance in a chat. [Install the command](skills/task-budget/README.md#command-line) for a local preview or a separate managed session. The controller can request interruption on observed thresholds, skip follow-ups and stage a patch. Focused Editing limits the files available to that controller.

## Native budget for a single Codex TUI

```sh
task-budget codex --doctor
task-budget codex --budget-units 15000
```

The launcher requests Codex's experimental `rollout_budget` for one interactive session. It uses the official CLI with `--no-daemon` and per-invocation settings. The native gate can prevent further work after an observed charge exceeds the limit. The current request can overshoot. [Usage and compatibility](skills/task-budget/README.md#native-session)

**Account percentages are advisory in a chat.** `task-budget codex --percent 5` exits with code 3 before launching Codex. Account usage is shared across sessions and the runtime exposes no verified conversion from a remaining quota percentage to rollout units. For observed account thresholds use an explicitly separate Managed Session.

## Try it offline

From a checkout, use Git and Python 3.10+ on Linux or Python 3.13+ on macOS. The POSIX benchmark watchdog needs waitid. The controller itself requires Python 3.10+. The offline checks require no credentials.

```sh
python3 -B skills/task-budget/evals/demo.py
python3 -B skills/task-budget/scripts/task-budget advisory --percent 5
python3 -B skills/task-budget/scripts/task-budget managed --preflight --adaptive text "Check a calculation"
./scripts/check.sh
```

The check script runs the watchdog first, then the offline suite, evidence checks, demo and a temporary installation. It scans for common private data patterns and validates frozen evidence hashes. On macOS run it in a normal terminal that allows sandbox-exec. For a separate, read-only check of the current commit's GitHub Actions matrix, use `./scripts/check.sh --ci` with an authenticated GitHub CLI. A pending, missing or failed matrix returns a nonzero exit code.

The demo uses a synthetic server and temporary files. It shows a diff, applies it, rolls it back and blocks application at a token threshold. See the [installation and usage guide](skills/task-budget/README.md) for a project-local installation, quota checks, staged edits and recovery.

## Install and start

Use a reviewed checkout. From a project root on macOS or Linux, set `source_dir` to the checkout path. The destination must be new.

```sh
source_dir=/path/to/agent-skills
mkdir -p .agents/skills
mkdir .agents/skills/task-budget && \
  cp -R "$source_dir/skills/task-budget/." .agents/skills/task-budget/ && \
  cp "$source_dir/LICENSE" .agents/skills/task-budget/
python3 -B .agents/skills/task-budget/scripts/budget.py --preflight --adaptive text "Check a calculation"
```

Open a new Codex chat and ask `$task-budget Review this function using 5% of my remaining quota` for advisory guidance. For a managed run, start with the [controller quickstart](skills/task-budget/README.md#quickstart). The live controller requires a signed-in CLI and a compatible App Server. A 5% budget with 20% of a window already used sets a threshold of 24% used. A second window can stop the run earlier.

## Measured results

The [native integration test](https://github.com/carminecoppola/agent-skills/actions/runs/53184943460) used the real App Server at `60f8337` with a simulated HTTP provider. The control completed after two requests. With enforcement, the first response accounted for 35 units against a limit of 30. The server reported `sessionBudgetExceeded` and the provider received one request. This verifies the server behavior for that fixture. Interactive TUI enforcement and subscription savings remain unverified.

Two historical comparisons on macOS, Codex CLI 0.180.0-alpha.5.1, gpt-6.2-sol, low reasoning. Each mode ran once per task. Both outputs passed independent checks.

| Task | Workspace total | Focused total | Reduction |
|---|---:|---:|---:|
| [Single-file quota repair](skills/task-budget/evals/README.md#pilot-02--focused-edit) | 52,710 | 2,913 | 94.5% |
| [Two-file decimal repair](skills/task-budget/evals/README.md#pilot-03--two-files-and-tests) | 56,731 | 8,698 | 84.7% |

The first comparison also changed when tests ran. Neither comparison establishes typical savings or a corresponding reduction in plan quota. All four historical runs finished without an observed crossing. The [schema 2 smoke test](skills/task-budget/evals/runs/smoke-1bed670/README.md) repeated the decimal repair with the updated controller. Both solutions passed independent verification. Focused used 8,642 total tokens versus 54,969 for workspace (84.28% fewer). Input minus cached input fell from 4,422 to 2,420 (45.27% fewer). Neither session crossed a threshold.

The [refactor pair](skills/task-budget/evals/runs/refactor-385ee07/README.md) at controller 385ee07 used 50,258 Workspace tokens and 1,552 Focused tokens. Both passed independent verification. Gross total fell 96.91% and uncached input fell 51.89%. Each mode ran once. The two native CLI attempts are separate failed verifications. [N at d279e7a](skills/task-budget/evals/runs/native-d279e7a/README.md) used the wrong helper name and generated an extra bytecode file. [N at 2d850e5](skills/task-budget/evals/runs/native-2d850e5/README.md) used the right name but excluded it from wildcard imports. The watchdog then blocked A before launch. Neither block yielded a native comparison.

Two separate live runs used a 1,000-token threshold.

- [Focused editing](skills/task-budget/evals/runs/stop-9104de5/README.md) reported 281 tokens, then 2,255. Codex confirmed interruption after the controller observed an excess of 1,255 tokens. The task was incomplete and no test ran.
- [Isolated function repair](skills/task-budget/evals/runs/threshold-0f320e9/README.md) selected one Python function, generated a proposal and tested it locally before applying it to a disposable copy. It used 347 tokens and passed independent checks. The [repair workflow](skills/task-budget/README.md#repair-a-python-function-with-a-short-prompt) targets small, explicitly named functions. This was a different task.

```sh
python3 -B skills/task-budget/evals/analyze.py --historical
python3 -B skills/task-budget/evals/compare.py skills/task-budget/evals/runs/smoke-1bed670/A skills/task-budget/evals/runs/smoke-1bed670/C
python3 -B -m unittest discover -s skills/task-budget/evals -p test_refactor_evidence.py -v
python3 -B skills/task-budget/evals/bench.py --seed 42 --repeats 1
```

The first two commands replay public measurements and recorded verdicts. The third uses Git to apply four reviewed patches to temporary copies and checks two successes and two expected failures. The last command prints a schedule only. See [evidence and privacy](skills/task-budget/evals/README.md#public-evidence-and-replay). Read the [protocol](skills/task-budget/evals/PROTOCOL.md) before any live experiment.

## Limits and contributions

The [main CI matrix](https://github.com/carminecoppola/agent-skills/actions/runs/52637270642) covers the merged controller on macOS, Ubuntu and Windows. The experimental benchmark watchdog requires POSIX. Live results come from specific macOS configurations. See the [release proposal](RELEASE.md) for the candidate checks and [external validation plan](RELEASE.md#external-validation).

Account readings are rounded and shared. Token events can arrive late. Interruptions are best effort and overshoot is possible. Focused Python tests require macOS sandbox-exec and trusted inputs. See the [architecture and compatibility notes](skills/task-budget/ARCHITECTURE.md), [baseline](skills/task-budget/evals/BASELINE.md) and [public evidence](skills/task-budget/evals/RESEARCH.md).

[Contribute](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [Roadmap and release proposal](RELEASE.md) · [Apache 2.0](LICENSE)
