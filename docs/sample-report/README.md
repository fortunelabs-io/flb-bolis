# The sample report

[**Open the report of run 3**](https://fortunelabs-io.github.io/flb-bolis/bolis-3.html). It is the report that `bolis run` writes for a real run, and every number in it links to the run record.

## The result

The verification pair of run 3 and run 4 passed on 2026-12-25, so its result counts as reproduced. The result is that no variable changed the loss at channel 1 `[configured]`, power set value 44 `[configured]`, and payload 128 bytes `[configured]`. [The evidence file of the pair](../../evidence/2026-12-25-the-second-run-of-the-new-pair.md) states the verdict and how `bolis pair` computed it. The report itself gives no verdict, because it reads one run and the verdict needs both.

## The limits

- **The scope is one bench.** The result holds for one pair of ESP32-S3 nodes, at one baseline, at 1 Mbps `[configured]`. It does not show what another board, another site, or another baseline does.
- **The margin is narrow.** In run 4, 2 more lost packets in one visit `[derived]` give another verdict. That visit had the power set value 8 `[configured]` and lost 6 of 2000 packets `[derived]`.

## The files

| File | Contents |
|---|---|
| [`bolis-3.json`](./bolis-3.json) | The unedited run record of run 3 |
| [`bolis-3.html`](./bolis-3.html) | The report that the report builder writes from that record. GitHub shows its source text, and the link at the top of this page opens the report |

The SHA-256 of `bolis-3.json` is `32217dbb077b484ffb57f932717afabd2f42037493a39f44f219728f72999cf0`, as [the evidence file of run 3](../../evidence/2026-12-24-the-fill-check-on-a-node-and-the-first-run-of-the-new-pair.md) states. The report has the layout of the current report builder. The Bolis version in it is the version that ran the sweep.

[`2026-12-30-the-sample-report-of-the-repository.md`](../adr/2026-12-30-the-sample-report-of-the-repository.md) states why the repository holds this run and when another run replaces it.
