# The second run of the verification pair

This file holds the observations of the second run of the verification pair and the verdict of the pair. It closes the fifth fact of the bench spike ([`docs/bench-spike.md`](../docs/bench-spike.md) section 1, fact 5).

The pair does not pass. The baseline loss intervals of the two runs overlap, and the lists of variables that moved loss differ, so the pair fails the test of [`docs/design.md` section 9](../docs/design.md#9-reproducibility). The reproducibility record states that a failed pair is published as a log entry in the same form as any other entry, which this file is ([`2026-10-01-reproducibility-verification.md`](../docs/adr/2026-10-01-reproducibility-verification.md)).

The first run of the pair ran on the previous calendar day, and [`2026-12-21-the-first-run-of-the-verification-pair.md`](./2026-12-21-the-first-run-of-the-verification-pair.md) holds its numbers. This file states the numbers of run 2 and the comparison of the two runs. It does not restate the numbers of run 1, and every comparison below names the file above as the source of the run 1 side.

Every number of this session rests on the chip and the transport that [`2026-12-04-the-chip-of-the-first-bench-run.md`](../docs/adr/2026-12-04-the-chip-of-the-first-bench-run.md) fixes. A number measured here holds for the ESP32-S3 and reaches another supported chip only through a run on that chip.

## Provenance

| Field | Value |
|---|---|
| Session date | 2026-12-22 |
| Repository commit | `a7b1abca8ab0bd710eafa895239599a4228491ad` |
| Toolchain | ESP-IDF v5.5.4, `xtensa-esp-elf-gcc` 14.2.0, crosstool-NG esp-14.2.0_20260121 |
| Board revision | ESP32-S3, chip revision 2 on both nodes `[measured]` |
| Firmware | Path `source`, ELF SHA-256 `f8360d1654b2ec9d4a516670e608a8ad16e2cfd5ab893a1c45a577b894604322`, Bolis version 0.1.0, Bluetooth controller disabled, on both nodes `[measured]` |
| Radio | ESP-NOW version 2, payload limit 1470 bytes, country code `01`, on both nodes `[measured]` |
| Geometry | 20 cm apart `[declared]`, flat on the desk `[declared]`, PCB antenna `[declared]`, no enclosure `[declared]`, a packed desk with a clear line of sight between the two nodes `[declared]` |
| Control-line transport | USB-UART bridge, CH340, UART0 at 115200 baud `[configured]` |

The session built and flashed nothing. Both nodes reported the ELF SHA-256 of the row above, which equals the value that run 1 recorded, so the two runs of the pair carried one firmware. The repository commit names the commit that built that firmware and not the commit of this session, which is `6821425`.

The five declared values repeat those of run 1 character for character. The host read them from the `declared` section of `bolis-1.json` rather than from a retyped command line, and the `declared` sections of the two records compare equal.

Both nodes were removed from the desk and placed again according to the declared geometry before this run, which the reproducibility record requires between the two runs.

## Configuration

| Value | Setting |
|---|---|
| Run ID | 2 `[configured]` |
| Verification pair run ID | 1 `[configured]` |
| Plan | Default `[configured]` |
| Mode | Broadcast `[configured]` |
| Cells | 36 `[configured]` |
| Frames per cell | 2000 `[configured]` |
| Packets of the run | 71998 `[measured]` |
| Plan seed | 605157406 `[configured]` |
| Baseline | Channel 1, power set value 44, payload 128 bytes `[configured]` |
| Payload limit L | 1470 bytes `[configured]` |
| Started | 2026-12-22T02:08:06Z `[measured]` |
| Ended | 2026-12-22T02:12:32Z `[measured]` |

The plan resolved 36 cells of 2000 frames, which is 72000 frames `[configured]`. The sender put 71998 packets on the air `[measured]`, 2 short of the budget, in the cell at 2941 bytes, where a message of 3 packets does not divide the budget evenly. Run 1 showed the same shortfall in the same cell.

The plan seed differs from the seed of run 1, which was 4061014907, so the two runs visited the 36 cells in different orders. The pass test reads the baseline interval and the moved-loss list, and neither depends on the order of the cells.

## Observations

### The run completed

| Counter | Value |
|---|---|
| Cells valid | 36 of 36 `[measured]` |
| Status | `complete` `[measured]` |
| Packets sent | 71998 `[measured]` |
| Packets received | 71169 `[measured]` |
| Packets lost | 829 `[measured]` |
| `no_mem_events` | 0 `[measured]` |
| `callback_failed` | 0 `[measured]` |
| `send_errors` | empty on every cell `[measured]` |
| `duplicates` | 0 `[measured]` |
| `corrupt_packets` | 0 `[measured]` |
| `foreign_packets` | 0 `[measured]` |
| `dropped_packets` | 0 `[measured]` |
| `rejected_lines` | 0 on both nodes `[measured]` |

The run record met the schema of [`schema/run-record.schema.json`](../schema/run-record.schema.json) on the write and on a second check of the written file. Neither the record nor the report holds a MAC address, and the report holds no script and no reference to an external address.

The loss of this run is 1.151% of its packets `[derived]`, which is 829 lost over 71998 sent. Run 1 lost 67 packets of the same budget, which is 0.093% `[derived]`. The loss of run 2 is 12.4 times the loss of run 1 `[derived]`.

### The verdict of the pair

The pass test of [`docs/design.md` section 9](../docs/design.md#9-reproducibility) holds that a pair passes when the baseline loss intervals of the two runs overlap and the lists of variables that moved loss are identical.

| Quantity | Run 1 | Run 2 |
|---|---|---|
| Baseline cells of the broadcast pass | 8 `[measured]` | 8 `[measured]` |
| Baseline loss interval | 0 to 0.000500 `[derived]` | 0.000500 to 0.032500 `[derived]` |
| Drift band | 0.000500 `[derived]` | 0.032000 `[derived]` |
| Variables that moved loss | Channel, transmit power `[derived]` | Transmit power, payload `[derived]` |

| Test | Result |
|---|---|
| The baseline loss intervals overlap | Yes, over 0.000500 to 0.000500 `[derived]` |
| The lists of variables that moved loss are identical | No `[derived]` |
| The pair passes | No `[derived]` |

The preconditions of the pair hold. Each record names the other run, run 2 started on a later calendar day than run 1, both runs report the status `complete`, and the declared sections compare equal.

The report of each run states that its run belongs to a verification pair with the other run, and it states no verdict on the pair, which the report record intends ([`2026-11-18-the-verification-pair-in-a-report.md`](../docs/adr/2026-11-18-the-verification-pair-in-a-report.md)). The verdict of this section comes from a script of the session that reads both records with the functions of `host/src/bolis/report.py`, so the quantities it compares are the quantities that the two reports state. No command of the host computes this verdict, which the answers below record.

The overlap of the two intervals is a single point. The intervals share the value 0.000500 and nothing else. The reproducibility record calls overlapping intervals a weak test of equality and places the weight of the test on the identical list, and this pair shows that weakness directly: the two runs differ in loss by a factor of 12 and their intervals still overlap.

**How this file reads an interval.** Section 9 does not define the baseline loss interval of a run, and a run holds 8 baseline cells, each with its own Wilson interval. This file reads the interval as the span from the lowest baseline cell ratio to the highest, because `host/src/bolis/report.py` renders that span as the baseline loss of a pass, so it is the one baseline figure that a reader of either report sees. A pooled Wilson interval over the baseline counts and a union of the per-cell intervals are two other readings that section 9 permits, and neither was computed here.

### The list differs for two separate reasons

The two lists differ in two places, and the two differences do not have the same standing.

**The channel difference follows from the drift band and not from the link.** The drift band of a pass is the highest baseline ratio minus the lowest, so one outlier baseline cell sets the band of the whole run. The 8 baseline repeats of run 2 read 0.00100, 0.03250, 0.00100, 0.00250, 0.00050, 0.00200, 0.00400, and 0.00050 in plan order `[measured]`. One repeat at 0.03250 sets the band to 0.03200 `[derived]`, and the other 7 repeats sit between 0.00050 and 0.00400. The band is the threshold that a variable clears before it counts as having moved loss, so the band of run 2 was 64 times the band of run 1 `[derived]` and suppressed every difference below it.

The session recomputed both lists against bands other than the one each run produced:

| Record and band | Variables that moved loss |
|---|---|
| Run 1 at its own band of 0.000500 | Channel, transmit power `[derived]` |
| Run 2 at its own band of 0.032000 | Transmit power, payload `[derived]` |
| Run 2 at the band of run 1, 0.000500 | Channel, transmit power, payload `[derived]` |
| Run 1 at the band of run 2, 0.032000 | None `[derived]` |
| Run 2 at 0.003500, its band with its one highest baseline repeat dropped | Channel, transmit power, payload `[derived]` |

Run 2 moved loss with the channel. Its own band hid it. Channel 2 of run 2 states 0.00800 against channel 5 at 0.00000 `[measured]`, a difference of 0.00800 `[derived]`, which clears the band of run 1 and sits below the band of run 2.

**The payload difference is in the link and survives any band.** Run 2 lost packets at the large payloads where run 1 lost almost none.

| Payload | Run 1 first-attempt loss | Run 2 first-attempt loss |
|---|---|---|
| 1469 bytes | 0.00000 `[measured]` | 0.01900 `[measured]` |
| 1470 bytes | 0.00100 `[measured]` | 0.13050 `[measured]` |
| 1471 bytes | 0.00000 `[measured]` | 0.05000 `[measured]` |
| 2940 bytes | 0.00000 `[measured]` | 0.06700 `[measured]` |
| 2941 bytes | 0.00000 `[measured]` | 0.01101 `[measured]` |

At a common band of 0.000500 the two lists read channel and transmit power for run 1, against channel, transmit power, and payload for run 2 `[derived]`. The lists differ at the payload under every band this session computed, so the pair fails on the measurements and not only on the statistic.

### The loss of run 2 does not follow the signal strength

At the baseline payload of 128 bytes and the baseline power set value of 44, run 2 states these cells by channel.

| Channel | First-attempt loss | Mean RSSI |
|---|---|---|
| 1, over 8 repeats | 0.00050 to 0.03250 `[measured]` | -37.4 to -35.5 dBm `[measured]` |
| 2 | 0.00800 `[measured]` | -35.7 dBm `[measured]` |
| 3 | 0.00150 `[measured]` | -35.0 dBm `[measured]` |
| 4 | 0.00050 `[measured]` | -36.3 dBm `[measured]` |
| 5 | 0.00000 `[measured]` | -37.4 dBm `[measured]` |
| 6 | 0.00000 `[measured]` | -42.2 dBm `[measured]` |
| 7 | 0.00000 `[measured]` | -44.1 dBm `[measured]` |
| 8 | 0.00000 `[measured]` | -47.1 dBm `[measured]` |
| 9 | 0.00000 `[measured]` | -46.8 dBm `[measured]` |
| 10 | 0.00000 `[measured]` | -46.5 dBm `[measured]` |
| 11 | 0.00000 `[measured]` | -47.1 dBm `[measured]` |

The cells with the weakest signal lost nothing, and the cells with the strongest signal lost the most. The mean RSSI over the 36 cells of run 2 is -37.9 dBm against -37.0 dBm for run 1 `[measured]`, a difference under 1 dBm, while the loss of run 2 is 12.4 times the loss of run 1 `[derived]`.

The loss of run 2 arrived in short bursts. At 1470 bytes the loss run-length histogram holds 159 entries in bin 0, 36 in bin 1, and 10 in bin 2 `[measured]`, which is 159 losses of one packet, 36 of two, and 10 of three, and nothing above three.

This file states no cause. A report of Bolis names the variables that moved loss with no cause, and this file follows that rule ([`docs/design.md` section 8](../docs/design.md#8-the-report), [thinkbook section 10](../docs/fortunelabs_bolis_thinkbook.md#10-report-generation)). The pattern above is recorded so that a later session reads it, and the questions it raises sit in the answers below.

### The message assembly under real loss

Run 2 is the first run to lose packets in quantity, so it is the first to show the message counters of [`docs/design.md` section 5.5](../docs/design.md#55-the-receiver) separating the two loss quantities.

| Cell | Packets per message | First-attempt loss | Message loss |
|---|---|---|---|
| 1470 bytes | 1 `[derived]` | 0.13050 `[measured]` | 0.13050 `[measured]` |
| 2940 bytes | 2 `[derived]` | 0.06700 `[measured]` | 0.12500 `[measured]` |

At 1470 bytes a message is one packet, so the two quantities are equal, and the record states them equal. At 2940 bytes a message is 2 packets, so a message dies when either of its packets dies. The cell sent 1000 messages over 2000 packets, completed 875, and left 125 incomplete `[measured]`. For independent packet loss at 0.06700 over 2 packets, $1 - (1 - 0.06700)^2$ gives 0.12951 `[derived]`, against the 0.12500 that the receiver counted `[measured]`.

Over the whole run, `messages_incomplete` sums to 806 against 829 lost packets `[measured]`, so some lost packets fell in one message together.

## Labels

Every number in this file carries one label ([`2026-10-01-number-origin-labels.md`](../docs/adr/2026-10-01-number-origin-labels.md)):

- `[measured]` marks a number that a node counted or that the host computed from the counters of a node during a run of the pair.
- `[configured]` marks a number that this session set.
- `[derived]` marks a number that this file computes from other numbers, and the line states the computation.
- `[declared]` marks a number that a person stated, which covers the five geometry fields.

No field of this file holds a MAC address. A MAC address crossed the control line in the `role` command and the `role` reply alone ([specification section 7](../docs/fortunelabs_bolis_spec.md#7-data-handling)).

## Answers

| Question | Answer | The change it triggers |
|---|---|---|
| Whether a verification pair passes on the same bench, which is fact 5 of the bench spike | No. The baseline intervals overlap over one point and the moved-loss lists differ | None to a record. The reproducibility record states that a failed pair is published as a log entry, and this file is that entry. No release quotes a result of these runs as reproduced ([`2026-10-01-reproducibility-verification.md`](../docs/adr/2026-10-01-reproducibility-verification.md)) |
| Whether the declared geometry is enough to rebuild the result on this bench | No, on the evidence of this pair. The geometry was restored, the firmware was one image, and the desired-signal RSSI held within 1 dBm, and the result did not reproduce | A record decides whether the declared fields gain one that states the radio environment, and whether a run states the occupancy it saw. The five fields of the record cannot express it today |
| Whether the drift band of a pass is stable enough to carry the moved-loss rule | No, on the evidence of this run. The band is the highest baseline ratio minus the lowest, so one outlier repeat of 8 raised it 64 times and suppressed every variable below it | A record decides whether the band reads a statistic that one cell cannot set. The band and the rule sit in two accepted records, and an accepted record is never edited ([`2026-11-16-the-drift-band-and-the-record-link-of-a-report.md`](../docs/adr/2026-11-16-the-drift-band-and-the-record-link-of-a-report.md), [`2026-11-17-the-drift-band-of-a-unicast-pass.md`](../docs/adr/2026-11-17-the-drift-band-of-a-unicast-pass.md)) |
| Whether the message counters separate packet loss from message loss under real loss | Yes. A one-packet cell states the two quantities equal, and a two-packet cell states a message loss near the value that independent packet loss predicts | None. Section 5.5 of the design stands |
| Whether a command computes the verdict of a pair | No. The session computed it with a script that reads both records through the report functions, and that script is not in the repository | A package decides whether a developer script carries the verdict. Two readers of one pair compute it by hand today |
| Whether the receiver queue depth of 32 entries and the duplicate window of 64 positions are exercised | No. `dropped_packets` and `duplicates` read 0 on all 36 cells of run 2, as on run 1. A broadcast pass sends no retry, so the window stays unexercised | None. Both values keep `[proposal]` in `docs/design.md` |
