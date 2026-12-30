[Home](./README.md) | [Quickstart](./quickstart.md) | [Hardware and bench setup](./hardware.md) | [CLI reference](./cli-reference.md) | [Read the report](./read-the-report.md) | [Troubleshooting](./troubleshooting.md)

# Hardware and bench setup

You need two ESP32-S3 boards with a USB-UART bridge, and you place them in the position that you want to measure.

## Supported boards

Both boards must meet these requirements:

| Requirement | Check |
|---|---|
| The chip is an ESP32-S3 | The metal cover of the module shows the name of the module, such as ESP32-S3-WROOM-1 |
| The board has a USB-UART bridge | One USB connector has the mark "UART" or "COM". The documents of the board name the bridge chip, such as CH340 or CP2102N |

The **USB-UART bridge** is the chip that connects a USB connector to the UART of the ESP32-S3. The firmware of Bolis reads its commands from this UART alone. A board that has only the USB connector of the ESP32-S3 itself does not work.

The first release supports no other chip. Every bench run used ESP32-S3 boards with a CH340 bridge. [Known limits](./README.md#known-limits) states what no bench run tested.

## UART connector

![Two ESP32-S3 boards, the sender and the receiver, stand side by side. An arrow goes from the antenna of the sender to the antenna of the receiver, and its label is ESP-NOW. One USB cable goes from the UART connector of each board to one computer. The USB connector of each board is gray and has no cable.](./figures/bench.svg)

Connect each board to the same computer with its own USB cable. Many ESP32-S3 boards have two USB connectors:

- **Use the UART connector.** It goes to the USB-UART bridge.
- **Do not use the USB connector.** It goes to the ESP32-S3 itself, and the board does not answer Bolis on it.

The figure shows the layout of the ESP32-S3-DevKitC-1. With the antenna at the top, the UART connector is at the bottom left, and the USB connector is at the bottom right. On another board, look for the mark next to each connector.

The cable must carry data. If a connected board does not appear in the list of `bolis flash`, try another cable.

## Sender and receiver

The first port of a command is the sender, and the second port is the receiver. Both boards run the same firmware, so either board can be the sender. Keep the same order in every command.

To learn which port belongs to which board, disconnect one board. Then run `bolis flash` without ports. The list then shows the port of the board that is still connected.

## Board placement

Use the distance, the orientation, and the enclosure that you want to measure. Bolis recommends no distance, because the result holds only for the position that you tested.

- **Fasten both boards.** A small change in position or orientation can cause a large change in loss ([thinkbook section 4](../fortunelabs_bolis_thinkbook.md#4-variables-and-confounds)). Do not move a board or its cable during the sweep.
- **Note the position.** A second run needs the same position. A larger distance does not always give a weaker signal. In [one bench session](../../evidence/2026-12-27-the-pilot-of-the-weaker-pair.md), the signal was stronger at 40 cm `[declared]` than at 20 cm `[declared]`.
- **Declare the position.** The options `--distance`, `--orientation`, `--antenna`, `--enclosure`, and `--surroundings` write your description into the report. [CLI reference](./cli-reference.md#bench-options) shows an example. Bolis does not check the description.

[The bench of the sample report](../../evidence/2026-12-24-the-fill-check-on-a-node-and-the-first-run-of-the-new-pair.md) is one example. Its boards were 20 cm apart `[declared]` and flat on a desk, with PCB antennas, no enclosure, and a clear line of sight.

## LED states

![Four blink patterns on one time axis from 0 to 3 seconds. Ready has one short green blink every 2 seconds. Sender has long blue blinks with equal pauses. Receiver has one long and one short yellow blink, repeated. Error has fast red blinks without a longer pause.](./figures/led.svg)

The LED shows the state of a board. The pattern carries the meaning, and an addressable LED repeats it as a color. The times are design values, not measurements.

| State | Pattern | Color |
|---|---|---|
| Ready: the board waits for a command | 100 ms on, 1900 ms off `[proposal]` | Green |
| The sender sends packets | 600 ms on, 600 ms off `[proposal]` | Blue |
| The receiver listens for packets | 600 ms on, 200 ms off, 100 ms on, 600 ms off `[proposal]` | Yellow |
| Error: the start of the board failed, or a part of the sweep failed | 100 ms on, 100 ms off `[proposal]` | Red |

**A dark LED states nothing.** The firmware uses the pin GPIO48, and some boards have their LED on another pin. The LED of the ESP32-S3-DevKitC-1 v1.1 is on GPIO38, so it shows no state. Read the terminal instead, because it states every result and every error.

Next step: connect the boards with [step 2 of Quickstart](./quickstart.md#2-connect-the-boards).
