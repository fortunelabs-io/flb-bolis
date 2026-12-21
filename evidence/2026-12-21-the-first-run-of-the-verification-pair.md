# The first run of the verification pair

This file holds the observations of the first run of the verification pair of the bench spike. The pair answers the fifth fact of [specification section 13](../docs/fortunelabs_bolis_spec.md#13-open-items) open item 7, and its second run starts on a later calendar day, so it runs separately ([`docs/bench-spike.md`](../docs/bench-spike.md), [`2026-10-01-reproducibility-verification.md`](../docs/adr/2026-10-01-reproducibility-verification.md)). This file therefore states no verdict on the pair. The session of the second run writes its own file, which states the verdict and names this file.

This is the first run of Bolis that wrote a run record and a report. Every earlier session drove the control line one command at a time and wrote neither ([`2026-12-04-the-first-bench-session.md`](./2026-12-04-the-first-bench-session.md), [`2026-12-21-the-message-assembly-on-hardware.md`](./2026-12-21-the-message-assembly-on-hardware.md)).

Every number of the session rests on the chip and the transport that [`2026-12-04-the-chip-of-the-first-bench-run.md`](../docs/adr/2026-12-04-the-chip-of-the-first-bench-run.md) fixes. A number measured here holds for the ESP32-S3 and reaches another supported chip only through a run on that chip.

## Provenance

| Field | Value |
|---|---|
| Session date | 2026-12-21 |
| Repository commit | `1de799cadba63d1a4db343799b0fbbdb0907dc59`, which drove the host |
| Firmware commit | `a7b1abca8ab0bd710eafa895239599a4228491ad`, which built the image on the nodes |
| Toolchain | ESP-IDF v5.5.4, `xtensa-esp-elf-gcc` 14.2.0, crosstool-NG esp-14.2.0_20260121, as the build of the firmware commit recorded ([`2026-12-21-the-message-assembly-on-hardware.md`](./2026-12-21-the-message-assembly-on-hardware.md)) |
| Host runtime | CPython 3.14.10, Bolis host package 0.1.0 `[measured]` |
| Board revision | ESP32-S3, chip revision 2 on both nodes `[measured]` |
| Firmware | Path `source`, ELF SHA-256 `f8360d1654b2ec9d4a516670e608a8ad16e2cfd5ab893a1c45a577b894604322`, Bolis version 0.1.0, Bluetooth controller disabled, on both nodes `[measured]` |
| Radio | ESP-NOW version 2, payload limit 1470 bytes, country code `01`, on both nodes `[measured]` |
| Geometry | 20 cm apart `[declared]`, flat on the desk `[declared]`, PCB antenna `[declared]`, no enclosure `[declared]`, a packed desk with a clear line of sight between the two nodes `[declared]` |
| Control-line transport | USB-UART bridge, CH340, UART0 at 115200 baud `[configured]` |

Both nodes reported one ELF SHA-256, so the pair carried one firmware. That value equals the one that the session of 2026-12-21 recorded for the message assembly, so this run exercised the same image and the session built and flashed nothing.

The session did not build the firmware, so the toolchain row names the build of the firmware commit rather than a measurement of this session.

The repository commit and the firmware commit differ by two files, `.github/workflows/checks.yml` and one file under `evidence/`, so no change to the firmware or the host sits between them.

The geometry repeats the four values that the session of 2026-12-04 declared. The fifth field, the surroundings, had no earlier declaration, so this run states it for the first time. The second run of the pair repeats all five values, because the reproducibility record requires the same declared geometry.

## Configuration

| Value | Setting |
|---|---|
| Run ID | 1 `[configured]` |
| Verification pair run ID | 2 `[configured]` |
| Plan | The default plan, 36 cells `[configured]` |
| Mode | Broadcast `[configured]` |
| Plan seed | 4061014907 `[configured]` |
| Baseline channel | 1 `[configured]` |
| Baseline transmit power set value | 44, in units of 0.25 dBm `[configured]` |
| Baseline payload | 128 bytes `[configured]` |
| Baseline source | The fallback `[configured]` |
| Frames per cell | 2000 `[configured]` |
| Payload list | 14, 250, 251, 1469, 1470, 1471, 2940, and 2941 bytes `[configured]` |
| Packet payload limit L | 1470 bytes `[measured]` |
| PHY rate | 1 Mbps `[configured]` |
| Power save | None `[configured]` |

Every plan number carries `[configured]`, including the seed, because the plan resolves from the options of the command and not from a measurement ([`2026-12-04-the-stated-run-id-and-the-pair-link.md`](../docs/adr/2026-12-04-the-stated-run-id-and-the-pair-link.md)).

The two run IDs of the pair are crossed, so both were chosen before the first run started and each record carries its link when the host writes it.

The command was `bolis run /dev/ttyUSB0 /dev/ttyUSB1 --run-id 1 --pair 2 --mode broadcast --plan default` with the five geometry options and an output directory outside the repository. The run record and the report sit in that directory, which the second run of the pair reuses, because this repository holds neither a run record nor a report ([`evidence/README.md`](./README.md)).

## Observations

### The run completed

| Value | Reading |
|---|---|
| Cells planned | 36 `[configured]` |
| Cells valid | 36 `[measured]` |
| Record status | `complete` `[measured]` |
| Started at | 2026-12-21T02:14:10Z `[measured]` |
| Ended at | 2026-12-21T02:18:36Z `[measured]` |
| Wall clock | 266 s `[derived]`, from the two timestamps above |

No cell was invalid, and the run reported no early stop. The exit status was 0 and the standard error stream was empty `[measured]`.

The wall clock of 266 s `[measured]` sits below the 333 s of sending that the plan was estimated to cost `[derived]`. The estimate scaled the airtime model of [thinkbook section 3](../docs/fortunelabs_bolis_thinkbook.md#3-cost-and-loss-model) by a measurement of an earlier session, and both figures cover a different quantity: the estimate counts sending alone, and the 266 s counts sending and the control line together. The two do not combine into one figure, and the estimate is not confirmed by this run.

### The counters that stayed at zero

Summed over the 36 cells of the run:

| Counter | Node | Total |
|---|---|---|
| `no_mem_events` | sender | 0 `[measured]` |
| `callback_failed` | sender | 0 `[measured]` |
| `rejected_lines` | sender and receiver | 0 `[measured]` |
| `send_errors` | sender | empty on every cell `[measured]` |
| `duplicates` | receiver | 0 `[measured]` |
| `corrupt_packets` | receiver | 0 `[measured]` |
| `foreign_packets` | receiver | 0 `[measured]` |
| `dropped_packets` | receiver | 0 `[measured]` |

### The loss of the run

The run lost 67 packets over the 36 cells `[measured]`, and `messages_incomplete` summed to 67 over the same cells `[measured]`. The two totals are equal, and no cell whose payload maps to more than one packet lost a packet, so every loss of this run took exactly one message of one packet.

The baseline cells and the two quantities that the pass test of [`docs/design.md` section 9](../docs/design.md#9-reproducibility) reads:

| Value | Reading |
|---|---|
| Baseline cells | 8 `[measured]` |
| Baseline first-attempt loss, lowest ratio | 0 `[derived]` |
| Baseline first-attempt loss, highest ratio | 0.0005 `[derived]` |
| Drift band of the broadcast pass | 0.0005 `[derived]` |
| Variables that moved loss | Channel and transmit power `[derived]` |

The eight baseline cells read 0, 0.0005, 0, 0.0005, 0, 0, 0, and 0 `[derived]`. A broadcast pass reads first-attempt loss, so the band and the ratios above carry one unit ([`2026-11-16-the-drift-band-and-the-record-link-of-a-report.md`](../docs/adr/2026-11-16-the-drift-band-and-the-record-link-of-a-report.md)).

The second run of the pair is compared against the two rows above and nothing else. The pair passes when the baseline loss intervals of the two runs overlap and the two lists of variables are identical.

### The channel moved loss

Eleven channels at the baseline power and the baseline payload:

| Channel | Read back | Mean RSSI | First-attempt loss |
|---|---|---|---|
| 1 | 1 | -37.1 to -36.4 dBm over 8 cells `[measured]` | 0 to 0.0005 `[derived]` |
| 2 | 2 | -36.8 dBm `[measured]` | 0 `[derived]` |
| 3 | 3 | -36.7 dBm `[measured]` | 0 `[derived]` |
| 4 | 4 | -37.3 dBm `[measured]` | 0.0085 `[derived]` |
| 5 | 5 | -37.2 dBm `[measured]` | 0.0025 `[derived]` |
| 6 | 6 | -37.5 dBm `[measured]` | 0 `[derived]` |
| 7 | 7 | -36.4 dBm `[measured]` | 0 `[derived]` |
| 8 | 8 | -37.7 dBm `[measured]` | 0 `[derived]` |
| 9 | 9 | -37.6 dBm `[measured]` | 0 `[derived]` |
| 10 | 10 | -36.7 dBm `[measured]` | 0 `[derived]` |
| 11 | 11 | -35.5 dBm `[measured]` | 0 `[derived]` |

Every read-back channel equalled the requested channel `[measured]`.

Channel 4 holds the highest loss of the sweep at the baseline power, and its Wilson interval runs from 0.005314 to 0.013571 `[derived]`. Channel 2 reads 0 with an interval from 0 to 0.0019171 `[derived]`. The two intervals do not overlap and their difference of 0.0085 `[derived]` exceeds the drift band of 0.0005 `[derived]`, so the channel moved loss under the rule of [`docs/design.md` section 8](../docs/design.md#8-the-report).

The loss run-length histogram of channel 4 held 17 entries in bin 0 and nothing above it `[measured]`, so all 17 losses of that cell were isolated packets. The mean RSSI of channel 4 sits within 1 dBm of channels 3, 5, and 6 `[measured]`, so the loss of that cell does not follow the received signal strength of the cell. This file names no cause for it ([specification section 6](../docs/fortunelabs_bolis_spec.md#6-report-contents)).

### The transmit power moved loss

Eleven power set values at the baseline channel and the baseline payload:

| Set value | Read back | Mean RSSI | First-attempt loss |
|---|---|---|---|
| 8 | 8 | -49.2 dBm `[measured]` | 0.0200 `[derived]` |
| 20 | 20 | -47.0 dBm `[measured]` | 0 `[derived]` |
| 28 | 28 | -45.0 dBm `[measured]` | 0 `[derived]` |
| 34 | 34 | -42.9 dBm `[measured]` | 0 `[derived]` |
| 44 | 44 | -37.1 to -36.4 dBm over 8 cells `[measured]` | 0 to 0.0005 `[derived]` |
| 52 | 52 | -35.2 dBm `[measured]` | 0 `[derived]` |
| 56 | 56 | -34.2 dBm `[measured]` | 0 `[derived]` |
| 60 | 60 | -33.2 dBm `[measured]` | 0 `[derived]` |
| 66 | 66 | -30.4 dBm `[measured]` | 0 `[derived]` |
| 72 | 72 | -28.2 dBm `[measured]` | 0 `[derived]` |
| 80 | 80 | -25.9 dBm `[measured]` | 0 `[derived]` |

Every read-back set value equalled the requested set value `[measured]`, which repeats what the session of 2026-12-04 measured for the ladder.

The lowest set value of 8 holds a loss of 0.0200 with an interval from 0.014722 to 0.027119 `[derived]`, against 0 at the set value of 20 with an interval from 0 to 0.0019171 `[derived]`. The intervals do not overlap and the difference of 0.0200 `[derived]` exceeds the drift band, so the transmit power moved loss.

The loss run-length histogram of the set value 8 held 29 entries in bin 0, 4 in bin 1, and 1 in bin 2 `[measured]`, which accounts for 40 lost packets `[derived]` as 29 isolated losses, 4 runs of two, and 1 run of three. This is the only cell of the run that lost two packets in a row. The channel 4 cell lost more isolated packets and no run, so the two variables that moved loss produced a different loss structure in this run.

### The payload did not move loss

| Payload | Packets per message | First-attempt loss | Message loss | Populated histogram bins |
|---|---|---|---|---|
| 14 bytes | 1 `[derived]` | 0 `[derived]` | 0 `[derived]` | 4, 5, 6, and 7 `[measured]` |
| 250 bytes | 1 `[derived]` | 0 `[derived]` | 0 `[derived]` | 6, 7, and 8 `[measured]` |
| 251 bytes | 1 `[derived]` | 0.0005 `[derived]` | 0.0005 `[derived]` | 6, 7, 8, and 9 `[measured]` |
| 1469 bytes | 1 `[derived]` | 0 `[derived]` | 0 `[derived]` | 8, 9, and 10 `[measured]` |
| 1470 bytes | 1 `[derived]` | 0.0010 `[derived]` | 0.0010 `[derived]` | 8 and 9 `[measured]` |
| 1471 bytes | 2 `[derived]` | 0 `[derived]` | 0 `[derived]` | 7, 8, and 9 `[measured]` |
| 2940 bytes | 2 `[derived]` | 0 `[derived]` | 0 `[derived]` | 8 and 9 `[measured]` |
| 2941 bytes | 3 `[derived]` | 0 `[derived]` | 0 `[derived]` | 8 and 9 `[measured]` |

The packets per message follow $n(p) = \lceil p / L \rceil$ with $L = 1470$ bytes.

The highest payload loss is 0.0010 at 1470 bytes, with an interval from 0.000274 to 0.003639 `[derived]`. A payload cell that lost no packet holds an interval from 0 to 0.0019171 `[derived]`. The two intervals overlap, so the payload did not move loss, even though the difference of 0.0010 `[derived]` exceeds the drift band of 0.0005 `[derived]`. The rule requires both tests, and this cell is the first observation where one test holds and the other does not ([`docs/design.md` section 8](../docs/design.md#8-the-report)).

### The message counters of a run record

The payload of 1471 bytes maps to 2 packets per message and the payload of 2941 bytes maps to 3 `[derived]`. The sender counted 1000 messages over 2000 packets at 1471 bytes and 666 messages over 1998 packets at 2941 bytes `[measured]`, and the receiver completed every one of them `[measured]`. The cell at 2941 bytes sent 1998 packets rather than 2000, because 2000 frames hold 666 whole messages of 3 packets `[derived]`.

`message_loss.ratio` read 0 on every cell that lost no packet `[measured]`. Before the message assembly of WP-0010, every cell of every record would have read 1.0 in that field. This run is the first record to carry the field, so the fix of that package now shows in a run record rather than in a counter of one pass.

The three-packet geometry reached hardware for the first time in this run. The session of 2026-12-21 that confirmed the assembly covered one packet and two packets per message and no more.

### The host path on hardware

The handoff log of the package expected the first `bolis run` to find blockers, because no session had run the orchestrator, the run record writer, the schema check, or the report builder against hardware. The run found none. The command resolved the plan, assigned the roles, swept 36 cells, wrote the record, and wrote the report in one execution, and it returned 0.

The record met the schema of [`schema/run-record.schema.json`](../schema/run-record.schema.json) `[measured]`. The host validates a record before it writes the file, and a second check of the written file against the schema also passed.

The report states the verification pair in its coverage and limits section, as the sentence that this run belongs to a verification pair with run 2, followed by the statement that the report holds no verdict on the pair. The run ID links to the record with the fragment `/run/verification_pair_run_id` `[measured]`. The report holds no script element, no link element, and no external address `[measured]`, so it makes no network request.

No field of the record and no text of the report holds a MAC address `[measured]`, which a scan of both files for the two common MAC formats confirmed.

### One finding about the command

`bolis run` prints the node lines and the plan summary before the sweep and prints nothing again until the record and the report are written. An operator of a 36-cell run therefore sees no output for the 266 s between the two `[measured]`. When the output goes to a file rather than a terminal, the stream is block buffered, so even those first three lines reach the file only when the command ends. This cost no bench time in this run, and it leaves an operator with no way to tell a slow sweep from a hung one.

### The values that the passes bound

| Value | Current figure | Observation |
|---|---|---|
| Receiver queue depth | 32 entries `[proposal]` | `dropped_packets` read 0 on all 36 cells `[measured]`, which includes the cells at 2940 and 2941 bytes |
| Duplicate window | 64 positions `[proposal]` | `duplicates` read 0 on all 36 cells `[measured]`. The run was broadcast, which sends no retry, so the window stayed unexercised |
| `ESP_ERR_ESPNOW_NO_MEM` wait of 10 ms and 10 attempts | `[proposal]` | `no_mem_events` read 0 on all 36 cells over 71998 packets `[measured]`, so the path never ran |
| Frame magic `0x42` and `0x4F` | `[proposal]` | `corrupt_packets` and `foreign_packets` read 0 on all 36 cells `[measured]`, so every packet passed the header check. A pass of this kind confirms that a node accepts its own magic and measures no alternative value |

This run replaces no `[proposal]` value of [`docs/design.md`](../docs/design.md). Each of the four rows above states a figure that the run bounded or left unexercised, and none of them states a figure that the run measured.

## Labels

Every number in this file carries one label ([`2026-10-01-number-origin-labels.md`](../docs/adr/2026-10-01-number-origin-labels.md)):

- `[measured]` marks a number that a node counted, that the host timed, or that a check of the record or the report read during this session.
- `[configured]` marks a number that this session set, which includes every number of the plan.
- `[derived]` marks a number that this file or the host computes from other numbers, and the line states the computation. The loss ratios and the Wilson intervals are derived, because the host computes them from the counters of the two nodes ([`2026-11-13-loss-quantities-in-a-cell.md`](../docs/adr/2026-11-13-loss-quantities-in-a-cell.md)).
- `[declared]` marks a value that a person stated, which covers the five geometry fields.
- `[proposal]` marks a figure that a record fixed and that no run has confirmed.

No number of this file blends origins. The wall clock of 266 s `[measured]` and the sending estimate of 333 s `[derived]` are stated apart, because they cover different quantities.

No field of this file holds a MAC address. A MAC address crossed the control line in the `role` command and the `role` reply alone ([specification section 7](../docs/fortunelabs_bolis_spec.md#7-data-handling)).

## Answers

| Question | Answer | The change it triggers |
|---|---|---|
| Whether a verification pair passes on the same bench | Open. This file holds the first run of the pair, and the pass test reads both runs | None yet. The session of the second run states the verdict |
| Whether `bolis run` drives a whole run against hardware | Yes. One execution swept 36 cells, wrote the record, wrote the report, and returned 0 | None. The blockers that the package expected did not appear |
| Whether the record of a run meets the schema | Yes, on the write and on a second check of the file | None |
| Whether a report states that its run belongs to a verification pair | Yes, with the run ID, the record link, and no verdict | None. Section 8 of the design stands |
| Whether `message_loss.ratio` reads the loss of the link in a run record | Yes. It read 0 on every cell that lost no packet | None. The message assembly of WP-0010 holds in a record |
| Whether a message of three packets completes on hardware | Yes. 666 messages of 3 packets each completed, and none was incomplete | None. Section 5.5 of the design stands |
| Whether the channel moved loss in this run | Yes. Channel 4 read 0.0085 against 0 on channel 2, with intervals that do not overlap | None. The list enters the pair test |
| Whether the transmit power moved loss in this run | Yes. The set value 8 read 0.0200 against 0 at the set value 20 | None. The list enters the pair test |
| Whether the payload moved loss in this run | No. The largest difference exceeded the drift band, and the two intervals overlap | None. The rule requires both tests, and this is the first cell to separate them |
| Whether a read-back value differed from a requested value | No, on all 11 channels and all 11 power set values | None |
| Whether this run replaces a `[proposal]` value of the design | No. The run bounded three figures and left the fourth measurable only by an alternative value | None |
| Whether an operator sees progress during a sweep | No. The command prints nothing for the 266 s between its header and its result | A decision on whether the command reports progress, which belongs to its own package |
