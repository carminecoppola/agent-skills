# Roadmap and release proposal

**Proposed version** 0.2.0 experimental. This is a review candidate on a local branch based on PR 1. No release, merge, marketplace listing or promotion is implied.

1. Review the [baseline](skills/task-budget/evals/BASELINE.md) and [architecture](skills/task-budget/ARCHITECTURE.md). Resolve the PR dependency. Check the git diff for private files and keep historical traces unchanged.
2. With publication approval, submit the research branch for review. Require all offline CI jobs to pass. Check installer, manifest and script paths on each platform. Keep macOS test execution explicitly platform-specific.
3. With separate budget approval, perform the [two-run smoke](skills/task-budget/evals/PROTOCOL.md). Confirm actual isolation and independent correctness. Record incomplete and unsuccessful runs. Keep the evidence for any threshold crossing, including missing acknowledgements.
4. Review the release notes and privacy checklist. Publish only after explicit approval. Include the license, skill manifest, scripts, local usage guide, known limits and offline demo. Mark all current results by controller version.
5. Next research milestones include an authorized randomized block, separate plain CLI and native goal controls, repeated trials with fixed inputs, cancellation latency and overshoot under realistic work. Revisit automatic scope selection only if the measured outcomes support it.

Open engineering work includes atomic conflict detection beyond ordinary file replacement, stronger child process containment, telemetry freshness and cross-platform validation. The first release should characterize observed behavior. Defer claims of guaranteed stopping, portable test sandboxing or typical savings.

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
