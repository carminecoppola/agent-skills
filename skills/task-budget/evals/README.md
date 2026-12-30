# When does Codex report quota consumption?

These are historical schema 1 observations. The live reproduction commands below describe the original controller at ab29982. Use that revision for the historical workflow. For new runs use the [schema 2 protocol](PROTOCOL.md).

**Question.** Can a client observe a threshold crossing while a turn is still active, early enough to request interruption? A quota notification and a change in the reported percentage are separate observations.

## Pilot 01 · 28 December 2026

One real repair of the quota update logic on macOS, Codex CLI 0.180.0-alpha.5.1, gpt-6.2-sol, low reasoning, workspace write, 5% of remaining quota. The [trace](results/pilot-01.json) records elapsed client time. The independent verifier passed. The [frozen input](fixtures/policy.py) preserves the original defect.

| Metric | Observed |
|---|---:|
| Started tasks | 1 |
| Correct and within observed budget | 1/1 |
| Threshold reached | 0/1 |
| Observed overshoot | 0/1 |
| Confirmed quota-triggered interruptions | 0 |
| Total tokens | 52,710 |
| Input / output tokens | 52,448 / 262 |

| Client time | Cumulative tokens |
|---:|---:|
| Baseline | 0 |
| 4.427 s | 12,507 |
| 6.839 s | 25,838 |
| 8.173 s | 39,219 |
| 9.960 s | 52,710 |
| 10.607 s, explicit read | 52,710 |

All four notifications arrived before turn completion at 9.962 s. The percentages stayed constant. This run cannot establish the delay before a visible change, the accuracy of the account meter or the overshoot after interruption. The account was shared with the development chat. The controller observed the account only through the final explicit read.

## Pilot 02 · Focused edit

The [second trace](results/pilot-02.json) uses the same frozen file, prompt, model, reasoning level, budget fraction and independent verifier. The client exposes two tools in an isolated thread. The first reads both files together. The second replaces one unique block in the authorized file. The focused run defers test execution until after review. The workspace run also invoked the test in the model loop.

| Metric | Workspace write | Focused edit |
|---|---:|---:|
| Input tokens | 52,448 | 2,507 |
| Output tokens | 262 | 406 |
| Total tokens | 52,710 | 2,913 |
| Cumulative usage events | 4 | 3 |
| Time to turn completion | 9.962 s | 11.012 s |
| Independent verification | Pass | Pass |

Both files had SHA-256 `ef11bc91ad245dd9fc9378ee9abb703051565479bb3c175d8f5733e7cf610e07`. Input fell by 95.2% and total tokens by 94.5%. The initial usage event fell from 12,507 to 245 total tokens. The experiment changes the initial instructions, available tools and verification workflow together. It cannot isolate each effect or estimate typical savings. Neither run reached its quota threshold.

## Pilot 03 · Two files and tests

On 28 December 2026 both sessions fixed a real parsing and formatting bug in the [frozen inputs](fixtures/decimal). The same prompt, gpt-6.2-sol model, low reasoning, 5% budget and three tests were used. Focused ran first. Codex requested the preselected Python test after both edits. The workspace agent ran the same script through its standard tools. Independent verification used fresh copies of the original tests.

| Metric | [Workspace](results/decimal-workspace.json) | [Focused](results/decimal-focused.json) |
|---|---:|---:|
| Input tokens | 56,414 | 8,445 |
| Output tokens | 317 | 253 |
| Total tokens | 56,731 | 8,698 |
| Usage events | 4 | 5 |
| Time to turn completion | 10.832 s | 10.349 s |
| Independent tests | 3/3 | 3/3 |

Both output files were byte-identical across modes. Input fell by 85.0% and total tokens by 84.7%. The first usage event reported 12,415 input tokens with workspace access and 267 with focused access. The focused run had more events, with smaller cumulative inputs. The shared account meter cannot establish a percentage saving on plan quota. Neither run crossed its threshold.

To reproduce on macOS, run each command from the skill directory. Each live run consumes quota. Inspect both diffs before running the independent checks, which execute the generated code. Use unused paths.

```sh
python3 -B evals/paired.py ../decimal-focused focused
python3 -B evals/paired.py ../decimal-workspace workspace
diff -u evals/fixtures/decimal/policy.py ../decimal-focused/policy.py
diff -u evals/fixtures/decimal/summary.py ../decimal-focused/summary.py
diff -u ../decimal-focused/policy.py ../decimal-workspace/policy.py
diff -u ../decimal-focused/summary.py ../decimal-workspace/summary.py
python3 -B evals/paired.py ../decimal-focused verify
python3 -B evals/paired.py ../decimal-workspace verify
```

## Public evidence and replay

The eleven public measurement files are projections of the original schema 1 and 2 traces. They retain event times, token counts, tool names, outcomes and budget settings. Account readings and absolute targets are private. The `quota_redacted` record preserves the reviewed no-crossing verdict and final-read status. The analyzer can replay token and timing calculations. Rechecking quota arithmetic requires the private originals. Missing account quantities remain unknown.

## Reproduce

Run the [native and managed refactor checks](runs/native-2d850e5/README.md) for patch-level correctness. The [decimal smoke](runs/smoke-1bed670/README.md) replays the reported arithmetic and original verification outcomes. The [repair patch](runs/repair-a81ecfb/README.md) and [threshold patch](runs/threshold-0f320e9/README.md) have separate disposable replay procedures. The [interruption](runs/stop-9104de5/README.md) and [withheld read](runs/preventive-5f0ffae/README.md) are incomplete tasks. The [diagnosis](runs/diagnosis-d48c4ca/README.md) has a manual rubric.

From the skill directory, recompute the published result offline.

```sh
python3 -B evals/analyze.py evals/results/pilot-01.json
python3 -B evals/analyze.py evals/results/pilot-02.json
python3 -B -m unittest discover -s evals
```

For a live replication use a new output directory. The plan reads quota without generating tokens. The live step spends quota on one repair in a temporary workspace. Review the saved policy before running the independent verifier, which executes the generated Python code. Keep the recovery note private.

```sh
python3 -B evals/pilot.py ../pilot-plan --plan
python3 -B evals/pilot.py ../pilot-run --percent 5
diff -u evals/fixtures/policy.py ../pilot-run/policy.py
python3 -B evals/pilot.py ../pilot-run --verify
python3 -B evals/analyze.py ../pilot-run/metrics.json
```

For the focused variant use `python3 -B evals/pilot.py ../pilot-focused --focused --percent 5`, then repeat the diff, verification and analysis with `../pilot-focused` as the output directory.

The verifier checks rejection of malformed, decreasing and out-of-range readings without partial mutation, followed by valid sparse and complete updates. The live runner uses the default model. Record the version and model for each replication. A different model or plan may produce different results.

## Collecting ordinary work

Use `--metrics` on normal tasks. Record every started task, including failures, interrupted runs and traces with missing final reads. Use a predeclared independent test for correctness and mark `verified` true or false in the JSON only after running it. Leave unknown outcomes unset. Report each model, mode and budget separately. Avoid simultaneous sessions when possible and disclose concurrent activity. Review the trace before publishing.

The analyzer fixes each threshold at the initial used percentage plus the selected percentage of the remaining quota. It reports the first observed crossing during a turn or at a post-turn read, the maximum positive excess per window in percentage points, and verified completions within the observed budget. A crossing at exact equality has zero excess. A missing final read is incomplete. A threshold seen during a turn is an opportunity to request interruption. Compare the `interrupt` and `end` timestamps and status to establish the actual outcome. A crossing first seen after completion can only prevent subsequent turns.

The pilot is a single observation. Future reports should include the distribution of excess among crossings, interruption confirmation times, the proportion of tasks with independent verification and the count of inconclusive runs. Keep simulations out of the live dataset.
