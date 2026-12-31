# Bench example

The example project for source builds and for the prebuilt images (`docs/adr/2026-10-01-radio-ownership-and-prebuilt-firmware.md`).

`main/main.c` calls only `bol_start`. The host assigns the sender role and the receiver role at run time, so both nodes run this one image.

`sdkconfig.defaults` disables the Bluetooth controller, because an active controller takes time slices from WiFi (thinkbook section 4).

`main/idf_component.yml` finds the component in this repository with `override_path`, so a local build needs no registry.

## Build

Build from the repository root:

```bash
idf.py -C components/bolis/examples/bench set-target esp32s3
idf.py -C components/bolis/examples/bench build
```

The first release supports the ESP32-S3 (`docs/adr/2027-01-01-the-supported-chips-of-the-first-release.md`). The build needs ESP-IDF v5.5 or later.

## Show the state on an LED

On the ESP32-S3, the example shows the state of the node on an addressable LED on GPIO48 (`sdkconfig.defaults.esp32s3`). On every other chip, it configures no LED. The README of the component holds the legend of the blink patterns.

The LED of an ESP32-S3 board can sit on another pin, such as GPIO38 on ESP32-S3-DevKitC v1.1. The LED of such a board stays dark, and the node still drives GPIO48. To select another LED or none, open the `Bolis` menu and set the type and the GPIO number.

```bash
idf.py -C components/bolis/examples/bench menuconfig
```

## Flash and monitor

```bash
idf.py -C components/bolis/examples/bench -p <port> flash monitor
```

The node logs that the radio is ready, then waits. The control protocol and the sweep arrive in a later change.
