# The first bench session

This file holds the observations of the first Bolis bench session. The session followed [`docs/bench-spike.md`](../docs/bench-spike.md) section 3 and answered the first four facts of [specification section 13](../docs/fortunelabs_bolis_spec.md#13-open-items) open item 7. The fifth fact needs a verification pair and belongs to a later session ([`2026-10-01-reproducibility-verification.md`](../docs/adr/2026-10-01-reproducibility-verification.md)).

Every number of the session rests on the chip and the transport that [`2026-12-04-the-chip-of-the-first-bench-run.md`](../docs/adr/2026-12-04-the-chip-of-the-first-bench-run.md) fixes. A number measured here holds for the ESP32-S3 and reaches another supported chip only through a run on that chip.

## Provenance

| Field | Value |
|---|---|
| Session date | 2026-12-04 |
| Repository commit | `376665a6455bf180eba34b35f72b809a4042e486` |
| Toolchain | ESP-IDF v5.5.4, `xtensa-esp-elf-gcc` 14.2.0, crosstool-NG esp-14.2.0_20260121 |
| Board revision | ESP32-S3, QFN56, revision v0.2 on both nodes `[measured]` |
| Firmware | Path `source`, ELF SHA-256 `cd1e30f8783b3d8e6e4250b437da5f187497893460ad330b75b891dbdc1dd417`, Bolis version 0.1.0, Bluetooth controller disabled, on both nodes `[measured]` |
| Radio | ESP-NOW version 2, payload limit 1470 bytes, country code `01`, on both nodes `[measured]` |
| Geometry | 20 cm apart `[declared]`, flat on the desk `[declared]`, PCB antenna `[declared]`, no enclosure `[declared]` |
| Control-line transport | USB-UART bridge, CH340, UART0 at 115200 baud `[configured]` |

Both nodes reported one ELF SHA-256, so the pair carried one firmware.

The boards carry 8 MB of embedded PSRAM and 16 MB of flash `[measured]`. The build leaves PSRAM disabled and states a flash size of 2 MB `[configured]`, so the session used neither.

## Configuration

| Value | Setting |
|---|---|
| Run ID | 20261204 `[configured]` |
| Channel | 1 `[configured]` |
| Transmit power set value | 44, in units of 0.25 dBm, except where fact 3 swept the ladder `[configured]` |
| Payload | 128 bytes, except where fact 4 swept 14 bytes and 1470 bytes `[configured]` |
| Frames per pass | 2000, except the long pass of fact 2 `[configured]` |
| Frames of the long pass | 80000 `[configured]` |
| Passes | 8 broadcast and 3 unicast `[measured]` |

## Observations

### Fact 1, the rate configuration of the broadcast peer

Every `cell` command of the session answered `ok`, so `esp_now_set_peer_rate_config` returned `ESP_OK` on the broadcast peer and on the peer of the receiver `[measured]`.

The send-to-callback histogram of the broadcast pass at 128 bytes held 1854 of 2000 entries in bin 5, 107 in bin 6, and 39 in bin 7 `[measured]`. Bin 5 covers 1024 microseconds up to 2048 microseconds, excluding the upper edge ([`2026-11-13-the-sending-loop-of-a-pass.md`](../docs/adr/2026-11-13-the-sending-loop-of-a-pass.md)).

The model of [thinkbook section 3](../docs/fortunelabs_bolis_thinkbook.md#3-cost-and-loss-model) gives the airtime of one frame at 1 Mbps as $T(p) = 192 + 8 B(p)$ microseconds, with $B(p) = 36 + p + 7 k(p)$:

| Payload, bytes | $B(p)$, bytes | $T(p)$, microseconds | Bin that holds $T(p)$ | Bin that held the mass |
|---|---|---|---|---|
| 14 | 57 `[derived]` | 648 `[derived]` | 4 `[derived]` | 4 `[measured]` |
| 128 | 171 `[derived]` | 1560 `[derived]` | 5 `[derived]` | 5 `[measured]` |
| 1470 | 1548 `[derived]` | 12576 `[derived]` | 8 `[derived]` | 8 `[measured]` |

The floor of each distribution sits in the bin that the 1 Mbps airtime predicts, and no distribution held mass below that bin. A frame that left at a higher rate would occupy less airtime: at 11 Mbps the 1470-byte frame would take about 1318 microseconds `[derived]`, which falls in bin 5 rather than bin 8.

### Fact 2, the send failure near 78,000 broadcast frames

One broadcast pass carried 80000 frames inside one ESP-NOW session, because the long-run guard re-initializes ESP-NOW at the start of each pass and not inside one ([`2026-12-01-the-long-run-guard-of-a-pass.md`](../docs/adr/2026-12-01-the-long-run-guard-of-a-pass.md)). The pass crossed the reported count of about 78,000 frames ([S14] `[borrowed]`).

| Counter | Value |
|---|---|
| `frames_sent` | 80000 `[measured]` |
| `packets_sent` | 80000 `[measured]` |
| `callback_ok` | 80000 `[measured]` |
| `callback_failed` | 0 `[measured]` |
| `no_mem_events` | 0 `[measured]` |
| `send_errors` | empty `[measured]` |
| Pass duration | 154.153 s `[measured]` |

The pass reached its budget, and no `ESP_ERR_ESPNOW_NO_MEM` occurred.

The receiver counted 79959 packets of the 80000 that the sender put on the air `[measured]`, so the first-attempt loss of that pass was 0.051% `[derived]`. The loss run-length histogram held 41 entries in bin 0 and nothing above it `[measured]`, so every one of the 41 lost packets was an isolated loss rather than part of a burst.

RSSI over that pass held a minimum of -63 dBm, a mean of -45.1 dBm, and a maximum of -30 dBm `[measured]`. The shorter pass of fact 1 held -39 dBm, -33.4 dBm, and -32 dBm `[measured]`, so the spread widened over the longer pass.

### Fact 3, the read-back transmit power

One `cell` command per set value of the ladder of [thinkbook section 4](../docs/fortunelabs_bolis_thinkbook.md#4-variables-and-confounds) read `power_set_value_read_back` from the reply.

| Requested set value | Read-back set value |
|---|---|
| 8 | 8 `[measured]` |
| 20 | 20 `[measured]` |
| 28 | 28 `[measured]` |
| 34 | 34 `[measured]` |
| 44 | 44 `[measured]` |
| 52 | 52 `[measured]` |
| 56 | 56 `[measured]` |
| 60 | 60 `[measured]` |
| 66 | 66 `[measured]` |
| 72 | 72 `[measured]` |
| 80 | 80 `[measured]` |

The read-back equalled the request in all 11 rows, so no two set values of the sweep map onto one level in the value that the radio reports.

This observation covers the value that the driver reports and not the power that the antenna radiates. The ladder of 11 levels from 2 dBm to 20 dBm stays `[borrowed]` ([S2]), because an answer about radiated power needs an RF measurement, which specification section 4 puts outside v0.

### Fact 4, the send-to-callback histogram in unicast

One broadcast pass and one unicast pass ran at each of three payload sizes, on the same condition.

| Payload, bytes | Pass | Bin that held the mass | Entries in that bin |
|---|---|---|---|
| 14 | broadcast | 4 | 1883 `[measured]` |
| 14 | unicast | 5 | 1934 `[measured]` |
| 128 | broadcast | 5 | 1884 `[measured]` |
| 128 | unicast | 6 | 1940 `[measured]` |
| 1470 | broadcast | 8 | 1978 `[measured]` |
| 1470 | unicast | 8 | 1981 `[measured]` |

The unicast pass moved the mass one bin above the broadcast pass at 14 bytes and at 128 bytes, and it held the same bin at 1470 bytes `[measured]`.

No histogram of the session held an entry in bin 0 or in bin 15 `[measured]`, so the scale truncated no distribution at either end.

Every unicast pass counted `callback_failed` at 0 and `duplicates` at 0, and every pass received every packet that the sender put on the air `[measured]`. No frame of the session needed a retry, so the mass above the broadcast bin states the cost of the acknowledgement of a unicast frame and not the retry structure that [thinkbook section 2](../docs/fortunelabs_bolis_thinkbook.md#2-what-loss-means) predicts. A retry structure needs a link that loses frames, which this geometry did not produce.

### The five values that the passes bound

| Value | Current figure | Observation |
|---|---|---|
| Receiver queue depth | 32 entries `[proposal]` | The highest `dropped_packets` of any pass of the session was 0 `[measured]`, including the 80000-frame pass and the 1470-byte passes |
| Duplicate window | 64 positions `[proposal]` | `duplicates` was 0 on each of the three unicast passes `[measured]` |
| Progress reply interval | 1000 milliseconds `[proposal]` | 154 progress replies of the long pass held a gap of 0.999 s at the least, 1.006 s at the most, and 1.001 s on the mean `[measured]` |
| Short reply timeout | 2 s `[proposal]` | 58 commands of the session answered in 22.33 ms at the least, 43.82 ms at the most, and 31.31 ms on the mean `[measured]`. The widest came from a receiver `stats` reply |
| `go` liveness timeout | 3 s `[proposal]` | Three times the widest measured interval is 3.018 s `[derived]`. At 3 s the timeout absorbs one lost progress line, which costs 2.012 s `[derived]`, and it does not absorb two, which cost 3.018 s `[derived]` |

### A counter that the firmware does not keep

`messages_complete` and `messages_incomplete` read 0 on every pass, while the sender counted `messages_sent` at 2000 on the pass of fact 1 and at 80000 on the pass of fact 2 `[measured]`. At 128 bytes against a payload limit of 1470 bytes, one message is one packet, so a complete pass should count one message per packet.

The firmware declares both counters and states both in the `stats` reply, and it assigns neither. The message assembly of [`docs/design.md` section 5.5](../docs/design.md#55-the-receiver) is therefore unimplemented, which makes `message_loss.ratio` of every cell 1.0 while its first-attempt loss states 0 ([`2026-11-13-loss-quantities-in-a-cell.md`](../docs/adr/2026-11-13-loss-quantities-in-a-cell.md)). This session measured the gap and did not change it.

## Labels

Every number in this file carries one label ([`2026-10-01-number-origin-labels.md`](../docs/adr/2026-10-01-number-origin-labels.md)):

- `[measured]` marks a number that a node counted or that the host timed during this session.
- `[configured]` marks a number that this session set.
- `[derived]` marks a number that this file computes from other numbers, and the line states the computation.
- `[declared]` marks a number that a person stated, which covers the four geometry fields.
- `[borrowed]` marks a number from outside Fortune Labs, with its source key.
- `[proposal]` marks a figure that a record fixed and that no run had confirmed before this session.

No field of this file holds a MAC address. A MAC address crossed the control line in the `role` command and the `role` reply alone ([specification section 7](../docs/fortunelabs_bolis_spec.md#7-data-handling)).

## Answers

| Question | Answer | The change it triggers |
|---|---|---|
| Fact 1, whether the rate configuration applies to the broadcast peer | Yes. The call returned `ESP_OK`, and the histogram floor sat in the bin that the 1 Mbps airtime predicts at all three payload sizes | None. The PHY rate record stands |
| Fact 2, whether the send failure near 78,000 frames occurs | No. One session carried 80000 frames with `no_mem_events` at 0 and an empty `send_errors` | A record decides whether the long-run guard stays, because the guard is a consequence of an accepted record |
| Fact 3, whether the read-back transmit power matches the ladder | The read-back equalled the request in all 11 rows. The dBm mapping stays `[borrowed]` | None. The sweep already records both values |
| Fact 4, whether the histogram shows the retry structure in unicast | Partly. Unicast moved the mass one bin up at 14 bytes and 128 bytes and held the bin at 1470 bytes, and no frame needed a retry, so no retry structure appeared | A record decides whether the histogram scale stands. The measured distribution fits the current scale and truncates at neither end |
| The receiver queue depth | 32 entries stand. No pass dropped a packet | A record replaces the `[proposal]` label |
| The duplicate window | Untested. No pass produced a duplicate | A record states that this session did not exercise the window |
| The progress reply interval | 1000 milliseconds stand, measured at 1.001 s on the mean over 154 replies | A record replaces the `[proposal]` label |
| The short reply timeout | 2 s stand, against a widest measured command-to-reply time of 43.82 ms | A record replaces the `[proposal]` label |
| The `go` liveness timeout | 3 s stand, and they absorb one lost progress line and not two | A record replaces the `[proposal]` label |
| The wait and the attempt budget after `ESP_ERR_ESPNOW_NO_MEM` | Untested. No pass raised that error | A record states that this session did not exercise either value |

A change to a value that an accepted record fixed goes through a new record, because an accepted record is never edited ([`docs/record-lifecycle.md`](../docs/record-lifecycle.md)).
