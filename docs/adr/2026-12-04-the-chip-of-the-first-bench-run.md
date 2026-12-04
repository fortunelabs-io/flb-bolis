# The chip of the first bench run

Date: 2026-12-04
Status: Accepted

## Context

The bench spike needed hardware. One earlier session found no bench, and the next found one board rather than two. Two ESP32-S3 boards then became available, and no ESP32 board did.

[`docs/design.md` section 11](../design.md#11-distribution-and-release) states the ESP32 as the first chip, with the ESP32-S3, the ESP32-C3, and the ESP32-C6 following as hardware allows, each with its own prebuilt image ([`2026-10-01-radio-ownership-and-prebuilt-firmware.md`](./2026-10-01-radio-ownership-and-prebuilt-firmware.md), [`2026-10-01-esp-idf-v5-5-minimum.md`](./2026-10-01-esp-idf-v5-5-minimum.md)). The example project pins no target in `sdkconfig.defaults`, and the generated `sdkconfig` on the bench machine carried `esp32`.

Three accepted records bind the first bench run to replace eight values that carry `[proposal]`, and none of the three names a chip. [`2026-11-13-the-sending-loop-of-a-pass.md`](./2026-11-13-the-sending-loop-of-a-pass.md) binds the send-to-callback histogram scale, the wait after `ESP_ERR_ESPNOW_NO_MEM`, and the attempt budget after it. [`2026-11-13-the-receiving-loop-of-a-pass.md`](./2026-11-13-the-receiving-loop-of-a-pass.md) binds the receiver queue depth and the duplicate window. [`2026-11-12-serial-transport-reply-timeouts.md`](./2026-11-12-serial-transport-reply-timeouts.md) binds the progress reply interval, the short reply timeout, and the `go` liveness timeout.

Four of the eight values rest on the radio driver of a chip. The histogram scale, the wait, and the attempt budget read the time that a send takes and the time that a buffer needs. The queue depth reads the rate at which the receive task drains its queue.

One of the eight rests on the transport rather than on the chip. [`bench-spike.md` section 4](../bench-spike.md) bounds the short reply timeout with a command-to-reply time, and it derives about 44 milliseconds for one line of 512 bytes at 115200 baud and about 89 milliseconds for a command with its reply `[derived]`. The console of the example runs on UART0 at 115200 baud `[configured]`. An ESP32-S3 devkit carries the control line over a USB-UART bridge at that baud rate, or over the native USB-serial-JTAG port, which carries no baud rate at all.

Three of the eight rest on the firmware and on the frames of a pass more than on the chip. The duplicate window follows the reordering that a pass produces, the progress reply interval is an interval that the sender holds, and the `go` liveness timeout follows the progress interval by derivation.

Fact 3 reads a chip property that the thinkbook states from outside Fortune Labs. The transmit power ladder of [thinkbook section 4](../fortunelabs_bolis_thinkbook.md#4-variables-and-confounds) maps 11 set values to 2 to 20 dBm ([S2] `[borrowed]`). A power ladder belongs to a chip.

If nothing is decided, the first bench run replaces eight values of the design with numbers from a chip that the design does not name as its first chip, and no record states which chip each replaced value describes.

## Alternatives considered

Wait for a pair of ESP32 boards, which leaves the eight values unmeasured for an unknown time and leaves the available boards unused.

Run the spike on the ESP32-S3 and let its numbers replace the eight values for every supported chip, which writes the power ladder and the transport timing of one chip into values that the ESP32 carries as well.

Run the spike on the ESP32-S3 and split the eight values by their sensitivity to the chip, which asks this record to rank eight sensitivities that no run has measured.

Run the spike on the ESP32-S3 and name the chip and the transport of every number it produces, so that a value which a later record replaces states the hardware behind it.

## Decision

The first bench run uses the two ESP32-S3 boards.

Every number of the session names its chip, its chip revision, and its control-line transport in the evidence file of the session, beside the commit and the toolchain that [`evidence/README.md`](../../evidence/README.md) already requires.

A record that replaces one of the eight `[proposal]` values names the chip and the transport of the run that produced the number.

A number measured on the ESP32-S3 holds for the ESP32-S3. It holds for another supported chip when a run on that chip states it, or when a record states why the value cannot depend on the chip and gives that reason.

The control line of the session runs over a USB-UART bridge at 115200 baud, so the command-to-reply time stays comparable to the derivation that the serial transport record states. A session that runs the control line over the native USB port does not replace the short reply timeout, and it states that choice in the evidence file.

A session over the native USB port still replaces the `go` liveness timeout. That timeout follows the progress reply interval by derivation, the sender holds that interval on a timer, and about 89 milliseconds of line time `[derived]` stays small against the 1000 millisecond interval `[proposal]` that the sender holds.

## Consequences

The bench spike runs on the hardware that is available, which gives R-001 its cheapest test rather than a further wait ([specification section 13](../fortunelabs_bolis_spec.md#13-open-items)).

Each of the eight values gains a chip beside it, so one unlabeled figure that covers all four supported chips is ruled out.

The ESP32 keeps the four driver-bound values as `[proposal]` until a run on an ESP32 states them. Watch for a release that ships an ESP32 image whose firmware carries a constant that only an ESP32-S3 run measured.

Fact 3 answers the power ladder of the ESP32-S3 and leaves the ladder of the ESP32 open. Two set values that map to one level make two cells of the sweep identical in condition, and that outcome is a property of the chip under test.

The acceptance criteria of WP-0008 name no chip, so an ESP32-S3 answer meets them, and the done gate reads that the first four facts are answered.

The firmware has never been built for the ESP32-S3, so the build of this session is part of the evidence rather than a step that precedes it.

The target of the example is a generated configuration that git does not track, so a build for the ESP32-S3 changes no tracked file and a return to the ESP32 target costs one command.

`tools/prep` checks for the compiler driver `xtensa-esp32-elf-gcc` before it builds, and an ESP32-S3 build does not use that driver. The unified `xtensa-esp-elf` toolchain of ESP-IDF v5.5.4 ships every driver, so the check passes for a reason that does not hold for the target under build, and that gate needs a change of its own.
