# The state of a node on its LED

Date: 2026-12-26
Status: Accepted

## Context

A node stated its condition on the control line alone. A first use of Bolis showed that this was not enough: a look at the two boards did not tell whether a node had power, waited for the host, ran a pass, or had failed. A search of the component found no LED code and no GPIO code.

Four facts limited the choice.

**The driver.** Many development boards carry an addressable LED, which takes a timed bit pattern rather than a level. The usual driver, `espressif/led_strip`, comes from the ESP Component Registry, so [`2026-10-01-scope-the-dependency-rule.md`](./2026-10-01-scope-the-dependency-rule.md) requires a record for it. ESP-IDF v5.5 ships `esp_driver_rmt`, whose bytes encoder produces the same bit pattern, and `esp_driver_gpio`, which drives a plain LED.

**The pin.** No API reports the pin of an LED. The blink example of ESP-IDF v5.5.4 names GPIO38 for ESP32-S3-DevKitC v1.1 and GPIO48 for v1.0. The host package carries one image per chip ([`2026-11-10-firmware-image-carriage.md`](./2026-11-10-firmware-image-carriage.md)), so one image cannot match both boards through its build configuration. The bench boards carry no model name. A bench trial on 2026-12-26 drove both pins on them. An addressable LED answered on GPIO48, and no LED answered on GPIO38.

**The pass.** The pass runs on the console task, which sends each frame after the callback of the frame before it. Work between a send and its callback can change the send-to-callback time that Bolis measures. On the ESP32-S3 bench, a pass of 14-byte frames sent 1053 of its 2000 frames before its first progress reply, so it took about 1.9 s `[derived]`. A pass of the largest payload takes about 25 s ([`2026-11-12-serial-transport-reply-timeouts.md`](./2026-11-12-serial-transport-reply-timeouts.md)).

**The end of a receiver pass.** A receiver arms at `cell` and finishes at `stats` ([`2026-11-16-the-arm-and-finish-of-a-receiver-pass.md`](./2026-11-16-the-arm-and-finish-of-a-receiver-pass.md)). If the host stops between the two, the receiver stays armed.

If nothing was decided, the first LED code would fix the pin, the meaning of each pattern, and the default of the released images by accident.

## Alternatives considered

For the driver:

- Add `espressif/led_strip`, which brings a registry component into the manifest, the license review, and the supply chain for one LED.
- Drive a plain LED alone, which leaves a board with an addressable LED dark.
- Use the RMT driver and the GPIO driver that ESP-IDF ships.

For the pin:

- Drive GPIO38 and GPIO48 from one image, which toggles a pin that a board may use for another purpose.
- Send the pin on the control line, which adds a key to the contract and leaves the LED dark until the host connects.
- Build one image per board, which changes the manifest and asks the user to name a board.
- Set the pin at build time, with one pin for each prebuilt image.

For the default of a source build:

- Configure a common pin, which drives a pin of an unknown board.
- Configure no LED.

For the source of the blink:

- Change the LED from the sending loop, which adds work to the pass and stops the blink when the loop waits.
- Change the LED from an `esp_timer` callback, which runs at a priority above the console task and the receive task.
- Change the LED from a task that runs below the console task and the receive task.

For the meaning of the states:

- Separate the states by color alone, which a plain LED cannot show and which some readers cannot tell apart.
- Separate the states by blink pattern alone, which makes the sender and the receiver slower to tell apart.
- Separate the states by blink pattern, and repeat the difference in color.

## Decision

**The states.** The LED shows four states. The blink pattern carries the meaning, and the color repeats it on an addressable LED.

| State | Pattern | Color | Times `[proposal]` |
|---|---|---|---|
| Ready | One short blink, as a heartbeat | Green | 100 ms on, 1900 ms off |
| Sender in a pass | One long blink, repeated | Blue | 600 ms on, 600 ms off |
| Receiver in a pass | One long blink and one short blink, repeated | Yellow | 600 ms on, 200 ms off, 100 ms on, 600 ms off |
| Error | Fast blinks without a pause | Red | 100 ms on, 100 ms off |

A dark LED states nothing. The board has no power, it runs other firmware, or its build configures no LED.

**The start and the end of each state.**

- Ready starts when `bol_start` succeeds. It returns when no other state holds.
- A sender is in a pass from the first frame of `go` to the last callback.
- A receiver is in a pass from the arm at `cell` to the finish at `stats`.
- The pattern of a pass stays for 2 s `[proposal]` after the pass ends, so the LED does not return to ready between two cells.
- If a receiver stays armed for 60 s `[proposal]`, its LED returns to ready. The timeout changes the LED alone, and the receiver stays armed.
- Error starts when `bol_start` fails, or when a pass fails after the node accepted its `go` command. The next `cell` command that succeeds ends an error of a pass.
- A command that the node rejects is not an error state, because the reply already states it.

**The driver.** The component drives an addressable LED through `esp_driver_rmt` and a plain LED through `esp_driver_gpio`. It adds no component from a registry.

**The configuration.** Kconfig states the LED type (none, plain, or addressable), the GPIO, and the active level of a plain LED. The default type is none, so a source build changes no pin until its user selects an LED.

**The prebuilt images.** An image configures an LED only when a bench trial showed that LED on a board of that chip. The ESP32-S3 image uses GPIO48. An image of a chip without such a trial configures no LED.

**The task.** One task drives the LED. Its priority is 1, below the console task and the receive task. The sending loop and the receive callback set a state and never write to the LED.

**A failure of the LED.** If the LED driver does not start, the node logs a warning and runs without the LED. The LED starts before the radio, so it can show a failure of the radio.

**The comparison.** One bench session compares two builds of one commit, with the LED and without it, in alternating order. It states the loss and the send-to-callback histogram of both. A prebuilt image configures the LED only if both statements hold:

- The Wilson intervals of the loss overlap at each payload.
- The histogram bin that holds the most callbacks is the same at each payload.

## Consequences

- A look at both boards tells which node sends and which node receives.
- The states stay distinct on a plain LED and for a reader who does not see the color.
- The component gains `esp_driver_rmt` and `esp_driver_gpio`, and its manifest still lists `idf` alone.
- The RMT driver allocates memory from the heap when it starts. The code of the component still allocates none.
- The Kconfig symbols become part of the configuration that a source build relies on.
- A board whose LED sits on another pin, such as ESP32-S3-DevKitC v1.1, needs a source build to show its state.
- A prebuilt image drives its LED pin on every board of that chip, and a user who connects hardware to that pin meets the signal.
- The control line contract, the frame header, and the run record format do not change.
- A run record names the LED configuration through the ELF SHA-256 alone.
- A look at the LED does not tell a receiver in a pass from a receiver whose host stopped less than 60 s ago.
- The comparison detects a large effect alone. The baseline loss of the bench is near 0, and each histogram bin is twice as wide as the bin below it.
- The comparison on the ESP32-S3 holds for the ESP32-S3 ([`2026-12-04-the-chip-of-the-first-bench-run.md`](./2026-12-04-the-chip-of-the-first-bench-run.md)). An image of another chip needs its own comparison.
- Watch the order of the color bytes. An addressable LED that reads red before green shows ready and error in exchanged colors, and the patterns stay correct.
