[Home](./README.md) | [Quickstart](./quickstart.md) | [Hardware and bench setup](./hardware.md) | [CLI reference](./cli-reference.md) | [Read the report](./read-the-report.md) | [Troubleshooting](./troubleshooting.md)

# Bolis user guide

Bolis shows which variable changes the packet loss of an ESP-NOW link between two ESP32-S3 boards. A **variable** is the channel, the transmit power, or the payload size. A **value** is one state of a variable, such as channel 8.

**Loss** is the share of the sent packets that the receiver did not get. Bolis sends packets from one board to another on a bench, changes one variable at a time, and counts the packets that arrive. This is a **sweep**. At its end, Bolis writes one report that names each variable that changed the loss. The report calls this "moved loss".

## Requirements

- **Two ESP32-S3 boards.** Each board needs a USB-UART bridge, which is the chip behind the USB connector marked "UART". [Hardware and bench setup](./hardware.md#supported-boards) shows how to check your boards.
- **Two USB cables that carry data.** Some USB cables carry power only.
- **One computer with Python 3.10 or later.** Every bench run of Bolis used Linux. The tests of the host package also pass on Windows and macOS, but no bench run used them.

Bolis replaces the firmware on both boards. Your own application does not run on them until you write it again.

The sweep took 14 min 5 s `[measured]` in [the run of 2026-12-26](../../evidence/2026-12-26-the-guided-run-on-two-nodes.md). A label such as `[measured]` states where a number comes from, and [Read the report](./read-the-report.md#labels) explains each label.

## Pages

- [Quickstart](./quickstart.md) takes you from two boards to your first report.
- [Hardware and bench setup](./hardware.md) states which boards work, which connector to use, and how to place the boards.
- [CLI reference](./cli-reference.md) explains every command and every option.
- [Read the report](./read-the-report.md) explains the result and how far you can trust it.
- [Troubleshooting](./troubleshooting.md) lists the messages of Bolis and what to do about each one.

## Limits of a result

Every report states this sentence: "This report states how one configuration behaves under controlled conditions." Three limits apply to every result:

- **One rate.** The results apply to a rate of 1 Mbps `[configured]`.
- **One baseline.** The baseline is the channel, the transmit power, and the payload size that stay the same while Bolis changes one of them. The conclusions hold at the baseline of the run.
- **No interactions.** The sweep does not test how two variables act together.

## Out of scope

- **The cause of a loss.** The report names the variable that moved loss and gives no cause.
- **Energy.** Bolis does not measure it.
- **WiFi links and LoRa links.** Bolis tests ESP-NOW only.
- **Links at an installed site.** Bolis tests two boards on a bench.
- **Your application or your Arduino project.** Bolis runs its own firmware on both boards.

Bolis sends nothing off your computer.

## Release status

Bolis is a pre-release, and this version is 0.1.0. The first release has the version number 1.0.0. Bolis is not on PyPI yet, so `pip install bolis` does not work, and no package carries the firmware.

Until the release, you can build Bolis from source. [The README of the host package](../../host/README.md) states how to install the commands, and [the bench example](../../components/bolis/examples/bench/README.md) states how to build and write the firmware with ESP-IDF.

## Known limits

These limits of the first release have no solution yet:

- **A variable that moves loss has no reproduced result.** One pair of runs has passed, and in both runs no variable moved loss. No pair shows that two runs name the same variable.
- **A board without a USB-UART bridge does not work.** The firmware reads its commands from the UART alone. The source code shows this limit, and no bench run tested such a board.
- **No test compared Bolis with a known loss.** The tests check the calculations. No test on hardware removed a known share of packets and compared it with the report.
- **The LED of some boards shows no state.** The firmware uses the LED pin GPIO48. The ESP32-S3-DevKitC-1 v1.1 has its LED on GPIO38, so its LED shows no state. No bench run tested that board.
- **Bolis uses one packet limit, 1470 bytes `[configured]`.** If your application splits its messages at 250 bytes, the report does not show the loss of those messages.

Next step: check your boards against the list in [Quickstart](./quickstart.md#requirements).
