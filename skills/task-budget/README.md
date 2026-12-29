# task-budget

Use the skill in a regular Codex chat for concise, budget-aware work. Run the optional Python controller for a separate session with automatic interruption on observed quota thresholds.

## Install

From the collection root, copy `skills/task-budget` into `.agents/skills/` in the target project. Start a new Codex chat and invoke `$task-budget` with your task and a percentage of the remaining plan quota. Remove the copied folder to uninstall.

The controller requires Python 3.10+ and a signed-in Codex CLI with the App Server quota interface. Tested on macOS with Codex CLI 0.180.0-alpha.5.1. From the target project root:

```sh
python3 .agents/skills/task-budget/scripts/budget.py --check
python3 .agents/skills/task-budget/scripts/budget.py --percent 5 "Review the latest change for regressions"
python3 .agents/skills/task-budget/scripts/budget.py --isolated --percent 10 "Check this calculation: 5% of the remaining quota when 20% is used"
python3 .agents/skills/task-budget/scripts/budget.py --isolated --percent 5 "Review this function: def percent(x): return float(x)" --follow-up "Suggest two regression tests" --follow-up "Propose a fix"
```

The first command reads quota without a model turn. The second runs a read-only review with plugins, apps, web search and delegation disabled in that session. The isolated mode uses only supplied text with brief instructions and no tools. The controller starts a fresh ephemeral thread. It cannot interrupt the chat that launched it.

Repeat `--follow-up` for additional messages in the same thread. The controller checks the quota after each turn and skips remaining messages after a threshold, interruption or failure. Each summary uses the original quota baseline and cumulative thread token counts.

## Plan, edit and resume

For a small change, repeat `--edit-file` for writable files and `--reference` for read-only context. Use UTF-8 files in the current directory, with at most 12 KB per file and 12,000 characters in total. The isolated session can read these files together and replace one unique block per target. This mode requires Codex support for isolated dynamic tools.

```sh
python3 .agents/skills/task-budget/scripts/budget.py --percent 5 \
  --edit-file policy.py --edit-file summary.py --test-file check.py \
  "Fix the percentage round trip and run the tests"
```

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

The local checkpoint records the goal, the latest completed message, observed file edits, commands and exit codes, and the next step. Review it and the working tree before starting a new session. It can contain private code, paths and secrets. Keep it local. The JSON trace contains timing, quota, outcome and token counts. Review it before sharing. Neither file is uploaded automatically.

## Measurement and limits

For each available plan window the controller fixes a threshold at startup. With 20% used and a 5% budget, the threshold is 24% used. The first window to reach its threshold triggers an interruption request. The controller also requests interruption after 30 seconds without a complete quota update. A turn can finish before the first update or during interruption. Plan usage is shared across sessions, and a displayed change of zero can hide consumption.

The controller writes model text to stdout and an Italian summary to stderr. Add `--report budget.html` to save a standalone HTML report alongside the terminal summary. Choose a new file name. The report compares 5% and 10% thresholds against the same account reading. Only the selected percentage controls interruption.

Exit code 0 means the turn completed below the observed thresholds. Code 2 indicates interruption, an incomplete turn, a reached threshold, a focused session with no applied edit or a missing or failed requested test. Code 1 indicates an unavailable measurement or unconfirmed status.

## Prototype results

See the [public experiment](evals/README.md) for the verified workspace repair, the timing trace and the procedure for reproducing the results.

A three-turn isolated development review used 883 total tokens (661 input, 222 output). The displayed account usage remained at 34% for five hours and 5% for seven days. The active 5% budget was not reached. The 10% comparison used the same readings. Offline tests exercise interruption and skipped follow-ups at both percentages. The one-point excess in the interruption tests is synthetic.

Run the offline checks from the collection root:

```sh
python3 -B skills/task-budget/evals/test_budget.py
```
