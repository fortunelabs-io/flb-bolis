# The message assembly on hardware

This file holds the observations of the bench session that confirmed the message assembly of the receiver on hardware. The session closes the hardware criterion of WP-0010 and the done condition of M-004.

The session of 2026-12-04 measured `messages_complete` at 0 on every pass, because the firmware declared both message counters and assigned neither ([`2026-12-04-the-first-bench-session.md`](./2026-12-04-the-first-bench-session.md)). The assembly of [`docs/design.md` section 5.5](../docs/design.md#55-the-receiver) now runs on both nodes, and this session states what the counters report.

Every number of the session rests on the chip and the transport that [`2026-12-04-the-chip-of-the-first-bench-run.md`](../docs/adr/2026-12-04-the-chip-of-the-first-bench-run.md) fixes. A number measured here holds for the ESP32-S3 and reaches another supported chip only through a run on that chip.

## Provenance

| Field | Value |
|---|---|
| Session date | 2026-12-21 |
| Repository commit | `a7b1abca8ab0bd710eafa895239599a4228491ad` |
| Toolchain | ESP-IDF v5.5.4, `xtensa-esp-elf-gcc` 14.2.0, crosstool-NG esp-14.2.0_20260121 |
| Board revision | ESP32-S3, chip revision 2 on both nodes `[measured]` |
| Firmware | Path `source`, ELF SHA-256 `f8360d1654b2ec9d4a516670e608a8ad16e2cfd5ab893a1c45a577b894604322`, Bolis version 0.1.0, Bluetooth controller disabled, on both nodes `[measured]` |
| Radio | ESP-NOW version 2, payload limit 1470 bytes, country code `01`, on both nodes `[measured]` |
| Geometry | 20 cm apart `[declared]`, flat on the desk `[declared]`, PCB antenna `[declared]`, no enclosure `[declared]` |
| Control-line transport | USB-UART bridge, CH340, UART0 at 115200 baud `[configured]` |

Both nodes reported one ELF SHA-256, so the pair carried one firmware.

The ELF SHA-256 of this session differs from the one that the session of 2026-12-04 recorded, because the message assembly reached `main` between the two sessions. The chip revision that the `hello` reply states as 2 is the revision that the file of 2026-12-04 recorded as v0.2.

The host drove the nodes through `Orchestrator.run_cell` of the host package. The `bolis run` command offers the default plan and the grid plan alone, and this confirmation needs one cell per payload, so the session reached the orchestrator directly and wrote no run record. The orchestrator applies the `cell`, `go`, and `stats` commands of a pass in the order that [`docs/design.md` section 5.2](../docs/design.md#52-the-control-plane) states, so the counters below come from the same code path that a run uses.

## Configuration

| Value | Setting |
|---|---|
| Run ID | 20261221 `[configured]` |
| Channel | 1 `[configured]` |
| Transmit power set value | 44, in units of 0.25 dBm `[configured]` |
| Payload of the first cell | 128 bytes `[configured]` |
| Payload of the second cell | 1471 bytes `[configured]` |
| Frames per pass | 2000 `[configured]` |
| Mode | Broadcast `[configured]` |
| Passes | 4 broadcast `[measured]` |

The session ran the two cells twice. The first execution of the second cell lost one packet, which section "A message that lost a fragment" below states. The host did not retain the output of the first cell of that execution, so this file states the counters of the second execution for both cells and the counters of the first execution for the second cell alone.

The payload of the second cell sits one byte above the payload limit, so one message maps to 2 packets `[derived]` by $n(p) = \lceil p / L \rceil$ with $p = 1471$ bytes and $L = 1470$ bytes. The payload of the first cell maps to 1 packet `[derived]` by the same formula.

## Observations

### A message of one packet

The cell at 128 bytes sends one packet per message, so a complete pass counts one message per packet.

| Counter | Node | Value |
|---|---|---|
| `messages_sent` | sender | 2000 `[measured]` |
| `packets_sent` | sender | 2000 `[measured]` |
| `frames_sent` | sender | 2000 `[measured]` |
| `callback_ok` | sender | 2000 `[measured]` |
| `callback_failed` | sender | 0 `[measured]` |
| `no_mem_events` | sender | 0 `[measured]` |
| `send_errors` | sender | empty `[measured]` |
| `packets_received` | receiver | 2000 `[measured]` |
| `messages_complete` | receiver | 2000 `[measured]` |
| `messages_incomplete` | receiver | 0 `[measured]` |
| `duplicates` | receiver | 0 `[measured]` |
| `corrupt_packets` | receiver | 0 `[measured]` |
| `foreign_packets` | receiver | 0 `[measured]` |
| `dropped_packets` | receiver | 0 `[measured]` |

`messages_complete` equalled the `messages_sent` of the sender, and `messages_incomplete` stayed at 0. The pass lost no packet, so the loss run-length histogram held 0 in every one of its 16 bins `[measured]`.

The host computed `first_attempt_loss.ratio` at 0 and `message_loss.ratio` at 0 for this cell `[derived]`, each from the counters of the two nodes by the quantities of [`2026-11-13-loss-quantities-in-a-cell.md`](../docs/adr/2026-11-13-loss-quantities-in-a-cell.md). A cell that lost no packet therefore states a message loss of 0 rather than the 1.0 that the session of 2026-12-04 measured.

RSSI over the pass held a minimum of -43 dBm, a mean of -38.7 dBm, and a maximum of -35 dBm `[measured]`.

The send-to-callback histogram held 1877 entries in bin 5, 91 in bin 6, and 32 in bin 7 `[measured]`, which repeats the bin that the session of 2026-12-04 measured at this payload.

### A message of two packets

The cell at 1471 bytes sends two packets per message, so a complete pass counts one message per two packets.

| Counter | Node | Value |
|---|---|---|
| `messages_sent` | sender | 1000 `[measured]` |
| `packets_sent` | sender | 2000 `[measured]` |
| `frames_sent` | sender | 2000 `[measured]` |
| `callback_ok` | sender | 2000 `[measured]` |
| `callback_failed` | sender | 0 `[measured]` |
| `no_mem_events` | sender | 0 `[measured]` |
| `send_errors` | sender | empty `[measured]` |
| `packets_received` | receiver | 2000 `[measured]` |
| `messages_complete` | receiver | 1000 `[measured]` |
| `messages_incomplete` | receiver | 0 `[measured]` |
| `duplicates` | receiver | 0 `[measured]` |
| `corrupt_packets` | receiver | 0 `[measured]` |
| `foreign_packets` | receiver | 0 `[measured]` |
| `dropped_packets` | receiver | 0 `[measured]` |

The sender counted 2000 packets and 1000 messages, and the receiver completed all 1000 of them. The two fragments of each message therefore reached the assembly in order, and the assembly closed each message at its second fragment. The pass lost no packet, so the loss run-length histogram held 0 in every bin `[measured]`, and `message_loss.ratio` of the cell read 0 `[derived]`.

RSSI over the pass held a minimum of -43 dBm, a mean of -38.7 dBm, and a maximum of -34 dBm `[measured]`.

The send-to-callback histogram held 1940 entries in bin 7, 59 in bin 8, and 1 in bin 9 `[measured]`. The sender divides a message as evenly as it can, so a message of 1471 bytes over 2 packets carries a fragment of 736 bytes and a fragment of 735 bytes `[derived]` ([`components/bolis/src/bol_sender.c`](../components/bolis/src/bol_sender.c)). The model of [thinkbook section 3](../docs/fortunelabs_bolis_thinkbook.md#3-cost-and-loss-model) gives $B(736) = 793$ bytes and $T(736) = 6536$ microseconds `[derived]`, and $B(735) = 792$ bytes and $T(735) = 6528$ microseconds `[derived]`. Both values fall in bin 7, which covers 4096 microseconds up to 8192 microseconds, excluding the upper edge ([`2026-11-13-the-sending-loop-of-a-pass.md`](../docs/adr/2026-11-13-the-sending-loop-of-a-pass.md)). The mass of the histogram sits in the bin that the airtime of an even fragment predicts.

### A message that lost a fragment

The first execution of the cell at 1471 bytes lost one packet.

| Counter | Node | Value |
|---|---|---|
| `messages_sent` | sender | 1000 `[measured]` |
| `packets_sent` | sender | 2000 `[measured]` |
| `callback_ok` | sender | 2000 `[measured]` |
| `callback_failed` | sender | 0 `[measured]` |
| `no_mem_events` | sender | 0 `[measured]` |
| `packets_received` | receiver | 1999 `[measured]` |
| `messages_complete` | receiver | 999 `[measured]` |
| `messages_incomplete` | receiver | 1 `[measured]` |
| `duplicates` | receiver | 0 `[measured]` |
| `corrupt_packets` | receiver | 0 `[measured]` |
| `dropped_packets` | receiver | 0 `[measured]` |

The loss run-length histogram held 1 entry in bin 0 and nothing above it `[measured]`, so the pass lost one isolated packet. The first-attempt loss of the pass was 0.05% `[derived]`, which is 1 lost packet over 2000 packets sent.

One lost packet took exactly one message. `messages_complete` and `messages_incomplete` sum to 1000 `[derived]`, which equals the `messages_sent` of the sender, so the finish of the pass accounted for every message that the sender put on the air. This is the only pass of the session that raised `messages_incomplete`, and it is the rule that a fragment of a later message closes a message whose fragment is missing ([`2026-11-13-the-receiving-loop-of-a-pass.md`](../docs/adr/2026-11-13-the-receiving-loop-of-a-pass.md)).

RSSI over the pass held a minimum of -43 dBm, a mean of -38.2 dBm, and a maximum of -34 dBm `[measured]`. The send-to-callback histogram held 1907 entries in bin 7 and 93 in bin 8 `[measured]`.

### The values that the passes bound

| Value | Current figure | Observation |
|---|---|---|
| Receiver queue depth | 32 entries `[proposal]` | `dropped_packets` was 0 on each of the 4 passes `[measured]`, including the two passes at 1471 bytes |
| Duplicate window | 64 positions `[proposal]` | `duplicates` was 0 on each of the 4 passes `[measured]`. Every pass of the session ran in broadcast mode, which sends no retry, so the session exercised the window no more than the session of 2026-12-04 did |

## Labels

Every number in this file carries one label ([`2026-10-01-number-origin-labels.md`](../docs/adr/2026-10-01-number-origin-labels.md)):

- `[measured]` marks a number that a node counted or that the host computed from the counters of a node during this session.
- `[configured]` marks a number that this session set.
- `[derived]` marks a number that this file computes from other numbers, and the line states the computation.
- `[declared]` marks a number that a person stated, which covers the four geometry fields.
- `[proposal]` marks a figure that a record fixed and that no run has confirmed.

No field of this file holds a MAC address. A MAC address crossed the control line in the `role` command and the `role` reply alone ([specification section 7](../docs/fortunelabs_bolis_spec.md#7-data-handling)).

## Answers

| Question | Answer | The change it triggers |
|---|---|---|
| Whether a pass that loses no packet, at a payload of one packet, reports `messages_complete` equal to `messages_sent` | Yes. Both counters read 2000, and `messages_incomplete` read 0 | None. Section 5.5 of the design stands |
| Whether a pass above the payload limit reports `messages_complete` equal to the messages whose every fragment arrived | Yes. The sender counted 1000 messages over 2000 packets, and the receiver completed 1000 | None. Section 5.5 of the design stands |
| Whether a message that lost a fragment counts in `messages_incomplete` | Yes. One isolated lost packet raised `messages_incomplete` to 1 and held `messages_complete` at 999 | None. Section 5.5 of the design stands |
| Whether `message_loss.ratio` of a cell that lost no packet reads 0 | Yes, on both cells | None. The loss quantities record stands |
| Whether the counters of a pass account for every message | Yes. The two counters sum to the `messages_sent` of the sender on every pass of the session | None |
