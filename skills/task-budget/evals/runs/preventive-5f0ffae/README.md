# Withholding focused file delivery · controller 5f0ffae

One live attempt on the [same decimal repair](../stop-9104de5/README.md), same prompt and frozen inputs, model, effort, 1,000 observed token threshold, 5% remaining quota and 120 seconds. Set --read-reserve 1974 from the prior 2,255 − 281 step. This single observation is a heuristic.

The client withheld the first read reply. The one-second wait for usage expired. The client requested interruption at 2,783 ms with cause telemetry. The first usage event arrived at 2,787 ms with 281 tokens. Interrupted status arrived at 2,790 ms. The final quota read stayed at 86% and 19%. No files changed and no tests ran. The previous run changed one file. Both tasks were incomplete.

Observed excess fell from 1,255 to zero. The timing is consistent with usage delivery depending on a tool reply, but cannot establish server causality. The timeout path triggered before the estimate could be evaluated. The later offline change 008f7d2 stops at the read request if the reserve alone exceeds the threshold. It has no live measurement.

From the skill directory replay each version separately with `python3 -B evals/compare.py evals/runs/preventive-5f0ffae` and `python3 -B evals/compare.py evals/runs/stop-9104de5`.
