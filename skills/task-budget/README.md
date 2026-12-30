# task-budget

Use the skill in a regular Codex chat for concise, budget-aware work. Run the optional Python controller for a separate session with automatic interruption on observed quota thresholds.

## Install

Use Python 3.10+ and a reviewed checkout. Run the offline demo with `python3 -B skills/task-budget/evals/demo.py` from the collection before installing. The following project-local copy includes the [Apache 2.0 license](https://github.com/carminecoppola/agent-skills/blob/main/LICENSE). From the target project root, substitute the absolute checkout path. Stop if the destination already exists.

```sh
source_dir=/path/to/agent-skills
mkdir -p .agents/skills
mkdir .agents/skills/task-budget && \
  cp -R "$source_dir/skills/task-budget/." .agents/skills/task-budget/ && \
  cp "$source_dir/LICENSE" .agents/skills/task-budget/
```

For a minimal installation keep SKILL.md, README.md, ARCHITECTURE.md, scripts/ and LICENSE. The evals directory contains the optional research suite. Open a new Codex chat and invoke `$task-budget` with the task and budget. For updates, move the old copy outside all skill search paths, then install the reviewed replacement. To uninstall, move the directory out of `.agents/skills/` and open a new chat. Keep checkpoints and proposals separate.

## Quickstart

From the target project root, run the local preflight. It requires no account. The optional doctor reads the locally installed CLI bindings without a session. A missing CLI or incompatible schema requires review before continuing.

```sh
python3 -B .agents/skills/task-budget/scripts/budget.py --preflight --adaptive text "Check a calculation"
python3 -B .agents/skills/task-budget/scripts/budget.py --doctor
```

For the next steps use a signed-in Codex CLI supporting App Server quota reads. Historical live tests used macOS with CLI 0.180.0-alpha.5.1. The check reads quota. The plan opens a thread and checks runtime compatibility. Both omit the model turn.

```sh
python3 -B .agents/skills/task-budget/scripts/budget.py --check
python3 -B .agents/skills/task-budget/scripts/budget.py --plan --percent 5 "Review the latest change for regressions"
```

**The next commands consume quota.** Choose one. The first uses read-only workspace access. The second uses supplied text only and no tools. The controller starts a fresh ephemeral thread. It cannot interrupt the chat that launched it.

```sh
python3 -B .agents/skills/task-budget/scripts/budget.py --percent 5 "Review the latest change for regressions"
python3 -B .agents/skills/task-budget/scripts/budget.py --isolated --percent 5 "Review this function: def percent(x): return float(x)" --follow-up "Suggest two regression tests" --follow-up "Propose a fix"
```

Repeat `--follow-up` for additional messages in the same thread. The controller checks the quota after each turn and skips remaining messages after a threshold, interruption or failure. Each summary uses the original quota baseline and cumulative thread token counts.

## Select the scope and limits

`--doctor` reads local CLI bindings without a session. `--preflight` checks inputs and scope locally. `--plan` opens a thread and reads account quota to check runtime compatibility, without a model turn. A live command starts a separate session.

```sh
python3 .agents/skills/task-budget/scripts/budget.py --preflight --adaptive files \
  --reference policy.py "Find the smallest failing case"
python3 .agents/skills/task-budget/scripts/budget.py --plan --adaptive text \
  --percent 5 --reserve-5h 10 --reserve-week 20 --max-tokens 15000 --max-seconds 120 \
  "Review this function: def percent(x): return float(x)"
```

| Option | Behavior |
|---|---|
| `--adaptive text` | Self-contained input, isolated thread, zero tools. |
| `--adaptive files` | Read-only with references, focused editing with explicit targets. Missing dependencies require a new scope. |
| `--adaptive workspace` | Read-only unless explicitly combined with `--write`. |
| `--percent` | Share of remaining quota at start, default 5. Percentages accept up to 100 fractional digits after trimming trailing zeros. |
| `--reserve-5h`, `--reserve-week` | Minimum percentage of the full window to keep available. Use the earlier threshold. Missing window blocks startup. |
| `--max-tokens`, `--max-seconds` | Cumulative observed thread tokens and elapsed time from session start. Equality triggers a stop request. |
| `--read-reserve` | Optional focused read gate with `--max-tokens`. Reserve a user-estimated next step before sending files. If the estimate exceeds the whole budget, stop immediately. Otherwise wait up to one second for the first usage event and stop on missing telemetry or insufficient headroom. See the [live timeout experiment](evals/runs/preventive-5f0ffae/README.md). |
| `--max-tool-calls` | Allow N calls, reject the next focused request. Workspace tools are observed through selected item starts and may already be running. |
| `--max-test-runs` | One to three focused test starts, default three. |
| `--stale-seconds` | Default 30 seconds per turn without a complete changed quota reading. Repeats and partial readings do not refresh this timer. |
| `--model`, `--effort` | Request a model and reasoning level. Default effort low. Availability depends on server and model. |

The adaptive selector uses explicit scope, file availability and size. It does not infer permissions from the prompt. History informs the preview. Quota and guard checks can prevent execution. See [architecture](ARCHITECTURE.md) for telemetry and limits.

## Repair a Python function with a short prompt

From the directory containing the files, use a trusted, self-contained Python test that exits nonzero on failure. The first command is offline. The second spends quota on one isolated turn, then tests a private proposal locally on macOS. Use a new stage path outside the project.

```sh
python3 .agents/skills/task-budget/scripts/budget.py --preflight \
  --repair-file policy.py --test-file check.py --stage ../proposal.json \
  --max-tokens 1000 "Fix threshold for tiny positive fractions"
python3 .agents/skills/task-budget/scripts/budget.py \
  --repair-file policy.py --test-file check.py --stage ../proposal.json \
  --max-tokens 1000 "Fix threshold for tiny positive fractions"
```

The selector matches top-level Python function names in the task. Use repeatable `--function NAME` to resolve ambiguity, and repeat `--repair-file` for several files. The preflight lists the selection. Up to four distinct, undecorated functions and relevant imports are sent with the task, within 3,000 characters. Tests and references remain local. Describe the expected behavior explicitly. Use `--reference` for local test dependencies. The regular focused file limits apply.

The controller requires a single completed answer containing just the selected functions. It checks signatures, syntax and scope, and restricts new imports to standard-library modules already imported by the file. The AST checks are structural. Use trusted code and review the diff before applying. The local test runs once on a temporary copy after a successful turn and final quota check. Missing token telemetry blocks the test and application. Failed tests or a deadline reached during verification leave a review-only proposal. Use `--diff` and `--apply` as below, or explicitly add `--apply-tested` for automatic application after a successful test. A passing test covers only its assertions. The token threshold remains observational.

[Single live repair and offline replay](evals/runs/threshold-0f320e9/README.md)

## Plan, edit and resume

For a small change, repeat `--edit-file` for writable files and `--reference` for read-only context. Use UTF-8 files in the current directory, with at most 12 KB per file and 12,000 characters in total. The isolated session can read these files together and replace one unique block per target. This mode requires Codex support for isolated dynamic tools.

```sh
python3 .agents/skills/task-budget/scripts/budget.py --percent 5 \
  --edit-file policy.py --edit-file summary.py --test-file check.py \
  "Fix the percentage round trip and run the tests"
```

For a reviewable proposal, add `--stage ../proposal.json` to a focused invocation. This leaves originals untouched. Use these commands separately from the same directory. Inspect the diff and verify the result before applying. Only use trusted local bundles. A requested test must pass after the final edit. Without a test, application is an explicit manual decision. An incomplete proposal is review-only.

```sh
python3 .agents/skills/task-budget/scripts/budget.py --diff ../proposal.json
python3 .agents/skills/task-budget/scripts/budget.py --apply ../proposal.json
python3 .agents/skills/task-budget/scripts/budget.py --rollback ../proposal.json
```

With direct focused editing, changes are written when the tool runs. In both modes use a quiet workspace. Atomic replacement is per file. A multi-file apply can fail partway through. Inspect the recorded applied set and current files before rollback.

On macOS, `--test-file` selects a trusted, read-only Python script. Codex can request up to three runs in a temporary copy of the selected files, with network and writes blocked. The runner uses the controller's Python interpreter, a ten-second timeout and the last 1,200 bytes of output. The model cannot select another command. Any later edit invalidates the previous result. Use self-contained tests and include local dependencies with `--reference`. Without `--test-file`, review the diff and run tests separately.

In the [two-file comparison](evals/README.md#pilot-03--two-files-and-tests), both modes produced identical files and passed the same three tests. Focused editing reduced input tokens by 85.0% on that task.

In the [paired repair experiment](evals/README.md#pilot-02--focused-edit), the focused session used 2,507 input tokens versus 52,448 for workspace write. Both produced identical code and passed independent verification. This is a single comparison.

Run these commands from the target project. The first reads quota and previews scope without a model turn. The second explicitly enables workspace edits. Use new paths outside the project for private notes and measurements.

```sh
python3 .agents/skills/task-budget/scripts/budget.py --plan --write --percent 5 "Fix the failing login test"
python3 .agents/skills/task-budget/scripts/budget.py --write --percent 5 \
  --checkpoint ../resume.md --metrics ../metrics.json "Fix the failing login test"
```

Repeat `--history ../metrics.json` with previous traces for a range of observed token counts from completed sessions with the same model, mode and planned turn count. This is a historical range. Task complexity and account usage may differ. Without comparable history the preview identifies feasible actions and reports that the cost estimate is unavailable.

Use a new `--checkpoint ../resume.json` for structured recovery. Check inputs with `--resume-check ../resume.json` offline. To start a new budgeted thread, explicitly request `--resume ../resume.json --percent 5`. It reuses the objective and action summary for interrupted isolated or focused tasks, with read-only access to the verified files. It rejects changed inputs, completed tasks and unconfirmed states. Review staged proposals and distributed workspace work manually. The controller does not replay commands or restore a server thread.

The local checkpoint records the goal, the latest completed message, observed file edits, commands and exit codes, and the next step. Review it and the working tree before starting a new session. It can contain private code, paths and secrets. Keep it local. The JSON trace contains timing, quota, outcome and token counts. Review it before sharing. Neither file is uploaded automatically.

## Measurement and limits

For each available plan window the controller fixes a threshold at startup. With 20% used and a 5% budget, the threshold is 24% used. The first window to reach its threshold triggers an interruption request. The controller also requests interruption after 30 seconds without a complete changed quota update by default. A turn can finish before the first update or during interruption. Plan usage is shared across sessions, and a displayed change of zero can hide consumption.

The controller writes model text to stdout and an Italian summary to stderr. Add `--report budget.html` to save a standalone HTML report alongside the terminal summary. Choose a new file name. The report compares 5% and 10% thresholds against the same account reading. The effective quota target also reflects any configured reserve.

Exit code 0 means the turn completed below the observed thresholds and any required verification passed. Code 2 indicates interruption, an incomplete turn, a reached threshold, missing token events with a token limit, a focused editing session with no proposed edit or a missing or failed requested test. Code 1 indicates a controller error, unavailable quota or unconfirmed status.

## Prototype results

See the [public experiment](evals/README.md) for the verified workspace repair, the timing trace and the procedure for reproducing the results.

A three-turn isolated development review used 883 total tokens (661 input, 222 output). The active 5% budget was not reached. The 10% comparison used the same readings. Offline tests exercise interruption and skipped follow-ups at both percentages. The one-point excess in the interruption tests is synthetic.

Run the offline checks from the collection root with Git installed. The [research guide](evals/README.md) explains the redacted measurements and historical replay.

```sh
python3 -B -m unittest discover -s skills/task-budget/evals
```
