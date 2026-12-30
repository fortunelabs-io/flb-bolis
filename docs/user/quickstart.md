[Home](./README.md) | [Quickstart](./quickstart.md) | [Hardware and bench setup](./hardware.md) | [CLI reference](./cli-reference.md) | [Read the report](./read-the-report.md) | [Troubleshooting](./troubleshooting.md)

# Quickstart

Your first report takes five steps: install Bolis, connect two boards, write the firmware, start the sweep, and open the file that Bolis writes.

> [!IMPORTANT]
> Steps 1 and 3 do not work before the first release. [Home](./README.md#release-status) states the release status and how to build Bolis from source until then. The example output of step 3 comes from a test without boards.

## Requirements

- **Boards:** two ESP32-S3 boards, each with a USB-UART bridge. [Check your boards](./hardware.md#supported-boards) before you continue.
- **Cables:** two USB cables that carry data.
- **Computer:** Python 3.10 or later. Every bench run used Linux.
- **Firmware:** Bolis replaces the firmware on both boards.
- **Time:** about 25 minutes `[proposal]` for steps 1 to 4. No trial has tested this time yet. The sweep alone took 14 min 5 s `[measured]` in [the run of 2026-12-26](../../evidence/2026-12-26-the-guided-run-on-two-nodes.md).

## 1. Install Bolis

These commands create a directory for your reports and install Bolis into it:

```bash
mkdir bolis-bench
cd bolis-bench
python3 -m venv .venv
. .venv/bin/activate
pip install bolis
bolis
```

The last command shows a logo and the steps that follow:

```text
Bolis measures frame loss between two ESP32 boards over ESP-NOW.

  1. Connect two boards by USB.
  2. Write the firmware:   bolis flash /dev/ttyUSB0 /dev/ttyUSB1
  3. Sweep the link:       bolis run /dev/ttyUSB0 /dev/ttyUSB1
  4. Open the report that step 3 names.

Run "bolis <command> --help" for every option.
```

**Expected result.** The terminal shows these four steps. If not, see [Install and connect](./troubleshooting.md#install-and-connect).

If you open a new terminal later, go to `bolis-bench`. Then run `. .venv/bin/activate` again.

## 2. Connect the boards

Connect each board to the computer with its own USB cable. Use the connector marked "UART". [UART connector](./hardware.md#uart-connector) shows it.

Then ask Bolis which ports it finds:

```bash
bolis flash
```

Without ports, this command writes nothing. It lists the ports and prints a command for you to copy:

```text
bolis flash needs two serial ports: the sender, then the receiver.

USB serial ports on this machine:
  /dev/ttyUSB0   USB Serial
  /dev/ttyUSB1   USB Serial

Try:  bolis flash /dev/ttyUSB0 /dev/ttyUSB1
```

**Expected result.** The list shows two ports, and the last line starts with `Try:`. If not, see [Install and connect](./troubleshooting.md#install-and-connect).

The first port is the sender, and the second port is the receiver. Keep this order in every command.

## 3. Write the firmware

Copy the command after `Try:` from your own terminal. Then run it. It looks like `bolis flash /dev/ttyUSB0 /dev/ttyUSB1`.

Bolis writes the firmware to one board and then to the other:

```text
[1/2] sender on /dev/ttyUSB0: detecting the chip.
[1/2] sender on /dev/ttyUSB0: writing the esp32s3 image.
[1/2] sender on /dev/ttyUSB0: starting the image and reading the hello reply.
[1/2] sender on /dev/ttyUSB0: the node runs the image.
[2/2] receiver on /dev/ttyUSB1: detecting the chip.
[2/2] receiver on /dev/ttyUSB1: writing the esp32s3 image.
[2/2] receiver on /dev/ttyUSB1: starting the image and reading the hello reply.
[2/2] receiver on /dev/ttyUSB1: the node runs the image.
Both nodes run the image that this package carries.
```

A **node** is a board that runs the firmware of Bolis. Your terminal shows more lines than this example. The lines between the steps come from esptool, the program that writes the firmware. The two lines before the last one describe your boards.

**Expected result.** The last line is `Both nodes run the image that this package carries.` If not, see [Flash](./troubleshooting.md#flash).

If the LED of your board is on GPIO48, it now blinks green once every 2 s `[proposal]`. A dark LED is not an error, because some boards have their LED on another pin.

## 4. Start the sweep

Place the boards first, because they must not move during the sweep. [Board placement](./hardware.md#board-placement) helps you choose a position.

Then ask for the command:

```bash
bolis run
```

Bolis lists the ports again and prints a command that starts with `bolis run`. Copy that command. Then run it. The sweep takes about 14 minutes.

Bolis first states the run. The values in angle brackets are those of your version:

```text
Bolis run 2564790761
  Sender     /dev/ttyUSB0   esp32s3, Bolis <version>, ESP-IDF <version>
  Receiver   /dev/ttyUSB1   esp32s3, Bolis <version>, ESP-IDF <version>
  Baseline   channel 1, 11 dBm (set 44), 128 bytes
  Plan       108 cells of 2000 frames, broadcast, seed 633843863
  Time       about 13 min
  Output     /home/you/bolis-bench

! No geometry is declared, so this run cannot join a verification pair.
  To declare it, press Ctrl-C now and add --distance "20 cm".

Do not move the boards during the sweep.
```

The **baseline** is the channel, the transmit power, and the payload size that stay the same while Bolis changes one of them. A **cell** is one combination of the three. The notice that starts with `!` needs no action for your first report.

During the sweep, one line and a bar show the progress:

```text
Sweeping  cell 42/108  39%  baseline  5:15 elapsed, about 8 min left
[###########-------------------]
```

At the end, Bolis states the result and the two files that it wrote:

```text
Success: the sweep finished in 13 min 23 s. 108 of 108 cells are valid.

Result: channel and payload size moved loss.
  Loss at channel 3       0.8% to 0.95% [derived]
  Loss at channel 8       0% to 0% [derived]
  Loss at 2940 bytes      7.25% to 11.2% [derived]
  Loss at 14 bytes        0.45% to 0.7% [derived]
  Baseline loss interval  0.25% to 0.85% [derived]
  Drift band              0.6% [derived]

Report  /home/you/bolis-bench/bolis-2564790761.html
Record  /home/you/bolis-bench/bolis-2564790761.json

Next: open the report. To check that a result repeats, make two runs that
name each other with --run-id and --pair, on two days (UTC).
```

**Expected result.** The first line starts with `Success`, and the end names a report. If not, see [Run](./troubleshooting.md#run).

Your numbers and your result differ from this example, which comes from [a bench run of 2026-12-28](../../evidence/2026-12-28-the-run-options-and-a-lost-cable.md). `Result: no variable moved loss.` is a valid result too. [Read the report](./read-the-report.md) explains each number.

## 5. Open the report

Open the report in your browser:

```bash
xdg-open bolis-*.html
```

If the directory contains more than one report, open the file that the line `Report` names. On Windows and macOS, open that file from the file manager.

**Expected result.** The title of the page is "Bolis run" with your run ID, and the first section is "What moved loss". If not, see [Report](./troubleshooting.md#report).

The report states how one configuration behaves under controlled conditions. Three limits apply to its result:

- The results apply to a rate of 1 Mbps `[configured]`.
- The conclusions hold at the baseline of this run.
- The sweep does not test interactions between the variables.

Next step: [read the report](./read-the-report.md) to learn what your result means and how far you can trust it.
