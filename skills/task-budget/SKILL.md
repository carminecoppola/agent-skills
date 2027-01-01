---
name: task-budget
license: Apache-2.0
description: Use when the user explicitly sets a task budget, asks to conserve Codex tokens, or wants to protect remaining plan quota. For a percentage, use the remaining quota at task start unless the user specifies another basis.
---

# Task budget

1. Establish the smallest verifiable outcome. Identify the budget unit and scope. Keep plan quota, task tokens and context capacity distinct.
2. In an existing chat, `$task-budget 5% Fix this bug` is advisory. Use only available measurements. The skill cannot arm or change a runtime budget mid-turn. Never infer percentages from token counts or promise a hard cap. Use `scripts/task-budget advisory --percent 5` for a local preview.
3. For a new interactive session, offer `scripts/task-budget codex --doctor` and an explicit native limit such as `scripts/task-budget codex --budget-units 15000`. The user runs these in a terminal. The native budget uses rollout units, can overshoot and cannot enforce an account percentage. For observed account thresholds, Managed Session starts a separate read-only session by default. Do not start a second agent or resend the task without explicit authorization.

   `python3 scripts/budget.py --percent 5 "Review the changed function and identify one regression"`

   For a self-contained prompt, add `--isolated` to omit inherited tools and instructions. Use `--check` alone to inspect available quota without a model turn. Repeat `--follow-up "next message"` to share one budget across planned turns.
4. Before starting, state the smallest useful result, the optional follow-up and the evidence behind the estimate. Use `--plan` for a no-generation preview. The controller defaults to read-only. With explicit edit permission, repeat `--edit-file` for small changes to named files. On macOS, add `--test-file check.py` for an authorized, self-contained Python test. Use `--write` for broader workspace access. Use `--checkpoint` for a private recovery note and `--metrics` for a content-free trace.
   For an offline diagnostic use `--doctor` or `--preflight --adaptive text|files|workspace` with the declared scope. For budget controls and recovery consult [the controller guide](README.md). Token and time thresholds request interruption when observed. Use `--stage` for private proposals and review with `--diff` before explicit application. Never apply or resume without authorization.

   For named Python functions with a trusted self-contained test on macOS, use `--repair-file` with `--max-tokens`, `--test-file` and `--stage`. Check the selection with `--preflight`. Use `--function` to disambiguate. Request `--apply-tested` only with explicit permission for automatic application. See [the repair workflow](README.md#repair-a-python-function-with-a-short-prompt).

5. Search narrowly, read only relevant ranges, filter logs locally and reuse prior results. Avoid redundant calls and delegation. Reserve room for a focused verification.
6. Before extending the scope, check the remaining budget. Stop at the agreed threshold or when reliable measurements become unavailable in a managed run. Show a short summary in the user's language with task status, available token counts, initial and current quota, threshold and remaining margin for each window. Mark missing values as unavailable. Include any unfinished step. If using the controller, relay its summary and link the report when generated with `--report new-file.html`.
