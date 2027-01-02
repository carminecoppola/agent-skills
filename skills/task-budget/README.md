# task-budget

Use the skill in an existing chat for advisory guidance. Start a native Codex TUI with an absolute rollout budget, or use the separate Python controller for observed account thresholds and Focused Editing.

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

## Command line

On macOS or Linux, from the project root after installation, expose the optional command without editing your shell configuration. Use a new link and keep the installed skill directory in place.

```sh
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/.agents/skills/task-budget/scripts/task-budget" "$HOME/.local/bin/task-budget"
export PATH="$HOME/.local/bin:$PATH"
task-budget status
task-budget advisory --percent 5
task-budget managed --preflight --adaptive text --percent 5 "Check the change"
```

On Windows, use `python -B .agents/skills/task-budget/scripts/activation.py status`. The `managed` subcommand forwards its arguments to the existing controller. The original `scripts/budget.py` commands remain available. On uninstall, remove the link you created before moving the skill directory. Check its target with `readlink` first. The PATH change lasts for this shell only.

## Native session

```sh
task-budget codex --doctor
task-budget codex --budget-units 15000 --cd . --no-alt-screen
```

The doctor checks the CLI version, embedded TUI flags and feature activation with `features list`. It opens no TUI and reads no account quota. For a different project, use the same `--cd` on both commands. The launcher accepts `--model`, `--cd`, `--no-alt-screen` and an optional initial prompt. It passes settings only to this invocation and keeps the normal Codex approval policy. Use a fresh session. The launcher starts no supervisory model or RPC client.

The reviewed versions are Codex CLI `0.180.0-alpha.5.1` and `0.180.0`. The first passed local CLI diagnostics on macOS and the [pinned App Server test](https://github.com/carminecoppola/agent-skills/actions/runs/53184943460) on Linux. The stable version has matching accounting and gate logic in the [source](https://github.com/openai/codex/blob/cc8ab2ea5654c15673ca3095fee461c88429a0c3/codex-rs/core/src/rollout_budget.rs#L114-L165). Its binary and interactive enforcement on both versions remain unverified. The feature is under development. The launcher refuses unknown versions, missing flags and disabled features. Use `task-budget advisory --percent 5` for an explicit guidance preview.

The budget applies to the session. With unit weights, the fallback charge is uncached input plus output. A provider can supply its own units, and hooks can add charges. The gate checks posted usage after a response. Exactly reaching the limit can still allow more work. In-flight requests can overshoot. This setting does not reserve account quota, restrict the context window or guarantee a token ceiling. The launcher disables budget reminders in the model context. [Accounting and gate](https://github.com/openai/codex/blob/60f833706f78dd3b923817d27484e6c6b1d79684/codex-rs/core/src/rollout_budget.rs#L114-L165)

The launcher refuses `codex --percent 5` before probing the CLI. A percentage guard would require a reliable account baseline, fresh readings for each window and a native check before admitting the next request. The existing skill cannot arm this mechanism inside an already running chat. Exit code 2 signals invalid arguments and 3 signals an unavailable native mode. Once launched, the TUI supplies the exit status.

## Quickstart

Run the examples from the target project root after installation. Use a disposable project for the sample below. The controller needs Python 3.10+, a signed-in Codex CLI on PATH and a compatible App Server. The local preflight needs only Python. The doctor checks the installed CLI schema without a turn. Check reads account quota and plan checks a fresh thread without generating tokens.

```sh
budget=.agents/skills/task-budget/scripts/budget.py
python3 -B "$budget" --preflight --adaptive text "Check a calculation"
python3 -B "$budget" --doctor
python3 -B "$budget" --check
python3 -B "$budget" --plan --percent 5 "Review the latest change for regressions"
```

**Advisory chat.** Start `codex` in the project, select `$task-budget` or use `/skills` in the CLI or IDE extension. Enter the following in the chat. The existing session can follow the instructions and report available measurements. For account-based interruption, explicitly start a separate managed session. See [skill discovery](https://learn.chatgpt.com/docs/build-skills).

```text
$task-budget Review the latest diff for one regression. Use 5% of remaining quota as a planning target. Do not start another session.
```

**Managed Workspace.** The following commands spend quota. Run directly in your terminal to avoid a supervising AI turn. A controller started from a chat opens another thread. Both the supervising conversation and managed work can consume resources. The reported thread tokens cover the managed work only. The first example is read-only. Use the second only for authorized workspace edits. The token threshold counts cached input again on every model call. The recorded [workspace repairs](evals/README.md) used 50,258 to 56,731 tokens on small tasks, and a 15,000 threshold would have stopped every traced one after its first tool calls. Choose a higher value for larger projects.

```sh
notes="$(mktemp -d ../task-budget.XXXXXXXX)"
python3 -B "$budget" --percent 5 --max-tokens 70000 --max-seconds 120 \
  "Review the latest diff for one regression"
python3 -B "$budget" --write --percent 5 --max-tokens 70000 --max-seconds 120 \
  --checkpoint "$notes/workspace.md" "Fix the failing regression test and summarize the changes"
```

**Focused Editing.** In an empty disposable project, create this example. The public check should fail before the edit. The proposal stays outside the project. Use the macOS example with a trusted Python test. On other platforms omit `--test-file check.py` and run the test separately after review. Use a fresh notes directory for each task.

```sh
printf '%s\n' 'def clamp(x, low, high):' '    return max(low, min(x, high - 1))' > app.py
printf '%s\n' 'from app import clamp' 'assert clamp(3, 0, 3) == 3' > check.py
python3 -B "$budget" --preflight --edit-file app.py --test-file check.py "Fix the inclusive upper bound"
python3 -B "$budget" --edit-file app.py --test-file check.py --stage "$notes/proposal.json" \
  --percent 5 --max-tokens 15000 --max-seconds 120 "Fix the inclusive upper bound and run check.py"
python3 -B "$budget" --diff "$notes/proposal.json"
```

After reviewing a ready proposal, apply and check it. Rollback is a separate choice.

```sh
python3 -B "$budget" --apply "$notes/proposal.json"
python3 -B check.py
```

```sh
python3 -B "$budget" --rollback "$notes/proposal.json"
```

**Stop and resume.** Use observed limits to request interruption. The controller can overshoot between updates. For a resumable example, use an isolated task and a new JSON checkpoint. Only after a confirmed incomplete run, inspect the checkpoint, validate it and explicitly request a new read-only thread with a fresh budget.

```sh
python3 -B "$budget" --isolated --percent 5 --max-seconds 30 --max-tokens 1000 \
  --checkpoint "$notes/resume.json" "Explain how to test an inclusive clamp function"
```

```sh
python3 -B "$budget" --resume-check "$notes/resume.json"
python3 -B "$budget" --resume "$notes/resume.json" --percent 5 --max-tokens 15000
```

Ctrl+C can leave an unconfirmed state. Review the files and status manually before taking further action. Workspace, staged, completed and unconfirmed runs require separate review. For a new task use a fresh path. Repeat `--follow-up` for additional planned turns in the same supported session.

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
| `--stale-seconds` | Default 30 seconds per turn without progress. Progress is a changed complete quota reading, or growing tokens together with a complete reading. Repeats and partial readings alone do not refresh this timer. Nothing is reported while a command runs or a long answer is generated, so set it above the longest step you expect. |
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

For each available plan window the controller fixes a threshold at startup. With 20% used and a 5% budget, the threshold is 24% used. The first window to reach its threshold triggers an interruption request. The controller also requests interruption after 30 seconds without observed progress by default. A turn can finish before the first update or during interruption. Plan usage is shared across sessions, and a displayed change of zero can hide consumption. Whole-number readings are coarse when little quota is left. With 95% used, a 5% budget can only stop at 96%, which is 20% of what is left. The controller warns when this at least doubles the chosen share. Use `--max-tokens` for a finer limit.

The controller writes model text to stdout and a short summary to stderr. Add `--report budget.html` to save a standalone HTML report alongside the terminal summary. Choose a new file name. The report compares 5% and 10% thresholds against the same account reading. The effective quota target also reflects any configured reserve.

Exit code 0 means the turn completed below the observed thresholds and any required verification passed. Code 2 indicates interruption, an incomplete turn, a reached threshold, missing token events with a token limit, a focused editing session with no proposed edit or a missing or failed requested test. Code 1 indicates a controller error, unavailable quota or unconfirmed status.

## Prototype results

See the [public experiment](evals/README.md) for the verified workspace repair, the timing trace and the procedure for reproducing the results.

A three-turn isolated development review used 883 total tokens (661 input, 222 output). The active 5% budget was not reached. The 10% comparison used the same readings. Offline tests exercise interruption and skipped follow-ups at both percentages. The one-point excess in the interruption tests is synthetic.

Run the offline checks from the collection root with Git installed. The [research guide](evals/README.md) explains the redacted measurements and historical replay.

```sh
python3 -B -m unittest discover -s skills/task-budget/evals
```
