# Native CLI · revised protocol 2d850e5

N completed one turn, exit 0. **Verification failed.** The revised prompt required the exact name `normalize`. Only app.py changed. The protected test and modes were preserved. Two ordinary runs of check.py and two imports left no bytecode. The parent had PYTHONDONTWRITEBYTECODE=1. The model shell variable itself was unobserved. Public checks, seven behavioral samples, the shared helper and name passed. The [patch](refactor.patch) limits `__all__` to key and label. The frozen wildcard import leaves normalize undefined, producing NameError.

| Input | Cached | Uncached | Output | Reasoning | Derived total | Wall time |
|---:|---:|---:|---:|---:|---:|---:|
| 67,413 | 64,862 | 2,551 | 530 | 13 | 67,943 | 17,796 ms |

The 36 native events contain one terminal usage record. macOS arm64, Python 3.14.8, CLI 0.180.0-alpha.5.1. Requested gpt-6.2-sol and low effort, without native attestation. No observed crossing. Cache and account activity uncontrolled. A's prelaunch watchdog rejected its log directory inside the runner cwd before starting a process. C was suspended. No retries. No eligible comparison. Original traces, account readings and manifests stay private.

## Offline replay

From the skill directory, inspect the four patches and run with Git and Python 3.10+.

```sh
python3 -B -m unittest discover -s evals -p test_refactor_evidence.py -v
```

The test replays this patch, the [original N](../native-d279e7a/README.md) and the separate [A/C pair](../refactor-385ee07/README.md). It checks the original oracle failures on both native patches. A passing test run confirms those expected failures. A separate diagnostic using `app.normalize` succeeds only on the revised patch. Neither verdict changes. The test reproduces source-level correctness, while the measurement table summarizes private events. Cached input and reasoning are included in their parent counts.
