# The second run of the new pair

This file holds the observations of the second run of the new verification pair and the verdict on the pair. [`2026-12-24-the-fill-check-on-a-node-and-the-first-run-of-the-new-pair.md`](./2026-12-24-the-fill-check-on-a-node-and-the-first-run-of-the-new-pair.md) holds the first run.

**The verdict.** The pair passes. `bolis pair` computed the verdict from the two unedited run records, under the pass test of [`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](../docs/adr/2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md). The result that reproduced is that no variable moved loss at this baseline.

Every number of the session rests on the chip and the transport that [`2026-12-04-the-chip-of-the-first-bench-run.md`](../docs/adr/2026-12-04-the-chip-of-the-first-bench-run.md) fixes. A number measured here holds for the ESP32-S3 and reaches another supported chip only through a run on that chip.

## Provenance

| Field | Value |
|---|---|
| Session date | 2026-12-25 |
| Repository commit | `22eb45938d9f4eb88635aad74114b4c8c4db907e`, which drove the host |
| Firmware commit | `bc97c63edd9a86325f2f3204731d773879ad9f73`, which built the image on the nodes |
| Toolchain | ESP-IDF v5.5.4, `xtensa-esp-elf-gcc` 14.2.0, crosstool-NG esp-14.2.0_20260121, as the session of the first run recorded |
| Host runtime | CPython 3.14.10, Bolis host package 0.1.0 `[measured]` |
| Board revision | ESP32-S3, chip revision 2 on both nodes `[measured]` |
| Firmware | Path `source`, ELF SHA-256 `70a022c9deffd6169de545a03fa9afbd86c2edaac9a84e1922f0893d4faa38fe`, Bolis version 0.1.0, Bluetooth controller disabled, on both nodes `[measured]` |
| Radio | ESP-NOW version 2, payload limit 1470 bytes, country code `01`, on both nodes `[measured]` |
| Geometry | 20 cm apart `[declared]`, flat on the desk `[declared]`, PCB antenna `[declared]`, no enclosure `[declared]`, a packed desk with a clear line of sight between the two nodes `[declared]` |
| Control-line transport | USB-UART bridge, CH340, UART0 at 115200 baud `[configured]` |

The session built and flashed nothing. Both nodes reported the ELF SHA-256 of the first run, so both runs used one image. The repository commit and the firmware commit differ by one evidence file and by `docs/design.md`, so no change to the firmware or to the host sits between the two runs.

Both nodes were removed from the desk and placed again according to the declared geometry before this run, which the reproducibility record requires between the two runs. No measurement of the session confirms the placement. Each node kept its USB port, so the sender of the first run stayed the sender.

## Configuration

| Value | Setting |
|---|---|
| Run ID | 4 `[configured]` |
| Verification pair run ID | 3 `[configured]` |
| Plan | The default plan, 108 cells `[configured]` |
| Mode | Broadcast `[configured]` |
| Plan seed | 2770820432 `[configured]` |
| Baseline | Channel 1, power set value 44, and payload 128 bytes `[configured]`, from the fallback |
| Frames per cell | 2000 `[configured]` |
| Payload list | 14, 250, 251, 1469, 1470, 1471, 2940, and 2941 bytes `[configured]` |
| PHY rate | 1 Mbps `[configured]` |
| Power save | None |

The `firmware`, `nodes`, `setup`, and `declared` sections of the two records are equal. The geometry text of this run came from the record of the first run, so both records declare one text. The seed differs, because the host draws one for each run, so the two runs visited the same cells in different orders.

## Observations

### The verdict of the pair

`bolis pair` returned exit status 0, which states a pair that passes. The order of the two records did not change its output:

```text
Verdict: the pair of run 3 and run 4 passes.

Run 3 started at 2026-12-24T12:07:04Z.
Run 4 started at 2026-12-25T12:13:09Z.

Condition 1, 3 [configured] valid visits of every swept condition: met.
  Run 3: 0 [derived] of 28 [configured] swept conditions hold too few visits.
  Run 4: 0 [derived] of 28 [configured] swept conditions hold too few visits.

Condition 2, the baseline loss intervals of first-attempt loss overlap: met.
  Run 3: 0.0000 [derived] to 0.0005 [derived], with a drift band of 0.0005 [derived].
  Run 4: 0.0000 [derived] to 0.0000 [derived], with a drift band of 0.0000 [derived].

Condition 3, the lists of variables that moved loss are identical: met.
  Run 3: none.
  Run 4: none.

The records do not state whether both nodes were removed and placed again between the runs, so this command does not check it.
```

| Condition of the pass test | Run 1 of the pair, run ID 3 | Run 2 of the pair, run ID 4 | Result |
|---|---|---|---|
| Three valid visits of each of the 28 swept conditions | All 28 `[measured]` | All 28 `[measured]` | Met |
| The baseline loss intervals overlap | 0 to 0.0005 `[derived]` | 0 to 0 `[derived]` | Met, at 0 |
| The lists of variables that moved loss are identical | None | None | Met |

The two runs started on 2026-12-24 and on 2026-12-25 in UTC `[measured]`, so the second run started on a later calendar day.

### What the pass states

The pass shows that this result held on one bench, after both nodes were placed again at the declared geometry on a later day. It does not show that the declared geometry is enough to rebuild the result ([`2026-12-24-the-radio-environment-of-a-run.md`](../docs/adr/2026-12-24-the-radio-environment-of-a-run.md)). It does not show that the result holds on other hardware or at another site ([`2026-10-01-reproducibility-verification.md`](../docs/adr/2026-10-01-reproducibility-verification.md)).

The result is an absence. The design names a baseline in a strong-signal region as the case where no variable moves loss ([`docs/design.md` section 8](../docs/design.md#8-the-report)). This pair does not show that two runs name the same variable when a variable does move loss.

### The transmit power came close to the rule in this run

At the power set value of 8, the three visits lost 11, 11, and 6 packets `[derived]`. Of the 9 other swept set values, 8 lost no packet on any visit `[derived]`.

The rule for moved loss needs every Wilson interval of the lower condition to lie below every Wilson interval of the higher condition. A visit that lost 6 of 2000 packets has a lower bound of 0.0014 `[derived]`, and a visit that lost none has an upper bound of 0.0019 `[derived]`. The two intervals overlap, so the transmit power did not move loss.

A visit that lost 8 of 2000 packets has a lower bound of 0.0020 `[derived]`. If the visit with 6 lost packets had lost 8, the transmit power would have moved loss in this run and not in the first run, and the pair would not pass. The functions of the host package confirmed this on a copy of the record with 8 lost packets in that visit, and with 7 the pair still passes. The verdict does not change, because the rule reads the counts that the nodes stated. A reader of the verdict needs this margin, because it is 2 packets of 2000 `[derived]`.

### The second run completed

| Value | Reading |
|---|---|
| Cells planned | 108 `[configured]` |
| Cells valid | 108 `[measured]` |
| Record status | `complete` |
| Started at | 2026-12-25T12:13:09Z `[measured]` |
| Ended at | 2026-12-25T12:26:38Z `[measured]` |
| Wall clock | 809 s `[derived]`, from the two timestamps above |
| Record | `bolis-4.json`, SHA-256 `ab9f417f4d3bafc402d105fb59dd9f9f360f3da6f815184c64daa630c76dea97` |

The record of the first run still has the SHA-256 that its evidence file states, so no record was edited.

`corrupt_packets`, `foreign_packets`, `dropped_packets`, `duplicates`, `callback_failed`, `no_mem_events`, and `rejected_lines` read 0 on every cell, and `send_errors` was empty on every cell `[measured]`.

### The loss of the two runs

| Value | Run 1 of the pair | Run 2 of the pair |
|---|---|---|
| Packets sent | 215994 `[measured]` | 215994 `[measured]` |
| Packets received | 215855 `[measured]` | 215953 `[measured]` |
| Packets lost | 139 `[derived]` | 41 `[derived]` |
| Passes that lost a packet | 35 of 108 `[derived]` | 7 of 108 `[derived]` |
| Lost in cells 0 to 35, 36 to 71, and 72 to 107 | 16, 22, and 101 `[derived]` | 16, 11, and 14 `[derived]` |
| Baseline cells that lost a packet | 12 of 24 `[derived]` | 0 of 24 `[derived]` |
| Swept conditions whose visits disagree | 4 of 28 `[derived]` | 1 of 28 `[derived]` |

Two visits disagree when their Wilson intervals do not overlap. In this run, the one condition is the power set value of 20. The rise of loss in the last third of the first run did not appear in this run.

The loss run-length histograms of this run sum to 27 runs of 1 packet and 7 runs of 2 packets `[derived]`, which accounts for the 41 lost packets.

### The loss of each condition

Each row states the three visits in run order.

| Channel | First-attempt loss | Mean RSSI |
|---|---|---|
| 2 | 0.0005, 0, and 0 `[derived]` | -37.6, -37.9, and -37.8 dBm `[measured]` |
| 3 | 0, 0, and 0 `[derived]` | -36.6, -36.6, and -36.5 dBm `[measured]` |
| 4 | 0, 0, and 0 `[derived]` | -36.4, -36.6, and -36.4 dBm `[measured]` |
| 5 | 0, 0, and 0 `[derived]` | -32.6, -33.4, and -33.5 dBm `[measured]` |
| 6 | 0, 0, and 0 `[derived]` | -31.2, -31.2, and -31.4 dBm `[measured]` |
| 7 | 0, 0, and 0 `[derived]` | -30.4, -30.3, and -30.7 dBm `[measured]` |
| 8 | 0, 0, and 0 `[derived]` | -29.8, -29.8, and -30.0 dBm `[measured]` |
| 9 | 0, 0, and 0 `[derived]` | -29.3, -29.3, and -29.5 dBm `[measured]` |
| 10 | 0, 0, and 0 `[derived]` | -29.0, -29.0, and -29.0 dBm `[measured]` |
| 11 | 0, 0, and 0 `[derived]` | -29.0, -29.0, and -29.0 dBm `[measured]` |

| Power set value | First-attempt loss | Mean RSSI |
|---|---|---|
| 8 | 0.0055, 0.0055, and 0.0030 `[derived]` | -51.2, -50.9, and -51.1 dBm `[measured]` |
| 20 | 0.0015, 0, and 0.0040 `[derived]` | -47.4, -47.5, and -47.3 dBm `[measured]` |
| 28 | 0, 0, and 0 `[derived]` | -45.4, -45.3, and -45.4 dBm `[measured]` |
| 34 | 0, 0, and 0 `[derived]` | -44.7, -44.7, and -44.6 dBm `[measured]` |
| 52 | 0, 0, and 0 `[derived]` | -37.1, -37.0, and -37.1 dBm `[measured]` |
| 56 | 0, 0, and 0 `[derived]` | -35.5, -36.3, and -36.3 dBm `[measured]` |
| 60 | 0, 0, and 0 `[derived]` | -33.1, -33.0, and -33.2 dBm `[measured]` |
| 66 | 0, 0, and 0 `[derived]` | -29.7, -30.1, and -30.1 dBm `[measured]` |
| 72 | 0, 0, and 0 `[derived]` | -28.6, -29.0, and -29.0 dBm `[measured]` |
| 80 | 0, 0, and 0 `[derived]` | -27.3, -27.4, and -27.2 dBm `[measured]` |

| Payload | First-attempt loss | Mean RSSI |
|---|---|---|
| 14 bytes | 0, 0, and 0 `[derived]` | -41.4, -41.7, and -41.3 dBm `[measured]` |
| 250 bytes | 0, 0, and 0 `[derived]` | -41.9, -41.5, and -41.6 dBm `[measured]` |
| 251 bytes | 0, 0, and 0 `[derived]` | -41.5, -42.0, and -40.0 dBm `[measured]` |
| 1469 bytes | 0.0005, 0, and 0 `[derived]` | -42.1, -42.0, and -42.0 dBm `[measured]` |
| 1470 bytes | 0, 0, and 0 `[derived]` | -42.0, -41.7, and -41.9 dBm `[measured]` |
| 1471 bytes | 0, 0, and 0 `[derived]` | -42.1, -41.9, and -42.0 dBm `[measured]` |
| 2940 bytes | 0, 0, and 0 `[derived]` | -41.5, -42.1, and -41.7 dBm `[measured]` |
| 2941 bytes | 0, 0, and 0 `[derived]` | -41.2, -41.4, and -41.1 dBm `[measured]` |

### The wait share of each pass that lost packets

[`2026-12-24-the-radio-environment-of-a-run.md`](../docs/adr/2026-12-24-the-radio-environment-of-a-run.md) defines the wait share. Two wait shares compare only at one payload size. The table states the 7 passes of this run that lost packets `[derived]`. The evidence file of the first run states the 35 passes of that run.

| Cell | Channel | Power set value | Payload | Lost packets | First-attempt loss | Wait share |
|---|---|---|---|---|---|---|
| 3 | 2 | 44 | 128 bytes | 1 `[derived]` | 0.0005 `[derived]` | 0.091 `[derived]` |
| 8 | 1 | 20 | 128 bytes | 3 `[derived]` | 0.0015 `[derived]` | 0.088 `[derived]` |
| 18 | 1 | 44 | 1469 bytes | 1 `[derived]` | 0.0005 `[derived]` | 0.016 `[derived]` |
| 27 | 1 | 8 | 128 bytes | 11 `[derived]` | 0.0055 `[derived]` | 0.141 `[derived]` |
| 54 | 1 | 8 | 128 bytes | 11 `[derived]` | 0.0055 `[derived]` | 0.082 `[derived]` |
| 81 | 1 | 20 | 128 bytes | 8 `[derived]` | 0.0040 `[derived]` | 0.108 `[derived]` |
| 98 | 1 | 8 | 128 bytes | 6 `[derived]` | 0.0030 `[derived]` | 0.080 `[derived]` |

The highest wait share of this run is 0.689 `[derived]`, in cell 88 at a payload of 251 bytes, and that pass lost no packet. This file names no cause for any loss.

### The signal strength of the two runs

Each value is the mean over the cells of that channel at the baseline power and the baseline payload. Channel 1 has 24 cells in each run, and every other channel has 3. Each difference comes from the means before rounding.

| Channel | Run 1 of the pair | Run 2 of the pair | Difference |
|---|---|---|---|
| 1 | -44.2 dBm `[derived]` | -41.6 dBm `[derived]` | +2.5 dB `[derived]` |
| 2 | -40.9 dBm `[derived]` | -37.8 dBm `[derived]` | +3.1 dB `[derived]` |
| 3 | -37.8 dBm `[derived]` | -36.6 dBm `[derived]` | +1.2 dB `[derived]` |
| 4 | -37.5 dBm `[derived]` | -36.5 dBm `[derived]` | +1.1 dB `[derived]` |
| 5 | -36.5 dBm `[derived]` | -33.2 dBm `[derived]` | +3.3 dB `[derived]` |
| 6 | -34.8 dBm `[derived]` | -31.3 dBm `[derived]` | +3.5 dB `[derived]` |
| 7 | -33.8 dBm `[derived]` | -30.5 dBm `[derived]` | +3.3 dB `[derived]` |
| 8 | -32.6 dBm `[derived]` | -29.9 dBm `[derived]` | +2.7 dB `[derived]` |
| 9 | -32.7 dBm `[derived]` | -29.4 dBm `[derived]` | +3.3 dB `[derived]` |
| 10 | -32.7 dBm `[derived]` | -29.0 dBm `[derived]` | +3.7 dB `[derived]` |
| 11 | -32.3 dBm `[derived]` | -29.0 dBm `[derived]` | +3.3 dB `[derived]` |

The signal was stronger in this run on every channel. The two records declare one geometry, and both nodes were placed again between the runs, so the records do not separate the placement from the environment.

## Labels

Every number in this file carries one label ([`2026-10-01-number-origin-labels.md`](../docs/adr/2026-10-01-number-origin-labels.md)):

- `[measured]` marks a number that a node counted or that the host timed during a run of the pair.
- `[configured]` marks a number that the session set.
- `[derived]` marks a number that is computed from other numbers of the two run records.
- `[declared]` marks a number that was stated for the bench, which covers the geometry fields.

No field of this file holds a MAC address, and a scan of the run record and of the report found none.

## Answers

| Question | Answer | The change it triggers |
|---|---|---|
| Whether the new verification pair passes | Yes. All three conditions of the pass test hold | The result of the pair counts as reproduced on this bench ([`2026-10-01-reproducibility-verification.md`](../docs/adr/2026-10-01-reproducibility-verification.md)). A later change decides whether a report of this pair replaces the mockup |
| Which result reproduced | No variable moved loss at channel 1, power set value 44, and payload 128 bytes, at 1 Mbps | None |
| Whether the verdict has a wide margin | No. In the second run, 2 more lost packets in one visit at the power set value of 8 give a different verdict | None to the verdict. A later pair at a weaker signal can show whether two runs name the same variable |
| Whether the loss of the first run in its last cells is a property of the plan | No sign of it. The second run did not repeat it | None |
