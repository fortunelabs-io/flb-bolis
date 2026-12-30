[Home](./README.md) | [Quickstart](./quickstart.md) | [Hardware and bench setup](./hardware.md) | [CLI reference](./cli-reference.md) | [Read the report](./read-the-report.md) | [Troubleshooting](./troubleshooting.md)

# Troubleshooting

Search this page for the text that your terminal shows, without its ports, paths, and numbers. Each heading names a problem, and its entry shows the full message.

The entries follow the order of use: [Install and connect](#install-and-connect), [Flash](#flash), [Run](#run), and [Report](#report). If your problem is not here, see [Report a problem](#report-a-problem). [Known limits](./README.md#known-limits) lists each limit without a solution.

Some examples come from tests without boards.

## Install and connect

### Command not found

```text
bash: bolis: command not found
```

**Meaning.** Your terminal does not find Bolis. Each new terminal needs the environment of Bolis again.

**Action.** Go to the directory of [Quickstart, step 1](./quickstart.md#1-install-bolis). Then activate the environment again:

```bash
cd bolis-bench
. .venv/bin/activate
```

**Expected result.** `bolis --version` prints a version.

### Missing serial port

```text
bolis flash needs two serial ports: the sender, then the receiver.

USB serial ports on this machine:
  /dev/ttyUSB0   USB Serial

Connect the second board by USB, and run the command again. If a connected
board is not in the list, use a USB cable that carries data.
```

**Meaning.** The computer finds fewer than two boards. If it finds none, the message states `This machine has no USB serial port.`

**Action.**

1. Connect both boards to the computer, each with its own cable.
2. If a connected board is not in the list, use another cable. Some USB cables carry power only.
3. Check that the cable is in the [UART connector](./hardware.md#uart-connector).

**Expected result.** `bolis flash` without ports lists two ports.

### Permission denied

`bolis flash` shows this text at the end of a longer message:

```text
bolis: Bolis did not detect the chip of the board on /dev/ttyUSB0.
Bolis wrote nothing to the board on /dev/ttyUSB0.
Add your user to the group that owns the port, which is often dialout, and log in again.
The system reported: Could not open /dev/ttyUSB0, the port is busy or doesn't exist.?([Errno 13] could not open port /dev/ttyUSB0: [Errno 13] Permission denied: '/dev/ttyUSB0')??Hint: Try to add user into dialout or uucp group.?
```

`bolis run` shows it in this message:

```text
bolis: the host did not open the port /dev/ttyUSB0.
Bolis wrote no file.
Add your user to the group that owns the port, which is often dialout, and log in again.

USB serial ports on this machine:
  /dev/ttyUSB0   USB Serial
  /dev/ttyUSB1   USB Serial

The system reported: [Errno 13] could not open port /dev/ttyUSB0: [Errno 13] Permission denied: '/dev/ttyUSB0'
```

**Meaning.** The port exists, but Linux does not let your user open it. The cable and the board are not the cause.

**Action.**

1. Find the group that owns the port. It is the fourth word of the output, such as `dialout` or `uucp`:

   ```bash
   ls -l /dev/ttyUSB0
   ```

2. Add your user to this group. If the group is not `dialout`, change the name:

   ```bash
   sudo usermod -a -G dialout "$USER"
   ```

3. Log out of the computer. Then log in again. A new terminal is not enough.

**Expected result.** The command `groups` shows the group, and the `bolis` command opens the port.

### Serial port not available

```text
bolis: the host did not open the port /dev/ttyUSB9.
Bolis wrote no file.
Check the name of the port and the USB cable of the board. Close every other program that uses the port.

USB serial ports on this machine:
  /dev/ttyUSB0   USB Serial
  /dev/ttyUSB1   USB Serial

The system reported: [Errno 2] could not open port /dev/ttyUSB9: [Errno 2] No such file or directory: '/dev/ttyUSB9'
```

**Meaning.** The port that you typed does not exist, or another program uses it. If the last line contains "Permission denied", see [that entry](#permission-denied).

**Action.** Close every serial monitor, such as the monitor of ESP-IDF or of the Arduino IDE. Then use a port from the list in the message. A port can get another name after you connect a board again.

**Expected result.** The command continues without this message.

### Invalid option or value

```text
bolis: the power set value is 50. The radio quantizes to one of: 8, 20, 28, 34, 44, 52, 56, 60, 66, 72, 80.
Run "bolis run --help" for every option.
```

**Meaning.** Bolis does not accept an option or a value that you typed. The first line states which one and what Bolis accepts.

**Action.** Correct the command. [CLI reference](./cli-reference.md) lists every option and its values.

**Expected result.** The command starts.

## Flash

### Missing firmware image

```text
bolis: /home/you/bolis/host/src/bolis/firmware/manifest.json is absent, so this package carries no prebuilt image. An installed release carries the images, and a checkout does not.
Bolis wrote nothing to the board on /dev/ttyUSB0.
Install a release of Bolis, or build and write the image with idf.py from components/bolis/examples/bench.
```

**Meaning.** You run Bolis from its source code. The source code does not contain the firmware, and an installed release does.

**Action.** Install a release. If you want to work from source, [build the firmware](../../components/bolis/examples/bench/README.md). Then write it to both boards with ESP-IDF.

**Expected result.** `bolis flash` starts with `detecting the chip`. If you wrote the firmware yourself, `bolis run` states both boards.

### Chip not detected

```text
bolis: Bolis did not detect the chip of the board on /dev/ttyUSB0.
Bolis wrote nothing to the board on /dev/ttyUSB0.
Check the name of the port and the USB cable of the board. Close every other program that uses the port.
The system reported: Failed to connect to Espressif device: No serial data received.
```

**Meaning.** The board did not answer when Bolis asked for its chip. The last line gives more detail. If it contains "Permission denied", see [that entry](#permission-denied).

**Action.**

1. Close every program that uses the port, such as a serial monitor.
2. Run `bolis flash` without ports. Check that the port is in the list.
3. Disconnect the board. Connect it again. Repeat the command.
4. If the message appears again, start the board in its download mode. Hold the BOOT button. Press the RESET button. Release the RESET button. Release the BOOT button. Repeat the command.

**Expected result.** The terminal shows `writing the esp32s3 image.`

### Unsupported chip

```text
bolis: the node reports the chip 'esp32c3', and this package carries an image for: esp32s3.
Bolis wrote nothing to the board on /dev/ttyUSB0.
Use a board with one of these chips.
```

**Meaning.** The release has no firmware for the chip of this board. Bolis did not change the board.

**Action.** Use two boards with a chip that the message lists. [Supported boards](./hardware.md#supported-boards) states the requirements.

**Expected result.** The terminal shows `writing the esp32s3 image.`

### Incomplete firmware write

```text
bolis: the write to the board on /dev/ttyUSB0 failed.
The image on this board is incomplete.
Check the USB cable of the board, and run the command again.
```

**Meaning.** The connection stopped while Bolis wrote the firmware. The board does not start until you write the firmware again. This does not damage the board.

**Action.** Connect the cable firmly or use another cable. Then run the same command again.

**Expected result.** The last line is `Both nodes run the image that this package carries.`

### No start after the firmware write

```text
bolis: the board on /dev/ttyUSB0 did not start again.
The image is on the board on /dev/ttyUSB0, and no reply confirms it.
Press the reset button of the board, and run the command again.
```

**Meaning.** Bolis wrote the firmware, but the board did not answer after its start.

**Action.**

1. Press the RESET button of the board. Then run the same command again.
2. If the message appears again, check the connector. The board answers Bolis on the [UART connector](./hardware.md#uart-connector) only.

**Expected result.** The last line is `Both nodes run the image that this package carries.`

### Wrong firmware after the write

```text
bolis: the node runs ELF SHA-256 <hash>, and the image states <hash>. The write did not take effect.
Run the command again.
```

**Meaning.** The board answered, but it does not run the firmware that Bolis wrote.

**Action.** Run the same command again. If the message appears again, [report the problem](#report-a-problem).

**Expected result.** The last line is `Both nodes run the image that this package carries.`

### Dark LED

**Meaning.** A dark LED states nothing. Many boards have their LED on a pin other than GPIO48, and the LED of these boards shows no state.

**Action.** Read the terminal. If `bolis flash` ends with `Both nodes run the image that this package carries.`, both boards work.

**Expected result.** The terminal shows no error. The LED can stay dark.

## Run

### No answer from a board

```text
bolis: the receiver on /dev/ttyUSB1 did not answer.
Bolis wrote no file.
If a run on this board stopped in the last 30 s, wait and start the run again.
Otherwise, write the firmware of this Bolis version to both boards:
  bolis flash /dev/ttyUSB0 /dev/ttyUSB1
The host reported: the node answered no 'hello' in 2 attempts, each of 2.0 s.
```

**Meaning.** One board did not answer. It still sends the packets of an earlier run, it runs different firmware, or its cable is in the wrong connector.

**Action.**

1. If you stopped a run a moment ago, wait 30 s. Then start the run again.
2. If not, copy the `bolis flash` command from the message. Then run it.
3. If `bolis flash` works and this message appears again, press the RESET button of the board.

**Expected result.** The terminal shows `Bolis run` with both boards below it.

### Firmware of another Bolis version

```text
bolis: this host cannot use the receiver on /dev/ttyUSB1.
Bolis wrote no file.
To use this board, write the firmware of this Bolis version to both boards:
  bolis flash /dev/ttyUSB0 /dev/ttyUSB1
The host reported: the node states proto 1.
```

**Meaning.** The board runs the firmware of another version of Bolis.

**Action.** Copy the `bolis flash` command from the message. Then run it. Do this after each update of Bolis.

**Expected result.** The terminal shows `Bolis run` with both boards below it.

### Different firmware on the two boards

```text
bolis: the two nodes run different firmware.
Bolis wrote no file.
To run a sweep, write the firmware of this Bolis version to both boards:
  bolis flash /dev/ttyUSB0 /dev/ttyUSB1
The sender reports ELF SHA-256 <hash>, and the receiver reports <hash>.
```

**Meaning.** The two boards must run the same firmware, and they do not.

**Action.** Copy the `bolis flash` command from the message. Then run it.

**Expected result.** The terminal shows `Bolis run` with both boards below it.

### Output directory not available

```text
bolis: the output directory /home/you/reports is absent or is not a directory.
Bolis wrote no file.
Create the directory, or name another one with --out.
```

**Meaning.** The directory after `--out` does not exist. Bolis does not create it. The message `the host cannot write into the directory` has a similar cause: your user has no permission to write there.

**Action.** Create the directory, or name one in which you can write.

**Expected result.** The terminal shows `Bolis run` and the line `Output` names your directory.

### Run ID already in use

```text
bolis: the run ID 101 already names a record in /home/you/bolis-bench. Two records of one directory that share an ID overwrite each other, so state another ID or write into another directory.
Bolis wrote no file.
```

**Meaning.** You used `--run-id` with an ID that an earlier run in this directory has. Bolis protects the earlier run.

**Action.** Use another ID. If you omit `--run-id`, Bolis selects a free ID.

**Expected result.** The terminal shows `Bolis run` with your new ID.

### No declared geometry

```text
! No geometry is declared, so this run cannot join a verification pair.
  To declare it, press Ctrl-C now and add --distance "20 cm".
```

**Meaning.** This is a notice, and the run continues. You did not describe the position of the boards, so `bolis pair` cannot use this run.

**Action.** For a first report, do nothing. If you want to [verify a result](./read-the-report.md#verify-a-result), press Ctrl-C. Then repeat the command with `--distance` and your own distance.

**Expected result.** The notice is absent after you add `--distance`.

### Board started again

```text
! Cell 42: a node started again. Bolis runs the cell again.
```

**Meaning.** One board started again during the sweep, for example because its power stopped for a moment. Bolis repeats this cell, and the sweep continues.

**Action.** For one such line, do nothing. If you see many, check both cables. Then connect the boards to other USB connectors of the computer.

**Expected result.** The end of the run states `108 of 108 cells are valid.`

### No answer from the sender

```text
! Cell 42: the sender stopped replying. Bolis runs the cell again.
```

**Meaning.** The sender wrote nothing for some seconds. Before this line, the progress line shows `waiting for the sender`. Bolis repeats the cell once. If the sender still does not answer, the run stops.

**Action.** If the run continues, do nothing. If it stops, check the cable of the sender. Then press its RESET button. Then start a new run.

**Expected result.** The progress line continues with the next cell.

### Invalid cell

```text
! Cell 42 is invalid: the receiver counted more packets than the sender sent. Bolis leaves it out of the result.
```

**Meaning.** The data of this cell is not usable. The text after `is invalid:` states the reason. The value that this cell tested, such as channel 8, then has fewer than three valid visits. The report cannot name this value.

**Action.** Let the sweep finish. If the report omits a value that matters to you, start a new run.

**Expected result.** A new run ends with `108 of 108 cells are valid.`

### Cell with 100% loss

```text
! Cell 42: the receiver got 0 of 2000 packets. Bolis keeps the cell in the result.
```

**Meaning.** No packet of this cell arrived. The loss of the cell is 100%, which is a valid measurement.

**Action.** If only some values show this line, let the sweep finish. Then read the report. If every cell shows it, press Ctrl-C. Then follow [No packet arrived](#no-packet-arrived).

**Expected result.** The next cells do not show this line.

### Lost serial port

```text
Failed: the run stopped in cell 67, because the host lost the serial port of a board.
66 of 108 cells are saved.
Report  /home/you/bolis-bench/bolis-2055572668.html
Record  /home/you/bolis-bench/bolis-2055572668.json
This run is incomplete. Use a complete run for a verification pair.
Check the USB cable of the board on /dev/ttyUSB0, and run the command again.
The system reported: device reports readiness to read but returned no data (device disconnected or multiple access on port?)
```

**Meaning.** The USB connection to one board stopped, or another program opened the port. Bolis saved the cells that finished.

**Action.** Connect the cable again. Close every other program that uses the port. Then run the same command again. The new run starts from the first cell.

**Expected result.** The new run ends with `Success`.

### No packet arrived

```text
Failed: the sweep finished in 13 min 36 s. 108 of 108 cells are valid.

Result: none, because the receiver counted no packet as received.
  Baseline loss interval  100% to 100% [derived]
  Drift band              0% [derived]

Report  /home/you/bolis-bench/bolis-101.html
Record  /home/you/bolis-bench/bolis-101.json

Next: check the antenna of each board and the distance between the boards.
Then start the run again.
```

**Meaning.** Both boards worked, but no packet went from one board to the other. No bench run has shown this message, so this example is an illustration.

**Action.**

1. If your board uses an external antenna, check that it is connected.
2. Place the boards near each other, with nothing between them.
3. Start the run again. If the first cells show `the receiver got 0 of`, press Ctrl-C, because the rest of the run does not help you.

**Expected result.** The end of the run starts with `Success`.

### Too few valid cells

```text
Result: none, because no condition holds 3 valid visits.
```

**Meaning.** Too many cells are invalid, so no value has the three valid visits that a result needs. If every cell is invalid, the message is `Result: none, because no cell is valid.`

**Action.** Read the lines that start with `!` above the result. They state why the cells are invalid. Correct the cause. Then start a new run.

**Expected result.** The new run states a result.

### Fast-blinking LED

**Meaning.** The board has an error: its start failed, or it could not finish a part of the sweep. On an addressable LED, the color is red.

**Action.**

1. If a sweep runs, read the terminal. Bolis states the problem there, and the LED leaves this state when the next cell works.
2. If no sweep runs, press the RESET button of the board.
3. If the LED still blinks fast, write the firmware again with `bolis flash`.

**Expected result.** The LED shows [one short blink every 2 s](./hardware.md#led-states) `[proposal]`.

### Unexpected error

```text
bolis: an error that Bolis does not expect stopped the command.
Bolis wrote no file.
Report it with the last line of this text: https://github.com/fortunelabs-io/flb-bolis/issues
KeyError: 'rssi'
```

**Meaning.** You found a defect in Bolis. The last line names the error for the developers.

**Action.** Copy the complete text. [Report the problem](#report-a-problem). Then start the command again, because the error can be a single event.

**Expected result.** The command finishes.

## Report

### Report not written

```text
bolis: the host did not write the report /home/you/bolis-bench/bolis-101.html.
The run record is saved: /home/you/bolis-bench/bolis-101.json
Check that the disk has free space before the next run.
The system reported: [Errno 28] No space left on device
```

**Meaning.** The sweep finished, and the run record contains all its data. Only the report is absent.

**Action.** Keep the run record, because `bolis pair` can read it. Make space on the disk. If you need the report, start a new run, because Bolis has no command that builds a report from a run record.

**Expected result.** The end of the new run names a report.

### Two runs on the same day

```text
bolis: both runs started on 2026-12-24 in UTC. The second run of a pair starts on a later day.
```

**Meaning.** `bolis pair` judges two runs from two different days. It uses the date in UTC, which can differ from your local date.

**Action.** Make the second run again on a later day, with the same run ID in another directory or with a new pair of IDs. [Verify a result](./read-the-report.md#verify-a-result) states the procedure.

**Expected result.** `bolis pair` prints a line that starts with `Verdict:`.

### Missing or different geometry

```text
bolis: the two runs declare no geometry, and a pair needs the same declared geometry.
```

**Meaning.** Neither run describes the position of the boards. If the two descriptions differ, the message is `the declared geometry of the two runs differs in` with the options that differ.

**Action.** Make both runs again. Give both the same text after `--distance` and after each other option that you use.

**Expected result.** `bolis pair` prints a line that starts with `Verdict:`.

### Runs of different pairs

```text
bolis: run 3 names run 4 as the other run of its pair, and the other record holds run 2564790761.
```

**Meaning.** The two records do not belong to one pair. Each run must name the ID of the other run.

**Action.** Check that you named the correct two files. If you did, make both runs again with `--run-id` and `--pair`. In the second run, exchange the two IDs.

**Expected result.** `bolis pair` prints a line that starts with `Verdict:`.

## Report a problem

If your problem is not on this page, open [the form for a problem report](https://github.com/fortunelabs-io/flb-bolis/issues/new?template=report.yml). The form is public, and it asks for these items:

- **What happened:** the step that did not work, and what you expected.
- **Bolis version:** the output of `bolis --version`.
- **Board:** its name and its version. If your two boards differ, state both.
- **Operating system:** its name and its version.
- **Command and output:** the command and all the text that the terminal printed. The text can contain your user name in the path of a file. Remove each part that you do not want to publish.
- **Run record:** the file that the line `Record` names at the end of a run, if the run wrote one. Your own description of the bench is in this file.

Next step: after you solve a problem, continue with [Quickstart](./quickstart.md) at the step that stopped.
