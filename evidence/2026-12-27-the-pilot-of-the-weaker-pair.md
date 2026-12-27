# The pilot of the weaker pair

This file holds the pilot that chooses the geometry of a verification pair in which a variable moves loss. The passes of the pilot do not enter the pair.

**The verdict.** No distance qualifies, so the pair does not start. The bench has space for 80 cm at most `[declared]`. At 20 cm and at 40 cm, the pass at the lowest power set value lost too little. At 80 cm, the pass at the highest power set value lost too much.

The section "The rule" was committed before the first pass of the pilot. The commit history of this file shows the order.

## The rule

The pilot aims at transmit power. The power set value of 8 had the highest loss of the swept power set values in the second run of the last pair ([`2026-12-25-the-second-run-of-the-new-pair.md`](./2026-12-25-the-second-run-of-the-new-pair.md)).

**The passes.** Each distance has three rounds. Each round holds one broadcast pass at each of the power set values 8, 44, and 80 `[configured]`, on channel 1 with a payload of 128 bytes and 2000 frames `[configured]`. The order of the three values rotates from one round to the next. The rounds start 270 s apart `[configured]`, which is about one third of the duration of a run of the default plan. Loss on this bench arrives in windows of time, so three adjacent passes can all fall into one window.

**The test.** A distance qualifies when both conditions hold for the first-attempt loss:

- Each of the three passes at the power set value of 8 loses at least 0.05 `[proposal]`.
- Each of the three passes at the power set value of 80 loses at most 0.001 `[proposal]`.

The test reads each pass and not the mean, because the rule for moved loss needs all three visits of a condition to agree ([`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](../docs/adr/2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md)). The passes at the power set value of 44 have no limit. They state the loss at the baseline of the pair.

**The early stop.** When a pass breaks its limit, the distance cannot qualify, so the pilot stops at that distance after the round that holds the pass. This paragraph was added after round 1 at 20 cm and before the first pass at 40 cm. Round 1 at 20 cm lost 0.0235 `[derived]` at the power set value of 8, and both nodes were moved before round 2. The early stop does not change which distance qualifies. It leaves fewer passes that show how the loss changes over time.

**The distances.** The pilot starts at 20 cm and doubles the distance after each distance that does not qualify, for as long as the bench has space. Each distance gets one set of three rounds. The first distance that qualifies is the geometry of the pair, and the pilot stops there.

**An invalid pass.** The host runs an invalid pass again once, as it does in a run. If the second attempt is also invalid, the distance does not qualify.

**No geometry.** If no distance qualifies, the pair does not start, and this file states why.

**The evidence.** This file states every pass of the pilot, which includes the passes at a distance that did not qualify.

## Provenance

| Field | Value |
|---|---|
| Session date | 2026-12-27 |
| Repository commit | `97c91bc90f9ad8f3be48ca1aeaa9e112ce89581a`, which drove the host and built the image. The later commits of the session change this file alone |
| Toolchain | ESP-IDF v5.5.4, `xtensa-esp-elf-gcc` 14.2.0, crosstool-NG esp-14.2.0_20260121 |
| Host runtime | CPython 3.14.10, Bolis host package 0.1.0 `[measured]` |
| Board revision | ESP32-S3, chip revision 2 on both nodes `[measured]` |
| Firmware | Path `source`, ELF SHA-256 `7903d05705a46c5cdefa33537fcb2fb0d6724bd03192332b89512f116a5865e5`, Bolis version 0.1.0, Bluetooth controller disabled, on both nodes `[measured]` |
| Radio | ESP-NOW version 2, payload limit 1470 bytes, country code `01`, on both nodes `[measured]` |
| Geometry | 20 cm, 40 cm, and 80 cm apart `[declared]`. At each distance: flat on the desk `[declared]`, PCB antenna `[declared]`, no enclosure `[declared]`, a packed desk with a clear line of sight between the two nodes `[declared]` |
| Control-line transport | USB-UART bridge, CH340, UART0 at 115200 baud `[configured]` |

The image came from a new clone of the repository commit with the default configuration of the example. The session flashed it to both nodes before the first pass.

## Configuration

| Value | Setting |
|---|---|
| Channel | 1 `[configured]` |
| Transmit power set values | 8, 44, and 80, in units of 0.25 dBm `[configured]` |
| Payload | 128 bytes `[configured]` |
| Frames per pass | 2000 `[configured]` |
| Mode | Broadcast `[configured]` |
| PHY rate | 1 Mbps `[configured]` |
| Power save | None |

The host drove the passes through `Orchestrator.run_cell` of the host package, because `bolis run` offers no plan smaller than the default plan. The passes wrote no run record.

## Observations

### The passes

Every pass was valid on its first attempt. The time is the start of the pass in UTC.

| Distance | Round | Power set value | Start | Packets sent | Packets received | First-attempt loss | Mean RSSI |
|---|---|---|---|---|---|---|---|
| 20 cm `[declared]` | 1 | 8 `[configured]` | 2026-12-27T10:06:13Z | 2000 `[measured]` | 1953 `[measured]` | 0.0235 `[derived]` | -61.8 dBm `[measured]` |
| 20 cm `[declared]` | 1 | 44 `[configured]` | 2026-12-27T10:06:17Z | 2000 `[measured]` | 1975 `[measured]` | 0.0125 `[derived]` | -52.1 dBm `[measured]` |
| 20 cm `[declared]` | 1 | 80 `[configured]` | 2026-12-27T10:06:22Z | 2000 `[measured]` | 1999 `[measured]` | 0.0005 `[derived]` | -43.3 dBm `[measured]` |
| 40 cm `[declared]` | 1 | 8 `[configured]` | 2026-12-27T10:08:45Z | 2000 `[measured]` | 1986 `[measured]` | 0.0070 `[derived]` | -50.1 dBm `[measured]` |
| 40 cm `[declared]` | 1 | 44 `[configured]` | 2026-12-27T10:08:49Z | 2000 `[measured]` | 2000 `[measured]` | 0.0000 `[derived]` | -42.4 dBm `[measured]` |
| 40 cm `[declared]` | 1 | 80 `[configured]` | 2026-12-27T10:08:54Z | 2000 `[measured]` | 2000 `[measured]` | 0.0000 `[derived]` | -30.0 dBm `[measured]` |
| 80 cm `[declared]` | 1 | 8 `[configured]` | 2026-12-27T10:11:55Z | 2000 `[measured]` | 1661 `[measured]` | 0.1695 `[derived]` | -58.9 dBm `[measured]` |
| 80 cm `[declared]` | 1 | 44 `[configured]` | 2026-12-27T10:12:01Z | 2000 `[measured]` | 1949 `[measured]` | 0.0255 `[derived]` | -48.6 dBm `[measured]` |
| 80 cm `[declared]` | 1 | 80 `[configured]` | 2026-12-27T10:12:06Z | 2000 `[measured]` | 1988 `[measured]` | 0.0060 `[derived]` | -39.7 dBm `[measured]` |

### The result of each distance

**20 cm does not qualify.** The pass at the power set value of 8 lost less than 0.05 `[proposal]`. Both nodes were moved before round 2, so this distance has one round.

**40 cm does not qualify.** The pass at the power set value of 8 lost less than 0.05 `[proposal]`. The pilot stopped after round 1 under the early stop.

**80 cm does not qualify.** The pass at the power set value of 8 met its limit. The pass at the power set value of 80 lost more than 0.001 `[proposal]`. The pilot stopped after round 1 under the early stop.

**No distance is left.** The next distance of the rule is 160 cm `[derived]`, as twice 80 cm, and the bench has space for 80 cm at most `[declared]`. The limits did not change after the first pass, and no distance ran a second set.

### The loss did not follow the signal strength

The mean RSSI was higher at 40 cm than at 20 cm at each of the three power set values. The larger distance therefore did not give the weaker signal in these two placements.

At the power set value of 8, the pass at 80 cm had a higher mean RSSI than the pass at 20 cm and lost 339 packets `[derived]` against 47 `[derived]`. The pass at 80 cm and the power set value of 80 lost 12 packets `[derived]` at -39.7 dBm `[measured]`. The pass at 40 cm and the power set value of 44 lost none `[derived]` at -42.4 dBm `[measured]`.

Each distance has one round, so these passes do not separate the distance from the placement or from the moment of the pass. This file names no cause.

### The wait share of each pass

[`2026-12-24-the-radio-environment-of-a-run.md`](../docs/adr/2026-12-24-the-radio-environment-of-a-run.md) defines the wait share. All passes have one payload size, so the shares compare.

| Distance | Power set value | Frames above the bin of the airtime | Wait share |
|---|---|---|---|
| 20 cm `[declared]` | 8 `[configured]` | 141 of 2000 `[derived]` | 0.070 `[derived]` |
| 20 cm `[declared]` | 44 `[configured]` | 152 of 2000 `[derived]` | 0.076 `[derived]` |
| 20 cm `[declared]` | 80 `[configured]` | 187 of 2000 `[derived]` | 0.093 `[derived]` |
| 40 cm `[declared]` | 8 `[configured]` | 104 of 2000 `[derived]` | 0.052 `[derived]` |
| 40 cm `[declared]` | 44 `[configured]` | 122 of 2000 `[derived]` | 0.061 `[derived]` |
| 40 cm `[declared]` | 80 `[configured]` | 137 of 2000 `[derived]` | 0.069 `[derived]` |
| 80 cm `[declared]` | 8 `[configured]` | 618 of 2000 `[derived]` | 0.309 `[derived]` |
| 80 cm `[declared]` | 44 `[configured]` | 174 of 2000 `[derived]` | 0.087 `[derived]` |
| 80 cm `[declared]` | 80 `[configured]` | 125 of 2000 `[derived]` | 0.062 `[derived]` |

The pass with the highest loss has the highest wait share. One pass does not show that the two are related.

### The test of the script

Before the geometry was declared, the session ran three passes of 100 frames `[configured]` to test the script. They do not count for any distance.

| Power set value | Start | Packets sent | Packets received | Mean RSSI |
|---|---|---|---|---|
| 8 `[configured]` | 2026-12-27T10:05:42Z | 100 `[measured]` | 94 `[measured]` | -63.3 dBm `[measured]` |
| 44 `[configured]` | 2026-12-27T10:05:43Z | 100 `[measured]` | 99 `[measured]` | -50.9 dBm `[measured]` |
| 80 `[configured]` | 2026-12-27T10:05:44Z | 100 `[measured]` | 100 `[measured]` | -43.2 dBm `[measured]` |

## Labels

Every number in this file carries one label ([`2026-10-01-number-origin-labels.md`](../docs/adr/2026-10-01-number-origin-labels.md)):

- `[measured]` marks a number that a node counted or that the host read during the session.
- `[configured]` marks a number that the session set.
- `[derived]` marks a number that is computed from other numbers of the session.
- `[declared]` marks a number that was stated for the bench, which covers the distances.
- `[proposal]` marks a limit of the rule that no run has confirmed.

No field of this file holds a MAC address.

## Answers

| Question | Answer | The change it triggers |
|---|---|---|
| Whether a distance on this bench meets the rule | No. 20 cm, 40 cm, and 80 cm each broke one limit, and the bench has no space for the next distance | The pair does not start |
| Whether two runs name the same variable when a variable moves loss | Not answered. No run of the pair started | None. The question stays open |
| Whether a larger distance gives a weaker signal on this bench | Not in every placement. The signal at 40 cm was stronger than at 20 cm | A later pilot needs another way to weaken the signal, or another baseline, and a rule of its own |
