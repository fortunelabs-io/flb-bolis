# The guided run on two nodes

This file holds the bench session of the terminal output that guides a user through a run. The session drove one interrupted run and one full run of the default plan, and it recorded the terminal of both. [`docs/design.md` section 4](../docs/design.md#4-the-user-flow) states what the terminal shows.

**The verdict.** The three criteria that need two nodes hold. The duration that the command stated before the sweep was 7.7% shorter than the sweep. The time left at half of the run was wrong by 0.3% of the run. A run that Ctrl-C stopped left both nodes ready for the next run, without a manual reset.

The session tests the terminal and not the link. No figure of this file supports a statement about the loss of a configuration.

## Provenance

| Field | Value |
|---|---|
| Session date | 2026-12-26 |
| Repository commit | `2fce1aafc2f2974924f29a7ff80c855a8c49dd2a` merged with `5f051dc6c8702831f537935e0b971dacb775b8ab`, which drove the host. The merge has the tree `6f370c8d522ca67d9da453114f206922407656ff` |
| Firmware commit | `1955115972fbf5ef7dd22d968977000fb1a84168`. The build ended 45 s before that commit and states the version `f6bd89b-dirty`, so it came from the working tree. No check compared that tree with the commit |
| Toolchain | ESP-IDF v5.5.4 |
| Host runtime | CPython 3.14.10, Bolis host package 0.1.0, rich 15.0.0, pyserial 3.5 |
| Terminal | tmux 3.8, 80 columns and 34 rows `[configured]` |
| Board revision | ESP32-S3, chip revision 2 on both nodes `[measured]` |
| Firmware | Path `source`, ELF SHA-256 `0373e3cbc06f68674f808456d16d62e5a8b742d6963343e8de4a862a6d1ed00a`, Bolis version 0.1.0, Bluetooth controller disabled, on both nodes `[measured]` |
| Radio | ESP-NOW version 2, payload limit 1470 bytes, country code `01`, on both nodes `[measured]` |
| Geometry | None declared, so neither run can join a verification pair |
| Control-line transport | USB-UART bridge, CH340, UART0 at 115200 baud `[configured]` |

The session flashed nothing. `git merge-tree --write-tree` with the two repository commits gives the tree again. A later commit of the same branch changed the shape and the color of the logo alone, so the recorded start screen shows the older logo.

## Configuration

| Value | Interrupted run | Full run |
|---|---|---|
| Run ID `[configured]` | 3555746654 | 4143177846 |
| Plan seed `[configured]` | 2272893980 | 1893564755 |
| Plan | The default plan, 108 cells `[configured]` | The default plan, 108 cells `[configured]` |
| Mode | Broadcast | Broadcast |
| Baseline | Channel 1, power set value 44, and payload 128 bytes `[configured]`, from the fallback | The same |
| Frames per cell | 2000 `[configured]` | 2000 `[configured]` |
| PHY rate | 1 Mbps `[configured]` | 1 Mbps `[configured]` |
| Power save | None | None |

Both runs used the command `bolis run /dev/ttyUSB0 /dev/ttyUSB1` with no option. The interrupted run came first, so the full run also tests the state of the nodes after a Ctrl-C.

## Observations

A script typed each command into the terminal and read the screen every 0.2 s `[configured]`. Each time below carries that step as its uncertainty, unless the record or the terminal states the time.

### The stated duration

The command stated "about 13 min" before the first cell, which is 780 s `[derived]`. The sweep took 14 min 5 s `[measured]`, which is 845 s `[derived]`. The stated duration was therefore 65 s too short, or 7.7% of the sweep `[derived]`. The criterion allows 20%.

### The time left

| Moment of the sweep | Time left on the screen | Actual time left | Error, as a share of the sweep `[derived]` |
|---|---|---|---|
| 10% | 12 min `[derived]` | 761 s `[measured]` | 4.8% too short |
| 25% | 11 min `[derived]` | 634 s `[measured]` | 3.1% too long |
| 50% | 7 min `[derived]` | 423 s `[measured]` | 0.3% too short |
| 75% | 4 min `[derived]` | 211 s `[measured]` | 3.4% too long |
| 90% | 1 min `[derived]` | 84 s `[measured]` | 2.9% too short |

The criterion allows 10% at half of the run. Over every recorded screen, the largest error was 61 s, or 7.2% of the sweep, at 4 s after its start `[derived]`. The screen states whole minutes, so an error of up to 30 s comes from the rounding.

### The interrupted run

Ctrl-C arrived in the ninth cell, in the middle of a pass of 1470-byte packets. That pass is one of the longest of the plan.

| Event | Time after Ctrl-C `[measured]` |
|---|---|
| The terminal states that Bolis stops and saves the finished cells | Less than 0.2 s |
| The terminal names the report and the record | 0.2 s |
| The terminal states that both nodes are ready, and the command ends with status 130 | 27.0 s |
| The next `bolis run` starts | 40.8 s |

The record passes the schema. It states the status `stopped` and holds the 8 finished cells, all valid `[measured]`. The next run read the `hello` reply of both nodes and completed its plan. Nobody touched a reset button between the two runs.

### The full run

The command ended with status 0. All 108 cells were valid `[measured]`. The terminal and the report state one result:

```text
Sweep finished in 14 min 5 s. 108 of 108 cells are valid.

Result: no variable moved loss.
  No two conditions of one variable stayed apart in all 3 visits by more
  than the drift band.
  Baseline loss interval  0% to 0% [derived]
  Drift band              0% [derived]
```

The run lost 25 of 215994 packets `[derived]`. The receiver dropped no packet and counted no duplicate, no foreign packet, and no corrupt packet `[measured]`.

### The live line

The live line never wrapped and never appeared twice on one screen. Its longest form took the 80 columns of the terminal `[measured]`. The percent never fell. The terminal received the line 3371 times `[measured]` in 845 s, which is 4.0 redraws per second `[derived]`. The design allows 4.

No recorded screen, record, or report holds a MAC address.

### The number of the interrupted cell

The terminal and the report name the interrupted cell with two numbers. The terminal states "Stopped by the user in cell 9", because it counts from 1. The record and the report state "the user interrupted the run in cell 8", because a cell ID counts from 0. A reader of both cannot know that the two numbers name one cell.

### What the session does not show

- No pass stalled, no pass ran again, and no cell was invalid, so no line about such an event appeared. The tests of the host package cover those lines.
- No USB cable was removed during a sweep.
- The session used one terminal. Another terminal can show other colors.

## Labels

- `[measured]` marks a number that a node counted or that the host timed during the session.
- `[configured]` marks a number that the session set.
- `[derived]` marks a number that this file computes from other numbers, and the text states the computation.

## Answers

| Question | Answer | The change it triggers |
|---|---|---|
| Whether the duration stated before the sweep is within 20% of the actual duration | Yes, 7.7% too short | None |
| Whether the time left at half of the run is wrong by at most 10% of the run | Yes, 0.3% | None |
| Whether a Ctrl-C leaves both nodes able to start the next run without a manual reset | Yes, in the middle of a pass of 1470-byte packets | None |
| Whether the terminal and the report name the interrupted cell alike | No, cell 9 and cell 8 | A correction of its own |
