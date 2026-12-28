# The run options and a lost cable on two nodes

This file holds the bench session that tested each option of `bolis run` that changes the sweep, and a USB cable that is removed during a sweep. [`docs/design.md` section 4](../docs/design.md#4-the-user-flow) states the options and the response to a lost serial port. [`2026-12-28-the-options-that-leave-the-run-command.md`](../docs/adr/2026-12-28-the-options-that-leave-the-run-command.md) states which options left the command before this session.

**The verdict.** A unicast run with its own channel, transmit power, and payload completed its plan with 108 of 108 valid cells `[measured]`. A removed cable stopped the run with exit status 1, once for the sender and once for the receiver. Each run named the port and kept every finished cell. After each reconnection, the next run started without a new flash.

The session tests the command and not the link. It holds no verification pair, so no loss figure of this file is a reproduced result.

## Provenance

| Field | Value |
|---|---|
| Session date | 2026-12-28 and 2026-12-29 in UTC+8. Every run started on 2026-12-28 in UTC |
| Repository commit | Host: `9d7eede58e36f120d5c2ccb7c513b1b7688cb228`. Firmware: `97c91bc90f9ad8f3be48ca1aeaa9e112ce89581a`, which holds the same files in `components/` |
| Toolchain | ESP-IDF v5.5.4, `xtensa-esp-elf-gcc` 14.2.0, crosstool-NG esp-14.2.0_20260121 |
| Host runtime | CPython 3.14.10, Bolis host package 0.1.0 `[measured]` |
| Board revision | ESP32-S3, chip revision 2 on both nodes `[measured]` |
| Firmware | Path `source`, ELF SHA-256 `7903d05705a46c5cdefa33537fcb2fb0d6724bd03192332b89512f116a5865e5`, Bolis version 0.1.0, Bluetooth controller disabled, on both nodes `[measured]` |
| Radio | ESP-NOW version 2, payload limit 1470 bytes, country code `01`, on both nodes `[measured]` |
| Geometry | 20 cm apart `[declared]`, flat on the desk `[declared]`, PCB antenna `[declared]`, no enclosure `[declared]`, a packed desk with a clear line of sight between the two nodes `[declared]` |
| Control-line transport | USB-UART bridge, CH340, UART0 at 115200 baud `[configured]` |

The session flashed nothing. The nodes kept the image of [`2026-12-28-the-reset-of-a-node-on-the-bench.md`](./2026-12-28-the-reset-of-a-node-on-the-bench.md), and the ELF SHA-256 of both nodes matches that file.

**The geometry.** It was declared during the unicast run, after its start. The `declared` section of all five records is therefore empty, and no run of this session can join a verification pair. A cable was removed and connected again after the unicast run, and no check compared the positions of the nodes before and after. The geometry above therefore holds for the unicast run alone.

## Configuration

Every run used the default plan of 108 cells `[configured]`, 2000 frames per cell and pass `[configured]`, and a PHY rate of 1 Mbps `[configured]`. The sender was on `/dev/ttyUSB0`, and the receiver was on `/dev/ttyUSB1`.

| Run ID `[configured]` | Start, UTC `[measured]` | Seed `[configured]` | Mode | Baseline `[configured]` | Purpose |
|---|---|---|---|---|---|
| 4119056689 | 14:14:01 | 2957662274 | Unicast | Channel 6, power set value 60, 250 bytes, from the user | The options |
| 2564790761 | 14:50:36 | 633843863 | Broadcast | Channel 1, power set value 44, 128 bytes, from the fallback | A first attempt at the sender cable. No cable was removed, so the run completed |
| 2055572668 | 17:12:51 | 1183454471 | Broadcast | The fallback | The sender cable |
| 4122210522 | 17:22:09 | 3752963610 | Broadcast | The fallback | The start after the reconnection of the sender, and the receiver cable |
| 936129195 | 17:24:42 | 2908058149 | Broadcast | The fallback | The start after the reconnection of the receiver |

The unicast run used this command, with an `--out` directory outside the repository:

```text
bolis run /dev/ttyUSB0 /dev/ttyUSB1 --mode unicast --channel 6 --power 60 --payload 250
```

The other four runs used `bolis run /dev/ttyUSB0 /dev/ttyUSB1` and an `--out` directory. The host writes no record into the repository. The SHA-256 of each record is:

| Run ID | SHA-256 of the record |
|---|---|
| 4119056689 | `359da2502c6d2fea4c212323ae6b60686edf2a748df9e7de64c70b313ba43839` |
| 2564790761 | `545b0ffcb94ff942da28e6b83f05f1b8e21942941f7fcf99b2b1d9e8bb07182f` |
| 2055572668 | `e2eb901ed85c69359e896643a0fb36aee44f596dead9758eed03fca84bbba9b7` |
| 4122210522 | `839fd18496941f19cb9a3b874b16d05ea3fbca79b6093d33816f17ec8beaae78` |
| 936129195 | `b804f561ac7db5c062558cdf3825a9d646434a6dd18de1f3c04f40631a632dd5` |

## Observations

Every record passes the schema. No record and no report holds a MAC address. No cell of any run was invalid, and no pass ran again `[measured]`.

| Run ID | Exit status `[measured]` | Status in the record | Finished cells `[measured]` | Packets sent per pass `[measured]` | Packets lost `[derived]` |
|---|---|---|---|---|---|
| 4119056689, broadcast | 0 | `complete` | 108 | 215994 | 349 |
| 4119056689, unicast | 0 | `complete` | 108 | 215994 | 0 |
| 2564790761 | 0 | `complete` | 108 | 215994 | 3406 |
| 2055572668 | 1 | `stopped` | 66 | 131996 | 3612 |
| 4122210522 | 1 | `stopped` | 8 | 16000 | 203 |
| 936129195 | 130 | `stopped` | 1 | 2000 | 495 |

The packets lost are the packets sent minus the packets received. The receiver counted no duplicate, no foreign packet, no corrupt packet, and no dropped packet in any run `[measured]`.

### The options of the unicast run

The record states the three values of the command as the baseline and names the user as its source. In every cell, the channel and the payload size that the receiver reported equal the requested ones `[measured]`.

The report states a broadcast pass and a unicast pass. The heading above each group of three charts names the mode, and each chart names its loss quantity: first-attempt loss for the broadcast pass, and post-retry loss for the unicast pass. The terminal states the same two results:

```text
Success: the sweep finished in 33 min 35 s. 108 of 108 cells are valid.

Broadcast pass, first-attempt loss
Result: channel moved loss.
  Loss at channel 1       0.65% to 2.55% [derived]
  Loss at channel 8       0% to 0% [derived]
  Baseline loss interval  0% to 0.1% [derived]
  Drift band              0.1% [derived]

Unicast pass, post-retry loss
Result: no variable moved loss.
  No two conditions of one variable stayed apart in all 3 visits by more
  than the drift band.
  Baseline loss interval  0% to 0% [derived]
  Drift band              0% [derived]
```

### The duration of a unicast run

The sweep took 2015 s `[measured]`, which is 33.6 minutes `[derived]`. The host stated about 32 minutes before the first cell. Its model gives 1944 s for this plan `[derived]`, which is 3.5% shorter than the sweep `[derived]`.

The model gives 1616 s, or 26.9 minutes, for a unicast run at the fallback baseline `[derived]`. The difference comes from the baseline payload, because every cell that does not sweep the payload sends it. This run sent 250 bytes in those cells, and the fallback sends 128 bytes.

### The cable of the sender

The kernel log of the host states the removal at 17:20:57 UTC `[measured]`, during cell 67. The record states the same second as the end of the run. The terminal stated:

```text
Failed: the run stopped in cell 67, because the host lost the serial port of a board.
Check the USB cable of the board on /dev/ttyUSB0, and run the command again.
```

The record and the report hold the 66 finished cells, all valid `[measured]`. Cell 67 has no entry, as [`docs/design.md` section 4](../docs/design.md#4-the-user-flow) states for a cell that did not finish.

The cable was connected again at 17:21:53 UTC `[measured]`, and the node returned on the same port. The next run, 4122210522, started without a flash.

### The cable of the receiver

The kernel log states the removal at 17:23:26 UTC `[measured]`, during cell 9. The run ended at 17:23:37 UTC `[measured]`, 11 s later `[derived]`. The host sends the receiver no command during a pass, so it learned of the lost port at the next command. The terminal stated:

```text
Failed: the run stopped in cell 9, because the host lost the serial port of a board.
Check the USB cable of the board on /dev/ttyUSB1, and run the command again.
```

The record and the report hold the 8 finished cells, all valid `[measured]`. Cell 9 has no entry.

The cable was connected again at 17:24:18 UTC `[measured]`, and the node returned on the same port. The next run, 936129195, started without a flash, and its first cell was valid. One Ctrl-C then stopped that run on purpose. The command ended with status 130 and stated that both boards were ready for the next run.

### The name of the port

The terminal names the port of the lost node. The record and the report state the reason "the host lost the serial port of a board", without the port.

### Activity outside the runs

Between the first two runs, a script kept the sender in a pass so that its LED identified the board. The script wrote no record. The cable of the sender was removed at 14:49:39 UTC `[measured]`, while that script ran and no run was active. That removal is not a test of this file.

### What the session does not show

- The loss differs between the runs, from 0.16% of the packets of the broadcast pass of the unicast run to 24.75% of the single cell of the last run `[derived]`. The runs differ in baseline, in completed cells, and possibly in the position of the nodes, so this file names no cause.
- The channel moved loss in one unicast run. No second run tested that result.
- Each node lost its cable once during a run. No log states whether the sender was in a pass at that moment, or whether the host was preparing the pass.
- Both nodes returned on their former port. A node that returns on another port needs that port in the next command.
- The session used one bench, one chip, and one operating system, which is Linux.

## Labels

- `[measured]` marks a number that a node counted or that the host timed during the session.
- `[configured]` marks a number that the session set.
- `[derived]` marks a number that this file computes from other numbers, and the text states the computation. The terminal output states its own labels.
- `[declared]` marks a value of the geometry that Bolis did not check.

## Answers

| Question | Answer | The change it triggers |
|---|---|---|
| Whether `--mode unicast`, `--channel`, `--power`, and `--payload` reach a complete run and its report | Yes, 108 of 108 cells | None |
| Whether a removed cable of the sender stops the run and keeps the finished cells | Yes, exit status 1 and 66 cells | None |
| Whether a removed cable of the receiver stops the run and keeps the finished cells | Yes, exit status 1 and 8 cells | None |
| Whether the next run starts after a reconnection without a new flash | Yes, for each node | None |
| How long a unicast run takes | 33.6 minutes at a baseline payload of 250 bytes | [`docs/design.md` section 6](../docs/design.md#6-the-sweep) states this duration beside the estimate for the fallback baseline |
