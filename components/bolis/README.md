# Bolis ESP-IDF component

This directory is the ESP-IDF component `fortunelabs-io/bolis` on the ESP Component Registry. The registry uploads this directory only.

The component owns the radio during a run (`docs/adr/2026-10-01-radio-ownership-and-prebuilt-firmware.md`). It requires ESP-IDF v5.5 or later (`docs/adr/2026-10-01-esp-idf-v5-5-minimum.md`).

## Public API

```c
#include "bolis.h"

esp_err_t bol_start(void);
```

`bol_start` initializes WiFi in station mode, keeps the WiFi settings in RAM, sets the country code, starts WiFi, disables power save, initializes ESP-NOW, and starts the control task on the console. If WiFi is already initialized, it returns `ESP_ERR_INVALID_STATE` and leaves the radio unchanged.

`bol_start` is the whole API. The host drives everything else over the control line, so a caller passes no role and no condition.

## The control line

The node and the host exchange one line at a time on the console. Each line starts with `@bol ` and carries one JSON object, so the application log and the control plane share one serial port. The node ignores every other line.

This component speaks contract version 2 and answers five commands.

| Command | Reply |
|---|---|
| `hello` | The chip, the revision, the ESP-IDF and ESP-NOW versions, the packet payload limit, the Bolis version, the firmware path, the ELF SHA-256, the state of the Bluetooth controller, and the country code |
| `role` | The role that the node took, and the address of the node |
| `cell` | The condition that the node applied, with the transmit power that the radio reports |
| `go` | The frames that the pass sent, at an interval during the pass and once at its end |
| `stats` | The counters of the pass, for the role that answered |

A node writes a line of at most 512 bytes. A command that the node cannot carry out draws a reply whose `ok` is false and whose `err` names an ESP-IDF error code.

## Configuration

| Symbol | Default | Purpose |
|---|---|---|
| `BOL_COUNTRY_CODE` | `"01"` | The country code that the component sets. It limits the channels that a run can sweep, and the `hello` reply states the code that the radio reports |
| `BOL_LED_TYPE` | `BOL_LED_NONE` | Selects the LED that shows the state of the node: none, a plain LED (`BOL_LED_PLAIN`), or an addressable LED (`BOL_LED_ADDRESSABLE`) |
| `BOL_LED_GPIO` | `48` for an addressable LED on the ESP32-S3, otherwise `-1` | The pin of the LED. With `-1`, the LED does not start, and the node logs a warning |
| `BOL_LED_ACTIVE_LOW` | `n` | States that a low level turns a plain LED on |
| `BOL_PREBUILT` | `n` | Marks the image as a release image, so the `hello` reply states the firmware path. CI sets it. A source build leaves it off |

## The LED

The component configures no LED by default. The bench example configures one on the ESP32-S3, on GPIO48. A build with an LED shows the state of the node on it (`docs/adr/2026-12-26-the-state-of-a-node-on-its-led.md`). The blink pattern carries the meaning. An addressable LED repeats it in color.

| State | Pattern | Color |
|---|---|---|
| Ready: the node waits for the host | One short blink every 2 seconds | Green |
| Sender in a pass | One long blink, repeated | Blue |
| Receiver in a pass | One long blink and one short blink, repeated | Yellow |
| Error: the start of the node failed, or a pass failed | Fast blinks without a pause | Red |

A dark LED states nothing. The board has no power, it runs other firmware, or its build configures no LED.

The pattern of a pass stays for 2 seconds after the pass, so the LED does not return to ready between two cells. If the host stops during a pass, the LED of the receiver returns to ready after 60 seconds.

A build without an LED drives no pin and holds no RMT driver. A build with an addressable LED uses the RMT driver of ESP-IDF, and ESP-IDF stops an application that also uses the legacy RMT driver.

## Files

| Path | Contents |
|---|---|
| `include/bolis.h` | The public header, which declares `bol_start` |
| `src/bol_radio.c` | The radio owner, `bol_start`, the condition of a cell, and the peers of a sender |
| `src/bol_console.c` | The control line: the reader, the five command handlers, and every reply |
| `src/bol_json.c` | The reader of the flat JSON object of a control line |
| `src/bol_node.c` | The state that a node holds between two commands, and the positions of a pass |
| `src/bol_frame.c` | The 14-byte frame header and the fill that follows it |
| `src/bol_sender.c` | The sending loop of a pass |
| `src/bol_receiver.c` | The receive callback, its queue, and the task that drains it |
| `src/bol_stats.c` | The counters of a sender and the bins of its histogram |
| `src/bol_rxstats.c` | The counters of a receiver and the bins of its run-length histogram |
| `src/bol_rxcheck.c` | The checks that a received packet passes before it reaches a position |
| `src/bol_ledstate.c` | The state that the LED shows, and the blink pattern of each state |
| `src/bol_led.c` | The task that drives the LED |
| `src/bol_led_port.c` | The LED that Kconfig states |
| `src/bol_led_plain.c` | The driver of a plain LED |
| `src/bol_led_addressable.c` | The driver of an addressable LED |
| `priv_include/` | The private headers. `bol_led.h` covers the four `bol_led` files, and each other module has its own |
| `test/` | The reader tests, which run on the host |
| `examples/bench/` | The example project for source builds and for the prebuilt images |

The component allocates no heap. It creates every task, queue, and semaphore with static storage. The RMT driver of ESP-IDF, which an addressable LED uses, allocates memory when it starts.

## License

Apache-2.0 (`docs/adr/2026-10-01-apache-2-0-license.md`). The repository root holds the license text in `LICENSE`.
