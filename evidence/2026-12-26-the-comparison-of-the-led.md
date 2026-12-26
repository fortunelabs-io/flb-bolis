# The comparison of the LED

This file holds the comparison that [`2026-12-26-the-state-of-a-node-on-its-led.md`](../docs/adr/2026-12-26-the-state-of-a-node-on-its-led.md) requires before a prebuilt image configures an LED. The session drove two builds of one commit, with the LED and without it, in alternating order.

**The verdict.** Both statements of the record hold at each payload. The Wilson intervals of the loss overlap, and the histogram bin that holds the most callbacks is the same.

The session shows no large effect of the LED. It does not show that the LED has no effect. The loss of the bench sits near 0, and each histogram bin is twice as wide as the bin below it.

Every number of the session holds for the ESP32-S3. An image of another chip needs its own comparison.

## Provenance

| Field | Value |
|---|---|
| Session date | 2026-12-26 |
| Repository commit | `ee75afe3114e42de30bd9c0d985a46e91d0ab003`, which built both images and drove the host |
| Toolchain | ESP-IDF v5.5.4, `xtensa-esp-elf-gcc` 14.2.0, crosstool-NG esp-14.2.0_20260121 |
| Host runtime | CPython 3.14.10, Bolis host package 0.1.0 |
| Board revision | ESP32-S3, chip revision 2 on both nodes `[measured]` |
| Firmware without the LED | Path `source`, ELF SHA-256 `d50f8a9b147911351d4dcb9bd9d25dc9899eb79e010e9cb2a6c16302a37dbc97`, Bolis version 0.1.0, Bluetooth controller disabled, on both nodes `[measured]` |
| Firmware with the LED | Path `source`, ELF SHA-256 `cac5abb726e950ce80054d95a1485fc7d24094c786e15282edaead1ae559502a`, Bolis version 0.1.0, Bluetooth controller disabled, on both nodes `[measured]` |
| Radio | ESP-NOW version 2, payload limit 1470 bytes, country code `01`, on both nodes `[measured]` |
| Geometry | About 30 cm apart, an estimate `[declared]`, flat on a packed desk `[declared]`, a clear line of sight between the two nodes `[declared]`, PCB antenna `[declared]`, no enclosure `[declared]` |
| Control-line transport | USB-UART bridge, CH340, UART0 at 115200 baud `[configured]` |

The two builds differ by the Kconfig symbols of the LED alone. The build with the LED sets `BOL_LED_ADDRESSABLE` and `BOL_LED_GPIO` to 48 `[configured]`. The build without it keeps the default, `BOL_LED_NONE`.

Both nodes took the image of each block before the block began. Each node then reported the ELF SHA-256 of that image in its `hello` reply. The procedure kept both nodes in place between the first block and the last block. No measurement of the session confirms the placement.

## Configuration

| Value | Setting |
|---|---|
| Blocks | 6, in the order off, on, off, on, off, on `[configured]` |
| Passes per block | 3, one per payload, in the order of the payload list `[configured]` |
| Payload list | 14, 1470, and 1471 bytes `[configured]` |
| Frames per pass | 2000 `[configured]` |
| Pass | Broadcast `[configured]` |
| Channel | 1 `[configured]` |
| Transmit power set value | 44, in units of 0.25 dBm `[configured]` |
| PHY rate | 1 Mbps `[configured]` |
| Power save | None |

The payload list holds one short frame, one frame at the payload limit, and one message of two packets. The session fixed the order, the payload list, and the pooling of the blocks before the first pass of the comparison.

A short trial of 200 frames per pass `[configured]` tested the procedure first. Its counters are not part of any figure below.

The session drove single passes and not a run, so no run record exists.

## Observations

The passes began at 03:59 UTC and ended at 04:05 UTC. All 18 passes were valid `[measured]`. No receiver dropped a packet, and no pass counted a duplicate, a foreign packet, a corrupt packet, or a failed callback `[measured]`.

### The loss with the LED and without it

Each row pools the three blocks of one build. The lost packets are the packets sent less the packets received, summed over the blocks `[derived]`. The interval is the Wilson interval at 95% of that share `[derived]`.

| Payload in bytes `[configured]` | LED | Lost packets `[derived]` | Wilson interval `[derived]` |
|---|---|---|---|
| 14 | Off | 1 of 6000 | 0.00003 to 0.00094 |
| 14 | On | 0 of 6000 | 0.00000 to 0.00064 |
| 1470 | Off | 4 of 6000 | 0.00026 to 0.00171 |
| 1470 | On | 0 of 6000 | 0.00000 to 0.00064 |
| 1471 | Off | 1 of 6000 | 0.00003 to 0.00094 |
| 1471 | On | 0 of 6000 | 0.00000 to 0.00064 |

The two intervals overlap at each payload, so the first statement holds. The build with the LED lost no packet.

The counters of each pass follow. Each cell states the packets received, the packets sent, and the mean RSSI `[measured]`.

| Block | LED | 14 bytes `[measured]` | 1470 bytes `[measured]` | 1471 bytes `[measured]` |
|---|---|---|---|---|
| 1 | Off | 1999 of 2000, -37.5 dBm | 1997 of 2000, -37.4 dBm | 1999 of 2000, -38.0 dBm |
| 2 | On | 2000 of 2000, -39.7 dBm | 2000 of 2000, -40.0 dBm | 2000 of 2000, -40.3 dBm |
| 3 | Off | 2000 of 2000, -40.6 dBm | 1999 of 2000, -40.6 dBm | 2000 of 2000, -40.6 dBm |
| 4 | On | 2000 of 2000, -40.7 dBm | 2000 of 2000, -40.6 dBm | 2000 of 2000, -41.1 dBm |
| 5 | Off | 2000 of 2000, -40.7 dBm | 2000 of 2000, -40.2 dBm | 2000 of 2000, -41.1 dBm |
| 6 | On | 2000 of 2000, -40.9 dBm | 2000 of 2000, -40.6 dBm | 2000 of 2000, -40.5 dBm |

Block 1 holds 5 of the 6 lost packets `[derived]`, and its mean RSSI is about 2 to 3 dB above the mean RSSI of the later blocks `[derived]`. The session does not state the cause.

### The send-to-callback time with the LED and without it

Each row sums the histograms of three passes `[derived]`. Bins 0 to 3 and bins 12 to 15 hold no callback `[measured]`. The bin edges stand in [`docs/design.md` section 5.4](../docs/design.md#54-the-sender).

| Payload in bytes `[configured]` | LED | Bin 4 | Bin 5 | Bin 6 | Bin 7 | Bin 8 | Bin 9 | Bin 10 | Bin 11 |
|---|---|---|---|---|---|---|---|---|---|
| 14 | Off | 5012 | 627 | 235 | 119 | 7 | 0 | 0 | 0 |
| 14 | On | 4928 | 792 | 242 | 35 | 3 | 0 | 0 | 0 |
| 1470 | Off | 0 | 0 | 0 | 0 | 5490 | 502 | 8 | 0 |
| 1470 | On | 0 | 0 | 0 | 0 | 5435 | 556 | 8 | 1 |
| 1471 | Off | 0 | 0 | 0 | 4799 | 1132 | 68 | 1 | 0 |
| 1471 | On | 0 | 0 | 0 | 4398 | 1523 | 78 | 1 | 0 |

The bin with the most callbacks is bin 4 at 14 bytes, bin 8 at 1470 bytes, and bin 7 at 1471 bytes, for both builds `[derived]`. The second statement holds.

At 1471 bytes, 1602 of 6000 callbacks sit outside bin 7 with the LED, against 1201 of 6000 without it `[derived]`. The blocks of one build differ by more than the two builds do: 377, 690, and 134 without the LED, and 606, 176, and 820 with it, each of 2000 `[derived]`. The session therefore does not separate an effect of the LED from the change between blocks.

## Labels

- `[measured]` marks a number that a node counted or that the host timed during the session.
- `[configured]` marks a number that the session set.
- `[derived]` marks a number that this file computes from other numbers, and the text states the computation.
- `[declared]` marks a statement about the bench that no counter confirms.

## Answers

| Question | Answer | The change it triggers |
|---|---|---|
| Whether the Wilson intervals of the loss overlap at each payload | Yes, at 14, 1470, and 1471 bytes | None on its own |
| Whether the bin with the most callbacks is the same at each payload | Yes, bin 4, bin 8, and bin 7 | None on its own |
| Whether a prebuilt image of the ESP32-S3 may configure the LED | Yes. Both statements hold | The configuration of the ESP32-S3 image selects the addressable LED on GPIO48, in a change of its own |
