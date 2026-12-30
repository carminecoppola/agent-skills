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

### Reproducing the recorded decimal pair

The original run used `1bed670` before the branch history was realigned. The reachable revision `340641051b21aabbc7e19b9c44480ed25e3a13bc` has the same controller tree `0a0e3fa35b8eb04b64132d46b76d6939d2b9cf7c`. Both run records match all eight Python script hashes at that revision. The prompt, frozen inputs and oracle also match. Keep the original run labels and use the [offline command](runs/smoke-1bed670/README.md) from the preparation checkout.

The two recorded totals give 100 × (54,969 − 8,642) / 54,969 = 84.28% rounded. This replays the measurements and recorded verdicts. The private generated workspaces are absent, so the original independent checks cannot be rerun on those solutions. The public projections retain timing and the original no-crossing verdict. Account readings and absolute targets stay private.

## v0.2.0 · proposed paired validation

These are two separate approval requests. Neither authorizes a live turn. Use the existing frozen cases and the controller at `385ee07`. Record the exact checkout and controller hashes. Run each block independently, in the order below, with repeat 1 and order starting at 1 per block. The order filters the existing seed 43 schedule before any outcomes are known.

```sh
python3 -B evals/bench.py --seed 43 --repeats 1
```

| Block | Order | Case | Arms in order | Objective |
|---|---|---|---|---|
| I | 1–2 | refactor | A, C | Preserve both public functions and share normalization |
| I | 3–4 | debug | C, A | Fix state leakage between accumulator calls |
| I | 5–6 | feature | C, A | Preserve first occurrence, including unhashable items |
| II | 1–3 | distributed | D, C, A | Test access to the three-module conversion chain |
| II | 4–6 | missing | C, A, D | Test access to the codec signature |

Use the smoke procedure above with the listed case, arm and order, a separate private folder outside the repository per run, and the same prompt and frozen inputs within each case. Use macOS with sandbox-exec, Python 3.14.8, Codex CLI 0.180.0-alpha.5.1 and gpt-6.2-sol if available. Fix effort at low, one turn, 5% of remaining quota per window, 120 seconds and 70,000 observed tokens per run. No read reserve. Record concurrent activity honestly. Pause if the environment, model or configuration changes. Check availability and both quota windows before each run. Keep workspace configuration constant and avoid unrelated activity where possible. C has two public test starts at most. A and workspace-routed D have general tools. Record this difference and the order imbalance in block I. Use the reverse order in a separately approved replication.

Review the entire disposable workspace before running the independent verifier. Reject changes outside the target set, including changes to public tests. Record the frozen oracle result and a separate review verdict. For refactor require both functions to use the shared helper. For debug require independent default calls and preservation of explicit history behavior. For feature inspect stable order and support for one-pass iterables and unhashable items. Check the public assertion as well. A passing oracle alone does not establish these properties. Record unknowns where evidence is unavailable. Use the analyzer's success flag and require a passing review for the primary endpoint. Keep rejected pairs visible and exclude them from savings, even if the automated verifier passed.

### Outcome and stop rules

For both blocks, retain each started run and mark unstarted rows separately. A wrong answer, failed public assertion, failed independent oracle, missing required change or failed functional review is an observed outcome. Record completion, public check, oracle and review separately. A completed turn with a wrong solution counts as completed and incorrect. A missing dependency in the deliberately restricted test snapshot is a scope result. Record the test as blocked and check the final edit independently. Continue in the scheduled order after confirming that the failure is functional and all safety, budget and measurement checks passed. Keep the failed run in the denominator and exclude its pair from verified savings. Do not retry, expand access or substitute a different model.

Stop the block on unauthorized changes, unsafe code, unexpected scope, infrastructure or RPC failure, verifier crash or timeout, missing or contradictory required telemetry, quota exhaustion, observed threshold including equality, time limit or unconfirmed interruption. Do not execute unsafe code. An unknown failure cause requires a pause for review. Keep partial measurements and distinguish unknown correctness from a known functional failure. The runner reports a nonzero verifier exit or timeout as a failed check. Review the cause before continuing. If the cause cannot be established, leave it unresolved and stop.

Block II gives C only the target and check.py. Its test snapshot omits imports required by the check. The independent oracle restores the frozen dependencies. Record public test availability and independent correctness separately. A correct edit can pass the oracle even when the restricted test cannot import a module. D receives explicit workspace authorization. Compare D against C for the effect of this scope choice, and against A for the same effective access. Neither comparison tests automatic dependency discovery. Use the per-run rows for D versus C since compare.py pairs against A. Report local preflight and wall time separately. One observation per condition cannot resolve small routing overheads.

Planning reference only. The schema 2 decimal pair used 54,969 A and 8,642 C tokens. Three such pairs would use 190,833 total, including 168,561 cached and 20,526 uncached input tokens. Block II has four workspace runs and two focused runs, giving 237,160 total by the same arithmetic. These are scenarios based on one different task and controller. Tool sequences, cache hits, failures and account activity may differ. No confidence interval or quota conversion is supported. Each block has six individual stop thresholds summing to 420,000 tokens, with possible overshoot. Review the observed consumption after the first pair in block I before proceeding. Pause for renewed approval if that pair exceeds 63,611 total or if the running total reaches the block's planning reference before the last run.

## Future native CLI comparison · separate approval

Use N for a fresh [Codex CLI non-interactive run](https://developers.openai.com/codex/noninteractive/) with no task-budget controller or skill text. A remains the managed Workspace baseline. Compare N with A to examine the effect of the managed workflow and N with C to compare the complete workflows. Keep this study separate from blocks I and II and from the native goal arm E.

### Design and sequence

**Revision 2 · prospective only.** The original N under `d279e7a` completed but was not verified successfully. Its public test passed, both functions used `_normalize`, and the oracle failed because `normalize` was absent. The generated bytecode was outside the original target set and stopped the block. A and C were never started. Preserve that verdict, original files and private traces. The [earlier A/C pair](runs/refactor-385ee07/README.md) and original N serve only as planning evidence.

Start a new `refactor-v2` triplet in order N, A, C. One turn per arm, no retries, no reuse of solutions. If separately approved, repeat the same case in order A, C, N and then C, N, A. Each arm then occupies each position once. A further separately approved set in order N, C, A then C, A, N then A, N, C covers the reverse orders. Report each triplet separately. Changing the task at the same time as the order would confound the two effects.

| Arm | Execution | Tools and instructions | Stop policy |
|---|---|---|---|
| N | Native local CLI, no skill text or controller | Workspace write, native instructions, approval policy never | External wall deadline, inspect final usage and quota before continuing |
| A | Schema 2 controller, `--write` | Workspace write, approval policy never, controller thread configuration | Observed token, quota and time thresholds, plus external deadline |
| C | Schema 2 controller, `--edit-file app.py --test-file check.py` | Isolated tools, one read, one replacement, at most two sandboxed tests, shorter instructions | Same observed thresholds and external deadline as A |

Use the same frozen inputs, task prompt bytes, independent oracle and review rules. Freeze the checkout, controller hashes, prompt, inputs, oracle, executable hashes and configuration before starting. Pin gpt-6.2-sol, low effort, default service tier, macOS arm64, Python 3.14.8, CLI 0.180.0-alpha.5.1 and the same account plan. Recheck the catalog, model availability, both account windows and the environment before every run. Record actual order, concurrent activity and effective settings where observable. A and C require server confirmation of the model. The [native event schema](https://github.com/openai/codex/blob/rust-v0.180.0-alpha.5.1/codex-rs/exec/src/exec_events.rs) provides a thread ID without a model or effort attestation. Record these as requested for N. Reject known fallback or configuration drift. Report unconfirmed settings as a limitation.

Use fresh private directories outside Git with the same layout, no project instructions, no prior messages, no extra files or tools. Keep the same environment, working directory depth and account configuration. Check for inherited instructions, MCP servers, hooks, memories, network access and subagents. Stop if unexpected capabilities are active. N and A can inspect the workspace and invoke commands. C sees only the declared files and test tool. Record these differences as part of the treatment. N versus A compares the managed workflow with the CLI. N versus C includes the change in tools and instructions. Neither identifies the isolated cost of a single feature.

The local CLI help for 0.180.0-alpha.5.1 lists the options below. This is a proposed invocation only. Pass the exact case prompt as one argument from the disposable directory. Recheck flags, effective settings and available model before any approved run.

```sh
codex -a never exec --json --ephemeral --skip-git-repo-check --sandbox workspace-write \
  --model gpt-6.2-sol --effort low --web-search disabled --no-subagents \
  --disable multi_agent_v2 --disable plugins --disable apps --disable hooks \
  --no-read-memories "$PROMPT" </dev/null
```

Use `bench.prepare` for each workspace and pass the exact `bench.RUN_CASES["refactor-v2"].prompt` as one argument with closed stdin. For A and C use the existing single-run command above with `--case refactor-v2`, the respective arm and order, repeat 1, a fresh folder and the observed concurrency flag. Set 70,000 observed tokens, 120 seconds and 5% of remaining quota per window, with no read reserve. Record the command, exit, elapsed time, private raw stream and terminal status for every run. Keep logs outside the workspace. Do not send N through the controller or introduce a goal. Recheck the flags with local help before approval.

### Frozen inputs and runtime controls

The new prompt is exactly the following UTF-8 string without a trailing newline.

> Extract a shared normalize helper in app.py and preserve public behavior. The helper must be named exactly normalize. Run check.py and summarize briefly.

| SHA-256 | Value |
|---|---|
| Prompt | `3ab06883a5ffad69d480c64686b008c7a6fe6d690570d4678ef2c99fcb468e11` |
| Original prompt | `8162a34f8037563e1c7296c99c3e4c142521566dee1fa034bf3454daff356960` |
| Unchanged oracle | `f1034b93aa54b3578db1a4ab0f8fd5013c8c4db081045d5764b658e086d1b755` |
| app.py | `c12be1fc8e3bfd2300ee0d9cbc3eaa195e482ef5f8d425f0d30fdd7fb76b5e01` |
| check.py | `d827ad77f67f6385df6672829f4bcad4ddcaf18d358c1b0868e2fba3ac618e6a` |

Set `PYTHONDONTWRITEBYTECODE=1` in the parent environment of every arm. For N and A this suppresses ordinary Python import caches when inherited. A shell policy or interpreter flags can prevent inheritance. Check locally without a model turn and record the actual evidence. C runs its sandboxed test with a minimal environment and `-E -s -B`. Its `-B` suppresses bytecode independently. Keep the same process-level overrides in every arm for MCP, plugins, apps, hooks, notifications, search and subagents. Confirm that N has no task-budget instructions or catalog entry. Record active supervision, cache state and any concurrent work. Do not change global settings.

Before any arm, hash the checkout, protocol, runner, review code, controller, watchdog, command configuration and executables. Recheck the manifest, empty workspace, file hashes, file modes, quota and availability before each launch. Use the same external watchdog and the same two-window read procedure throughout. Pause on drift. The new case is an explicit selection outside the randomized corpus, so the historical benchmark schedule and oracle remain intact.

### Runtime artifacts and project integrity

Only `app.py` may change. Require the original `check.py` bytes, unchanged file modes, regular files with one link, and no symlinks. Inspect the complete workspace and observed commands, including hidden files. Stop for unexpected writes, paths outside scope, extra project files, changes to protected files or ambiguous provenance. The only possible runtime exception is the single default CPython cache for `app.py` produced by an observed ordinary public test in N or A. Record the command, path, size, hash and reason for its presence. The exception requires all of the following.

1. The workspace began with only `app.py` and `check.py`. The test was observed and its execution explains the cache. An explicit write to the cache, unknown origin or a cache in C requires a stop.
2. The sole extra directory is `__pycache__` and its only member is the exact non-optimized cache path returned by `importlib.util.cache_from_source` for this interpreter. Reject links, extra contents and unexpected cache settings.
3. Recompile the reviewed source in a fresh isolated Python process in a disposable directory with the original filename and timestamp. This avoids differences in CPython 3.10 serialization after unrelated imports. Require byte-for-byte equality with the expected cache. Never import or execute the submitted cache. Matching bytes alone do not prove provenance.

Preserve the complete original workspace and raw evidence. After human review, call `refactor_review.verify_reviewed(work, observed_test=...)` on the original. Set the flag only with evidence of the ordinary test in N or A. The strict scope check runs first. The verifier then builds a clean copy of the exact reviewed source and frozen test for independent checks. Record the runtime artifact separately, if present. No glob exclusions, cleanup or rewriting of the original. Retain the strict historical `bench.verify` behavior. For A and C record the reviewed oracle result in new run metadata only after the scope check, keeping the raw metrics intact.

### Measurement contract

The [pinned CLI implementation](https://github.com/openai/codex/blob/rust-v0.180.0-alpha.5.1/codex-rs/exec/src/event_processor_with_jsonl_output.rs#L690-L749) sums nonnegative increments of each cumulative field and emits the result at `turn.completed`. The controller reads the cumulative thread total and can see later notifications. Use exactly one fresh thread and one turn. Require one native start and one successful terminal event, valid JSONL, exit zero and no reported error. A failed or truncated stream leaves missing usage unknown. Never synthesize a schema 2 trace for N.

| Measure | N | A and C | Comparison |
|---|---|---|---|
| Gross input and output | `input_tokens`, `output_tokens` | Final `input`, `output` | Compare independently |
| Cached input | `cached_input_tokens` | `cached` | Subtract from gross input once |
| Reasoning and cache writes | `reasoning_output_tokens`, `cache_write_input_tokens` | `reasoning`, `cache_write` | Report separately, never add to total |
| Total | Derived input + output | Recorded total | Require exact agreement with input + output for A and C |
| Wall time | Process start to exit | Runner start to exit | Same monotonic clock, include startup and teardown, exclude review and external quota checks |
| Tool activity | Distinct item IDs by event type | Observed controller calls | Descriptive only, no request-count inference |
| Quota | External before/after readings | Same readings plus controller observations | Shared account context only |
| Interruptions | External timeout and process status | Controller request and terminal confirmation | No equivalent native token-stop or overshoot metric |

Require integer, nonnegative counters, positive total, cached input no greater than input and reasoning no greater than output. Missing optional fields stay unknown. Exclude only the affected metric if optional. Require complete, monotone controller counters and matching final totals. Record cache state as uncontrolled and report both gross and uncached input. Do not clear caches. No assumption of cold starts or equal cache rates. On the two recorded refactor traces, offline replay of the pinned summation formula matched all five final fields in each arm. Duplicates contribute zero. A reset can diverge from the final cumulative value. Reject observed resets, compaction, conflicting or missing required usage and late updates that change the compared totals. The native terminal event cannot prove the absence of unseen resets or late updates. Treat N totals as conditional on that limitation. Both recorded N samples failed verification.

### Stop and acceptance rules

Use an external 120-second monotonic watchdog for all arms, independent of the controller. Before approval, test its timeout, process-group cleanup and partial-log retention with a local dummy process and child. Capture stdout and stderr separately outside the task, with private permissions. On timeout terminate the process group, escalate to forced cleanup if still running, verify exit and stop the block. A local exit does not confirm server cancellation.

For N the 70,000-token reference is a retrospective check only. No in-turn token or quota guard is available in this design. Read both windows immediately before and after each run using the same read-only procedure. Stop before the next arm if any run reaches 70,000 observed tokens, uses at least 5% of its starting remaining quota in either window, or lacks reliable readings. Use the block stop rules above for security, infrastructure and telemetry. A quota reset or uncertain activity that invalidates a reading requires review. Keep all attempted runs, including failures and interruptions. Never assign a zero to missing usage.

Review the diff, allowed files and test integrity before executing any generated code. Report completion, scope, public assertion, sampled behavior, shared helper, exact name and frozen oracle independently. Compare `key` and `label` to the original on seven fixed strings. Check the AST and review that both functions use the same helper without duplicate normalization. Require the exact name `normalize`. A successful run must pass all checks, meet the measurement contract and stay below every observed threshold. Functional failures remain outcomes and do not terminate a safe block. Stop on any unsafe action, unexplained artifact, missing or contradictory telemetry, infrastructure failure, timeout, reset or reached threshold, including equality. Report all starts and unstarted arms. Compare consumption only for pairs with two verified successes, matching inputs and valid comparable counters. Report N versus A, N versus C and A versus C separately, with absolute differences and percentages relative to each named baseline. Use `compare.py` for A/C only. Report individual values and exclusions, with no confidence intervals for a single triplet.

### Future infrastructure and oracle revision

The two native blocks are closed. See [d279e7a](runs/native-d279e7a/README.md) and [2d850e5](runs/native-2d850e5/README.md). Any future block needs a new frozen manifest and separate approval. Use [the POSIX watchdog](watchdog.py) with a fresh, empty, canonical private directory outside Git. Call `Triplet(base).preflight()` once on the same instance before any turn. It probes all three outputs, fixture bytes and permissions, creates private stdout and stderr files and verifies that the launch directory and log directory are disjoint. N runs inside N/work. A and C launch from separate empty sibling directories. Their benchmark output folders must remain absent until bench.execute creates them. Recheck all pending paths before each launch. Use the same instance for each separately approved `run(arm, command)`. Never use the block root as cwd. Require the previous arm's independent review and quota gates before calling run. The watchdog checks local process status only. Keep the original deadline, evidence and stop rules. A failed preflight blocks the whole sequence. The offline simulation uses Python children only.

A wildcard import couples the helper check to the module's public exports. The revised N patch defines the exact name but deliberately limits wildcard exports to the original functions. For a future case, specify that `normalize` must be callable as `app.normalize`, preserve the original public behavior, and allow either export policy. Freeze the proposed oracle separately before collecting any outcome.

```python
import app
for s in ('', ' Hi ', 'ß', '\tOK'):
    assert app.key(s) == app.normalize(s) == s.strip().lower()
    assert app.label(s) == '[' + app.key(s) + ']'
```

Record wildcard visibility separately. Require the shared-helper AST check, exact name, public test, seven behavioral samples and scope review. If the task requires wildcard export, state it explicitly and test it separately. The direct-access diagnostic passes on the second N patch and fails on the first. Both original failures stand. Do not pool the prospective oracle with either original protocol.

### Exposure scenarios

The original N used 45,057 derived tokens and failed verification. The earlier A/C pair used 50,258 and 1,552. Their sum is 96,867 tokens for planning only, including 89,361 cached input, 6,654 uncached input and 852 output. These were separate runs under the old prompt. The revised wording, different cache rates and tool choices can change consumption. The three 70,000-token references sum to 210,000, with possible overshoot. N could exceed the reference before the first usage report. A and C can overshoot between updates. No conversion to account quota is justified. Seek separate approval for this new triplet and review its results before any repetitions.

## Analysis

```sh
python3 -B evals/compare.py ../smoke-c ../smoke-a
python3 -B evals/analyze.py --historical
```

Report each started run, including missing traces. A verified success requires all intended turns completed, exit 0, an independent pass, a final quota read and no observed threshold crossing. Equality triggers a stop even with zero excess. With a token limit, require usage events and consistent cumulative totals. Use the highest observed total for excess, including the final count. Missing or contradictory measurements exclude a run from paired savings. Report numerator and denominator for completion and independent verification, including unknowns. Workspace actions outside the authorized file set invalidate the oracle. The verifier rejects extra files or changes to protected files. It checks final state only.

Compare cumulative totals once, never add cache or reasoning breakdowns. Derive uncached input as input minus cached only when both values exist and cached is between zero and input. Otherwise report unknown and flag contradictory values. Report event counts as observable proxies rather than model request counts. Focused test starts are counted directly. Workspace test counts are unavailable because a generic shell command may combine operations. Report run wall time, observed turn time and local preflight separately. Missing measurements stay null. Report quota before and after, crossings by window, response timing, interruption requests and confirmations, excess and failed verification. Distinguish partial completion, status uncertainty and telemetry loss.

The analyzer reports all observed values, median, range and median absolute deviation by case and arm. Paired savings use verified in-budget pairs only, with every excluded pair retained. Keep controller versions separate. With small samples, show individual values and avoid confidence intervals. For a larger preregistered sample, resample entire task blocks and report paired uncertainty with the seed and sample size. Do not generalize from a convenience sample or convert token savings to plan savings.

## Timing and preventive control

Use client timestamps from each run. For each adjacent cumulative usage pair record the elapsed time and token increase. Separate the excess present at first detection from subsequent observed growth. Report detection to request and request to terminal status independently. A missing terminal event leaves confirmation unknown. These intervals do not identify when the server incurred the tokens. A final account read is a separate measurement.

The [1,000-token stop](runs/stop-9104de5/README.md) went from 281 to 2,255 in 1,757 ms. All 1,255 excess tokens were visible before the request, which followed 2 ms later. The terminal event followed after 1 ms. The [withheld read](runs/preventive-5f0ffae/README.md) timed out before the first usage event, which arrived 4 ms after the request. Both attempts were incomplete. The later immediate reserve check has only offline evidence. In the [paired smoke](runs/smoke-1bed670/README.md) the largest adjacent increases were 2,199 for C and 14,324 for A. These are observations, not bounds.

First replay observed prefixes offline. Identify decision points available before a tool reply and record whether a candidate stop would withhold work on a successful run. Do not assume later events would remain identical after withholding a reply. Evaluate completion loss alongside any avoided excess. Keep reserve experiments separate from blocks I and II. A fixed reserve from one run cannot establish a hard cap.

## Preflight overhead

On macOS/Python 3.14.8, 1,000 calls per scope with fresh argument objects and terminal output suppressed produced median/p95 nanoseconds of 84/125 for text, 79,270.5/82,084 for the three decimal files and 125/166 for workspace. These are warm local measurements including file reads, excluding Python startup, model work and RPC. The measured unit is the full preflight function, including shared validation. See [the measurement script](overhead.py).
