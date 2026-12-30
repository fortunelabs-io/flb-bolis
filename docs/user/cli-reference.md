[Home](./README.md) | [Quickstart](./quickstart.md) | [Hardware and bench setup](./hardware.md) | [CLI reference](./cli-reference.md) | [Read the report](./read-the-report.md) | [Troubleshooting](./troubleshooting.md)

# CLI reference

This page explains every command of Bolis and every option of each command.

| Command | Description |
|---|---|
| [`bolis flash`](#bolis-flash) | Writes the firmware to both boards |
| [`bolis run`](#bolis-run) | Sweeps the link and writes one report and one run record |
| [`bolis pair`](#bolis-pair) | Judges whether two runs gave the same result |

## `bolis`

Without a command, `bolis` states the steps from two boards to a report.

| Option | Description |
|---|---|
| `--version` | Prints the version of Bolis |
| `-h`, `--help` | Prints the commands. After a command, it prints the options of that command |

## `bolis flash`

`bolis flash` replaces the firmware on both boards with the firmware that the package carries.

```bash
bolis flash /dev/ttyUSB0 /dev/ttyUSB1
```

| Argument | Description |
|---|---|
| `sender_port` | The serial port of the sender |
| `receiver_port` | The serial port of the receiver |

If you omit a port, the command lists the USB serial ports and prints a command to copy.

| Option | Description |
|---|---|
| `-h`, `--help` | Prints the arguments of this command |

## `bolis run`

`bolis run` sweeps the link between the two boards and writes a report and a run record. Both files have the name `bolis-<run ID>`.

```bash
bolis run /dev/ttyUSB0 /dev/ttyUSB1
```

| Argument | Description |
|---|---|
| `sender_port` | The serial port of the sender |
| `receiver_port` | The serial port of the receiver |

If you omit a port, the command lists the USB serial ports and prints a command to copy.

To stop a sweep, press Ctrl-C. Bolis saves every finished cell. Wait until it states that both boards are ready for the next run.

### Baseline options

The **baseline** is the channel, the transmit power, and the payload size that stay the same while Bolis changes one of them. Set it to the values of your own application, because the result holds at this baseline only.

| Option | Description | Values | Default |
|---|---|---|---|
| `--channel` | Channel | 1 to 11 | 1 |
| `--power` | Transmit power, as a power set value | See the table below | 44 |
| `--payload` | Payload size, in bytes | 14 or more | 128 |

A **power set value** is the number that ESP-IDF uses for the transmit power, in units of 0.25 dBm. The radio reaches these values:

| Power set value | Transmit power |
|---|---|
| 8 | 2 dBm |
| 20 | 5 dBm |
| 28 | 7 dBm |
| 34 | 8 dBm |
| 44 | 11 dBm |
| 52 | 13 dBm |
| 56 | 14 dBm |
| 60 | 15 dBm |
| 66 | 16 dBm |
| 72 | 18 dBm |
| 80 | 20 dBm |

This command uses channel 6, 15 dBm, and 250 bytes:

```bash
bolis run /dev/ttyUSB0 /dev/ttyUSB1 --channel 6 --power 60 --payload 250
```

A larger payload makes the sweep longer, because most cells send the payload of the baseline.

### Mode option

| Option | Description | Values | Default |
|---|---|---|---|
| `--mode` | Selects the passes of each cell | `broadcast` or `unicast` | `broadcast` |

- `broadcast` sends each packet once, and the receiver sends no acknowledgment. The report states the loss of this first attempt.
- `unicast` runs the broadcast pass and then a second pass with acknowledgments. The radio sends a lost packet again, and the report adds the loss that remains after these retries. The sweep takes about twice as long.

A **pass** is all packets of one cell in one mode. If your application sends to the address of one board, use `unicast`. `bolis pair` accepts broadcast runs only.

### Bench options

These options write your description of the bench into the report and the run record. Bolis does not check the text and labels it `[declared]`. The default is no text.

| Option | Description |
|---|---|
| `--distance` | The distance between the boards |
| `--orientation` | The direction of each board |
| `--antenna` | The antenna of the boards |
| `--enclosure` | The enclosure of the boards |
| `--surroundings` | The space around the boards |

Put quotation marks around a text that contains a space:

```bash
bolis run /dev/ttyUSB0 /dev/ttyUSB1 --distance "20 cm" --enclosure "none"
```

### Run ID and pair options

A **verification pair** is two runs that test whether a result repeats. [Verify a result](./read-the-report.md#verify-a-result) shows the full procedure.

| Option | Description | Values | Default |
|---|---|---|---|
| `--run-id` | ID of this run | 0 to 4294967295 | A random ID |
| `--pair` | ID of the other run of the pair | 0 to 4294967295 | No pair |

Bolis refuses a run ID that a record in the output directory already has.

### Output options

| Option | Description | Default |
|---|---|---|
| `--out` | Directory of the report and the run record | The working directory |
| `--print-plan` | Prints the cells of the sweep and stops | Off |
| `--plain` | Prints one line for each finished cell and no progress bar | Off |
| `--quiet` | Prints the result and the errors only | Off |
| `-h`, `--help` | Prints the arguments and the options of this command | |

- The directory of `--out` must exist.
- `--print-plan` opens no port and writes no file.
- To save the output in a log file, use `--plain`. If the output is not a terminal, `--plain` is on.
- You cannot use `--plain` and `--quiet` together.
- To print no color, set the environment variable `NO_COLOR` to `1`.

## `bolis pair`

`bolis pair` reads the run records of two runs and prints a verdict: the pair passes, or it does not pass. It opens no port and writes no file.

```bash
bolis pair bolis-101.json bolis-102.json
```

| Argument | Description |
|---|---|
| `record` | The run record of one run |
| `other_record` | The run record of the other run |

The order of the two records does not change the verdict.

| Option | Description |
|---|---|
| `-h`, `--help` | Prints the arguments of this command |

## Exit status

A script can read the exit status to learn how a command ended.

| Status | Meaning |
|---|---|
| 0 | The command finished. A run without received packets also ends with 0, so read its result |
| 1 | An error stopped the command |
| 2 | An argument is missing or wrong |
| 3 | `bolis pair` gave the verdict that the pair does not pass |
| 130 | You pressed Ctrl-C |

## Run record

The run record is a JSON file that contains every number of the report. [The schema](../../schema/run-record.schema.json) defines its format, and [the decision record](../adr/2026-11-12-run-record-format.md) states the reasons for this format.

Next step: after a run, [read the report](./read-the-report.md).
