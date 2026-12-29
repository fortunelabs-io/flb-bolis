# Test data

This directory holds the run records and the reference values that a test case reads. A record here is test data. The numbers of a bench session and their provenance stay in [`evidence/`](../../../evidence/).

| File | Origin | SHA-256 |
|---|---|---|
| `bolis-1.json` | Run 1 of the failed verification pair, 2026-12-21 | `ea567018ecc494f9cbd3d1d9654e6a1ba7f9fc30b42f19f2cda1693ab5d68cf6` |
| `bolis-2.json` | Run 2 of the failed verification pair, 2026-12-22 | `c26a7a59ebb469d54131f6d3443a3597fb97f2939db8346e49993f63cc34ec46` |

[`2026-12-24-the-correction-of-the-second-run.md`](../../../evidence/2026-12-24-the-correction-of-the-second-run.md) states the same two hashes. Never edit a record. `test_pair.py` checks each file against its hash.

`loss-reference.json` holds the loss and the Wilson interval of 48 loss counts. `host/tools/loss_reference.py` computes them with statsmodels 0.15.0 and imports nothing from `bolis`. Never write a value of Bolis into that file.
