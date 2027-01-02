# Execution model and limits

```mermaid
flowchart TD
    U[Explicit task and permissions] --> P[Local preflight]
    P --> T[Initialize App Server and verify thread]
    T --> Q[Read account windows and fix thresholds]
    Q --> G[Session guard]
    G --> R[Start managed turn]
    R --> M[JSONL event loop]
    M --> G
    M -->|Authorized tools| F[Focused files and optional test worker]
    F -->|Result or cancellation| M
    G -->|Limit observed| I[Request interruption once]
    I --> M
    M -->|Terminal event| A[Read quota and process late events]
    A -->|Allowed follow-up| G
    A -->|Successful isolated repair| L[Validate functions and test a temporary copy]
    L --> B
    A -->|Finish or stop| S[Private checkpoint and optional metrics]
    F --> B[Private proposal]
    B --> V[Review diff and verify]
    V -->|Explicit decision| W[Apply or roll back]
```

## Decision record

- **Authority.** The controller owns one new ephemeral thread. It checks the response before sending evidence. Isolated modes require affirmative isolation, no instruction sources, empty environments and an ephemeral thread without a path. Missing fields fail closed. The protocol does not enumerate every internal capability. Dynamic requests are checked by turn, namespace, call ID and local allowlist. Managed hooks and host configuration are outside this boundary. See [protocol evidence](evals/BASELINE.md).
- **Guard.** Each window starts at used percentage U. The task target is U + (100 − U) × fraction / 100. A reserve lowers that ceiling to 100 − reserve when earlier. A missing requested window, reset, decreased reading or inconsistent snapshot prevents further work. Sparse notifications update only present windows. Duplicate or partial notifications alone cannot extend the no-progress deadline. Growing tokens extend it only with a complete quota reading, so a flat meter does not stop an active turn and missing quota data still does. A step longer than the deadline can still be interrupted. No server timestamp establishes freshness.
- **Timing.** The monotonic session clock includes inter-turn waits. It excludes startup and may overrun while blocked on local I/O, a final RPC or shutdown. An expired deadline, stale data or reached threshold latches the first cause. The client asks for interruption once, then waits up to ten seconds for terminal status. An acknowledgement alone proves only receipt. A completed turn can race the request. An unconfirmed run requires manual review.
- **Units.** Account percentage points, cumulative token counts, model context capacity and monetary cost are distinct. The controller does not estimate price. A token budget can only react to reported totals. Late usage from a completed turn in the same thread can trigger a stop during a follow-up. Each turn still needs its own usage event when a token threshold is configured. A notification after the last read can remain invisible. The account meter can reflect other sessions. No hard quota or token cap is claimed.
- **Tools.** Repeated reads return a compact response. One additional changed snapshot can include just the changed files. One unique replacement per target and explicit reference files bound context. Test execution uses a single worker. The event loop retains authority over results, sends and file changes. Late results are discarded after cancellation. A working subprocess is asked to stop and its process group is killed on timeout. A blocked OS call or escaped child can outlive that request. Workspace commands are controlled by Codex and may already be executing when observed.
- **File safety.** Focused mode accepts small UTF-8 regular files in the current directory. It rejects links, ambiguous matches and changed identities, permissions or contents. The same-directory replacement preserves ordinary mode bits. Controller-owned artifacts are checked for external changes before replacement. Ownership, ACLs and extended attributes may change. The final check and atomic rename are separate operations. Use a quiet workspace and trusted local proposals. Multi-file application is sequential. A crash between a write and journal update can leave incomplete metadata. Inspect current files before any recovery.
- **Recovery.** Markdown is a manual note. JSON checkpoints contain private goals, actions, measurements and focused input fingerprints. Explicit recovery checks file content and permissions before starting a new read-only thread. It does not replay tools. Staged and distributed workspace recovery requires manual review. Keep notes and proposals outside the repository. Metrics exclude task text and paths by design. Review shared fields such as the model name and usage before publishing.
- **Adaptive routing.** Explicit text, file and workspace scopes avoid another model call. Unknown dependencies or oversized inputs require a new decision. History guides the preview. Quota can block the selected mode. No automatic permission escalation.
- **Function repair.** One isolated turn receives selected functions and relevant imports. Tests and references remain local. The controller checks syntax and signatures, stages a private proposal and runs the trusted test on a copy. A failed test or expired deadline blocks automatic application. The deadline is checked around local verification. The local runner has its own ten-second timeout. The final account read precedes this test.
- **Precision.** A fixed arithmetic context preserves the product of two percentages with up to 100 fractional digits each and the division by 100. This avoids allocating precision proportional to a user-supplied exponent. The [historical generated patch](evals/runs/threshold-0f320e9/README.md) remains an experimental artifact.

## Compatibility and validation

| Component | Evidence |
|---|---|
| Historical controller | Live pilots on macOS, Codex CLI 0.180.0-alpha.5.1 |
| Current controller | 74 local offline tests on macOS, Python 3.13.3 and 3.14.8. The synthetic server exercised the real macOS runner, application and rollback. See [live interruption](evals/runs/stop-9104de5/README.md) and [isolated repair](evals/runs/threshold-0f320e9/README.md) for earlier revisions. |
| Focused tests | macOS sandbox-exec only. Local synthetic process cancellation and bounded output checked. Requires trusted test code. The profile restricts networking, writes and selected paths. It is not a general untrusted-code sandbox. |
| Hosted CI | The [PR checks](https://github.com/carminecoppola/agent-skills/pull/2/checks) cover Ubuntu 3.10 and 3.13, Windows 3.13 and macOS 3.13. The [merged controller](https://github.com/carminecoppola/agent-skills/actions/runs/52637270642) passed all four jobs on 2be4010. This evidence predates the candidate evaluation changes. |
| Benchmark watchdog | POSIX process groups. Offline test coverage on macOS. Separate from controller execution. |
| Other Codex releases | Experimental APIs may change. Run --doctor and validate startup with --plan. |
| Agensi | [Setup guide](https://www.agensi.io/learn/installation) covers local skills and MCP. Local scripts require Python, filesystem access, subprocesses, a signed-in CLI and intact relative paths. MCP delivery alone does not establish those capabilities. Verify packaging and Apache-2.0 distribution terms before listing. No integration test or marketplace publication. |

The [Agent Skills guide](https://developers.openai.com/codex/skills/) documents the manifest and search paths. The local package needs no third-party runtime dependency. A temporary project-local copy passed the offline diagnostic and text preflight. The [benchmark protocol](evals/PROTOCOL.md) distinguishes offline checks from live results.
