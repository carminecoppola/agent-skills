# Isolated function repair · threshold

The original `scripts/policy.py` at 0f320e9 rounds a positive budget down to its starting value under limited Decimal precision. This can prevent a turn from starting. The [local test](check.py) failed before the repair at the tiny-fraction assertion.

One live turn on a disposable copy using the initial repair implementation, Codex CLI 0.180.0-alpha.5.1, macOS, Python 3.14.8, gpt-6.2-sol, low effort, 5% of remaining quota, 30 seconds, 1,000 observed tokens. The [reconstructed prompt](prompt.txt) contains 559 characters. The test script remained local. The controller selected threshold from the task, captured the completed answer, staged the change, tested it and applied it to the copy.

The [trace](metrics.json) reports 347 tokens, 173 input and 174 output, including 67 reasoning tokens. One usage event. Turn completion at 5.766 s, local test at 6.310–6.373 s, finish at 6.376 s. No interruption or overshoot. The test passed. The patched copy also passed 42 extra comparisons against a 120-digit reference and the 62-test suite after the integration changes. The model did not run tools. The independent verification is recorded here, outside the immutable trace.

The generated [patch](repair.patch) scales precision with the decimal exponent. Extreme inputs may demand excessive precision. The patch is experimental and lives in this fixture only. This one task cannot establish typical savings.

## Offline replay

From the candidate skill directory in a full Git checkout, use a fresh directory. The original controller revision 0f320e9 is outside the public branch history. The reachable revision ab29982 contains the identical policy.py Git blob `589b11be464c2b6fb921af9c803b726c0aa8c8e4`. Verify its SHA-256 before applying the original patch.

```sh
run="$PWD/evals/runs/threshold-0f320e9"
mkdir ../threshold-replay
git show ab29982:skills/task-budget/scripts/policy.py > ../threshold-replay/policy.py
python3 -B -c "import hashlib, pathlib; assert hashlib.sha256(pathlib.Path('../threshold-replay/policy.py').read_bytes()).hexdigest() == '49c6e6083c298801cc3254805e5f862187a7373921984a5116aa45522125d93d'"
cp "$run/check.py" ../threshold-replay/
python3 -B ../threshold-replay/check.py
git -C ../threshold-replay apply --no-index "$run/repair.patch"
python3 -B ../threshold-replay/check.py
python3 -B evals/analyze.py "$run/metrics.json"
```

The first check.py invocation should fail. The second should pass. For the extra comparisons use the patched directory as the working directory.

```python
from decimal import Decimal, localcontext
from policy import threshold

for used in [0, 1, 20, 99, 100, '99.9999999999999999999999999999', '0.00001']:
    for fraction in [0, 5, 100, '1e-30', '0.001', '12.125']:
        with localcontext() as ctx:
            ctx.prec = 120
            expected = Decimal(used) + (100 - Decimal(used)) * Decimal(fraction) / 100
            ctx.prec = 8
            assert threshold(used, fraction) == expected
```
