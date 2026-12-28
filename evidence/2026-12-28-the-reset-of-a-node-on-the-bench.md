# The reset of a node on the bench

This file holds the first bench test of a node that resets during a pass. The rule under test is [`2026-12-26-the-reset-of-a-node-during-a-run.md`](../docs/adr/2026-12-26-the-reset-of-a-node-during-a-run.md).

**The verdict.** A reset of the sender, a reset of the receiver, and a reset of both nodes in one pass each cost one rerun, and the next pass ran. A node answered again at most 0.591 s after its reset ended `[measured]`, against a short timeout of 2 s `[configured]`.

## Provenance

| Field | Value |
|---|---|
| Session date | 2026-12-28 |
| Repository commit | Firmware: `97c91bc90f9ad8f3be48ca1aeaa9e112ce89581a`. Host: `b8768f87dc92901670d32c858245edf581f76c8e`, which holds the same files in `components/` |
| Toolchain | ESP-IDF v5.5.4, `xtensa-esp-elf-gcc` 14.2.0, crosstool-NG esp-14.2.0_20260121 |
| Host runtime | CPython 3.14.10, Bolis host package 0.1.0 `[measured]` |
| Board revision | ESP32-S3, chip revision 2 on both nodes `[measured]` |
| Firmware | Path `source`, ELF SHA-256 `7903d05705a46c5cdefa33537fcb2fb0d6724bd03192332b89512f116a5865e5`, Bolis version 0.1.0, Bluetooth controller disabled, on both nodes `[measured]` |
| Radio | ESP-NOW version 2, payload limit 1470 bytes, country code `01`, on both nodes `[measured]` |
| Geometry | 20 cm apart `[declared]`, flat on the desk `[declared]`, PCB antenna `[declared]`, no enclosure `[declared]`, a packed desk with a clear line of sight between the two nodes `[declared]` |
| Control-line transport | USB-UART bridge, CH340, UART0 at 115200 baud `[configured]` |

The nodes kept the image of [`2026-12-27-the-pilot-of-the-weaker-pair.md`](./2026-12-27-the-pilot-of-the-weaker-pair.md), and that file states its toolchain. The ELF SHA-256 of both nodes matches that file.

## Configuration

| Value | Setting |
|---|---|
| Channel | 1 `[configured]` |
| Transmit power set value | 44, in units of 0.25 dBm `[configured]` |
| Payload | 128 bytes `[configured]` |
| Frames per pass | 2000 `[configured]` |
| Pass | Broadcast `[configured]` |
| Settle time after a pass | 0.5 s `[configured]` |
| Short timeout and liveness timeout | 2 s and 3 s `[configured]` |
| Hold of a reset | 0.1 s `[configured]` |

A script drove the cells through `Orchestrator.run_cell` of the host package, because `bolis run` offers no plan smaller than the default plan. The cells wrote no run record.

**The reset.** The script reset a node through the RTS line of the USB-UART bridge, which pulls the EN pin of the chip low. The boot log of each node states `rst:0x1 (POWERON)` after such a reset. A reset during a pass came at the first progress reply of the sender, about 1 s into the pass. No reset came from a loss of supply voltage, a panic, or a watchdog.

**The executions.** The script ran three times. The first one stopped before its first cell, for the reason that the section "Several commands during a start" states. The second one ran every cell with the same results as the third one, and it lost its log to a fault of the script when it wrote the file. The tables below hold the third execution, except where the text names the second one.

## Observations

### The time that a node needs to answer again

The time runs from the end of the hold to the arrival of the `hello` reply. The script sent one `hello` 0.1 s after the end of the hold `[configured]`, and the node answered it when its control task started.

| Node | Resets | Shortest | Longest |
|---|---|---|---|
| Sender, second execution | 10 `[configured]` | 0.579 s `[measured]` | 0.586 s `[measured]` |
| Sender, third execution | 10 `[configured]` | 0.579 s `[measured]` | 0.587 s `[measured]` |
| Receiver, second execution | 10 `[configured]` | 0.583 s `[measured]` | 0.591 s `[measured]` |
| Receiver, third execution | 10 `[configured]` | 0.583 s `[measured]` | 0.587 s `[measured]` |

The time includes the transfer of the `hello` reply over the serial line.

### The response of the host

Each row is one cell. "Refused" names the command that the node refused with `ESP_ERR_INVALID_STATE`.

| Cell | Reset | Refused | Attempts | Received of 2000 sent in the valid attempt `[measured]` |
|---|---|---|---|---|
| 0 | None | None | Valid | 1960 |
| 1 | Sender, after 406 frames `[measured]` | `stats`, by the sender | Invalid, valid | 1968 |
| 2 | Receiver, after 478 frames `[measured]` | `stats`, by the receiver | Invalid, valid | 1979 |
| 3 | Both nodes, after 481 frames `[measured]` | `stats`, by the sender | Invalid, valid | 1987 |
| 4 | Sender in both attempts, after 474 and 455 frames `[measured]` | `stats`, by the sender, twice | Invalid, invalid | No valid attempt |
| 5 | None | None | Valid | 1989 |
| 6 | Receiver in both attempts, after 486 and 493 frames `[measured]` | `stats`, by the receiver, twice | Invalid, invalid | No valid attempt |
| 7 | None | None | Valid | 1996 |
| 8 | Receiver, after the pass ended | `stats`, by the receiver | Invalid, valid | 1997 |
| 9 | None | None | Valid | 1987 |

- **The sender.** The pass fell silent, the liveness timeout ended it, and the sender refused the `stats` that followed. The host sent both roles and ran the pass again.
- **The receiver.** The sender ended its pass, and the receiver refused `stats` after the settle time.
- **Both nodes.** One rerun served both resets, because the host sent both roles before it. The reason of the attempt names the sender alone, because the host sent the receiver no command after the reset.
- **A second reset.** Cells 4 and 6 kept two invalid attempts. The host sent both roles before cells 5 and 7, and both cells were valid.
- **A command during the start.** In cell 8, the host sent `stats` to the receiver 0.500 s after the end of the hold `[measured]`, which is earlier than any answer in the table above. The refusal arrived 0.061 s later `[measured]`, on the first attempt of the command.

`rejected_lines` was 0 on both nodes in every valid attempt `[measured]`.

### Several commands during a start

The first execution sent a `hello` every 20 ms `[configured]` while a node was starting. The node then answered no `hello` of the host in two attempts, and the script stopped.

A separate test sent commands to the node on the first port:

- One `hello`, sent at 17 times from 0 ms to 700 ms after the end of the hold `[configured]`. The node lost the one sent at 0 ms and answered the other 16 `[measured]`. It then answered five further commands in order after each reset `[measured]`.
- 40 `hello` commands, 100 ms apart `[configured]`, from the end of the hold. The node wrote 36 replies `[measured]`. Each of the next five commands then drew the reply of the command two places before it `[measured]`.
- 40 `hello` commands, 20 ms apart `[configured]`, to a node that was running. The node answered all 40 and then five further commands in order `[measured]`.

A node that receives several commands during its start can therefore stay behind by a number of replies. The session does not state the cause. The host does not reach this state on this bench: it sends one command and waits 2 s before its one retry, and the node answers again in less than that time.

## Labels

- `[measured]` marks a number that a node counted or that the host timed during the session.
- `[configured]` marks a number that the session set.
- `[declared]` marks a statement about the bench that no counter confirms.

## Answers

| Question | Answer | The change it triggers |
|---|---|---|
| Whether a reset of the sender during a pass costs one rerun | Yes | None |
| Whether a reset of the receiver during a pass costs one rerun | Yes | None |
| Whether a run continues after a rerun that ends in a reset | Yes, for either node | None |
| How long a node needs to answer again | At most 0.591 s in 40 resets `[measured]` | None. The short timeout of 2 s covers it |

## What this file does not state

- The time that another chip needs. The session used the ESP32-S3 alone.
- The behavior of a sender that stalls without a reset. The host tests cover it, and no bench test does.
- A result about loss. The passes test the response to a reset, and their counters show only that a pass ran.
