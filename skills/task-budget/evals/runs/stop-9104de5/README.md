# Live interruption · controller 9104de5

One focused decimal repair, using the [same frozen case](../../corpus.py) as the paired smoke. The observed token threshold was 1,000, with 5% of remaining quota and 120 seconds as additional limits. This is a separate interruption experiment.

| Client time | Event |
|---:|---|
| 1,860 ms | First token notification, 281 total |
| 3,604 ms | First replacement in policy.py |
| 3,617 ms | Second token notification, 2,255 total |
| 3,619 ms | Interrupt requested for tokens |
| 3,620 ms | Terminal status interrupted |
| 4,111 ms | Explicit account read, 82% five-hour and 18% weekly, unchanged |

Observed excess was 1,255 tokens (125.5% of the threshold). The full observed excess was present at detection. No later usage notification was received before the final read. Client timing cannot establish the exact server-side stop time or final billing. The controller returned exit 2. Only policy.py changed in the disposable workspace. No test ran and the incomplete repair is excluded from successful tasks.

Recompute from the skill directory with `python3 -B evals/compare.py evals/runs/stop-9104de5`. The generic interrupt fields cover token stops. The quota-specific counts remain zero.
