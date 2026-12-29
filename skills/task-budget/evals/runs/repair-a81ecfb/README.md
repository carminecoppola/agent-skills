# Isolated repair · controller a81ecfb

One live turn on the [decimal fixture](../../fixtures/decimal), with the same excerpt as the [diagnosis](../diagnosis-d48c4ca). Only the first instruction changed. Codex CLI 0.180.0-alpha.5.1, macOS, Python 3.14.8, gpt-6.2-sol, low effort, no tools. The controller used a 1,000 observed token threshold, 30 seconds and 5% of remaining quota.

The turn completed in 5.378 seconds. One notification reported 421 tokens (244 input, 177 output including 22 reasoning). No interruption or excess. Account readings stayed at 90% and 19%.

The two returned functions were reviewed and applied verbatim to disposable copies. The original check.py passed all three tests. The independent decimal oracle in corpus.py passed. The full offline suite passed 57 tests with only policy.py and summary.py replaced in a separate copy. The three decimal tests are included in the 57. No model-side tool or test runs took place. The original trace is unchanged. The verification outcome is documented here.

Replay offline from the skill directory. Use a new directory outside the repository.

```sh
python3 -B evals/analyze.py evals/runs/repair-a81ecfb/metrics.json
cp -R evals/fixtures/decimal ../decimal-replay
git -C ../decimal-replay apply --no-index "$PWD/evals/runs/repair-a81ecfb/repair.patch"
python3 -B ../decimal-replay/check.py
```

This single result measures generation with human-controlled offline application and verification. It does not establish a general success rate or account quota saving.
