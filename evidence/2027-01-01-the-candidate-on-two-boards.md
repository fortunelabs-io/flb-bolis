# The release candidate on two boards

This file holds the bench test of the release candidate `v1.0.0-rc.2` on two ESP32-S3 boards. [`2027-01-01-the-supported-chips-of-the-first-release.md`](../docs/adr/2027-01-01-the-supported-chips-of-the-first-release.md) states the test that a chip must pass, and [`2027-01-01-the-candidate-of-a-release.md`](../docs/adr/2027-01-01-the-candidate-of-a-release.md) states what a candidate is.

**The verdict.** The ESP32-S3 passes. The wheel of the candidate was installed in a new virtual environment, outside a checkout. `bolis flash` wrote the image to both boards, and both nodes confirmed the ELF SHA-256 of the manifest. `bolis run` then completed the default plan with exit status 0 and 108 of 108 valid cells `[measured]`.

The session tests the candidate and not the link. It holds no verification pair, so no loss figure of this file is a reproduced result.

## Provenance

| Field | Value |
|---|---|
| Session date | 2027-01-01 |
| Repository commit | `cecda58e73906e53602137038c88609c978c2a5f`, which the tag `v1.0.0-rc.2` names. It built the firmware and the host package |
| Toolchain | ESP-IDF v5.5.7, `xtensa-esp-elf-gcc` 14.4.0, esp-14.4.0_20261030, in the container `espressif/idf:v5.5.7` |
| Build | The [CI run of the tag](https://github.com/fortunelabs-io/flb-bolis/actions/runs/53083630540) |
| Host runtime | CPython 3.14.10 on Linux, Bolis host package 1.0.0, esptool 5.7.0, pyserial 3.5, jsonschema 4.26.0, rich 15.0.0 |
| Board revision | ESP32-S3, chip revision 2 on both nodes `[measured]` |
| Firmware | Path `prebuilt`, ELF SHA-256 `a739338deaa86b36bd715b6d8c5c70d442442b98f16c8dde644925e21e3ccc10`, Bolis version 1.0.0, Bluetooth controller disabled, on both nodes `[measured]` |
| Radio | ESP-NOW version 2, payload limit 1470 bytes, country code `01`, on both nodes `[measured]` |
| Geometry | 20 cm apart `[declared]`, flat on the desk `[declared]`, PCB antenna `[declared]`, no enclosure `[declared]`, a packed desk with a clear line of sight between the two nodes `[declared]` |
| Control-line transport | USB-UART bridge, CH340, UART0 at 115200 baud `[configured]` |

### The files of the candidate

The five files came from the draft release of the tag. The SHA-256 of each file equals the value that `SHA256SUMS` of the draft states:

| File | SHA-256 |
|---|---|
| `bolis-1.0.0-py3-none-any.whl` | `676489adeec6e8402088f9ec793a411262e617cd5e5f231df34494cff5fea85f` |
| `bolis-esp32s3.bin` | `7ba31e4f996992132ae2acf5b5a14bee92080a90413acaa5fb4af5660664ad54` |
| `bolis-esp32s3-notices.txt` | `8634a99368050d6a104a654fb7e1869b78db6e9a4ba3dfacbcdb37b67010f59d` |
| `manifest.json` | `6f3f9c2f479736acffac7b0058e0a44a528d9e8bb6d6e431188a3ec29c22b1b5` |

`SHA256SUMS` does not list itself. The image, the notices, and the manifest inside the wheel equal the files of the draft byte for byte.

## Configuration

| Value | Setting |
|---|---|
| Run ID | 96570550 `[configured]` |
| Verification pair run ID | None |
| Plan | The default plan, 108 cells `[configured]` |
| Mode | Broadcast |
| Plan seed | 4264193428 `[configured]` |
| Baseline | Channel 1, power set value 44, and payload 128 bytes `[configured]`, from the fallback |
| Frames per cell | 2000 `[configured]` |
| Payload list | 14, 250, 251, 1469, 1470, 1471, 2940, and 2941 bytes `[configured]` |
| PHY rate | 1 Mbps `[configured]` |
| Power save | None |

The sender was on `/dev/ttyUSB0`, and the receiver was on `/dev/ttyUSB1`. The session used these commands, in a directory outside the repository:

```text
python3 -m venv .venv
. .venv/bin/activate
pip install draft/bolis-1.0.0-py3-none-any.whl
bolis --version
bolis flash /dev/ttyUSB0 /dev/ttyUSB1
bolis run /dev/ttyUSB0 /dev/ttyUSB1 --distance "20 cm" --orientation "flat on the desk" --antenna "PCB antenna" --enclosure "none" --surroundings "a packed desk, with a clear line of sight between the two nodes"
```

`draft/` is the directory that held the files of the candidate.

## Observations

### The installation

The virtual environment was new and had no access to the packages of the system. `pip` recorded the SHA-256 of the wheel that it installed, and this value equals the one in the table above. `bolis --version` stated `bolis 1.0.0`. Each of the 21 compared files of the installed package equals its copy in the wheel. The comparison left out `RECORD`, because `pip` writes that file again.

`pip` took the dependencies from PyPI. The candidate does not fix their versions, so a later installation can use others.

### The flash

`bolis flash` ended with exit status 0 `[measured]`. After each write, the command reads the `hello` reply of the node and refuses the node if its ELF SHA-256 differs from the manifest. It refused no node:

```text
sender on /dev/ttyUSB0: esp32s3 revision 2 [measured], ESP-IDF v5.5.7 [measured], ESP-NOW version 2 [measured], payload limit 1470 bytes [measured], Bolis 1.0.0 [measured], prebuilt firmware, Bluetooth controller disabled.
receiver on /dev/ttyUSB1: esp32s3 revision 2 [measured], ESP-IDF v5.5.7 [measured], ESP-NOW version 2 [measured], payload limit 1470 bytes [measured], Bolis 1.0.0 [measured], prebuilt firmware, Bluetooth controller disabled.
Both nodes run the image that this package carries.
```

### The run

`bolis run` ended with exit status 0 `[measured]`. The sweep took 813 s `[measured]`, from 05:49:56 to 06:03:29 UTC. The record states `complete` and holds 108 entries for 108 cells. Every entry is valid, so no pass ran again `[measured]`.

| Counter, over all cells | Value |
|---|---|
| Packets sent | 215994 `[measured]` |
| Packets received | 215286 `[measured]` |
| Packets lost, which are the packets sent minus the packets received | 708 `[derived]` |
| Duplicates, foreign packets, corrupt packets, and dropped packets | 0 each `[measured]` |
| Rejected control lines and `ESP_ERR_ESPNOW_NO_MEM` events | 0 each `[measured]` |

In every cell, the channel, the payload size, and the power set value that the receiver read back equal the requested ones `[measured]`.

### The record and the report

The record passes the schema that the wheel carries. It states the firmware path `prebuilt`, the Bolis version 1.0.0, and the ELF SHA-256 of the manifest. The SHA-256 of the record is `dfedc7c42d62180c284a512ebfbf947e0cad5d7d67b4de6d94e258cd6366c891`.

The report opened in Chrome 159 without a window, and the page showed its text and its three charts. It states the same firmware path and the same ELF SHA-256 as the record. The page refers to no address on a network. Neither file holds a MAC address.

### The result of the run

The terminal and the report name one variable:

```text
Success: the sweep finished in 13 min 33 s. 108 of 108 cells are valid.

Result: transmit power changed the loss.
  Loss at 2 dBm (set 8)    0.85% to 4.85% [derived]
  Loss at 14 dBm (set 56)  0% to 0% [derived]
  Baseline loss interval   0% to 0.1% [derived]
  Drift band               0.1% [derived]
```

The three visits of each power set value follow. The baseline holds the set value 44, so the sweep does not visit it as a condition of its own.

| Power set value `[configured]` | First-attempt loss `[derived]` | Mean RSSI `[measured]` |
|---|---|---|
| 8 | 0.0330, 0.0485, and 0.0085 | -55.0, -55.1, and -55.2 dBm |
| 20 | 0.0075, 0.0425, and 0.0405 | -51.1, -52.1, and -52.7 dBm |
| 28 | 0, 0.0195, and 0.0220 | -50.2, -50.9, and -50.7 dBm |
| 34 | 0.0070, 0.0050, and 0 | -49.2, -49.0, and -48.6 dBm |
| 52 | 0.0005, 0, and 0 | -45.7, -46.0, and -46.4 dBm |
| 56 | 0, 0, and 0 | -45.2, -44.2, and -45.2 dBm |
| 60 | 0, 0, and 0 | -43.9, -43.5, and -44.3 dBm |
| 66 | 0, 0, and 0 | -42.1, -42.0, and -42.6 dBm |
| 72 | 0, 0, and 0 | -40.4, -40.0, and -40.9 dBm |
| 80 | 0, 0, and 0 | -36.5, -38.4, and -37.4 dBm |

### What the session does not show

- One run named transmit power, and no second run tested that result.
- The session used one bench, two boards of one chip, and one operating system, which is Linux. No ESP32 took part.
- This is the first bench run of an image that ESP-IDF v5.5.7 built. The session did not run an image of v5.5.4 beside it, so it does not show whether the version changes a loss.
- The two runs of the last verification pair declared the same geometry and named no variable ([`2026-12-25-the-second-run-of-the-new-pair.md`](./2026-12-25-the-second-run-of-the-new-pair.md)). This file names no cause for the difference.
- The test holds for the files with the SHA-256 values above. If the firmware or the host package changes, a new candidate takes the whole test again.

## Labels

- `[measured]` marks a number that a node counted or read, or that the host timed or observed during the session.
- `[configured]` marks a number that the session set.
- `[derived]` marks a number that Bolis or this file computes from other numbers. The run record holds the counters behind each loss.
- `[declared]` marks a value of the geometry that Bolis did not check.

## Answers

| Question | Answer | The change it triggers |
|---|---|---|
| Whether the wheel of the candidate installs in a new environment outside a checkout | Yes | None |
| Whether `bolis flash` writes the image to two boards, and both nodes confirm the ELF SHA-256 of the manifest | Yes, exit status 0 | None |
| Whether `bolis run` completes the default plan with valid cells alone | Yes, exit status 0 and 108 of 108 cells | None |
| Whether the record and the report state the prebuilt path and the ELF SHA-256 of the manifest | Yes | None |
| Whether the manifest names only chips that passed this test | Yes, it names the ESP32-S3 alone | None |
