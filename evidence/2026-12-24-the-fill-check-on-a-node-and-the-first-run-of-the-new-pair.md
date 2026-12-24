# The fill check on a node and the first run of the new pair

This file holds the observations of one bench session with two parts. The first part measures the fill check of the receiver on a node, which [`2026-12-24-the-fill-and-the-length-of-a-received-packet.md`](../docs/adr/2026-12-24-the-fill-and-the-length-of-a-received-packet.md) requires before the next verification pair. The second part is the first run of that pair.

The second run starts on a later calendar day in UTC, so this file states no verdict on the pair. The session of the second run writes its own file, which states the verdict and names this file.

Every number of the session rests on the chip and the transport that [`2026-12-04-the-chip-of-the-first-bench-run.md`](../docs/adr/2026-12-04-the-chip-of-the-first-bench-run.md) fixes. A number measured here holds for the ESP32-S3 and reaches another supported chip only through a run on that chip.

## Provenance

| Field | Value |
|---|---|
| Session date | 2026-12-24 |
| Repository commit | `bc97c63edd9a86325f2f3204731d773879ad9f73`, which drove the host and built the image of the pair |
| Toolchain | ESP-IDF v5.5.4, `xtensa-esp-elf-gcc` 14.2.0, crosstool-NG esp-14.2.0_20260121 |
| Host runtime | CPython 3.14.10, Bolis host package 0.1.0 `[measured]` |
| Board revision | ESP32-S3, chip revision 2 on both nodes `[measured]` |
| Firmware | Path `source`, Bolis version 0.1.0, Bluetooth controller disabled, on both nodes `[measured]`. The next table states the ELF SHA-256 of each image |
| Radio | ESP-NOW version 2, payload limit 1470 bytes, country code `01`, on both nodes `[measured]` |
| Geometry | 20 cm apart `[declared]`, flat on the desk `[declared]`, PCB antenna `[declared]`, no enclosure `[declared]`, a packed desk with a clear line of sight between the two nodes `[declared]` |
| Control-line transport | USB-UART bridge, CH340, UART0 at 115200 baud `[configured]` |

The session flashed three images, in the order of the table. Both nodes held one image at a time, and both reported the same ELF SHA-256 for it.

| Image | Commit | ELF SHA-256 `[measured]` |
|---|---|---|
| The earlier image, without the fill check | `b3c0648ce32014bb12a053d6e3d0f86c9cee278e` | `f4674594a4355ceaff9f069ac61bcd7aa313b8e648a65f5acc18d09182048dcf` |
| The timing image, with the fill check and the timing code | `bc97c63edd9a86325f2f3204731d773879ad9f73` with the timing code on top | `fa8fa5e4a5b186c7359ccc5537649564b78474cbf4fc348108162f02c4c59b1f` |
| The image of the pair, with the fill check and without the timing code | `bc97c63edd9a86325f2f3204731d773879ad9f73` | `70a022c9deffd6169de545a03fa9afbd86c2edaac9a84e1922f0893d4faa38fe` |

The three images used one sdkconfig, with the debug optimization level and a clock of 160 MHz `[configured]`. The timing code reached no branch of the public repository, and it does not merge. It read the cycle counter of the processor before and after the fill check and before and after the receive callback, and the node logged the count, the lowest, the mean, and the highest reading of each pass.

## Configuration

### The bench passes

| Value | Setting |
|---|---|
| Channel | 1 `[configured]` |
| Transmit power set value | 44, in units of 0.25 dBm `[configured]` |
| Payloads | 14, 1470, and 1471 bytes `[configured]` |
| Frames per pass | 2000 `[configured]` |
| Mode | Broadcast `[configured]` |
| Passes | 3 on the earlier image, 5 on the timing image, and 5 on the image of the pair `[configured]` |

The host drove the passes through `Orchestrator.run_cell` of the host package, as the session of 2026-12-21 did, because `bolis run` offers no plan smaller than the default plan. The passes wrote no run record.

### The first run of the pair

| Value | Setting |
|---|---|
| Run ID | 3 `[configured]` |
| Verification pair run ID | 4 `[configured]` |
| Plan | The default plan, 108 cells `[configured]` |
| Mode | Broadcast `[configured]` |
| Plan seed | 614541017 `[configured]` |
| Baseline | Channel 1, power set value 44, and payload 128 bytes `[configured]`, from the fallback |
| Frames per cell | 2000 `[configured]` |
| Payload list | 14, 250, 251, 1469, 1470, 1471, 2940, and 2941 bytes `[configured]` |
| PHY rate | 1 Mbps `[configured]` |
| Power save | None |

Both run IDs were chosen before the run started, so the record names run 4 without an edit. The command was `bolis run /dev/ttyUSB0 /dev/ttyUSB1 --run-id 3 --pair 4 --mode broadcast --plan default`, with the five geometry options and an output directory outside the repository. The second run repeats the five geometry values and keeps the image that the nodes hold.

## Observations

### The checks rejected no intact packet

| Image | Payload | `packets_sent` | `packets_received` | `corrupt_packets` | `foreign_packets` | `dropped_packets` | Mean RSSI |
|---|---|---|---|---|---|---|---|
| Earlier | 1470 bytes | 2000 `[measured]` | 1994 `[measured]` | 0 `[measured]` | 0 `[measured]` | 0 `[measured]` | -43.9 dBm `[measured]` |
| Earlier | 1470 bytes | 2000 `[measured]` | 1999 `[measured]` | 0 `[measured]` | 0 `[measured]` | 0 `[measured]` | -44.0 dBm `[measured]` |
| Earlier | 1470 bytes | 2000 `[measured]` | 1999 `[measured]` | 0 `[measured]` | 0 `[measured]` | 0 `[measured]` | -43.9 dBm `[measured]` |
| Timing | 14 bytes | 2000 `[measured]` | 2000 `[measured]` | 0 `[measured]` | 0 `[measured]` | 0 `[measured]` | -43.2 dBm `[measured]` |
| Timing | 1470 bytes | 2000 `[measured]` | 1999 `[measured]` | 0 `[measured]` | 0 `[measured]` | 0 `[measured]` | -43.2 dBm `[measured]` |
| Timing | 1471 bytes | 2000 `[measured]` | 2000 `[measured]` | 0 `[measured]` | 0 `[measured]` | 0 `[measured]` | -43.1 dBm `[measured]` |
| Timing | 1470 bytes | 2000 `[measured]` | 2000 `[measured]` | 0 `[measured]` | 0 `[measured]` | 0 `[measured]` | -43.2 dBm `[measured]` |
| Timing | 1470 bytes | 2000 `[measured]` | 2000 `[measured]` | 0 `[measured]` | 0 `[measured]` | 0 `[measured]` | -43.7 dBm `[measured]` |
| Pair | 14 bytes | 2000 `[measured]` | 2000 `[measured]` | 0 `[measured]` | 0 `[measured]` | 0 `[measured]` | -43.6 dBm `[measured]` |
| Pair | 1470 bytes | 2000 `[measured]` | 1999 `[measured]` | 0 `[measured]` | 0 `[measured]` | 0 `[measured]` | -43.8 dBm `[measured]` |
| Pair | 1471 bytes | 2000 `[measured]` | 2000 `[measured]` | 0 `[measured]` | 0 `[measured]` | 0 `[measured]` | -44.0 dBm `[measured]` |
| Pair | 1470 bytes | 2000 `[measured]` | 2000 `[measured]` | 0 `[measured]` | 0 `[measured]` | 0 `[measured]` | -43.9 dBm `[measured]` |
| Pair | 1470 bytes | 2000 `[measured]` | 2000 `[measured]` | 0 `[measured]` | 0 `[measured]` | 0 `[measured]` | -44.0 dBm `[measured]` |

The table lists the passes in the order that they ran. The two images with the fill check sent 20000 packets in 10 passes `[derived]`, as the sum of `packets_sent`. The checks counted none of the packets that arrived as corrupt or foreign, so no check rejected an intact packet. The 1471-byte passes completed all 1000 messages of 2 packets `[measured]`, so the length check accepts both fragment sizes, which are 736 and 735 bytes `[derived]` from the mapping of [`docs/design.md` section 5.3](../docs/design.md#53-the-frame).

No bench pass sent a damaged packet, so this session does not show that a node rejects one. The host cases alone show that.

`callback_failed`, `no_mem_events`, `duplicates`, and `rejected_lines` read 0 on every pass, and `send_errors` was empty `[measured]`.

### The fill check is faster than its limit

The node reported 160 cycles per microsecond `[measured]`. Each time below is a cycle reading divided by 160.

| Payload | Packets timed | Fill check, lowest | Fill check, mean | Fill check, highest | Callback, mean | Callback, highest |
|---|---|---|---|---|---|---|
| 14 bytes | 2000 `[measured]` | 33 cycles `[measured]`, 0.2 us `[derived]` | 33 cycles `[measured]`, 0.2 us `[derived]` | 1098 cycles `[measured]`, 6.9 us `[derived]` | 1438 cycles `[measured]`, 9.0 us `[derived]` | 9083 cycles `[measured]`, 56.8 us `[derived]` |
| 1470 bytes | 1999 `[measured]` | 43713 cycles `[measured]`, 273.2 us `[derived]` | 43757 cycles `[measured]`, 273.5 us `[derived]` | 45387 cycles `[measured]`, 283.7 us `[derived]` | 45160 cycles `[measured]`, 282.3 us `[derived]` | 52873 cycles `[measured]`, 330.5 us `[derived]` |
| 1471 bytes | 2000 `[measured]` | 21663 cycles `[measured]`, 135.4 us `[derived]` | 21703 cycles `[measured]`, 135.6 us `[derived]` | 23337 cycles `[measured]`, 145.9 us `[derived]` | 23104 cycles `[measured]`, 144.4 us `[derived]` | 31057 cycles `[measured]`, 194.1 us `[derived]` |
| 1470 bytes | 2000 `[measured]` | 43713 cycles `[measured]`, 273.2 us `[derived]` | 43754 cycles `[measured]`, 273.5 us `[derived]` | 45420 cycles `[measured]`, 283.9 us `[derived]` | 45156 cycles `[measured]`, 282.2 us `[derived]` | 52565 cycles `[measured]`, 328.5 us `[derived]` |
| 1470 bytes | 2000 `[measured]` | 43713 cycles `[measured]`, 273.2 us `[derived]` | 43754 cycles `[measured]`, 273.5 us `[derived]` | 45322 cycles `[measured]`, 283.3 us `[derived]` | 45158 cycles `[measured]`, 282.2 us `[derived]` | 52951 cycles `[measured]`, 330.9 us `[derived]` |

The highest time of the fill check on a 1470-byte frame is 45420 cycles `[measured]`, which is 283.9 microseconds `[derived]`, over 5999 packets `[derived]`. It sits below the limit of 648 microseconds `[proposal]`. The highest reading decides the comparison and not the mean, because one slow callback is enough to delay the driver. A reading includes every interrupt that ran inside it.

The whole callback took at most 330.9 microseconds `[derived]` on a 1470-byte frame, which also sits below 648 microseconds. The callback reading includes the work of the timing code itself.

The record estimated a lower bound of 200 microseconds for the check. The mean of 273.5 microseconds `[derived]` agrees with that bound.

### The fill check lost no packet at 1470 bytes

| Image | `packets_received` of the 3 passes | Sum of 6000 sent |
|---|---|---|
| Earlier, without the fill check | 1994, 1999, and 1999 `[measured]` | 5992 `[derived]` |
| Timing, with the fill check | 1999, 2000, and 2000 `[measured]` | 5999 `[derived]` |
| Pair, with the fill check | 1999, 2000, and 2000 `[measured]` | 5999 `[derived]` |

`packets_received` did not fall on an image with the fill check. The loss run-length histogram held every lost packet of these passes in bin 0 `[measured]`, so each loss was one isolated packet.

### The gate of the pair

Two conditions decide whether the pair starts. The time of the fill check is below the limit, and no pass rejected an intact packet. Both conditions hold, so the pair started.

### The first run completed

| Value | Reading |
|---|---|
| Cells planned | 108 `[configured]` |
| Cells valid | 108 `[measured]` |
| Record status | `complete` |
| Started at | 2026-12-24T12:07:04Z `[measured]` |
| Ended at | 2026-12-24T12:20:40Z `[measured]` |
| Wall clock | 816 s `[derived]`, from the two timestamps above |
| Record | `bolis-3.json`, SHA-256 `32217dbb077b484ffb57f932717afabd2f42037493a39f44f219728f72999cf0` |

The run took 13.6 minutes `[derived]`, as 816 s over 60. The record of the three visits derived 798 s, so the run took 18 s more `[derived]`. The record states the ELF SHA-256 of the image of the pair.

The sender counted 215994 packets and the receiver counted 215855 `[measured]`, so the run lost 139 packets `[derived]`. `corrupt_packets`, `foreign_packets`, `dropped_packets`, `duplicates`, `callback_failed`, `no_mem_events`, and `rejected_lines` read 0 on every cell, and `send_errors` was empty on every cell `[measured]`.

### The values that the pair compares

`bolis pair` reads both records after the second run and computes the verdict. These are the values of the first run, from the same functions of the host package:

| Value | Reading |
|---|---|
| Valid visits | 3 of every one of the 28 swept conditions `[measured]` |
| Baseline cells | 24, with 6 dropped at each end `[derived]` |
| Baseline loss interval | 0 to 0.0005 `[derived]` |
| Drift band | 0.0005 `[derived]` |
| Variables that moved loss | None |

The 24 baseline cells read 0 in 12 cells, 0.0005 in 6 cells, 0.0010 in 2 cells, 0.0015 in 1 cell, and 0.0020 in 3 cells `[derived]`.

### The loss of each condition

Each row states the three visits in run order.

| Channel | First-attempt loss | Mean RSSI |
|---|---|---|
| 2 | 0, 0.0020, and 0.0060 `[derived]` | -42.5, -41.2, and -39.0 dBm `[measured]` |
| 3 | 0, 0, and 0 `[derived]` | -37.4, -38.2, and -37.7 dBm `[measured]` |
| 4 | 0, 0, and 0.0005 `[derived]` | -37.3, -37.4, and -37.9 dBm `[measured]` |
| 5 | 0, 0, and 0 `[derived]` | -36.5, -36.6, and -36.4 dBm `[measured]` |
| 6 | 0, 0, and 0 `[derived]` | -35.3, -35.7, and -33.4 dBm `[measured]` |
| 7 | 0, 0, and 0 `[derived]` | -34.5, -33.1, and -33.8 dBm `[measured]` |
| 8 | 0, 0, and 0 `[derived]` | -32.5, -33.1, and -32.1 dBm `[measured]` |
| 9 | 0, 0.0005, and 0 `[derived]` | -32.6, -32.9, and -32.5 dBm `[measured]` |
| 10 | 0, 0, and 0 `[derived]` | -32.3, -32.8, and -32.9 dBm `[measured]` |
| 11 | 0, 0, and 0 `[derived]` | -32.3, -32.9, and -31.7 dBm `[measured]` |

| Power set value | First-attempt loss | Mean RSSI |
|---|---|---|
| 8 | 0.0025, 0, and 0.0060 `[derived]` | -53.5, -52.2, and -52.1 dBm `[measured]` |
| 20 | 0, 0.0005, and 0.0080 `[derived]` | -49.3, -49.0, and -48.6 dBm `[measured]` |
| 28 | 0, 0, and 0.0010 `[derived]` | -47.2, -47.2, and -46.6 dBm `[measured]` |
| 34 | 0, 0.0010, and 0 `[derived]` | -47.6, -46.7, and -47.0 dBm `[measured]` |
| 52 | 0, 0, and 0 `[derived]` | -40.3, -41.3, and -43.3 dBm `[measured]` |
| 56 | 0, 0, and 0 `[derived]` | -38.9, -38.0, and -38.6 dBm `[measured]` |
| 60 | 0.0005, 0, and 0 `[derived]` | -37.6, -37.1, and -37.1 dBm `[measured]` |
| 66 | 0, 0, and 0 `[derived]` | -36.5, -34.1, and -35.0 dBm `[measured]` |
| 72 | 0, 0, and 0 `[derived]` | -31.7, -33.3, and -35.9 dBm `[measured]` |
| 80 | 0, 0, and 0 `[derived]` | -29.4, -30.0, and -30.7 dBm `[measured]` |

| Payload | First-attempt loss | Mean RSSI |
|---|---|---|
| 14 bytes | 0, 0, and 0.0010 `[derived]` | -45.1, -44.1, and -44.5 dBm `[measured]` |
| 250 bytes | 0, 0, and 0 `[derived]` | -43.9, -43.0, and -44.3 dBm `[measured]` |
| 251 bytes | 0, 0, and 0 `[derived]` | -44.4, -44.2, and -44.3 dBm `[measured]` |
| 1469 bytes | 0.0010, 0.0025, and 0.0010 `[derived]` | -44.6, -43.8, and -44.6 dBm `[measured]` |
| 1470 bytes | 0.0025, 0.0005, and 0.0025 `[derived]` | -45.0, -43.8, and -44.1 dBm `[measured]` |
| 1471 bytes | 0, 0, and 0.0030 `[derived]` | -44.0, -43.5, and -44.2 dBm `[measured]` |
| 2940 bytes | 0, 0.0010, and 0.0125 `[derived]` | -44.8, -43.9, and -43.7 dBm `[measured]` |
| 2941 bytes | 0, 0.0005, and 0.0005 `[derived]` | -44.0, -44.1, and -44.5 dBm `[measured]` |

### Some visits of one condition disagree

The record of the three visits asks a reader to watch this run for visits of one condition that disagree. In 4 of the 28 swept conditions `[derived]`, the Wilson interval of one visit lies apart from the interval of another visit. The conditions are channel 2, the power set values 8 and 20, and the payload of 2940 bytes. In each of the four, the third visit holds the highest loss.

The loss was not even over the run. Cells 0 to 35 lost 16 packets, cells 36 to 71 lost 22, and cells 72 to 107 lost 101 `[derived]`. The rule for moved loss needs all three visits to agree, so no condition with one lossy visit named a variable. This file names no cause.

The loss run-length histograms sum to 105 runs of 1 packet, 8 runs of 2, 3 runs of 3, and 1 run of 9 `[derived]`, which accounts for the 139 lost packets.

### The wait share of each pass that lost packets

The wait share is the share of the send-to-callback histogram above the bin that holds the airtime of the largest frame ([`2026-12-24-the-radio-environment-of-a-run.md`](../docs/adr/2026-12-24-the-radio-environment-of-a-run.md)). Two wait shares compare only at one payload size. The table states the 35 passes that lost packets `[derived]`.

| Cell | Channel | Power set value | Payload | Lost packets | First-attempt loss | Wait share |
|---|---|---|---|---|---|---|
| 11 | 1 | 44 | 128 bytes | 1 `[derived]` | 0.0005 `[derived]` | 0.170 `[derived]` |
| 14 | 1 | 8 | 128 bytes | 5 `[derived]` | 0.0025 `[derived]` | 0.108 `[derived]` |
| 18 | 1 | 60 | 128 bytes | 1 `[derived]` | 0.0005 `[derived]` | 0.134 `[derived]` |
| 20 | 1 | 44 | 1470 bytes | 5 `[derived]` | 0.0025 `[derived]` | 0.033 `[derived]` |
| 23 | 1 | 44 | 128 bytes | 1 `[derived]` | 0.0005 `[derived]` | 0.141 `[derived]` |
| 29 | 1 | 44 | 128 bytes | 1 `[derived]` | 0.0005 `[derived]` | 0.207 `[derived]` |
| 32 | 1 | 44 | 1469 bytes | 2 `[derived]` | 0.0010 `[derived]` | 0.024 `[derived]` |
| 37 | 2 | 44 | 128 bytes | 4 `[derived]` | 0.0020 `[derived]` | 0.172 `[derived]` |
| 40 | 1 | 44 | 2940 bytes | 2 `[derived]` | 0.0010 `[derived]` | 0.043 `[derived]` |
| 43 | 9 | 44 | 128 bytes | 1 `[derived]` | 0.0005 `[derived]` | 0.081 `[derived]` |
| 45 | 1 | 20 | 128 bytes | 1 `[derived]` | 0.0005 `[derived]` | 0.220 `[derived]` |
| 51 | 1 | 44 | 1470 bytes | 1 `[derived]` | 0.0005 `[derived]` | 0.036 `[derived]` |
| 54 | 1 | 44 | 1469 bytes | 5 `[derived]` | 0.0025 `[derived]` | 0.069 `[derived]` |
| 55 | 1 | 34 | 128 bytes | 2 `[derived]` | 0.0010 `[derived]` | 0.212 `[derived]` |
| 56 | 1 | 44 | 128 bytes | 1 `[derived]` | 0.0005 `[derived]` | 0.188 `[derived]` |
| 63 | 1 | 44 | 2941 bytes | 1 `[derived]` | 0.0005 `[derived]` | 0.003 `[derived]` |
| 71 | 1 | 44 | 128 bytes | 4 `[derived]` | 0.0020 `[derived]` | 0.272 `[derived]` |
| 73 | 1 | 44 | 1469 bytes | 2 `[derived]` | 0.0010 `[derived]` | 0.036 `[derived]` |
| 75 | 1 | 44 | 128 bytes | 4 `[derived]` | 0.0020 `[derived]` | 0.287 `[derived]` |
| 76 | 1 | 44 | 14 bytes | 2 `[derived]` | 0.0010 `[derived]` | 0.212 `[derived]` |
| 77 | 1 | 44 | 128 bytes | 1 `[derived]` | 0.0005 `[derived]` | 0.257 `[derived]` |
| 78 | 1 | 44 | 2941 bytes | 1 `[derived]` | 0.0005 `[derived]` | 0.001 `[derived]` |
| 79 | 4 | 44 | 128 bytes | 1 `[derived]` | 0.0005 `[derived]` | 0.088 `[derived]` |
| 83 | 1 | 44 | 128 bytes | 3 `[derived]` | 0.0015 `[derived]` | 0.271 `[derived]` |
| 85 | 1 | 20 | 128 bytes | 16 `[derived]` | 0.0080 `[derived]` | 0.213 `[derived]` |
| 87 | 2 | 44 | 128 bytes | 12 `[derived]` | 0.0060 `[derived]` | 0.164 `[derived]` |
| 89 | 1 | 44 | 128 bytes | 2 `[derived]` | 0.0010 `[derived]` | 0.180 `[derived]` |
| 90 | 1 | 28 | 128 bytes | 2 `[derived]` | 0.0010 `[derived]` | 0.139 `[derived]` |
| 92 | 1 | 44 | 2940 bytes | 25 `[derived]` | 0.0125 `[derived]` | 0.025 `[derived]` |
| 93 | 1 | 44 | 1471 bytes | 6 `[derived]` | 0.0030 `[derived]` | 0.086 `[derived]` |
| 95 | 1 | 44 | 128 bytes | 2 `[derived]` | 0.0010 `[derived]` | 0.131 `[derived]` |
| 101 | 1 | 44 | 128 bytes | 1 `[derived]` | 0.0005 `[derived]` | 0.153 `[derived]` |
| 105 | 1 | 8 | 128 bytes | 12 `[derived]` | 0.0060 `[derived]` | 0.148 `[derived]` |
| 106 | 1 | 44 | 1470 bytes | 5 `[derived]` | 0.0025 `[derived]` | 0.014 `[derived]` |
| 107 | 1 | 44 | 128 bytes | 4 `[derived]` | 0.0020 `[derived]` | 0.172 `[derived]` |

At the baseline condition, the 12 passes that lost packets hold wait shares from 0.131 to 0.287 `[derived]`, and the 12 passes that lost none hold wait shares from 0.081 to 0.363 `[derived]`. The two ranges overlap. This file names no cause.

### The signal strength differs from the earlier pair

At the baseline condition, the mean RSSI of the 24 cells ran from -45.2 to -43.4 dBm `[measured]`. The 8 baseline cells of the run of 2026-12-21 ran from -37.1 to -36.4 dBm at the same declared geometry ([`2026-12-21-the-first-run-of-the-verification-pair.md`](./2026-12-21-the-first-run-of-the-verification-pair.md)). On channel 11, the three visits of this run read -32.3, -32.9, and -31.7 dBm `[measured]`, against -35.5 dBm in that run.

The two sessions declared the same five geometry values, so those values do not separate the two placements. The new pair compares its own two runs, and this difference does not enter its verdict.

## Labels

Every number in this file carries one label ([`2026-10-01-number-origin-labels.md`](../docs/adr/2026-10-01-number-origin-labels.md)):

- `[measured]` marks a number that a node counted or that the host timed during the session.
- `[configured]` marks a number that the session set.
- `[derived]` marks a number that is computed from other numbers of the session or of its run record.
- `[declared]` marks a number that was stated for the bench, which covers the geometry fields.
- `[proposal]` marks a figure that a record fixed and that no run had confirmed.

No field of this file holds a MAC address, and a scan of the run record and of the report found none.

## Answers

| Question | Answer | The change it triggers |
|---|---|---|
| Whether the checks of the receiver reject an intact packet | No, over 10 passes at 14, 1470, and 1471 bytes and over the 108 cells of the run | None. [`docs/design.md` section 5.5](../docs/design.md#55-the-receiver) stands |
| Whether the fill check of a 1470-byte frame stays within 648 microseconds `[proposal]` | Yes. The highest time is 283.9 microseconds `[derived]` | None. The byte buffer that the record names as the next option is not needed on this chip |
| Whether the fill check in the callback loses packets at 1470 bytes | No loss was seen. Each image with the check received 5999 of 6000 packets, and the earlier image received 5992 of 6000 | None |
| Whether the pair starts | Yes. Both conditions of the gate hold | The second run follows on a later calendar day in UTC, after both nodes are removed and placed again |
| How long a broadcast run of the default plan takes | 816 s `[derived]` | [`docs/design.md` section 6](../docs/design.md#6-the-sweep) states the measured duration in place of the estimate |
