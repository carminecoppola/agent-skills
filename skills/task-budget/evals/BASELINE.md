# Baseline · 2026-12-29

GitHub [PR 1](https://github.com/carminecoppola/agent-skills/pull/1) open, mergeable, two successful checks. Clean local tree and origin agree. Main 21e223f, experiment/focused-edit ab29982 (5f99021 and ab29982 ahead, 17 files, +949/−15). No AGENTS.md in the repository. Research branch starts at ab29982. Apache-2.0.

macOS, Python 3.14.8, Codex CLI 0.180.0-alpha.5.1. Offline discovery passed 19 tests. The original analyzer found four independently verified runs, zero observed quota crossings, zero interruption requests. See [historical pilots](README.md) for individual timings, conditions and frozen inputs. No new model turns.

## Architecture at ab29982

SKILL.md supplies chat guidance. budget.py starts a stdio JSONL client, initializes experimental capabilities, opens an ephemeral thread and reads account limits. policy.py fixes Decimal thresholds at startup, validates each snapshot atomically and retains omitted windows in sparse updates. The controller handles streamed items and requests an interrupt on crossing or stale data, then reads quota before any follow-up. focused.py provides bounded file tools and optional macOS tests. record.py writes private recovery notes and opt-in event traces. summary.py renders the terminal and report.html. CI runs discovery and replays the traces on Linux/Python 3.10.

## Protocol evidence

[Official guide](https://developers.openai.com/codex/app-server/) and [upstream app server](https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md#isolated-dynamic-tools). Recheck the installed contract with `codex app-server generate-ts --experimental --out NEW_DIR`. The [RPC registry](https://github.com/openai/codex/blob/main/codex-rs/app-server-protocol/src/protocol/common.rs) and local bindings agree on these names.

- thread/start accepts model, ephemeral, explicit instructions, environments and experimental isolatedDynamicTools with standalone dynamicTools. Older servers may ignore the flag. The current protocol excludes inherited model instructions, MCP and built-ins, with managed hooks still possible. The response exposes isolation, instructionSources, thread.ephemeral and thread.environments, without a complete tool inventory.
- Offline probe with an empty temporary CODEX_HOME, no credentials and zero or one dynamic tool returned true isolation, true ephemeral, empty environments and instructionSources, null path. This tests startup only. No turn/start, account read or model request.
- turn/start accepts input and effort. item/tool/call is a server request with thread, turn and call identity. turn/interrupt requests cancellation. A successful RPC reply alone is insufficient to confirm it. Observe turn/completed and its status.
- account/rateLimits/read provides a multi-bucket view and legacy snapshot. account/rateLimits/updated is account-scoped. [Upstream conversion](https://github.com/openai/codex/blob/main/codex-rs/app-server-protocol/src/protocol/v2/account.rs) rounds used_percent to i32. No sequence or freshness proof in the local window schema.
- thread/tokenUsage/updated provides total, last and nullable modelContextWindow. Use cumulative totalTokens once. Cache and reasoning fields are breakdowns. A notification count is a proxy for activity, not an exact request count.
- Local ThreadGoalSetParams exposes tokenBudget, ThreadGoal exposes tokensUsed and timeUsedSeconds, and ThreadGoalStatus includes paused, usageLimited and budgetLimited. Native goal support needs a separate compatibility test. The isolated workflow uses a fresh ephemeral thread.

## Audit and acceptance gates

| Priority | Finding at baseline | Acceptance |
|---|---|---|
| P0 | Isolated text skips the focused confirmation. Both skip other response checks. | Reject incomplete or contradictory startup before sending input. |
| P0 | Synchronous tests block the event consumer. A tool request ID can equal a client request ID. Raw errors can disclose data. | Simulate cancellation during a test, late replies, concurrent calls, collisions and malformed frames. |
| P1 | Only quota is guarded. Complete duplicate notifications refresh the timer. | Bound observed tokens, elapsed time, calls and reserves independently. Report stale, requested and terminal states. |
| P2 | Reads repeat full content. Replace checks then writes with a race window. Tests buffer all output. | Bound repeated reads, verify identity, stage before review, use bounded cancellable tests. Document residual filesystem races. |
| P3–P4 | Manual mode choice and handwritten recovery. | Offline explicit scope routing and validated local recovery. |
| P5–P6 | Two paired comparisons, one CI platform. | Frozen corpus with negative controls, independent oracles, privacy-safe analysis and offline CI matrix. Live runs require explicit approval. |
