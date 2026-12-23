# The correction of the second run of the verification pair

This file corrects [`2026-12-22-the-second-run-of-the-verification-pair.md`](./2026-12-22-the-second-run-of-the-verification-pair.md), which this file names the corrected file. An evidence file is never edited after its session ends, so the correction is a new file ([`evidence/README.md`](./README.md)).

The verdict does not change. The verification pair does not pass, and no result of its two runs counts as reproduced ([`2026-10-01-reproducibility-verification.md`](../docs/adr/2026-10-01-reproducibility-verification.md)).

The correction covers three points:

- The received signal strength did not hold between the two runs on channels 6 to 11.
- The size of the payload effect in run 2 is not separated from the time at which the cells ran.
- The loss ratios of the corrected file carry the label `[measured]`, and their label is `[derived]`.

This file does not revise the other statements of the corrected file.

## Provenance

This correction used no node and started no run. Every number comes from the two run records of the pair, which the host read again with the functions of `host/src/bolis/report.py`.

| Field | Value |
|---|---|
| Correction date | 2026-12-24 |
| Repository commit | `be4025e4dc7df8de462bc820ba8291a309b61686`, which holds the functions that read the records |
| Host runtime | CPython 3.14.10 |
| Record of run 1 | `bolis-1.json`, SHA-256 `ea567018ecc494f9cbd3d1d9654e6a1ba7f9fc30b42f19f2cda1693ab5d68cf6` |
| Record of run 2 | `bolis-2.json`, SHA-256 `c26a7a59ebb469d54131f6d3443a3597fb97f2939db8346e49993f63cc34ec46` |
| Toolchain, board revision, firmware, radio, and geometry | As the corrected file states them |

## Configuration

The correction set no value. The corrected file and [`2026-12-21-the-first-run-of-the-verification-pair.md`](./2026-12-21-the-first-run-of-the-verification-pair.md) state the configuration of each run.

## Observations

### The signal strength changed on channels 6 to 11

The corrected file states that the RSSI of the desired signal held within 1 dBm between the two runs. That statement holds for the mean over the 36 cells and does not hold for each channel.

The table states the mean RSSI of each channel at the baseline power set value of 44 `[configured]` and the baseline payload of 128 bytes `[configured]`. The row of channel 1 states the mean over its 8 baseline cells. The difference is run 2 minus run 1.

| Channel | Run 1 | Run 2 | Difference |
|---|---|---|---|
| 1, over 8 cells | -36.9 dBm `[derived]` | -35.9 dBm `[derived]` | +1.0 dB `[derived]` |
| 2 | -36.8 dBm `[measured]` | -35.7 dBm `[measured]` | +1.1 dB `[derived]` |
| 3 | -36.7 dBm `[measured]` | -35.0 dBm `[measured]` | +1.7 dB `[derived]` |
| 4 | -37.3 dBm `[measured]` | -36.3 dBm `[measured]` | +1.0 dB `[derived]` |
| 5 | -37.2 dBm `[measured]` | -37.4 dBm `[measured]` | -0.2 dB `[derived]` |
| 6 | -37.5 dBm `[measured]` | -42.2 dBm `[measured]` | -4.7 dB `[derived]` |
| 7 | -36.4 dBm `[measured]` | -44.1 dBm `[measured]` | -7.7 dB `[derived]` |
| 8 | -37.7 dBm `[measured]` | -47.1 dBm `[measured]` | -9.4 dB `[derived]` |
| 9 | -37.6 dBm `[measured]` | -46.8 dBm `[measured]` | -9.2 dB `[derived]` |
| 10 | -36.7 dBm `[measured]` | -46.5 dBm `[measured]` | -9.8 dB `[derived]` |
| 11 | -35.5 dBm `[measured]` | -47.1 dBm `[measured]` | -11.6 dB `[derived]` |

The mean over the 36 cells hides this change, because 26 of the 36 cells run on channel 1 `[configured]` and 6 cells run on channels 6 to 11 `[configured]`.

The change of signal strength does not account for the loss of run 2. The 6 cells on channels 6 to 11 lost 0 packets in each run `[derived]`, as packets sent minus packets received.

Both nodes were removed and placed again between the two runs, and the radio environment was not recorded in either run. The two records therefore do not show whether the placement, the environment, or both changed the signal strength. This file states no cause.

### The payload effect is not separated from time

The corrected file states that the payload difference is in the link. The measurements support a payload difference in run 2. They do not support a size for it, because each payload other than the baseline payload ran in one cell and three adjacent cells hold most of the loss of the run.

The host runs the cells in the order of their index. Cells 9, 10, and 11 of run 2 ran one after the other:

| Cell | Condition | Packets lost | First-attempt loss |
|---|---|---|---|
| 9 | Payload of 2940 bytes `[configured]` | 134 `[derived]` | 0.0670 `[derived]` |
| 10 | Payload of 1470 bytes `[configured]` | 261 `[derived]` | 0.1305 `[derived]` |
| 11 | Baseline, payload of 128 bytes `[configured]` | 65 `[derived]` | 0.0325 `[derived]` |

The three cells lost 460 packets `[derived]`, which is 55.5% of the 829 packets that run 2 lost `[derived]`. Cell 11 is the baseline repeat that set the drift band of the run. Its payload is the baseline payload, and the other 7 baseline repeats read 0.0040 or less `[derived]`.

The payloads of 1469 bytes and 1470 bytes differ by 1 byte, and each one maps to 1 packet per message `[derived]`. Their cells ran apart, and their loss differs:

| Cell | Payload | First-attempt loss | Wilson interval |
|---|---|---|---|
| 10 | 1470 bytes `[configured]` | 0.1305 `[derived]` | 0.1164 to 0.1460 `[derived]` |
| 22 | 1469 bytes `[configured]` | 0.0190 `[derived]` | 0.0139 to 0.0260 `[derived]` |

The list of variables that moved loss was computed again without the cells in question:

| Cells of run 2 | Drift band | Variables that moved loss |
|---|---|---|
| All 36 cells | 0.0320 `[derived]` | Transmit power, payload `[derived]` |
| Without cells 9 and 10 | 0.0320 `[derived]` | Transmit power, payload `[derived]` |
| Without cells 9, 10, and 11 | 0.0035 `[derived]` | Channel, transmit power, payload `[derived]` |

The payload stays on the list in each row. Without cells 9 and 10, the payload of 1471 bytes in cell 4 reads 0.0500 `[derived]` against 0.0005 at 14 bytes in cell 19 `[derived]`, and that difference of 0.0495 `[derived]` exceeds the drift band. Run 1 does not name the payload, so the two lists differ in each row and the pair fails in each row.

The corrected file also states that the payload difference survives any band. It survives every band that the corrected file and this file computed. The largest payload difference of run 2 is 0.1300 `[derived]`, which is 0.1305 at 1470 bytes minus 0.0005 at 14 bytes, so a band of that width or more removes the payload from the list.

A run record states no time for a cell, so the position of a cell in the order is the only evidence of time that the record holds.

### The loss ratios are derived

The corrected file labels its first-attempt loss ratios and its message loss ratios `[measured]`. The host computes each ratio from the counters of the two nodes, and both run records label every ratio `[derived]`. A value computed only from `[measured]` values carries `[derived]` ([`2026-10-01-number-origin-labels.md`](../docs/adr/2026-10-01-number-origin-labels.md)).

Read `[derived]` for `[measured]` at each of these places of the corrected file:

- The 8 baseline ratios and the ratios of channels 2 and 5, in the section "The list differs for two separate reasons".
- The two ratio columns of the payload table, in the same section.
- The first-attempt loss column of the channel table, in the section "The loss of run 2 does not follow the signal strength".
- The two mean RSSI values over the 36 cells, in the same section, because each one is a mean of 36 `[measured]` values.
- The two ratio columns of the message table and the ratio of 0.12500 in the text below it, in the section "The message assembly under real loss".

The values of these numbers do not change.

## Labels

Every number that describes the link or the plan carries one label ([`2026-10-01-number-origin-labels.md`](../docs/adr/2026-10-01-number-origin-labels.md)):

- `[measured]` marks a number that a node counted or read during a run of the pair.
- `[configured]` marks a number that the plan of the pair set.
- `[derived]` marks a number that the host or this file computes from other numbers. A count of lost packets is packets sent minus packets received. A loss ratio is packets lost over packets sent.

No number of this file carries `[declared]`. No field of this file holds a MAC address.

## Answers

| Question | Answer of the corrected file | Corrected answer | The change it triggers |
|---|---|---|---|
| Whether the verification pair passes | No | No. The verdict stands | None |
| Whether the declared geometry is enough to rebuild the result on this bench | No, with the statement that the RSSI held within 1 dBm | No. The RSSI held on channels 1 to 5 within 1.7 dB `[derived]` and fell on channels 6 to 11 by 4.7 dB to 11.6 dB `[derived]` | The record that decides the declared fields weighs the precision of the placement as well as the radio environment. This pair does not separate the two |
| Whether the payload moved loss in run 2 | Yes, and the difference is in the link | Yes. The size of the effect is not separated from the time of the cells | None to a record. A later run that repeats each payload at separate positions of the order can separate the two |
| Whether the drift band is stable enough to carry the moved-loss rule | No | No. The answer stands, and the repeat that set the band ran directly after the two cells with the highest loss | None beyond the record that the corrected file names |
