# Experimental release candidate · v0.3.0

Review the [changelog](CHANGELOG.md), [installation guide](skills/task-budget/README.md) and [limitations](README.md#limits-and-contributions). Verify the offline checks, the four-job matrix and the native experiment separately. The experiment uses fixed synthetic responses and a real App Server in a disposable Linux container. Its scope is the behavior of the server at a native budget threshold.

The [first attempt](https://github.com/carminecoppola/agent-skills/actions/runs/53182692967) stopped at locked dependency resolution. The [second](https://github.com/carminecoppola/agent-skills/actions/runs/53183317954) confirmed the budget error but the internal sandbox denied the control command. The [third](https://github.com/carminecoppola/agent-skills/actions/runs/53184943460) used the restricted external sandbox for both turns. Both original oracles passed. The test recorded two requests for the control and one for enforcement, with 35 units derived from the first usage event. Compilation took about 6 minutes 35 seconds. The target directory used 5.9 GiB and Cargo home used 4.8 GiB. The test took 0.61 seconds.

The launcher has a local CLI capability check and a simulated process test. A real interactive turn and its provider accounting remain outside the verified scope. The tagged v0.2.0 release remains the published version.

The [native workflow](.github/workflows/m8-native-budget.yml) checks out the pinned Codex revision and applies the [test patch](.github/m8/native-budget.patch) in the runner. The [build script](.github/m8/prepare.sh) verifies the normalized lockfile before compiling offline. The [isolated runner](.github/m8/isolated.sh) validates Docker settings before launch and removes its container on exit. The test uses a mock HTTP provider and the official restricted external sandbox policy within that container. The experiment runs only on its dedicated branch, with an explicit trigger for retries.

## Historical release proposal · v0.2.0

**Status** Local candidate for review. The proposed public branch is `release/v0.2.0-candidate` based on main at `2be4010`. Keep the private preparation branch and raw archives local. The candidate contains reviewed evidence, not the preparation branch history. Publication, integration, tags and live experiments each require authorization.

## Proposed release notes

**task-budget** lets a Codex user set a percentage of remaining plan capacity and optional token, time and tool thresholds. The chat skill offers guidance. A separate controller can request interruption on an observed crossing, limit focused edits to named files and preserve a private recovery point. Use the [offline demo](README.md#try-it-offline) before installing. The [quickstart](skills/task-budget/README.md#quickstart) marks which commands spend quota.

**Validated offline.** The merged controller has tests for quota arithmetic, missing telemetry, isolation checks, interruption races, bounded reads, staged application, rollback and recovery. The candidate adds private log and directory preflight for all three benchmark arms and process-group tests with simulated children. The focused Python runner requires macOS and trusted tests. See [compatibility](skills/task-budget/ARCHITECTURE.md#compatibility-and-validation).

**Preliminary observations.** The [decimal smoke](skills/task-budget/evals/runs/smoke-1bed670/README.md) recorded 84.28% fewer total tokens and 45.27% fewer uncached input tokens for Focused versus managed Workspace. The [refactor pair](skills/task-budget/evals/runs/refactor-385ee07/README.md) recorded 96.91% and 51.89% respectively. Each pair has one verified result per arm. Scope, instructions and tools differ. Cache state was uncontrolled. The [1,000-token stop](skills/task-budget/evals/runs/stop-9104de5/README.md) reached 2,255 before cancellation. The [withheld read](skills/task-budget/evals/runs/preventive-5f0ffae/README.md) stopped at 281 after a telemetry timeout. Both were incomplete.

**Open questions.** The two [native attempts](skills/task-budget/evals/runs/native-2d850e5/README.md) failed the original oracle. Neither produced a comparable pair. Typical savings, native CLI advantage, reliability on large repositories, the benefit of scope routing and subscription savings remain untested. Observed thresholds can be exceeded. A process exit cannot prove remote cancellation. Keep checkpoints private and review edits after interruption. See the [limitations](skills/task-budget/ARCHITECTURE.md) and [protocol](skills/task-budget/evals/PROTOCOL.md).

## Integration and release gates

1. [PR 1](https://github.com/carminecoppola/agent-skills/pull/1) merged into main at [62c442a](https://github.com/carminecoppola/agent-skills/commit/62c442a08844843a6c5f8587b1322ca2bea5a81a). Its tree matched `2d6f88e`. [Main CI](https://github.com/carminecoppola/agent-skills/actions/runs/52636933177) passed 21 tests and verified four historical traces before PR 2 was retargeted.
2. PR 2 retained merge base `2d6f88e`, all 35 ordered commits, 61 file hashes and the reviewed diff. The [PR rerun](https://github.com/carminecoppola/agent-skills/actions/runs/52575095221/attempts/5) passed on the same content. GitHub retained the original synthetic merge ref. The actual [merge commit 2be4010](https://github.com/carminecoppola/agent-skills/commit/2be401032bdd591b6934ccc5e5faadacbd419ac7) has parents `62c442a` and `385ee07` and the same tree as `385ee07`. [Main CI](https://github.com/carminecoppola/agent-skills/actions/runs/52637270642) passed with 74 tests on macOS, 73 on each Ubuntu version and 72 on Windows. The earlier macOS cancellation was due to hosted runner capacity. Keep sandboxed test execution explicitly macOS-specific.
3. Reproduce the [offline checks](README.md#try-it-offline) and [measurements](skills/task-budget/evals/README.md#public-evidence-and-replay) from a clean checkout. Compare candidate scripts, manifest and license against main. Verify the two native failures and the two managed successes by replaying the source patches. Review the candidate diff, public projections and archive contents. Prior main history contains historical account readings. Distribute a clean snapshot for the release bundle. A new commit cannot erase data from older public revisions.
4. After authorization, run the full [CI matrix](.github/workflows/validate.yml) on the exact candidate. Check the installed paths and macOS runner. Require all jobs to pass before release. Earlier CI covers the merged controller only.
5. Review the approved tree, release notes and privacy checklist before creating a tag or publishing. Include the license, skill manifest, scripts, installation guide, limits, offline demo, protocol and sanitized evidence. Keep private checkpoints, raw streams and generated workspaces outside the bundle. Publish the exact revision and archive checksum.

## External validation

**Stage 1 · offline onboarding.** Invite three independent reviewers to install the candidate in disposable projects, run the demo and replay the four refactor patches. Collect OS, Python and Git versions, commit, setup friction, elapsed setup time and any reproducible failure. Ask for a minimal synthetic example instead of private files. Check that the reviewer can distinguish a successful replay of a failed oracle from a successful model solution. Include at least one macOS environment for the focused runner. Record skipped checks separately.

**Stage 2 · realistic tasks.** Before seeing outcomes, select two public Python repositories with compatible licenses, pinned commits, reproducible offline dependencies and passing baseline tests. Record provenance and build commands. Choose one localized regression and one change spanning modules per repository. Include a dependency outside the focused file set. Freeze the task text, permitted paths, test snapshot, independent regression tests and full suite. Require the regression test to fail before the fix and the baseline suite to pass. Use separate disposable copies. Review code before executing it. Exclude secrets, network access and private project material. Publish fixture hashes and instructions for obtaining upstream sources under their original terms.

**Stage 3 · optional live pilot.** Ask for separate approval and a measured budget per tester and block. Start with one paired A/C task per tester. Alternate A → C and C → A between testers. Hold model, effort, CLI, account, environment and prompt constant within each pair. Require fresh workspaces and no reuse of solutions. If approved separately, complete four tasks with two arms each per tester, eight runs per tester. Balance order by task and tester. Keep native controls and routing experiments separate. Record cache state, competing activity and deviations. Never ask a tester to share credentials or account readings.

**Acceptance and reporting.** Report all planned, started, completed, verified and unstarted arms. Primary endpoint is verified completion within observed limits among starts. Require permitted changes, independent regression and full-suite passes, structural review, valid terminal telemetry and no observed crossing. Record public test availability separately. Retain functional failures and continue only after the [safety gates](skills/task-budget/evals/PROTOCOL.md#outcome-and-stop-rules). Stop on unsafe actions, missing or contradictory telemetry, infrastructure errors, threshold equality or excess, resets or uncertain cancellation. Review every proposed publication with the tester. Publish task-level gross and uncached input, output, total, wall time, interruptions and excess. Compute paired differences only for verified successes. Keep unmatched failures visible. With small samples show individual results and avoid population estimates.

## Drafts for review

### GitHub

**Can a Codex client preserve a task budget while still verifying a repair?**

The experimental task-budget controller restricts file access, observes token and account thresholds and preserves a private recovery point. Two historical comparisons passed independent checks. The new controller has an offline demo and a nine-case benchmark proposal. We need feedback on missing telemetry, interrupted tests and cases where focused access is insufficient. Run the synthetic demo and share a reproducible failure without uploading private logs.

### Reddit

**I measured two small Codex repairs with restricted file access**

One repair used 52,710 total tokens with workspace tools and 2,913 with focused tools. A second used 56,731 and 8,698. Both passed independent checks. These are individual runs, with a different verification workflow in the first pair. The shared meter never reached the threshold. Which tasks would make a useful negative control for a restricted coding agent?

### LinkedIn

**Budget-aware coding agents need a correctness check.**

In two specific Codex repairs, a narrower tool set reduced observed total tokens by 94.5% and 84.7%. The shared account meter could not establish equivalent savings. The next experiment includes missing dependencies, independent tests and interrupted runs. The open-source project includes a synthetic demo that can be run without credentials.

[Project and protocol](https://github.com/carminecoppola/agent-skills)
