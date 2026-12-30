# Refactor · schema 2 · one paired observation

The [protocol](../../PROTOCOL.md) was frozen at `4b59984` with controller `385ee07`. The two fresh runs used the frozen `refactor` case, seed 43, Workspace (A) then Focused Editing (C), gpt-6.2-sol, low effort, Codex CLI 0.180.0-alpha.5.1, Python 3.14.8 and macOS arm64. Both had a 70,000 observed token threshold, 120 seconds and 5% of remaining quota per window. The supervising conversation was active. Initial cache state and other account activity were uncontrolled.

| Recorded measure | A | C |
|---|---:|---:|
| Total tokens | 50,258 | 1,552 |
| Input | 49,864 | 1,384 |
| Cached input | 46,987 | 0 |
| Input minus cached input | 2,877 | 1,384 |
| Output | 394 | 168 |
| Reported reasoning | 0 | 0 |
| Process time (ms) | 14,204 | 7,976 |
| Observed tool calls | 7 | 3 |
| Completed and independently verified | Yes | Yes |
| Threshold reached or interruption requested | No | No |

The paired difference was 48,706 total tokens (96.91%) and 1,493 uncached input tokens (51.89%). Cache is included in input. The comparison covers one small task with different tool access and instructions. It yields no estimate of subscription savings or interruption latency.

## Reproduce correctness

Use Python 3.10+ and Git from the skill directory. The [offline test](../../test_refactor_evidence.py) checks the original prompt, oracle and input hashes, reconstructs the frozen files with the existing runner, applies each patch in isolation and checks the public assertion, independent oracle and shared helper. Both outputs have the same AST and differ in two blank lines. The test uses no account or model.

```sh
python3 -B -m unittest discover -s evals -p test_refactor_evidence.py -v
```

The [A patch](A/refactor.patch) and [C patch](C/refactor.patch) contain only changes to the public fixture. The table is a summary of the original measurements. Raw telemetry, account readings, checkpoints and workspace paths remain private. The public test reproduces correctness, while the table supports arithmetic checks of the reported differences.
