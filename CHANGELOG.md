# Changelog

## v0.3.0 · experimental candidate

- Add `task-budget codex --budget-units` with CLI capability checks, an embedded Codex TUI and a per-invocation native budget. Reject percentage enforcement and unavailable capabilities before launch. The interactive path is tested with a CLI fixture.
- Verify the real App Server against a simulated HTTP provider. The control completed after two requests. The enforcement case stopped at 35 observed units on a limit of 30 with one request and `sessionBudgetExceeded`.

- Count growing tokens with a complete quota reading as progress. A flat account meter no longer stops an active turn after 30 seconds.
- Raise the token threshold in the workspace examples from 15,000 to 70,000. Recorded workspace repairs used 50,258 to 56,731 tokens.
- Show all controller messages, notes and reports in English. Older JSON checkpoints keep their meaning.
- Name the cause of common failures, such as a missing Codex CLI, a rejected or unanswered request and an unreadable file. Raw Codex errors stay hidden.
- Warn when whole-number quota readings can stop the session only at twice the chosen share or later, also with `--check`.
- Add a local command for mode diagnostics, advisory previews and direct access to Managed Session and Focused Editing. Preserve the existing Python controller interface.
- Add a reproducible native budget experiment using the official Codex App Server and a loopback provider. The experiment checks provider request counts and the terminal error code independently.

## v0.2.0 · experimental candidate

### Evaluation and distribution

- Add a project-local quickstart, offline reproduction instructions and a staged external validation plan.
- Preserve two native verification failures and one independently verified Workspace/Focused refactor pair. Replay four source patches offline. Keep the two original oracles and verdicts intact.
- Publish measurement projections with recorded quota outcomes. Exclude raw account readings and targets. Keep the original traces private.
- Add a POSIX benchmark watchdog with triplet-wide preflight, private logs, process-group cleanup and simulated failure tests. The skill and controller are unchanged from the merged implementation.

### Controller changes in PR 2

- Require affirmative isolation and ephemeral thread evidence. Reject unsupported tools and redact raw RPC errors.
- Add reserve percentages, observed token and elapsed-time thresholds, tool and test limits, explicit model and effort, and a no-progress deadline.
- Handle concurrent test execution and late notifications. Bound repeated reads and output. Record interruption outcomes separately.
- Add local preflight, read-only focused scope, private staged proposals, diff, controlled apply and rollback.
- Add JSON checkpoints and explicit logical recovery with input verification.
- Add schema 2 traces, nine benchmark cases, verification-gated analysis, offline demonstration and CI matrix.
- Add an optional focused read reserve and an isolated Python function repair workflow with a local test and opt-in application.
- Preserve tiny positive quota margins with bounded Decimal arithmetic. Reject percentages with more than 100 fractional digits after trailing zeros.
- Check the session deadline before local verification and application. Record proposal outcomes in checkpoints and test the full repair and rollback path with a synthetic server and real macOS runner.
- Preserve the original commands for direct focused edits and Markdown notes. The new stale policy treats unchanged readings as no progress.

## PR 1 · ab29982

Introduced isolated focused editing for named files, read-only references and preselected macOS tests. Published two paired historical comparisons.

## Initial prototype · 21e223f

Added the chat skill, percentage-based controller, local reports, multi-turn quota checks, private notes and original experimental protocol.
