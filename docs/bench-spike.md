# The bench spike

The bench spike answers the facts that [specification section 13](./fortunelabs_bolis_spec.md#13-open-items) lists as open item 7 and that [thinkbook Part 3](./fortunelabs_bolis_thinkbook.md) repeats. This file states the procedure of each one. It states what the operator configures, what the operator observes, what counts as an answer, and what the answer changes in [`docs/design.md`](./design.md).

## How to read this file

This file settles nothing new. Every statement here comes from a source, and the link beside it names that source.

**Labels.** No Bolis run has produced a measurement, so no number in this file carries `[measured]`. A value carries `[proposal]` when the record that fixed it marked it so. A value carries `[borrowed]` with its source key when it comes from outside Fortune Labs. A value that one line computes from another carries `[derived]`. A value with no label is a settled choice that a record fixed, in the convention that [`docs/design.md`](./design.md) states.

**Scope.** This file states a procedure, not a design choice. A result of the spike that replaces a value belongs to a new decision record, because every record that fixed one of those values carries `Accepted` and an accepted record is never edited ([`docs/record-lifecycle.md`](./record-lifecycle.md), [`docs/adr/README.md`](./adr/README.md)).

## 1. What the spike answers

The specification lists five facts. Four of them need one bench session. The fifth needs a verification pair, whose second run starts on a later calendar day, so it runs separately ([`2026-10-01-reproducibility-verification.md`](./adr/2026-10-01-reproducibility-verification.md)).

| Fact | Question | The record it tests |
|---|---|---|
| 1 | Whether `esp_now_set_peer_rate_config` applies to the broadcast peer | [`2026-10-01-phy-rate-fixed-at-1-mbps.md`](./adr/2026-10-01-phy-rate-fixed-at-1-mbps.md) |
| 2 | Whether the send failure near 78,000 broadcast frames occurs on a native ESP-IDF build | [`2026-10-01-loss-metric-and-send-mode.md`](./adr/2026-10-01-loss-metric-and-send-mode.md) |
| 3 | Whether the read-back transmit power matches the quantization table | [thinkbook section 4](./fortunelabs_bolis_thinkbook.md#4-variables-and-confounds) |
| 4 | Whether the send-to-callback histogram shows the retry structure in unicast | [`2026-11-13-the-sending-loop-of-a-pass.md`](./adr/2026-11-13-the-sending-loop-of-a-pass.md) |
| 5 | Whether a verification pair passes on the same bench | [`2026-10-01-reproducibility-verification.md`](./adr/2026-10-01-reproducibility-verification.md) |

## 2. The bench and the provenance

The spike runs on two ESP32 boards, both connected to one host by USB, which is the bench that [specification section 4](./fortunelabs_bolis_spec.md#4-scope) puts in scope.

Every number that the spike produces carries its provenance. [`evidence/README.md`](../evidence/README.md) states the fields of one evidence file and the directory that holds it. The operator writes one evidence file per bench session, before the session answers any fact.

The operator reads the provenance of the firmware from the `hello` reply of each node, which carries the chip, the chip revision, the ESP-IDF version, the ESP-NOW version, the payload limit, the Bolis version, the firmware path, the ELF SHA-256, the Bluetooth controller state, and the country code ([`docs/design.md` section 5.2](./design.md#52-the-control-plane)).

No evidence file holds a MAC address. A MAC address crosses the control line in the `role` command and the `role` reply alone ([specification section 7](./fortunelabs_bolis_spec.md#7-data-handling)).

## 3. The procedure of each fact

Each procedure below drives the nodes over the control line. The host sends `hello` to both nodes first, then `role` to the receiver, then `role` to the sender, because the MAC address of the receiver reaches the sender as `peer_mac` ([`docs/design.md` section 5.2](./design.md#52-the-control-plane)).

### 3.1 The rate configuration of the broadcast peer

The component sets 1 Mbps for every peer it adds ([`2026-10-01-phy-rate-fixed-at-1-mbps.md`](./adr/2026-10-01-phy-rate-fixed-at-1-mbps.md)). The record leaves open whether the call that sets the rate applies to the broadcast peer, and the API cannot read a rate back ([thinkbook section 4](./fortunelabs_bolis_thinkbook.md#4-variables-and-confounds)).

1. Start both nodes and read the return code of the call that sets the rate on the broadcast peer.
2. Run one broadcast pass at the fallback baseline, which is channel 1, power set value 44, and payload 128 bytes ([`2026-11-10-run-plan-resolution.md`](./adr/2026-11-10-run-plan-resolution.md)).
3. Record the send-to-callback histogram of that pass.

The answer states the return code. A return code of `ESP_OK` does not prove that the rate applies, because the API reads no rate back. The histogram carries the second half of the answer: the airtime of a frame at 1 Mbps sets the floor of the distribution, so a distribution whose floor sits below that airtime states that the frames left at a higher rate ([`2026-11-13-the-sending-loop-of-a-pass.md`](./adr/2026-11-13-the-sending-loop-of-a-pass.md)).

A return code other than `ESP_OK`, or a floor below the airtime of 1 Mbps, needs a new record, because the PHY rate record rests on the call applying to every peer.

### 3.2 The send failure near 78,000 broadcast frames

A public issue reports that ESP-NOW stops sending after about 78,000 broadcast frames on one ESP-IDF v5.x build, with `ESP_ERR_ESPNOW_NO_MEM` ([S14] `[borrowed]`, [thinkbook section 8](./fortunelabs_bolis_thinkbook.md#8-sweep-design)).

1. Configure one cell at the fallback baseline.
2. Set the frame budget of that cell above 78,000 frames `[borrowed]`, so that one pass crosses the reported count inside one ESP-NOW session.
3. Run the pass and record `send_errors`, `no_mem_events`, and `frames_sent` from the `stats` reply.
4. Record the frame count at the first `ESP_ERR_ESPNOW_NO_MEM`, if one occurs.

The `go` command takes the frame budget as an unsigned 32-bit value, and the firmware requires the budget of the `cell` command and the budget of the `go` command to agree, so one pass above 78,000 frames needs no change to the firmware ([`components/bolis/src/bol_console.c`](../components/bolis/src/bol_console.c)).

The answer states whether the failure occurs, and at which frame count. A pass that reaches its budget with `no_mem_events` at zero states that the failure does not occur on the build under test, which puts the need for the long-run guard in question. That guard is a consequence of an accepted record, so dropping it needs a new record ([`2026-10-01-loss-metric-and-send-mode.md`](./adr/2026-10-01-loss-metric-and-send-mode.md)).

### 3.3 The read-back transmit power

Set values quantize to 11 levels from 2 to 20 dBm ([S2] `[borrowed]`, [thinkbook section 4](./fortunelabs_bolis_thinkbook.md#4-variables-and-confounds)). A set value counts in units of 0.25 dBm, so the 11 points of the sweep carry the values below ([`docs/design.md` section 6](./design.md#6-the-sweep)).

| Set value | Expected power, dBm |
|---|---|
| 8 | 2 `[derived]` |
| 20 | 5 `[derived]` |
| 28 | 7 `[derived]` |
| 34 | 8.5 `[derived]` |
| 44 | 11 `[derived]` |
| 52 | 13 `[derived]` |
| 56 | 14 `[derived]` |
| 60 | 15 `[derived]` |
| 66 | 16.5 `[derived]` |
| 72 | 18 `[derived]` |
| 80 | 20 `[derived]` |

Each expected power is the set value multiplied by 0.25 dBm. The column is `[derived]` from the unit and the set value, and no run has confirmed it.

1. Send one `cell` command per set value of the table, in the order of the table.
2. Read `power_set_value_read_back` from each `cell` reply ([`docs/design.md` section 5.2](./design.md#52-the-control-plane)).
3. Record the requested set value and the read-back set value as one pair per row.

The answer states, for each of the 11 rows, whether the read-back value equals the requested value. A row where the two differ states that the chip quantized the request, and the pair of values states the level that the chip holds.

A mismatch changes no record by itself, because the sweep already records the requested power and the read-back power as separate numbers ([thinkbook section 4](./fortunelabs_bolis_thinkbook.md#4-variables-and-confounds)). A mismatch that maps two requested set values onto one level makes two cells of the sweep identical in condition, and the report states the read-back value in that case.

### 3.4 The send-to-callback histogram in unicast

Each retry adds backoff time, so the distribution of the send-to-callback time shows the retry structure ([S5] `[borrowed]`, [thinkbook section 2](./fortunelabs_bolis_thinkbook.md#2-what-loss-means)).

1. Run one broadcast pass and one unicast pass at the fallback baseline, on the same cell.
2. Record `send_to_callback_us_histogram` from the `stats` reply of each pass.
3. Repeat both passes at payload 14 bytes and at payload 1470 bytes, which are the ends of the swept payload list ([`docs/design.md` section 6](./design.md#6-the-sweep)).

The current scale holds microseconds on a doubling scale `[proposal]`. Bin 0 holds every value below 64 microseconds, bin $k$ for $k$ from 1 to 14 holds every value from $64 \times 2^{k-1}$ up to $64 \times 2^{k}$ excluding the upper edge, and bin 15 holds every value at or above 1048576 microseconds ([`2026-11-13-the-sending-loop-of-a-pass.md`](./adr/2026-11-13-the-sending-loop-of-a-pass.md)).

The answer states three things. It states whether the broadcast histogram of each payload sits in the bin that the airtime of that payload predicts, which is bin 4 for 14 bytes, bin 6 for 250 bytes, and bin 8 for 1470 bytes `[proposal]`. It states whether the unicast histogram holds mass above that bin. It states whether mass reaches bin 0 or bin 15, because mass in either one states that the scale truncates the distribution.

The record that fixed the scale states that the first bench run replaces it with a scale that the measured distribution supports, so this fact produces a replacement rather than a confirmation in most outcomes.

## 4. The proposal values that the first bench run replaces

Three accepted records bind the first bench run to replace a value. Each row below names the value, its place in the design, and the fact of section 1 that observes it.

| Value | Current figure | Design | Fact that observes it |
|---|---|---|---|
| The send-to-callback histogram scale | A doubling scale from 64 microseconds `[proposal]` | Section 5.4 | Fact 4 |
| The wait after `ESP_ERR_ESPNOW_NO_MEM` | 10 milliseconds `[proposal]` | Section 5.4 | Fact 2 |
| The attempt budget after `ESP_ERR_ESPNOW_NO_MEM` | 10 attempts `[proposal]` | Section 5.4 | Fact 2 |
| The receiver queue depth | 32 entries `[proposal]` | Section 5.5 | None |
| The duplicate window | 64 positions `[proposal]` | Section 5.5 | None |
| The progress reply interval | 1000 milliseconds `[proposal]` | Section 5.2 | None |
| The short reply timeout | 2 seconds `[proposal]` | Section 5.2 | None |
| The `go` liveness timeout | 3 seconds `[proposal]` | Section 5.2 | None |

[`2026-11-13-the-sending-loop-of-a-pass.md`](./adr/2026-11-13-the-sending-loop-of-a-pass.md) binds the first three rows. [`2026-11-13-the-receiving-loop-of-a-pass.md`](./adr/2026-11-13-the-receiving-loop-of-a-pass.md) binds the queue depth and the window. [`2026-11-12-serial-transport-reply-timeouts.md`](./adr/2026-11-12-serial-transport-reply-timeouts.md) binds the three timeouts.

Five rows carry no fact. The four facts of one bench session observe three of the eight values, and the records bind all eight. A bench session that answers the four facts therefore leaves five values at `[proposal]`.

Four of those five rows need no separate run. The passes of section 3 produce the observation at no extra cost, and the operator records these counters in the same evidence file:

- `dropped_packets` from each `stats` reply bounds the queue depth. A pass with a count above zero states that the queue filled ([`docs/design.md` section 5.5](./design.md#55-the-receiver)).
- `duplicates` from each unicast `stats` reply bounds the duplicate window, because a retry of a frame that already arrived is the event that the window catches ([thinkbook section 2](./fortunelabs_bolis_thinkbook.md#2-what-loss-means)).
- The interval between two progress replies of one pass states the progress interval that the sender holds.
- The time from a command to its reply, measured over every command of the session, bounds the short timeout. One line of 512 bytes takes about 44 milliseconds at 115200 baud, and a command with its reply takes about 89 milliseconds ([`2026-11-12-serial-transport-reply-timeouts.md`](./adr/2026-11-12-serial-transport-reply-timeouts.md)).

The `go` liveness timeout is the fifth row, and it rests on the progress interval. Three times the progress interval leaves one lost progress line without effect, so the liveness timeout follows the progress interval rather than a separate observation ([`2026-11-12-serial-transport-reply-timeouts.md`](./adr/2026-11-12-serial-transport-reply-timeouts.md)).

The magic value carries `[proposal]` and no run replaces it. The magic holds `0x42` and then `0x4F` `[proposal]`, it rests on no distribution, and its record states that a later record may replace the value and that no run rests on it yet ([`2026-11-12-frame-header-encoding.md`](./adr/2026-11-12-frame-header-encoding.md)).

## 5. What the spike does not answer

- The verification pair, which is the fifth fact. Its second run starts on a later calendar day ([`2026-10-01-reproducibility-verification.md`](./adr/2026-10-01-reproducibility-verification.md)).
- The settle time between the last `go` reply and a `stats` command. It sits with the orchestrator and with no record ([`docs/design.md` section 13](./design.md#13-what-this-file-does-not-state)).
- The magic value of the frame header, as section 4 states.
- How a report states the verification pair. [`2026-11-18-the-verification-pair-in-a-report.md`](./adr/2026-11-18-the-verification-pair-in-a-report.md) carries `Status: Proposed`, so no statement of it governs ([`docs/record-lifecycle.md`](./record-lifecycle.md)).

## 6. What the operator settles before the session

- The long-run guard of section 5.4 is a consequence of an accepted record, and the firmware does not implement it today. Fact 2 therefore measures a build without the guard, which is the build that the reported failure applies to.
- Fact 2 needs one pass above 78,000 frames `[borrowed]`. At the airtime that [thinkbook section 3](./fortunelabs_bolis_thinkbook.md#3-cost-and-loss-model) states for a frame, that pass runs far longer than a cell of the default plan, and the operator plans the session around that duration.
- The geometry of the bench is declared, not measured, and the evidence file carries the declaration ([thinkbook section 4](./fortunelabs_bolis_thinkbook.md#4-variables-and-confounds)).
