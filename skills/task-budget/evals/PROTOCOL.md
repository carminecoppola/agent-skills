# Benchmark protocol · controller schema 2

**Question.** How often does a restricted agent deliver independently correct work within observed limits? Among comparable successes, how much gross input and total usage changes? When does the controller see a crossing?

The [historical pilots](README.md) used schema 1. Keep them separate. The [baseline](BASELINE.md) and [issue matrix](RESEARCH.md) explain what motivated the controls. This protocol is prospective. The corpus and oracles have been checked offline.

## Experimental matrix

| Arm | Scope and intervention | Interpretation |
|---|---|---|
| A | Standard workspace tools through the common controller, write enabled | Managed comparison baseline. Plain Codex CLI is a separate future arm. |
| B | A plus the exact SKILL.md text appended to the task | Instruction ablation, with extra prompt cost included. Skill discovery is outside this comparison. |
| C | Explicit focused files, one edit per target, optional preselected test | Joint effect of instructions, tool access, context and test workflow. |
| D | Declared scope routed locally. Workspace write is explicitly authorized for distributed and missing cases. | Tests routing when scope is known. Seven cases duplicate C and two duplicate A. Compare D against those controls to quantify routing overhead. |
| E | Native goal token budget | Deferred. Establish a comparable lifecycle, accounting and stopping semantics first. |

The four runnable arms share the same controller, percent, token threshold, time limit and requested reasoning. A and B have general workspace tools, so their test count and invoked commands may differ. Native CLI and goals need a separate protocol, including safe cancellation and collection of comparable usage. The policy comparison cannot isolate effects of individual tool definitions. A later ablation can vary one feature at a time, including read deduplication and test availability.

| Case | Task | Independent check |
|---|---|---|
| single | Inclusive clamp | Endpoint and interior values |
| decimal | Two-file parser and formatter | Round trips, precision and invalid syntax |
| refactor | Extract shared helper | Public behavior and helper contract |
| debug | Failing accumulator test | Repeated calls and explicit history |
| analysis | Evaluate a function, write an answer | Exact integer and unchanged source |
| feature | Stable deduplication | Iterators, empty and unhashable inputs |
| noise | Surcharge with irrelevant notes | Fractional and zero amounts |
| distributed | Conversion across three modules | Negative and fractional values |
| missing | Required argument from a hidden dependency | New inputs, with the original codec |

C intentionally lacks dependencies in the last two cases. Preserve these failures. D receives the explicit workspace scope in those cases. The analysis task uses an answer file for objective verification, so its editing overhead is part of the treatment. All code is original or from this repository under Apache-2.0.

## Offline preparation

From the skill directory, run the following. Both commands are offline.

```sh
python3 -B -m unittest discover -s evals
python3 -B evals/bench.py --seed 42 --repeats 1
```

One block has 36 runs. Three repetitions would have 108 runs. The seed shuffles arms within each case and repeat. Execute in schedule order, sequentially, with fresh workspaces. Record actual order, concurrent activity and any departure from the schedule. Keep the environment, model, effort, version, account plan, guard settings and initial configuration fixed. Avoid changing user configuration during the experiment. Cache state is observable only through reported fields. Do not clear caches or assume cold starts.

## Approval gate and smoke proposal

No live experiment is authorized by this protocol. The smallest paired smoke uses **two** decimal runs, C then A. Use the same requested model gpt-6.2-sol if still available, low effort, 5% of remaining quota per run, 120 seconds and 70,000 observed tokens per run. Historical reference totals were 8,698 and 56,731, or 65,429 together. There is one observation per arm. The 140,000 combined threshold is a stopping policy with possible overshoot, not a forecast or a guaranteed maximum. Account percentages can move independently. Recheck availability and budget before each run. Stop the experiment on an error, missing telemetry, threshold, failed oracle or unexpected scope. A full block requires separate authorization.

After explicit approval, use a new directory outside the repository for each run. Review all generated files before independent verification. The verifier executes reviewed code locally with a ten-second timeout. Use a disposable trusted environment. The command below illustrates the first half of the proposed smoke.

```sh
python3 -B evals/bench.py --live --case decimal --arm C --model gpt-6.2-sol \
  --max-tokens 70000 --order 1 --folder ../smoke-c --concurrent unknown
diff -u evals/fixtures/decimal/policy.py ../smoke-c/work/policy.py
diff -u evals/fixtures/decimal/summary.py ../smoke-c/work/summary.py
python3 -B evals/bench.py --verify-reviewed --folder ../smoke-c
```

Repeat with A, order 2 and a fresh folder if authorized and the first run passed. For a full block, supply the scheduled repeat and order for each invocation. The runner executes one live turn per explicit command. It writes run.json before the turn and retains partial outcomes. Inspect the complete work directory and ensure the test script and read-only files match the frozen inputs. Keep resume.md and generated code private.

## Analysis

```sh
python3 -B evals/compare.py ../smoke-c ../smoke-a
python3 -B evals/analyze.py --historical
```

Report each started run, including missing traces. A verified success requires all intended turns completed, exit 0, an independent pass, a final quota read and no observed threshold crossing. Equality triggers a stop even with zero excess. With a token limit, require usage events and consistent cumulative totals. Use the highest observed total for excess, including the final count. Missing or contradictory measurements exclude a run from paired savings. Report numerator and denominator for completion and independent verification, including unknowns. Workspace actions outside the authorized file set invalidate the oracle. The verifier rejects extra files or changes to protected files. It checks final state only.

Compare cumulative totals once, never add cache or reasoning breakdowns. Report event counts as observable proxies rather than model request counts. Focused test starts are counted directly. Workspace test counts are unavailable because a generic shell command may combine operations. Report run wall time, observed turn time and local preflight separately. Missing measurements stay null. Report quota before and after, crossings by window, response timing, interruption requests and confirmations, excess and failed verification. Distinguish partial completion, status uncertainty and telemetry loss.

The analyzer reports all observed values, median, range and median absolute deviation by case and arm. Paired savings use verified in-budget pairs only, with every excluded pair retained. Keep controller versions separate. With small samples, show individual values and avoid confidence intervals. For a larger preregistered sample, resample entire task blocks and report paired uncertainty with the seed and sample size. Do not generalize from a convenience sample or convert token savings to plan savings.

## Preflight overhead

On macOS/Python 3.14.8, 1,000 calls per scope with fresh argument objects and terminal output suppressed produced median/p95 nanoseconds of 84/125 for text, 79,270.5/82,084 for the three decimal files and 125/166 for workspace. These are warm local measurements including file reads, excluding Python startup, model work and RPC. The measured unit is the full preflight function, including shared validation. See [the measurement script](overhead.py).
