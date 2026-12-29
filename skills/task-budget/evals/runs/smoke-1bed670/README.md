# Decimal smoke · schema 2 · controller 1bed670

One paired run on macOS, Python 3.14.8, Codex CLI 0.180.0-alpha.5.1, gpt-6.2-sol, low effort. C ran first and A second. Both used the same frozen inputs, prompt and independent oracle, 5% of remaining quota, 70,000 observed tokens and 120 seconds per run. See the [protocol](../../PROTOCOL.md). The development conversation was active. Other account activity was uncontrolled.

| Observation | C · Focused | A · Workspace |
|---|---:|---:|
| Input tokens | 8,403 | 54,626 |
| Cached input | 5,983 | 50,204 |
| Input minus cached input | 2,420 | 4,422 |
| Output tokens | 239 | 343 |
| Total tokens | 8,642 | 54,969 |
| Usage notifications | 5 | 4 |
| Observed tool calls | 4 | 5 |
| Time to terminal event | 9.462 s | 11.079 s |
| End-to-end controller time | 11.008 s | 12.445 s |
| Preflight | 169,750 ns | 1,000 ns |
| Five-hour used | 68% → 68% | 75% → 75% |
| Weekly used | 16% → 16% | 17% → 17% |
| Independent verification | Pass | Pass |

Both repairs passed the independent oracle after review. The parser implementations differed. The formatter changes matched. Neither run crossed an observed threshold or requested interruption. The shared meter changed between runs. Its readings cannot attribute quota consumption to either task.

Focused used 46,327 fewer total tokens (84.28%). Subtracting cached input from gross input gives a difference of 2,002 tokens (45.27%). This arithmetic does not establish billing or plan savings. The pair repeats one historical task with a revised controller. No claim about typical savings or real interruption latency follows.

From the skill directory, recompute the pair offline.

```sh
python3 -B evals/compare.py evals/runs/smoke-1bed670/C evals/runs/smoke-1bed670/A
```

Only the reviewed measurement traces and benchmark metadata are included. Private checkpoints and work directories stay local.
