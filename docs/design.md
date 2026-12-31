# Bolis design

This file states the current design of Bolis in one place. A session on this repository starts from this file and from the operational state that sits beside the repository.

## How to read this file

Every statement here comes from a source, and the link beside it names that source. This file settles nothing new. A reader who wants the reasoning behind a choice reads the record that the link names, because a record states the alternatives that lost and this file states only the choice that won.

**Precedence.** Three sources describe the design, and they carry different dates.

1. An accepted decision record in [`docs/adr/`](./adr/) governs. The records post-date both documents below, and each one names the sections of those documents that change in their next version.
2. The Bolis v0 specification, v0.4, governs over the thinkbook. The thinkbook states that rule in its own opening ([thinkbook opening](./fortunelabs_bolis_thinkbook.md)).
3. The Bolis thinkbook, v0.2, holds the theory and the high-level design.

**Labels.** No number in this file carries `[measured]`, because this file states the choices of the design rather than the observations of a run. The specification states that rule for itself ([specification opening](./fortunelabs_bolis_spec.md)), and the thinkbook states it for Part 2 ([thinkbook opening](./fortunelabs_bolis_thinkbook.md)). The first bench session ran on 2026-12-04, and [`evidence/2026-12-04-the-first-bench-session.md`](../evidence/2026-12-04-the-first-bench-session.md) holds every number that it measured.

A value below carries `[proposal]` when the record that fixed it marked it so and no run has exercised it yet. A value that the first session measured carries no label, because [`2026-12-04-the-bench-values-of-the-first-session.md`](./adr/2026-12-04-the-bench-values-of-the-first-session.md) settled it. A value with no label is therefore a settled choice, whether a record fixed it alone or a record and a session together.

**New detailed design.** A detailed design choice goes into this file. A choice that is hard to reverse, that rests on non-obvious reasoning, or that touches a reused asset goes into a new record first. [`docs/adr/README.md`](./adr/README.md) states that split.

## 1. What Bolis is

Bolis is a bench tool for ESP-NOW. It consists of firmware for two ESP32 nodes and a host CLI. It runs an automatic sweep on the ESP-NOW link between the two nodes and writes one report that shows which variable moves frame loss near the configuration of the user ([specification section 3](./fortunelabs_bolis_spec.md#3-one-sentence)).

The product exists for discovery first, for measured data second, and for money only if it comes ([specification section 1](./fortunelabs_bolis_spec.md#1-goal)).

The C function prefix is `bol_`, the host package is `bolis`, and the component is `fortunelabs-io/bolis` ([specification section 2](./fortunelabs_bolis_spec.md#2-name-and-identifiers)).

## 2. Scope of v0

In scope: ESP-NOW between two ESP32 nodes on one bench, both connected to one host by USB; prebuilt firmware per supported chip; a component for source builds; three sweep variables, which are channel, payload size, and transmit power; a sweep that changes one variable at a time; broadcast first-attempt loss in every run; a PHY rate fixed at 1 Mbps; power save off on both nodes; a host CLI that writes one run record per run; a static HTML report; and an origin label on every number ([specification section 4](./fortunelabs_bolis_spec.md#4-scope)).

Out of scope: energy measurement, integration into Arduino projects, WiFi links, LoRa links, a run setting for the PHY rate, a test of interactions between the sweep variables, field installation, a dashboard, and automatic diagnosis ([specification section 4](./fortunelabs_bolis_spec.md#4-scope)).

**Claim limit.** A report states how one configuration behaves under controlled conditions. Every report states three limits: its results apply to 1 Mbps, its conclusions hold at its baseline, and its sweep does not test interactions ([specification section 4](./fortunelabs_bolis_spec.md#4-scope)).

## 3. System shape

Bolis has two planes. The data plane is the ESP-NOW link under test. The control plane is a USB serial line from the host to each node. The control plane never uses the radio, so a failing channel cannot break the coordination of a channel change ([thinkbook section 6](./fortunelabs_bolis_thinkbook.md#6-system-overview)).

| Part | Runs on | Job |
|---|---|---|
| Bolis firmware | Both nodes | Takes a role from the host, applies each cell, sends or receives frames, counts, and reports |
| `bolis` host CLI, Python | The host | Flashes the nodes, orchestrates the sweep, writes the run record, and builds the report |
| `bol_` component | Source builds | Holds the firmware logic |
| Run record | A JSON file | Holds the conditions, the counters, and a label for every number |
| Report | A static HTML file | Shows the charts, the paragraph, the limits, and the label legend |

[thinkbook section 6](./fortunelabs_bolis_thinkbook.md#6-system-overview) states the parts.

Both nodes run the same firmware image, and the host assigns the sender role and the receiver role at run time ([`2026-10-01-radio-ownership-and-prebuilt-firmware.md`](./adr/2026-10-01-radio-ownership-and-prebuilt-firmware.md)).

The host sends nothing off the machine of the user ([specification section 7](./fortunelabs_bolis_spec.md#7-data-handling)).

## 4. The user flow

1. Install the host package with `pip install bolis`.
2. Connect two ESP32 boards to the host by USB.
3. Flash both boards with `bolis flash <port> <port>`.
4. Run the sweep with `bolis run <port> <port> --channel <c> --power <set value> --payload <bytes>`. The first port takes the sender role. `--mode unicast` adds the unicast pass.
5. Receive one report file beside the run record.

[specification section 5](./fortunelabs_bolis_spec.md#5-user-flow) states the flow, and [thinkbook section 6](./fortunelabs_bolis_thinkbook.md#6-system-overview) maps it to the design.

A user who needs a specific ESP-IDF version or sdkconfig replaces step 3 with a source build of the example project `components/bolis/examples/bench`, created with `idf.py create-project-from-example "fortunelabs-io/bolis:bench"` on ESP-IDF v5.5 or later ([thinkbook section 6](./fortunelabs_bolis_thinkbook.md#6-system-overview)).

`bolis run` also accepts `--print-plan`, which resolves the baseline, builds the plan, prints it, and returns 0. The command generates the shuffle seed and prints it, and it accepts no seed option ([`2026-11-10-run-plan-resolution.md`](./adr/2026-11-10-run-plan-resolution.md)). No option selects the packet payload limit or another plan ([`2026-12-28-the-options-that-leave-the-run-command.md`](./adr/2026-12-28-the-options-that-leave-the-run-command.md)).

`--out` names the directory that the host writes into, and the working directory applies when the user gives no `--out` ([`2026-11-12-run-record-format.md`](./adr/2026-11-12-run-record-format.md)).

`--run-id` states the run ID of the run, and `--pair` states the run ID of the other run of a verification pair. Each one takes an unsigned integer of 32 bits. A run that states no `--run-id` draws one, and a run that states no `--pair` writes `null` into `verification_pair_run_id`. The host refuses a stated run ID that a record of the output directory already names, a value outside 0 to 4294967295 in either option, and a `--pair` equal to the run ID of the same run ([`2026-12-04-the-stated-run-id-and-the-pair-link.md`](./adr/2026-12-04-the-stated-run-id-and-the-pair-link.md)).

**The start.** `bolis` without a command prints what Bolis does and the steps of a first run, and it exits with status 0. On a terminal, a logo stands above that text. `bolis run` and `bolis flash` without two ports list the USB serial ports of the machine and print a command to copy, and they exit with status 2. The list holds no port without a USB identity. It states no serial number, because the serial number of a native USB port can hold a MAC address. The scan opens no port.

**An error.** An error states four parts in one order: what failed, what Bolis did with the data, what the user can do, and the text of the system. An error that leaves a part empty omits it. An error about a port that did not open also lists the USB serial ports. A wrong or missing argument draws one line and the command that prints the help, and no list of options. `bolis pair` states its errors in one line. If the host loses a serial port during a sweep, the run stops as section 7 states, and the finished cells stay.

**The display of a run.** `bolis run` states the run before its first cell: both nodes, the baseline, the plan, the expected duration, and the output directory. It warns there about an empty geometry. During the sweep, the display has one of three forms.

| Form | Applies | Output during the sweep |
|---|---|---|
| Live | On a terminal | Two lines that redraw. The live line states the cell, the percentage, the condition, the elapsed time, and the time left. The progress bar below it shows the same percentage |
| Plain | With `--plain`, on a stream that is not a terminal, or when `TERM` is `dumb` | One complete line per cell, with no control character |
| Quiet | With `--quiet` | Nothing. The command prints the result and the errors alone |

The display goes to stderr, and the result goes to stdout. A retried pass, an invalid cell, and a cell with 0 received packets each leave one line that stays. The line states what happened and what Bolis does next, and it names no cause. The display states no loss by condition, because a user who sees loss during a sweep can stop a run whose result looks bad, and this biases the runs that remain.

The percentage and the time left follow the expected duration of each cell. That duration is the airtime of section 6 and a fixed time of 1.8 s per pass `[proposal]`. The time left also follows the measured pace of the run. If the sender writes nothing for 2 s `[proposal]`, the live line states that the host waits for it. The liveness timeout of section 5.2 still decides the pass.

The progress bar has 30 positions `[proposal]` and rounds down, so it is full only at 100%. It has its own line, because the live line takes up to 80 columns. A terminal that is too narrow for the bar shows no bar. The live line states the percentage at every width that holds the bar, so the bar is never the only place that states the progress. Both lines disappear when the sweep ends or stops.

Color repeats what the text states, and a reader who sees no color loses nothing. The live form uses these colors:

| Part | Color |
|---|---|
| The percentage and the finished part of the bar | Green. Yellow after a line that stays asks for attention |
| The live line while the host waits for the sender | Yellow |
| The condition under test | Cyan |
| The line of a retried pass, and of a cell with 0 received packets | Yellow |
| The line of an invalid cell | Red |

The end of a run has one colored line. `Success` is green, `Failed` is red, and a stop by the user is yellow. The first line of an error is red. The two streams decide separately: each one has color only when it is a terminal. `NO_COLOR`, `--plain`, and a `TERM` of `dumb` turn the color off. The answer to a wrong or missing argument has no color, because the host has not read `--plain` at that point.

The orchestrator reports the events of a run to an observer, and the display is that observer. It sends no command to a node. If an event raises inside the display, the display turns off and the sweep continues. `rich` draws the live line and the bar. The host package names it as a direct dependency, and `esptool` already installs it.

**The end of a run.** The first line states `Success` or `Failed`. A run fails when an error stops it, when no condition of any pass holds enough valid visits for a result, or when it is a run without received packets. A run that the user stops is neither. A complete run then states the duration of the sweep, the count of valid cells, the result of each pass, the path of the report, the path of the run record, and the next step. The result names each variable that changed the loss, and it states the baseline loss interval and the drift band. `pass_result` of the report builder computes the result, and the report calls the same function, so the terminal and the report of one run cannot disagree. The terminal states loss in percent with the label `[derived]`, and the run record keeps the ratio.

**A run without received packets.** A run is a run without received packets when it holds at least one valid pass and `packets_received` is 0 in every valid pass, broadcast and unicast together. The end of such a run states `Failed`, and the result of each pass states that the receiver counted no packet as received. It does not state that no packet arrived, because `foreign_packets`, `corrupt_packets`, and `dropped_packets` count packets that did. The terminal states the sum of each of these counters that is above 0, over the valid passes. The next step tells the user to check the antenna of each board and the distance between the boards, and then to start the run again. It names no cause and offers no verification pair. If one valid pass counted 1 packet or more, this rule does not apply, so a run with a single received packet can still state `Success` ([`2026-12-29-a-run-without-received-packets.md`](./adr/2026-12-29-a-run-without-received-packets.md)).

**An interruption.** The first Ctrl-C of a sweep takes effect at once. The host drops the attempt that it cut, writes the run record and the report with the status `stopped`, and states how many cells are saved. A cell that did not finish adds no entry, except for each attempt of it that ended before the interruption (section 7). If no cell finished, the host writes no file and states that. A sender runs no other command during a pass, and 2000 packets of 1470 bytes hold about 25 s of airtime `[derived]`. The host therefore waits, after both files stand, until the sender ends the pass. The next run can then start. A second Ctrl-C ends that wait, and it loses no file. The host holds a Ctrl-C that arrives while it writes the two files, and acts on it after the write. It sends no command to a node because of an interruption.

`bolis run` exits with status 0 for a complete run, which includes a run without received packets, with status 1 when an error stopped it, with status 2 when an argument is wrong or missing, and with status 130 when Ctrl-C ended it. The statuses 2 and 130 apply to every command of the host.

`bolis pair <record> <record>` reads the run records of the two runs of a verification pair and prints the verdict that section 9 defines. It opens no port and writes no file. It exits with status 0 for a pair that passes, with status 3 for a pair that does not pass, and with status 1 when the two records have no verdict.

## 5. The firmware

### 5.1 Radio ownership and the start contract

The public API is one function ([thinkbook section 7](./fortunelabs_bolis_thinkbook.md#7-firmware-component-and-control-protocol)):

```c
esp_err_t bol_start(void);
```

Bolis firmware owns the radio during a run. `bol_start` first calls `esp_wifi_get_mode`. If that call returns anything other than `ESP_ERR_WIFI_NOT_INIT`, WiFi is already initialized, and `bol_start` returns `ESP_ERR_INVALID_STATE` without changing the radio. Otherwise it initializes WiFi in station mode, disables power save, sets the country code, initializes ESP-NOW, registers the callbacks, and starts a control task on the console ([`2026-10-01-radio-ownership-and-prebuilt-firmware.md`](./adr/2026-10-01-radio-ownership-and-prebuilt-firmware.md), [thinkbook section 7](./fortunelabs_bolis_thinkbook.md#7-firmware-component-and-control-protocol)).

The component sets 1 Mbps for every peer it adds ([`2026-10-01-phy-rate-fixed-at-1-mbps.md`](./adr/2026-10-01-phy-rate-fixed-at-1-mbps.md)).

The role is not an argument of the start function. The host sends it through the control protocol ([`2026-10-01-radio-ownership-and-prebuilt-firmware.md`](./adr/2026-10-01-radio-ownership-and-prebuilt-firmware.md)).

The prebuilt image builds with the Bluetooth controller disabled and with a Kconfig option that marks the image as prebuilt. A source build leaves that option off, so the `hello` reply states the firmware path ([thinkbook section 7](./fortunelabs_bolis_thinkbook.md#7-firmware-component-and-control-protocol)).

The minimum ESP-IDF version is v5.5. The component uses one send callback signature and takes the v2.0 payload limit from `ESP_NOW_MAX_DATA_LEN_V2` at compile time ([`2026-10-01-esp-idf-v5-5-minimum.md`](./adr/2026-10-01-esp-idf-v5-5-minimum.md)).

A dependency on a component that ESP-IDF ships needs no decision record, and the pull request body names it and states why. A dependency on any other component stops the change and needs a record ([`2026-10-01-scope-the-dependency-rule.md`](./adr/2026-10-01-scope-the-dependency-rule.md)).

### 5.2 The control plane

**The envelope.** Every control line carries the prefix `@bol `, one JSON object, and a newline, in both directions. A reader ignores every other line, so the application log and the control plane share one serial line. A host line carries `cmd`, and a node line carries `reply`. Both carry `seq`, which the host raises for each command and the node copies into its reply. Both carry `proto`. A node reply carries `ok`, and a failed reply carries `err`, which holds the name of the ESP-IDF error code. A control line holds at most 512 bytes, including the prefix and the newline, and a node rejects a longer line and counts it. Key names use `snake_case`, and a key that names a quantity ends with its unit ([`2026-10-01-control-line-wire-format.md`](./adr/2026-10-01-control-line-wire-format.md)).

A node attaches no origin label to a value. The host attaches the label when it writes the run record ([`2026-10-01-control-line-wire-format.md`](./adr/2026-10-01-control-line-wire-format.md)).

**The contract version.** `proto` is 2. Version 2 has not shipped, so every key below reaches a node inside it. A key added after version 2 ships costs version 3 ([`2026-11-11-control-line-command-fields.md`](./adr/2026-11-11-control-line-command-fields.md), [`2026-11-12-frame-header-encoding.md`](./adr/2026-11-12-frame-header-encoding.md)).

The current contract is the command fields record plus four amendments. A reader of the contract reads all five ([`2026-11-16-the-arm-and-finish-of-a-receiver-pass.md`](./adr/2026-11-16-the-arm-and-finish-of-a-receiver-pass.md)).

| Command | Sent to | Keys | Reply keys |
|---|---|---|---|
| `hello` | Both nodes | None beyond the envelope | `chip`, `chip_revision`, `idf_version`, `espnow_version`, `payload_limit_bytes`, `bolis_version`, `firmware_path`, `elf_sha256`, `bluetooth_controller`, and `country_code` |
| `role` | Both nodes | `role`, `run_id`, and `peer_mac` when `role` holds `sender` | `role` and `mac` |
| `cell` | Both nodes | `cell_id`, `channel`, `power_set_value`, `payload_bytes`, `pass`, and `frames` | `cell_id`, `channel`, `payload_bytes`, and `power_set_value_read_back` |
| `go` | The sender | `cell_id`, `pass`, and `frames` | `cell_id`, `done`, and `frames_sent` |
| `stats` | Both nodes | `cell_id` and `pass` | `cell_id`, `pass`, `rejected_lines`, and the counters of the node that answered |

The nine original `hello` fields come from [`2026-10-01-control-line-wire-format.md`](./adr/2026-10-01-control-line-wire-format.md). `country_code` is the tenth field, read with `esp_wifi_get_country_code` after the radio starts, so the reply states the code that the radio holds rather than the macro that configured it ([`2026-11-16-the-country-code-in-the-hello-reply.md`](./adr/2026-11-16-the-country-code-in-the-hello-reply.md)). The widest `hello` reply measures 365 bytes against the 512-byte limit ([`2026-11-16-the-country-code-in-the-hello-reply.md`](./adr/2026-11-16-the-country-code-in-the-hello-reply.md)).

`elf_sha256` holds 64 lowercase hexadecimal characters, encoded from the 32 bytes of the application description. It does not use the ESP-IDF text helper, because that helper truncates to a configured length ([`2026-10-01-control-line-wire-format.md`](./adr/2026-10-01-control-line-wire-format.md)).

The keys of `role`, `cell`, `go`, and `stats` come from [`2026-11-11-control-line-command-fields.md`](./adr/2026-11-11-control-line-command-fields.md). `run_id` reaches `role` through [`2026-11-12-frame-header-encoding.md`](./adr/2026-11-12-frame-header-encoding.md). `pass` and `frames` reach `cell` through [`2026-11-16-the-arm-and-finish-of-a-receiver-pass.md`](./adr/2026-11-16-the-arm-and-finish-of-a-receiver-pass.md), and the host states the same `frames` on the `cell` and the `go` of one pass.

`cell_id` runs from 0 to 32767, and `pass` holds `broadcast` or `unicast` ([`2026-11-11-control-line-command-fields.md`](./adr/2026-11-11-control-line-command-fields.md)).

**The counters.** A sender reply carries `messages_sent`, `packets_sent`, `send_errors`, `callback_ok`, `callback_failed`, `no_mem_events`, and `send_to_callback_us_histogram`. A receiver reply carries `packets_received`, `duplicates`, `foreign_packets`, `messages_complete`, `messages_incomplete`, `corrupt_packets`, `loss_run_length_histogram`, `rssi_min_dbm`, `rssi_mean_dbm`, `rssi_max_dbm`, and `dropped_packets`. `send_errors` holds an array of objects, each carrying `err` and `count`. Each histogram holds 16 bins, from the lowest bin to the highest, and the last bin counts every value at or above its lower edge ([`2026-11-11-control-line-command-fields.md`](./adr/2026-11-11-control-line-command-fields.md), [`2026-11-13-the-receiving-loop-of-a-pass.md`](./adr/2026-11-13-the-receiving-loop-of-a-pass.md)).

At 16 bins, a sender reply measures 426 bytes and a receiver reply measures 458 bytes against the 512-byte limit. The receiver reply is the tighter of the two, and it leaves 54 bytes for a later field. A histogram wider than 16 bins needs a new record ([`2026-11-11-control-line-command-fields.md`](./adr/2026-11-11-control-line-command-fields.md)).

**The exchange of one cell.** The host sets the receiver first, so the receiver listens on the new channel before the first frame leaves the sender. A settle time after `done` catches late frames before the receiver reports. In a unicast run, the host repeats `go` and `stats` with the unicast pass before it moves to the next cell ([thinkbook section 7](./fortunelabs_bolis_thinkbook.md#7-firmware-component-and-control-protocol)). The host sends `role` to the receiver before the sender, because the MAC address of the receiver reaches the sender as `peer_mac` ([`2026-11-11-control-line-command-fields.md`](./adr/2026-11-11-control-line-command-fields.md)).

The settle time between the last `go` reply and a `stats` command sits with the orchestrator and with no record ([`2026-11-12-serial-transport-reply-timeouts.md`](./adr/2026-11-12-serial-transport-reply-timeouts.md)).

**The port and the timeouts.** The transport owns the port, the read timeout, and the retry of one command. It opens the port at 115200 baud, with eight data bits, no parity, one stop bit, and no flow control. It reads whole lines and discards every line that does not start with the prefix. It refuses a port name that pyserial reads as a URL, so no command reaches a serial server over a network ([`2026-11-12-serial-transport-reply-timeouts.md`](./adr/2026-11-12-serial-transport-reply-timeouts.md)).

A sender writes a `go` reply at an interval during a pass, and not at the end alone. A reply during a pass carries `done` set to false and `frames_sent` set to the number of frames whose send callback has returned. The reply at the end carries `done` set to true. Every reply of one pass carries the `seq` of its `go` command. A sender writes a progress reply when 1000 ms have passed since its last line of that pass, between two frames and never between a send and its callback ([`2026-11-12-serial-transport-reply-timeouts.md`](./adr/2026-11-12-serial-transport-reply-timeouts.md)).

Every command other than `go` carries the short timeout, which is 2 s. `go` carries a liveness timeout, which is 3 s, and the host restarts it on every line that the node writes for the pass, so the timeout measures silence rather than the duration of a pass ([`2026-11-12-serial-transport-reply-timeouts.md`](./adr/2026-11-12-serial-transport-reply-timeouts.md)). The first session measured the widest command-to-reply time at 43.82 ms, and it measured the progress interval at 1.001 s on the mean, so the liveness timeout absorbs one lost progress line and not two ([`2026-12-04-the-bench-values-of-the-first-session.md`](./adr/2026-12-04-the-bench-values-of-the-first-session.md)).

The host refuses a node whose `proto` differs from its own, and it refuses a pair of nodes whose `hello` replies differ in firmware ([`2026-10-01-control-line-wire-format.md`](./adr/2026-10-01-control-line-wire-format.md)).

**MAC addresses.** A MAC address crosses the control line in the `role` command and the `role` reply only. No side writes a MAC address to a log, a run record, or a report ([`2026-10-01-control-line-wire-format.md`](./adr/2026-10-01-control-line-wire-format.md), [`2026-11-11-control-line-command-fields.md`](./adr/2026-11-11-control-line-command-fields.md)). The host holds MAC addresses only in memory ([specification section 7](./fortunelabs_bolis_spec.md#7-data-handling)).

### 5.3 The frame

Each ESP-NOW packet starts with a 14-byte header, so the smallest swept payload is 14 bytes ([thinkbook section 7](./fortunelabs_bolis_thinkbook.md#7-firmware-component-and-control-protocol)).

| Field | Size | Purpose |
|---|---|---|
| Magic | 2 bytes | Marks a Bolis packet |
| Run ID | 4 bytes | Rejects packets from another run |
| Cell ID and pass | 2 bytes | The low 15 bits name the cell, and the top bit names the pass |
| Message ID | 4 bytes | Orders messages and exposes gaps |
| Fragment index and count | 2 bytes | Rebuilds messages |
| Fill | The rest of the frame | A pattern derived from the header, to detect truncation and corruption |

[`2026-11-12-frame-header-encoding.md`](./adr/2026-11-12-frame-header-encoding.md) fixes five encodings inside those widths.

- **Byte order.** Every multi-byte field is big-endian, with the most significant byte first, so a hex dump reads in field order.
- **Magic.** The magic holds `0x42` and then `0x4F` `[proposal]`, which reads as `BO` in a hex dump. The value avoids `0x0000` and `0xFFFF`, because erased memory and a stuck line produce those patterns.
- **Pass bit.** The pass bit is the most significant bit of the cell and pass field. It holds 0 for a broadcast pass and 1 for a unicast pass, so 0 names the pass that every run holds.
- **Fragment field.** The first byte holds the index, counting from 0, and the second byte holds the count.
- **Fill.** The fill holds every byte after the header, to the end of its frame. The byte at fill offset $i$ holds $f(i) = (s + i) \bmod 256$, where the frame seed is $s = (m + g) \bmod 256$, $m$ is the message ID, and $g$ is the fragment index. The fill detects a change to any fill byte of one frame. It follows the lowest byte of the message ID alone, so it does not detect a change to the three bytes above it. It does not tell one frame from another, and the header carries that job ([`2026-12-24-the-fill-and-the-length-of-a-received-packet.md`](./adr/2026-12-24-the-fill-and-the-length-of-a-received-packet.md)).

The header holds no version field, and its 14 bytes carry no spare byte. A run record therefore names the frame encoding of its run only through the ELF SHA-256 that the node reported ([`2026-11-12-frame-header-encoding.md`](./adr/2026-11-12-frame-header-encoding.md)).

A frame that fails the magic or the run ID counts in `foreign_packets`. A frame that fails the fill check, or whose length differs from the one that its header implies, counts in `corrupt_packets`. Section 5.5 states every check and its order ([`2026-11-12-frame-header-encoding.md`](./adr/2026-11-12-frame-header-encoding.md), [`2026-12-24-the-fill-and-the-length-of-a-received-packet.md`](./adr/2026-12-24-the-fill-and-the-length-of-a-received-packet.md)).

**The run ID.** The run ID is an unsigned 32-bit integer that the `role` command carries. The host draws it with `random.getrandbits(32)`, a sender stamps it into every frame, and a receiver rejects a frame whose run ID differs from the stored value. Before a run starts, the host compares the drawn value against the run IDs of the records in the directory it writes to, and it draws again on a match. A random draw of 32 bits reaches an even chance of a repeat at about 77,000 records, so a corpus large enough meets a repeat, and a corpus resolves a repeat when a shared record enters it. The draw is random rather than derived from the hardware, because a record carries no device identifier that the user did not add ([`2026-11-12-frame-header-encoding.md`](./adr/2026-11-12-frame-header-encoding.md), [specification section 7](./fortunelabs_bolis_spec.md#7-data-handling)).

**The mapping of a message to its frames.** A message of $p$ bytes maps to $n(p)$ frames, and those frames divide $p$ as evenly as they can. Let $n$ be $n(p)$, let $b$ be $\lfloor p / n \rfloor$, and let $r$ be $p \bmod n$. The first $r$ frames hold $b + 1$ bytes each, and the remaining $n - r$ frames hold $b$ bytes each. Each count holds the whole frame, which is the 14-byte header and the fill after it. The sender puts the frames of one message on the air in fragment index order, starting at index 0, and `fragment_count` holds $n$ ([`2026-11-16-the-mapping-of-a-message-to-its-frames.md`](./adr/2026-11-16-the-mapping-of-a-message-to-its-frames.md)).

| $p$ | $L$ | $n(p)$ | The frames |
|---|---|---|---|
| 14 | 1470 | 1 | 14 |
| 1470 | 1470 | 1 | 1470 |
| 1471 | 1470 | 2 | 736, 735 |
| 2941 | 1470 | 3 | 981, 980, 980 |
| 251 | 250 | 2 | 126, 125 |
| 501 | 250 | 3 | 167, 167, 167 |

Every frame of every payload of both lists holds its header, so the mapping states no padding rule and no minimum frame size. The bytes of one message on the air equal $p$ exactly. No frame of a fragmented cell sits at the limit, so the airtime that the thinkbook states for a full-size frame applies to an unfragmented cell only ([`2026-11-16-the-mapping-of-a-message-to-its-frames.md`](./adr/2026-11-16-the-mapping-of-a-message-to-its-frames.md)).

### 5.4 The sender

The sender sends the next packet after the callback of the previous packet returns, as the ESP-IDF guide recommends. It counts `esp_now_send` errors by code, and it bins the send-to-callback time into a histogram in memory, so the serial line carries only the histogram ([thinkbook section 7](./fortunelabs_bolis_thinkbook.md#7-firmware-component-and-control-protocol)).

**The frame budget.** `frames` counts packets on the air. A pass sends whole messages only. The sender sends the next message while the packets of that message fit inside the remaining budget, and it stops when they do not. `packets_sent` therefore reaches the budget exactly when $n(p)$ divides it, and falls short of it by fewer than $n(p)$ packets otherwise. A message cut short at the budget would reach the receiver with a missing fragment and would state a loss that the link did not cause ([`2026-11-13-the-sending-loop-of-a-pass.md`](./adr/2026-11-13-the-sending-loop-of-a-pass.md)).

`messages_sent` is `packets_sent` divided by $n(p)$, with no remainder ([`2026-11-13-the-sending-loop-of-a-pass.md`](./adr/2026-11-13-the-sending-loop-of-a-pass.md)).

**The send-to-callback histogram.** The bins hold microseconds on a doubling scale. Bin 0 holds every value below 64 microseconds. Bin $k$, for $k$ from 1 to 14, holds every value from $64 \times 2^{k-1}$ up to $64 \times 2^{k}$, excluding the upper edge. Bin 15 holds every value at or above 1048576 microseconds. The scale places the swept payload list across the middle of the range: the airtime of a 14-byte frame falls in bin 4, a 250-byte frame in bin 6, and a 1470-byte frame in bin 8. A callback cannot return before the airtime of its frame, so those bins are the floor of each cell, and the bins above them hold the retry structure that a unicast pass adds ([`2026-11-13-the-sending-loop-of-a-pass.md`](./adr/2026-11-13-the-sending-loop-of-a-pass.md)).

**A failed send.** The sender counts every `esp_now_send` error by its code. On `ESP_ERR_ESPNOW_NO_MEM` it waits 10 milliseconds `[proposal]`, counts one event in `no_mem_events`, and sends that packet again, for at most 10 such attempts `[proposal]`. After the last attempt it counts the error under its code in `send_errors`, counts the packet as neither sent nor delivered, and moves to the next packet. A pass therefore ends at its budget rather than at its first failure ([`2026-11-13-the-sending-loop-of-a-pass.md`](./adr/2026-11-13-the-sending-loop-of-a-pass.md)).

**The long-run guard.** A public issue reports that ESP-NOW stops sending after about 78,000 broadcast frames on one ESP-IDF v5.x build. A broadcast run sends about 216,000 frames and a unicast run about 432,000, so the guard is required ([thinkbook section 8](./fortunelabs_bolis_thinkbook.md#8-sweep-design), [`2026-10-01-loss-metric-and-send-mode.md`](./adr/2026-10-01-loss-metric-and-send-mode.md), [`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](./adr/2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md)).

The sender runs the guard at the start of each pass, inside the `go` command and before the first frame. It re-initializes ESP-NOW, registers the send callback again, and adds the peers again with the 1 Mbps rate at the channel of the cell. Every pass therefore starts on a session that carries the frames of that pass alone. A failed call of the guard fails the `go` command with the code of the failing call, and the pass does not run. The receiver does not re-initialize, because the reported failure is a failure to send and a re-initialization drops the receive callback inside the pass that the arm of the receiver prepared. The sender counts `ESP_ERR_ESPNOW_NO_MEM` in `no_mem_events` ([`2026-12-01-the-long-run-guard-of-a-pass.md`](./adr/2026-12-01-the-long-run-guard-of-a-pass.md)).

### 5.5 The receiver

The receive callback runs in the WiFi task. It checks the fill of a packet, places the header, the length, the RSSI, and the result of that check in a queue, and returns. It checks the fill because it alone sees the bytes that arrived. A lower-priority task checks the header and the length, tracks sequence numbers per cell and pass, and updates the counters ([`2026-12-24-the-fill-and-the-length-of-a-received-packet.md`](./adr/2026-12-24-the-fill-and-the-length-of-a-received-packet.md), [thinkbook section 7](./fortunelabs_bolis_thinkbook.md#7-firmware-component-and-control-protocol)).

**The arm and the finish.** A receiver arms at `cell`. It holds the run from its `role` command, and it takes the cell, the pass, and the payload size from `cell`. It derives the packets of one message from the payload size and the payload limit. It finishes at `stats`, before it reads its counters, and it derives the positions of the pass from the frame budget that `cell` carried ([`2026-11-16-the-arm-and-finish-of-a-receiver-pass.md`](./adr/2026-11-16-the-arm-and-finish-of-a-receiver-pass.md)).

**The queue.** The queue between the callback and the task holds 32 entries. Each entry holds the frame header, the length, the RSSI, and the result of the fill check, and not the payload ([`2026-11-13-the-receiving-loop-of-a-pass.md`](./adr/2026-11-13-the-receiving-loop-of-a-pass.md), [`2026-12-24-the-fill-and-the-length-of-a-received-packet.md`](./adr/2026-12-24-the-fill-and-the-length-of-a-received-packet.md)).

**A packet that the node drops.** `dropped_packets` states the packets that reached the callback and that the node did not process. A dropped packet is not a loss of the link and not a corrupt frame. It states that the node did not keep up, so the report reads a cell with a count above zero as a cell that measured the node rather than the link ([`2026-11-13-the-receiving-loop-of-a-pass.md`](./adr/2026-11-13-the-receiving-loop-of-a-pass.md)).

**Sequence numbers.** The receiver derives the position of a packet inside its pass from the message ID and the fragment index of its header. It holds a window of the 64 most recent positions `[proposal]`. A packet whose position the window already marks counts in `duplicates`, and so does a packet below the floor of the window. The window bounds the memory of the receiver at 64 bits per pass ([`2026-11-13-the-receiving-loop-of-a-pass.md`](./adr/2026-11-13-the-receiving-loop-of-a-pass.md)).

**The checks of a packet.** The receive task counts each packet of an armed pass by the first check that it fails ([`2026-12-24-the-fill-and-the-length-of-a-received-packet.md`](./adr/2026-12-24-the-fill-and-the-length-of-a-received-packet.md), [`2026-12-04-the-fragment-index-of-a-received-packet.md`](./adr/2026-12-04-the-fragment-index-of-a-received-packet.md)):

| Check | Counter of a packet that fails |
|---|---|
| The packet holds a whole header, with the magic, the run, the cell, and the pass of the armed pass | `foreign_packets` |
| The fragment count equals the packets of one message, and the fragment index is below that count | `corrupt_packets` |
| The message ID is below the messages of the pass | `corrupt_packets` |
| The length equals the frame size of that fragment, from the mapping of section 5.3 | `corrupt_packets` |
| The fill is intact | `corrupt_packets` |

A packet that fails a check reaches no position, no histogram bin, no message, and no RSSI value. Both nodes take the geometry from one `cell` command, so a packet that matched the run, the cell, and the pass and that fails a later check is damaged. `corrupt_packets` does not state where the damage happened, and it does not count a frame that never reached the callback. A damaged message ID that keeps its lowest byte and stays below the messages of the pass still passes every check. A count of 0 in a record of an image from before these checks does not state an intact fill or an intact length ([`2026-12-24-the-fill-and-the-length-of-a-received-packet.md`](./adr/2026-12-24-the-fill-and-the-length-of-a-received-packet.md)).

**A message.** The receiver assembles one message at a time, because a pass sends whole messages in order. A message counts in `messages_complete` when every fragment of it arrives. It counts in `messages_incomplete` when a fragment of a later message arrives first, or when the pass ends with a fragment missing ([`2026-11-13-the-receiving-loop-of-a-pass.md`](./adr/2026-11-13-the-receiving-loop-of-a-pass.md)).

**The assembly.** The assembly holds one message index and the fragments of that message that arrived, so it needs no table and no heap. A packet that passed every check and that repeats no position states its message as its position divided by the packets of one message, which the receiver armed at `cell`. A packet of the message that the assembly holds raises the fragments of it. A packet of a later message closes the message that the assembly holds, counts every message between the two in `messages_incomplete`, and opens the later one. A packet of a message that already closed reaches no message, because the assembly holds one message at a time. A packet that repeats a position raises `duplicates` and no fragment, so a repeated fragment completes no message.

**The messages of a pass.** The finish closes the message that the assembly holds, and it counts every message that the pass sent and that the assembly never opened in `messages_incomplete`. The finish derives those messages from the positions of the pass and the packets of one message. `messages_complete` and `messages_incomplete` together therefore state the messages of the pass, and `message_loss` of section 7 reads `messages_complete` against the `messages_sent` of the sender.

**The run-length histogram.** Bin $k$, for $k$ from 0 to 14, holds a run of exactly $k + 1$ lost packets. Bin 15 holds every run of 16 packets or more. The scale is linear, because the mass of a healthy pass sits at the shortest runs and a fit of the burst model needs resolution there ([`2026-11-13-the-receiving-loop-of-a-pass.md`](./adr/2026-11-13-the-receiving-loop-of-a-pass.md), [thinkbook section 3](./fortunelabs_bolis_thinkbook.md#3-cost-and-loss-model)).

**RSSI.** `rssi_min_dbm`, `rssi_mean_dbm`, and `rssi_max_dbm` cover the packets that passed the header check, and the mean is their arithmetic mean. A pass that received no such packet states no RSSI ([`2026-11-13-the-receiving-loop-of-a-pass.md`](./adr/2026-11-13-the-receiving-loop-of-a-pass.md)).

### 5.6 The LED

A node shows its state on an LED, and a build without an LED drives no pin ([`2026-12-26-the-state-of-a-node-on-its-led.md`](./adr/2026-12-26-the-state-of-a-node-on-its-led.md)). The blink pattern carries the meaning, and an addressable LED repeats it in color. The times below carry `[proposal]`.

| State | Pattern | Color |
|---|---|---|
| Ready | 100 ms on, 1900 ms off | Green |
| Sender in a pass | 600 ms on, 600 ms off | Blue |
| Receiver in a pass | 600 ms on, 200 ms off, 100 ms on, 600 ms off | Yellow |
| Error | 100 ms on, 100 ms off | Red |

**The events.** The control task states an event, and the LED task derives the state from it. A sender is in a pass while `go` sends its frames. A receiver is in a pass from the arm at `cell` to the finish at `stats`. The pattern of a pass stays for 2 s after the pass, and an armed receiver leaves the LED after 60 s. A failed start is an error until the node restarts. A failed pass is an error until the next `cell` command that succeeds. A command that the node rejects is not an error.

**The task.** The LED task runs at priority 1, below the control task and the receive task. The sending loop and the receive callback never write to the LED.

**The drivers.** A plain LED uses `esp_driver_gpio`, and an addressable LED uses `esp_driver_rmt`. One file names the driver of the configured type, so the linker takes that driver alone. A build without an LED therefore holds no RMT driver, because ESP-IDF stops an application that links it beside the legacy RMT driver.

**The prebuilt images.** An image configures an LED only after a bench trial of its chip, and after a comparison of the loss and the send-to-callback time with the LED and without it. The comparison on the ESP32-S3 found no large effect ([`2026-12-26-the-comparison-of-the-led.md`](../evidence/2026-12-26-the-comparison-of-the-led.md)). The bench example therefore configures the addressable LED on GPIO48 for the ESP32-S3, in `sdkconfig.defaults.esp32s3`, and a source build of the example takes the same default. An image of another chip configures no LED.

## 6. The sweep

A cell is one condition, which is a channel, a transmit power, and a payload size. A cell runs one pass per mode: a broadcast pass in every run, and a unicast pass after it in a unicast run. Every pass sends $N$ frames at 1 Mbps ([thinkbook section 8](./fortunelabs_bolis_thinkbook.md#8-sweep-design), [`2026-10-01-loss-metric-and-send-mode.md`](./adr/2026-10-01-loss-metric-and-send-mode.md), [`2026-10-01-phy-rate-fixed-at-1-mbps.md`](./adr/2026-10-01-phy-rate-fixed-at-1-mbps.md)).

Every run follows the default plan, which changes one variable at a time around a baseline ([`2026-10-01-local-one-variable-sweep.md`](./adr/2026-10-01-local-one-variable-sweep.md), [`2026-12-28-the-options-that-leave-the-run-command.md`](./adr/2026-12-28-the-options-that-leave-the-run-command.md)).

| Variable | Points |
|---|---|
| Channel | Every channel the country setting allows. Under the code `01` this is 1 to 11 |
| Transmit power | The 11 set values 8, 20, 28, 34, 44, 52, 56, 60, 66, 72, and 80, which map to 2 to 20 dBm |
| Payload | 14, 250, 251, 1469, 1470, 1471, 2940, and 2941 bytes |

[thinkbook section 8](./fortunelabs_bolis_thinkbook.md#8-sweep-design) states the points, and [thinkbook section 4](./fortunelabs_bolis_thinkbook.md#4-variables-and-confounds) states the mechanism of each variable.

- **Payload list.** Every run uses the payload list of the v2.0 limit, $L = 1470$, because the firmware applies that limit in every pass. Bolis does not show the loss of a message that an application splits at 250 bytes. A stored record can state the v1.0 list, which is 14, 128, 249, 250, 251, 499, 500, and 501 bytes, and `bolis pair` reads it ([`2026-12-28-the-options-that-leave-the-run-command.md`](./adr/2026-12-28-the-options-that-leave-the-run-command.md)).
- **Baseline.** The baseline is the configuration of the user. Without a configuration, Bolis uses the fallback baseline, which is channel 1, power set value 44, and payload 128 bytes. A plan carries the fallback baseline only when the user gives no channel, no transmit power, and no payload size, so a baseline that names one or two values counts as a configuration. The run record states which baseline applied ([`2026-10-01-local-one-variable-sweep.md`](./adr/2026-10-01-local-one-variable-sweep.md), [`2026-11-10-run-plan-resolution.md`](./adr/2026-11-10-run-plan-resolution.md)).
- **Visits.** The default plan visits each swept condition three times, in three rounds. Each round holds every swept condition once. The second round lies between the first visit and the third visit of each condition, so a window of the run order reaches all three visits only when it is longer than one round ([`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](./adr/2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md)).
- **Order.** The host shuffles each round with one seeded generator and records the seed, so the seed reproduces the three orders and slow drift spreads across all variables ([thinkbook section 8](./fortunelabs_bolis_thinkbook.md#8-sweep-design), [`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](./adr/2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md)).
- **Drift.** The baseline cell repeats after every 5 cells ([`2026-10-01-local-one-variable-sweep.md`](./adr/2026-10-01-local-one-variable-sweep.md), [thinkbook section 8](./fortunelabs_bolis_thinkbook.md#8-sweep-design)).
- **Frames per cell.** $N = 2000$ per cell and pass. At 5% loss, 2000 frames give a 95% interval half-width under 1 percentage point if losses are independent. With zero losses in $N$ frames, the 95% upper bound is about $3/N$, so at $N = 2000$ zero losses bound the loss below 0.15% ([`2026-10-01-local-one-variable-sweep.md`](./adr/2026-10-01-local-one-variable-sweep.md), [thinkbook section 3](./fortunelabs_bolis_thinkbook.md#3-cost-and-loss-model)).
- **Duration.** The default plan has 108 cells per pass, which are 90 swept cells and 18 baseline repeats. A broadcast run sends about 216,000 frames and took 816 s, about 13.6 minutes, in the run of 2026-12-24 ([`2026-12-24-the-fill-check-on-a-node-and-the-first-run-of-the-new-pair.md`](../evidence/2026-12-24-the-fill-check-on-a-node-and-the-first-run-of-the-new-pair.md)). Each cell of 1470-byte frames adds about 25 s of airtime. A unicast run doubles the frames, to about 432,000. At the fallback baseline it takes about 27 minutes, which is an estimate at twice the duration of that broadcast run. A longer baseline payload makes a run longer, because every cell that does not sweep the payload sends it. The unicast run of 2026-12-28 had a baseline payload of 250 bytes and took 2015 s, about 33.6 minutes ([`2026-12-28-the-run-options-and-a-lost-cable.md`](../evidence/2026-12-28-the-run-options-and-a-lost-cable.md), [thinkbook section 8](./fortunelabs_bolis_thinkbook.md#8-sweep-design), [`2026-10-01-local-one-variable-sweep.md`](./adr/2026-10-01-local-one-variable-sweep.md), [`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](./adr/2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md)).

**The channel authority.** The host holds no table of the channels that a country code allows, and it builds none. The channel list of a plan follows the range that the default code `01` allows, and the check that the host runs while it reads the command line keeps that range, so a channel of 12 fails before a port opens. A node refuses a channel that its own code does not allow, the `cell` command answers with that code, and the run stops at that cell and names it ([`2026-11-16-the-country-code-in-the-hello-reply.md`](./adr/2026-11-16-the-country-code-in-the-hello-reply.md)).

**The model behind the sweep.** The packet count of a message is $n(p) = \lceil p / L \rceil$. Inside one v2.0 frame the payload spreads over $k(p) = \lceil p / 250 \rceil$ elements. One frame with payload $p$ occupies $B(p) = 36 + p + 7\,k(p)$ bytes, and at rate $R$ it occupies $T(p) = 192\ \mu\text{s} + 8\,B(p) / R$. The loss estimate of a cell is $\hat{\ell} = \text{lost} / \text{sent}$, and the report uses the Wilson score interval at 95% ([thinkbook section 3](./fortunelabs_bolis_thinkbook.md#3-cost-and-loss-model)).

The payload sweep targets the step that $n(p)$ predicts. Every run uses the v2.0 limit, so loss rises smoothly through 250 and 500, and the step sits at $p = 1471$ ([thinkbook section 3](./fortunelabs_bolis_thinkbook.md#3-cost-and-loss-model)).

**The loss metric.** Every run sends each cell in broadcast mode, and broadcast first-attempt loss is the base metric of every run. The corpus compares runs on this metric. In a unicast run, each cell runs a unicast pass after its broadcast pass, and the report adds post-retry loss and the send-to-callback time histogram for that pass. Each chart states its mode and its loss quantity ([`2026-10-01-loss-metric-and-send-mode.md`](./adr/2026-10-01-loss-metric-and-send-mode.md)).

**Locality.** A one-variable-at-a-time sweep finds effects that hold only at its baseline, because the variables interact. The report states that its conclusions hold at the baseline and that the sweep does not test interactions ([`2026-10-01-local-one-variable-sweep.md`](./adr/2026-10-01-local-one-variable-sweep.md), [thinkbook section 4](./fortunelabs_bolis_thinkbook.md#4-variables-and-confounds)).

## 7. The run record

The host writes one JSON file per run, named `bolis-<run id>.json`, where the run ID takes the same decimal form that the control line and the frame header carry. The host writes into the directory that `--out` names. If the host cannot read or write that directory, it stops before the first cell and names the directory ([thinkbook section 9](./fortunelabs_bolis_thinkbook.md#9-run-record-and-origin-labels), [`2026-11-12-run-record-format.md`](./adr/2026-11-12-run-record-format.md)).

`schema/run-record.schema.json` is the normative statement of the format. It follows the JSON Schema 2020-12 dialect and carries `$schema` and `$id`. The host validates every record against the schema before it writes the file, and the host package takes `jsonschema` as a dependency for that check ([`2026-11-12-run-record-format.md`](./adr/2026-11-12-run-record-format.md)).

| Section | Contents |
|---|---|
| `run` | Run ID, start and end time in UTC, Bolis version, run mode, plan, shuffle seed, and the run ID of the other run in a verification pair |
| `firmware` | Firmware path, ELF SHA-256, ESP-IDF version, ESP-NOW version, and the v2.0 payload limit $L$ |
| `nodes` | Role, chip model, and chip revision of each node |
| `setup` | Country code, PHY rate, power-save mode, state of the Bluetooth controller, payload list, and baseline source |
| `declared` | Distance, orientation, antenna, enclosure, and surroundings, as the user typed them |
| `cells` | For each cell and pass: the mode, the condition, the read-back values, the counters, and the loss quantities |

[thinkbook section 9](./fortunelabs_bolis_thinkbook.md#9-run-record-and-origin-labels) names the sections.

**The version.** A record carries `record_version`, and the first version is 1. That key is separate from `proto`, which names the control line contract, and from `manifest_version`, which names the firmware manifest layout, because the three contracts change on their own schedules. `record_version` rises when a key changes meaning, moves, or leaves ([`2026-11-12-run-record-format.md`](./adr/2026-11-12-run-record-format.md)).

**A label beside a number.** Every number that states a quantity of the run is an object with two keys, `value` and `label`, and `label` holds `measured`, `configured`, `derived`, or `declared`. A number keeps its label when a reply quotes that number alone. A histogram is one object whose `value` holds the array of bin counts, because every bin shares one origin ([`2026-11-12-run-record-format.md`](./adr/2026-11-12-run-record-format.md)).

```json
"packets_received": {"value": 1987, "label": "measured"},
"power_set_value": {"value": 44, "label": "configured"},
"loss_ratio": {"value": 0.0065, "label": "derived"},
"distance_m": {"value": 2.0, "label": "declared"}
```

The keys of the format itself carry no label. `record_version`, the index of an array, and the length of an array state the shape of the file rather than a quantity of the run, and a timestamp is text in RFC 3339 form with a `Z` suffix ([`2026-11-12-run-record-format.md`](./adr/2026-11-12-run-record-format.md)).

**The four labels.** `[measured]` marks a value counted or read on a node during the run. `[configured]` marks a value that Bolis set. `[derived]` marks a value computed only from `[measured]` values. `[declared]` marks a value that the user typed and that Bolis did not check. A value computed from a `[configured]` or `[declared]` input carries the label of that input, not `[derived]` ([`2026-10-01-number-origin-labels.md`](./adr/2026-10-01-number-origin-labels.md), [thinkbook section 9](./fortunelabs_bolis_thinkbook.md#9-run-record-and-origin-labels)).

**A run that stops.** The `run` section carries `status`, which holds `complete` or `stopped`, and a `stopped` record carries `stopped_reason`. The host writes the record when a run stops, with the cells that ran. If the run stops inside a cell, the record also holds each attempt of that cell that ended. A Ctrl-C stops a run in the same way, except that a run without a finished cell leaves no record (section 4). The terminal, the text of `stopped_reason`, and the report count cells from 1. The field `cell_id` counts from 0, as on the control line. A record that an earlier host wrote counts from 0 in `stopped_reason` as well ([`2026-11-12-run-record-format.md`](./adr/2026-11-12-run-record-format.md)).

**A cell that a run invalidated.** Each entry of `cells` is one attempt. An entry carries `valid`, which holds false when the run invalidated that attempt, and the rerun of that cell is a further entry. A record therefore holds the attempt that failed beside the attempt that replaced it, so a reader filters on `valid` before computing a loss quantity ([`2026-11-12-run-record-format.md`](./adr/2026-11-12-run-record-format.md)).

**The read-back values.** `read_back` holds the channel, the payload size, and the transmit power that the receiver reported in its `cell` reply. Every valid entry states it. An invalid entry states it only if the receiver accepted the `cell` command of that attempt. If the receiver reported no value, the section is absent, and the host never fills it from the condition or from another attempt ([`2026-12-26-the-read-back-of-an-invalid-attempt.md`](./adr/2026-12-26-the-read-back-of-an-invalid-attempt.md)).

**The RSSI of a pass.** A receiver section states `rssi_min_dbm`, `rssi_mean_dbm`, and `rssi_max_dbm` if its `packets_received` is 1 or more. It states none of the three if its `packets_received` is 0, because no node read a value. The schema enforces both halves of the rule. A pass that ran to its end and received 0 packets is valid. If the sender sent packets, a broadcast pass of that kind states a `first_attempt_loss` ratio of 1 ([`2026-12-26-the-rssi-of-a-pass-without-packets.md`](./adr/2026-12-26-the-rssi-of-a-pass-without-packets.md)).

**The check of a reply.** The host copies values from the replies to three commands into the record: the `cell` reply of the receiver, the last `go` reply of a pass, and the `stats` reply of each node. It checks each reply when it reads the reply, so a faulty `cell` reply stops the run before the sender takes a command. A reply is faulty if it lacks a key that the record copies, if it breaks the rule for the RSSI, or if it holds a value that the schema refuses for its key. The host is stricter than the schema in two cases. It refuses an RSSI that is not finite, because JSON holds no such number, and it refuses a counter with a decimal point, because a node writes none. A faulty reply stops the run without a rerun, and the host keeps the record of the cells that ran and of the attempts that ended. The reason that the record states names the node, the reply, and the key. It does not quote the value, because a damaged line can hold any text ([`2026-11-12-run-record-format.md`](./adr/2026-11-12-run-record-format.md), [`2026-12-26-the-rssi-of-a-pass-without-packets.md`](./adr/2026-12-26-the-rssi-of-a-pass-without-packets.md)).

**The loss quantities.** A broadcast pass states `first_attempt_loss`. A unicast pass states `post_retry_loss`. Both passes state `message_loss`. Each of the three is an object with `ratio`, `wilson_interval_low`, and `wilson_interval_high`, and each holds a `[derived]` number. The record holds the interval beside the ratio, because an interval that each reader computes again is an interval that two readers can disagree about, and the report reads these values rather than computing them. The level is fixed at 95% and no cell states it ([`2026-11-13-loss-quantities-in-a-cell.md`](./adr/2026-11-13-loss-quantities-in-a-cell.md)).

Each ratio divides counters that the same entry already states, over the cell and the pass of that entry:

- `first_attempt_loss.ratio` is `packets_sent` less `packets_received`, over `packets_sent`.
- `post_retry_loss.ratio` is `callback_failed` over `packets_sent`.
- `message_loss.ratio` is `messages_sent` less `messages_complete`, over `messages_sent`.

Message loss divides against the messages that the sender sent rather than the messages that the receiver saw, so a message that produced no fragment counts as lost. Each Wilson interval takes the same denominator as its ratio as the sample count. An entry whose `valid` is false states no loss quantity. A ratio whose denominator is zero is absent rather than zero ([`2026-11-13-loss-quantities-in-a-cell.md`](./adr/2026-11-13-loss-quantities-in-a-cell.md)).

**The estimator.** The interval is the Wilson score interval at 95%, with $z = 1.96$ and without a continuity correction. The value of $z$ has two decimal places, as the formula of [thinkbook section 3](./fortunelabs_bolis_thinkbook.md#3-cost-and-loss-model) does. The value without rounding is 1.959964, and a program that uses it gets bounds that differ by at most $9.2 \times 10^{-6}$. At no loss the lower bound is exactly 0, and at total loss the upper bound is exactly 1. `host/tools/loss_reference.py` computes reference values with statsmodels, and a test compares the host with them. The comparison covers the arithmetic. It does not show that a node counts correctly.

**Privacy.** No key of the format holds a MAC address, and no key holds a device identifier. The `declared` section holds what the user typed ([`2026-11-12-run-record-format.md`](./adr/2026-11-12-run-record-format.md), [specification section 7](./fortunelabs_bolis_spec.md#7-data-handling)).

## 8. The report

The report builder reads the run record and writes one static HTML file, named `bolis-<run id>.html`, beside the record and in the directory that `--out` names. The file makes no network request ([thinkbook section 10](./fortunelabs_bolis_thinkbook.md#10-report-generation), [`2026-11-16-the-drift-band-and-the-record-link-of-a-report.md`](./adr/2026-11-16-the-drift-band-and-the-record-link-of-a-report.md)).

The contents follow [specification section 6](./fortunelabs_bolis_spec.md#6-report-contents) and [thinkbook section 10](./fortunelabs_bolis_thinkbook.md#10-report-generation), and neither one sets an order. The page starts with the title, the claim-limit sentence, the notice of a stopped run, and one line with the times, the plan, the mode, the Bolis version, and the seed. The notice appears only in the report of a stopped run. These parts follow, in this order:

- The result: one paragraph per pass that names the variables that changed the loss, with no cause. Its first sentence states the finding, so a reader meets the result on the first screen. The drift band, the baseline loss interval, and each condition that the rule excludes follow that sentence. The baseline loss interval sits next to the finding, so a reader can recognize a baseline in a strong-signal region, where no variable changes the loss.
- The test condition: the firmware path and hash, the ESP-IDF and ESP-NOW versions, $L$, the PHY rate, the country code, the run mode, the power-save mode, the state of the Bluetooth controller, and the declared geometry.
- One chart per swept variable and pass, with loss on the vertical axis. Each visit is one point with its Wilson interval, and the visits of one condition share one horizontal position. The baseline loss interval shows as a shaded range. Each chart states its mode and its loss quantity. The payload chart also shows message loss for payloads above $L$, as open squares. The center of a circle stands at the loss of its visit, and the center of a square stands at the message loss of its visit.
- For each unicast pass, the send-to-callback time histogram.
- The coverage and the limits of the run, which are the 1 Mbps limit, the locality of the conclusions, the absence of an interaction test, and whether the run belongs to a verification pair.
- A legend of the four origin labels. Every number of the page carries its origin label and a link to the run record.
- One table of the valid broadcast passes in run order, with the condition, the loss, and the wait share of each pass ([`2026-12-24-the-radio-environment-of-a-run.md`](./adr/2026-12-24-the-radio-environment-of-a-run.md)).

**The baseline loss interval and the drift band.** The host sorts the `ratio` of the $n$ valid baseline cells of one pass, and it drops the $\lfloor n / 4 \rfloor$ lowest and the $\lfloor n / 4 \rfloor$ highest. The baseline loss interval runs from the lowest remaining ratio to the highest, so one outlier does not move it. The drift band of the pass is the width of that interval. A broadcast pass reads `first_attempt_loss`, and a unicast pass reads `post_retry_loss`. A pass with fewer than two valid baseline cells has a drift band of 0, and a pass with none has no baseline loss interval. A chart shades the interval ([`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](./adr/2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md), [`2026-11-17-the-drift-band-of-a-unicast-pass.md`](./adr/2026-11-17-the-drift-band-of-a-unicast-pass.md)).

**The rule for moved loss.** The rule compares two conditions of one variable in one pass, and each condition needs three valid visits. The terminal and the report state that a variable changed the loss when two conditions meet both tests. Every Wilson interval of the lower condition lies below every Wilson interval of the higher condition. The lowest ratio of the higher condition minus the highest ratio of the lower condition exceeds the drift band of that pass. A difference that equals the band does not exceed it, and the host treats two shares closer than $10^{-9}$ as equal, so a rounding error names no variable. A cell at the baseline condition enters the rule through the drift band alone.

The rule compares the ratios of the same quantity that the band read, so the band and the difference carry one unit on both passes. Both tests read the record and nothing else, so two readers of one record name the same variables. The paragraph names the variable, the two conditions, and the ratio of every visit. It also names each condition with fewer than three valid visits. If several pairs of conditions meet both tests, the paragraph names the pair with the largest difference. A report of a grid run names no variable, because the grid visits each cell once. A record from before this rule holds one visit per condition, so a report built from it names no variable either ([`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](./adr/2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md), [`2026-11-17-the-drift-band-of-a-unicast-pass.md`](./adr/2026-11-17-the-drift-band-of-a-unicast-pass.md)).

**The report of a run without received packets.** Section 4 defines such a run. The paragraph of each pass states that the receiver counted no packet as received, and the report names no variable. This finding comes before the grid plan, the count of visits, and the rule for moved loss. It applies to a complete run, to a stopped run, and to a stored record of the grid plan. The report also states the sum of each of `foreign_packets`, `corrupt_packets`, and `dropped_packets` that is above 0. The charts, the baseline loss interval, and the drift band stay, because they state what the record holds ([`2026-12-29-a-run-without-received-packets.md`](./adr/2026-12-29-a-run-without-received-packets.md)).

**The wait share.** The wait share states the occupancy of the channel during one broadcast pass. Let $T$ be the airtime of the largest frame of the pass at 1 Mbps. The wait share is the count of `send_to_callback_us_histogram` in every bin above the bin that holds $T$, divided by the count of all bins. The payload size comes from the value that the receiver read back. The share carries `[derived]`, and its link leads to the histogram. A pass with an empty histogram states "none". A unicast pass has no wait share, because its time also holds the acknowledgment and each retry. A frame whose wait ends inside the bin of $T$ does not count, so the share is a lower bound, and two shares compare only at one payload size.

The report states four limits beside the table. The share is what the sender sensed during the pass. It does not measure the total use of the channel. It names no source, and it does not state whether that source is WiFi. It does not state what reached the receiver. The table marks no row and names no cause. The wait share does not enter the rule for moved loss, the drift band, or the pass test of section 9. An invalid pass states no counters, so the table holds no row for it ([`2026-12-24-the-radio-environment-of-a-run.md`](./adr/2026-12-24-the-radio-environment-of-a-run.md)).

**The record link.** A number in a report links to `bolis-<run id>.json`, with a fragment that holds the JSON Pointer of the key that states it, as in `bolis-7.json#/cells/3/first_attempt_loss/ratio`. The report sits beside the record, so the link is relative. A browser opens the record and does not resolve the fragment inside it, so the fragment serves a reader who looks the key up and a tool that follows it ([`2026-11-16-the-drift-band-and-the-record-link-of-a-report.md`](./adr/2026-11-16-the-drift-band-and-the-record-link-of-a-report.md)).

**The verification pair.** The report states the verification pair in the coverage and limits section, because whether a second run completes the result is a statement about the strength of the claim. When `verification_pair_run_id` holds a run ID, the report states that this run belongs to a verification pair with that run. When the field holds null, the report states that this run belongs to no verification pair, as a sentence and not an empty row. The report does not state whether the pair passed: it states that the pass test of section 9 reads both runs of the pair and that this report reads one record. The pair run ID carries no origin label, because a run ID names a run rather than stating a quantity of it. The ID links to `bolis-<run id>.json` of this run, with the fragment `/run/verification_pair_run_id`, and the report carries no link to the record or the report of the other run ([`2026-11-18-the-verification-pair-in-a-report.md`](./adr/2026-11-18-the-verification-pair-in-a-report.md)).

**The sample report.** [`docs/sample-report/`](./sample-report/README.md) holds the report of run 3, its unedited run record, and a text that states the verdict on the pair and its limits. Run 3 belongs to a verification pair that passed. A host test compares the record with the SHA-256 of its evidence file, and another one builds the report again and compares it with the file, so the sample cannot drift from the report that a run writes. GitHub shows an HTML file as source text, so `.github/workflows/pages.yml` publishes that directory, and no other, on GitHub Pages. Another run replaces the sample only if its verification pair passed ([`2026-12-30-the-sample-report-of-the-repository.md`](./adr/2026-12-30-the-sample-report-of-the-repository.md)).

## 9. Reproducibility

A result counts as reproduced when a verification pair of two runs passes. Both runs use the same bench and the same declared geometry. Between the runs, both nodes are removed and placed again according to the declared geometry. The second run starts on a later calendar day. The pair passes when three conditions hold:

- Each run holds three valid visits of every swept condition of the default plan.
- The baseline loss intervals of the two runs overlap.
- The lists of variables that changed the loss are identical.

A pair that misses the first condition does not pass, so two empty lists count as identical only when both runs could name a variable. A run with a pass that has no baseline loss interval does not pass either. A pair that holds a run without received packets does not pass, whatever the three conditions state, because such a run can name no variable ([`2026-12-29-a-run-without-received-packets.md`](./adr/2026-12-29-a-run-without-received-packets.md)). Overlapping intervals are a weak test of equality, so the identical list carries most of the test ([`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](./adr/2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md), [`2026-10-01-reproducibility-verification.md`](./adr/2026-10-01-reproducibility-verification.md), [specification section 6](./fortunelabs_bolis_spec.md#6-report-contents)).

**The command.** `bolis pair` of section 4 computes this test, so two readers of one pair get one verdict. It takes the intervals, the visits, and the lists from the functions of the report builder, so a verdict and a report state the same values for one record. It prints the verdict, the result of each condition, the two baseline loss intervals, and the two lists. The intervals and the drift bands appear in percent, with at most two decimal places, and the test compares the ratios of the records. The swept conditions come from the default plan at the baseline and the payload list of the record. A condition that a stopped run never reached therefore counts as zero visits. When the first condition fails, or when a run of the pair is a run without received packets, the command prints both lists and does not compare them. In the second case, it names each such run and the reason below the verdict, and it exits with status 3.

The start time decides which run is the first one, so the order of the two arguments changes nothing. The command gives no verdict, and states the reason, for these inputs:

- A record that does not name the other record as the other run of its pair.
- Two runs with different baselines, different payload lists, or different declared geometry, or two runs that declare no geometry.
- Two runs that started on one calendar day. The command reads the day in UTC, as the record states it, so the time zone of a reader does not change the verdict.
- A grid run, because the pass test names the default plan.
- A unicast run, because no record decides how a pair of unicast runs combines its two passes ([`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](./adr/2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md)).

No record states whether both nodes were removed and placed again, so the command prints that it does not check this.

**The claim of a pair.** A pass shows that the result held on one bench after both nodes were placed again at the declared geometry on a later day. It does not show that the declared geometry is enough to rebuild the result, because the radio environment is not controlled and the wait share of section 8 states only part of it. It does not show that the result holds on other hardware or at another site. A pair that does not pass does not show whether the placement, the environment, or both changed ([`2026-12-24-the-radio-environment-of-a-run.md`](./adr/2026-12-24-the-radio-environment-of-a-run.md)). A failed pair is published as a log entry in the same form as any other entry ([`2026-10-01-reproducibility-verification.md`](./adr/2026-10-01-reproducibility-verification.md)).

The `run` section of each record links to the other run of the pair ([thinkbook section 9](./fortunelabs_bolis_thinkbook.md#9-run-record-and-origin-labels)).

The user states both links with `--run-id` and `--pair` of section 4. The two runs of a pair state crossed values, so both run IDs are chosen before the first run starts, and each record carries the link when the host writes it rather than through a later edit. The host does not check that a pair ID names a record it can read, because the second run of a pair starts on a later calendar day and its record can sit in another directory ([`2026-12-04-the-stated-run-id-and-the-pair-link.md`](./adr/2026-12-04-the-stated-run-id-and-the-pair-link.md)).

A report states that the run belongs to a pair, and it states no verdict on the pair. Section 8 holds that statement ([`2026-11-18-the-verification-pair-in-a-report.md`](./adr/2026-11-18-the-verification-pair-in-a-report.md)).

## 10. Failure handling

| Failure | Detection | Response |
|---|---|---|
| No image for the detected chip | Chip detection in the esptool Python API | Stop before writing, and name the supported chips |
| Different firmware on the two nodes | The `hello` replies | Stop before the first cell |
| WiFi already initialized, in a source build | `esp_wifi_get_mode` returns `ESP_OK` | `bol_start` returns `ESP_ERR_INVALID_STATE` and leaves the radio unchanged |
| `ESP_ERR_ESPNOW_NO_MEM` | Return code of `esp_now_send` | Wait, retry, and count |
| Node reset during a run | The node refuses `cell`, `go`, or `stats` with `ESP_ERR_INVALID_STATE` | Mark the pass invalid, send both roles, and rerun the pass once |
| Silent pass | No line of the pass for the liveness timeout, and no refusal of the `stats` that follows | Mark the pass invalid, send both roles, and rerun the pass once |
| Serial line loss | A reply timeout | Retry the command, then stop the run and keep the partial record |
| Channel mismatch | `ESP_ERR_ESPNOW_CHAN` | Stop the cell and report a configuration error |
| Truncated packets | Length and fill check | Flag the cell |

[thinkbook section 11](./fortunelabs_bolis_thinkbook.md#11-compatibility-failure-handling-and-distribution) states the table, except the rows of a reset and of a silent pass, which follow [`2026-12-26-the-reset-of-a-node-during-a-run.md`](./adr/2026-12-26-the-reset-of-a-node-during-a-run.md).

**The reset of a node.** A node writes no line when it starts. It states its reset when it refuses a command. A reset clears the role, the cell, and the pass that the host sent, so the node answers `cell`, `go`, and `stats` with `ESP_ERR_INVALID_STATE` until the host sends them again. On these three commands the code has no other meaning, and any other code stops the run. The host reads the refusal as a reset, marks the pass invalid, and runs it again once. The reason in the record names the node and the command that it refused. The host sends the receiver no command during a pass, so it learns of a reset of the receiver after the pass ends ([`2026-12-26-the-reset-of-a-node-during-a-run.md`](./adr/2026-12-26-the-reset-of-a-node-during-a-run.md)).

**A silent pass.** Silence does not name its cause. After a silent `go`, the host sends `stats` for that pass to the sender. A refusal with `ESP_ERR_INVALID_STATE` states a reset. Any other reply states silence, and the host does not check the counters of that reply. If the sender answers neither that `stats` nor its one retry, the attempt ended in silence, the run stops, and the host keeps the partial record ([`2026-12-26-the-reset-of-a-node-during-a-run.md`](./adr/2026-12-26-the-reset-of-a-node-during-a-run.md)).

**The roles after a failed attempt.** After an attempt that ended in a reset or in silence, the host sends `role` to both nodes before the next `cell`, with the run ID of the run. This applies before a rerun and before the next pass, so two nodes that reset in one pass cost one rerun ([`2026-12-26-the-reset-of-a-node-during-a-run.md`](./adr/2026-12-26-the-reset-of-a-node-during-a-run.md)).

**The end of a rerun.** A rerun that ends in a reset leaves the pass invalid, the record holds both attempts, and the run continues with the next pass. A run that loses passes this way still states `complete`. A rerun that ends in silence stops the run, and the host keeps the partial record ([`2026-12-26-the-reset-of-a-node-during-a-run.md`](./adr/2026-12-26-the-reset-of-a-node-during-a-run.md)).

**A command timeout.** If a command other than `go` draws no reply, the host retries the command once. A retry carries the next `seq`, and the transport discards every reply whose `seq` does not match the outstanding command. The retry budget is one, because the host cannot separate a lost line from a rejected line at the moment of a timeout and an identical retry reproduces a rejection. If the retry also times out, the host stops the run and keeps the partial record ([`2026-11-12-serial-transport-reply-timeouts.md`](./adr/2026-11-12-serial-transport-reply-timeouts.md)).

The host does not retry a `go` command, because a retry sends the frames of a pass into a cell whose counters already moved ([`2026-11-12-serial-transport-reply-timeouts.md`](./adr/2026-11-12-serial-transport-reply-timeouts.md)).

The `rejected_lines` counter separates a rejected line from a lost line after a run, and the host states it in the run record ([`2026-11-12-serial-transport-reply-timeouts.md`](./adr/2026-11-12-serial-transport-reply-timeouts.md)).

## 11. Distribution and release

The firmware, the component, and the base scripts are open. A developer must install, run, and read the report without contacting Fortune Labs, and a step that requires contact is a defect ([specification section 8.1](./fortunelabs_bolis_spec.md#81-the-rule)).

Bolis carries Apache-2.0. The scope is the firmware component, the example project, the host package, the run record schema, and the report builder. The repository root holds the full license text in `LICENSE`, the component manifest states `license: "Apache-2.0"`, and the host package states the same SPDX identifier in `pyproject.toml`. Fortunelabs HK holds the copyright ([`2026-10-01-apache-2-0-license.md`](./adr/2026-10-01-apache-2-0-license.md)).

The channels, in order, are the GitHub repository, PyPI, the ESP Component Registry, the PlatformIO registry, a direct reply on public threads, and a technical log. The GitHub repository comes first because every other channel links to it ([specification section 8.2](./fortunelabs_bolis_spec.md#82-channels-in-order)).

**The wheel.** The wheel holds the modules of the host package, the type marker `py.typed`, the run record schema, the license text, and the firmware images with their notices and their manifest. A wheel built from a checkout holds none of these firmware files, because git tracks none of them. The schema and the license are copies, because a build reads no file above `host/`. `schema/run-record.schema.json` and `LICENSE` at the repository root are the sources, and a test fails when a copy differs from its source. The host reads the schema from its own package alone. If the schema does not load, `bolis run` stops before it opens a port. CI installs the wheel on Linux, Windows, and macOS, and it runs every host test against the installed package.

**The firmware images.** The host package carries one directory, `host/src/bolis/firmware/`. CI writes one image per supported chip and one `manifest.json` into that directory when it builds a candidate, and git tracks neither the images nor the manifest ([`2027-01-01-the-candidate-of-a-release.md`](./adr/2027-01-01-the-candidate-of-a-release.md)). The manifest carries `manifest_version`, and the first version is 1. Each entry carries the file name, the SHA-256 of the image file, the ELF SHA-256 that the image reports in its `hello` reply, and the Bolis version that built it ([`2026-11-10-firmware-image-carriage.md`](./adr/2026-11-10-firmware-image-carriage.md)).

`bolis flash` detects the chip of each node through the esptool Python API, reads the manifest, and resolves the entry of the detected chip. It stops before it writes when the manifest names no entry for that chip. It computes the SHA-256 of the image file and refuses to write when the value differs from the entry. After the write, the host reads the `hello` reply and refuses the node when its `elf_sha256` differs from the entry. The run record states the ELF SHA-256 that the node reported, as a `[measured]` value ([`2026-11-10-firmware-image-carriage.md`](./adr/2026-11-10-firmware-image-carriage.md)).

The command prints one line before each step that takes time, and one line after each confirmation. Each line names the position, the role, and the port of the node, so the progress of esptool below it belongs to a known board.

Authenticity rests on the wheel that PyPI serves, because the manifest travels beside the images. The manifest detects corruption, and it does not detect substitution ([`2026-11-10-firmware-image-carriage.md`](./adr/2026-11-10-firmware-image-carriage.md)).

A source build reports the firmware path `source` and matches no manifest entry, so `bolis flash` serves the prebuilt path alone ([`2026-11-10-firmware-image-carriage.md`](./adr/2026-11-10-firmware-image-carriage.md)).

**The notices.** An image holds compiled code of other owners, and most of their licenses ask a binary copy to carry the copyright notice and the license text. The build of an image therefore writes `bolis-<chip>-notices.txt` with `host/tools/notices.py`. The script reads the link maps of the application and of the bootloader, takes the notice from the header of each linked source file, and takes the license texts from the ESP-IDF and the compiler of that build. If a linked object has no known license, the script fails. The file states the ELF SHA-256 of its image, so a notices file of another build does not pass. The list covers the linked objects, and it is not a legal review ([`2027-01-01-the-notices-of-third-party-parts.md`](./adr/2027-01-01-the-notices-of-third-party-parts.md)).

**The supported chips.** The first release supports the ESP32-S3. A chip is supported when two boards of that chip pass one bench test with the files of a candidate:

- `bolis flash` writes the image to both boards, and both nodes confirm the ELF SHA-256 of the manifest.
- `bolis run` completes the default plan with exit status 0, and every cell is valid.

An evidence file states the test, and the manifest of a release names only the chips that passed. The ESP32 joins the first release if it passes before the bench test of that release ends, and the release does not wait for it. The ESP32-C3 and the ESP32-C6 wait for a later release. The file `.github/supported-chips.json` lists the supported chips, and both the Checks workflow and the release workflow read it. CI builds the bench example for each supported chip on every pull request that changes the firmware. It also builds the example for the ESP32, which protects the source build of that chip ([`2027-01-01-the-supported-chips-of-the-first-release.md`](./adr/2027-01-01-the-supported-chips-of-the-first-release.md)).

**The candidate.** A candidate is the set of files that one tag `v<version>-rc.<n>` produces: the wheel, one image for each supported chip, one notices file for each image, `manifest.json`, and a list of hashes. The list states the SHA-256 of each file and the ELF SHA-256 of each image. The package files state the final version number without the suffix. Every candidate of one version therefore carries a wheel with the same file name, and only the SHA-256 tells two of them apart ([`2027-01-01-the-candidate-of-a-release.md`](./adr/2027-01-01-the-candidate-of-a-release.md), [`2027-01-01-the-notices-of-third-party-parts.md`](./adr/2027-01-01-the-notices-of-third-party-parts.md)).

**The release steps.** A release takes these steps ([`2027-01-01-the-candidate-of-a-release.md`](./adr/2027-01-01-the-candidate-of-a-release.md)):

1. A tag `v<version>-rc.<n>` starts the release workflow. No other event starts it.
2. The workflow checks that the commit of the tag is on `main`, and that the tag, the host package, and the component state one version.
3. Every job of the Checks workflow passes on that commit.
4. The workflow builds one image for each supported chip on ESP-IDF v5.5.7, in the container `espressif/idf:v5.5.7`, which it names by its digest. The same job writes the notices of the image.
5. The workflow writes the manifest, and the reader of the host package accepts it.
6. The workflow builds the wheel, which carries the images, their notices, and the manifest. It installs that wheel on Linux, Windows, and macOS, and every host test passes against the installed package.
7. The workflow stores the files and the list of hashes in a draft release on GitHub. It publishes nothing, and only an account with push access can open the draft.
8. The bench test and the trial of the documentation use the files of that draft.
9. The final tag `v<version>` names the commit of the candidate. It starts no build.
10. PyPI and the GitHub release carry the files of the candidate byte for byte. PyPI receives the wheel alone, because a source distribution holds no image.

If one of the steps 2 to 6 fails, the workflow stores no file. If the firmware or the host package changes, a new candidate takes the next `n`, and the steps start again. A tag never moves. A second build of one commit gives another ELF SHA-256, so a build for the final tag would publish an image that no bench test used. For the same reason, the workflow stops when a release of the tag exists.

The Checks workflow takes the steps 4 to 6 on every pull request that changes how a candidate is built. It needs no tag and stores no draft release, so a defect in these steps shows up before a tag exists.

**Compatibility.** CI builds the component on ESP-IDF v5.5 and on each later minor release that Espressif supports. ESP-IDF v5.5 is supported through 2028-01-21, and a new record settles whether to raise the minimum before that date ([`2026-10-01-esp-idf-v5-5-minimum.md`](./adr/2026-10-01-esp-idf-v5-5-minimum.md), [thinkbook section 11](./fortunelabs_bolis_thinkbook.md#11-compatibility-failure-handling-and-distribution)). The prebuilt images use ESP-IDF v5.5.7, which corrects a heap corruption that a malformed ESP-NOW packet causes. A source build on an earlier v5.5 release can still hold that defect ([`2027-01-01-the-candidate-of-a-release.md`](./adr/2027-01-01-the-candidate-of-a-release.md)).

## 12. The coding baseline and the checks

Bolis C code follows MISRA C:2012 with Amendment 1 and Amendment 2, and the 99 rules of the SEI CERT C Coding Standard, 2016 Edition. If both standards cover a construct, the stricter rule applies. MISRA Compliance:2020 defines the compliance process. The component compiles with `-std=gnu17` on every supported ESP-IDF version, so Bolis C code cannot use C23 features even on ESP-IDF v6.x. ESP-IDF, FreeRTOS, newlib, the radio drivers, and managed components are adopted code, outside the check. The deviation records, the guideline compliance summary, and the list of implementation-defined behavior live in [`docs/compliance/`](./compliance/) ([`2026-10-01-misra-c-2012-coding-baseline.md`](./adr/2026-10-01-misra-c-2012-coding-baseline.md)).

The cppcheck MISRA addon and a manual review check the MISRA guidelines, and clang-tidy checks the CERT rules ([`2026-10-01-misra-c-2012-coding-baseline.md`](./adr/2026-10-01-misra-c-2012-coding-baseline.md)).

CI pins cppcheck 2.19.1, builds that version from source inside the container, prints the version that the build produced, and fails if the printed version differs from the pin. Every compliance claim names the checker version that produced it, and a change of the pinned version updates the workflow and the compliance summary in one change ([`2026-11-09-cppcheck-version-pin.md`](./adr/2026-11-09-cppcheck-version-pin.md)).

The reader test cases run on the host. `components/bolis/test/host_runner.c` supplies the hooks that `unity_config.h` of ESP-IDF expects, and `tools/prep test` compiles that runner, the test file, the reader source, and the unity sources of ESP-IDF with the host compiler, then runs the result. The host path covers the reader alone. The host compiler is not the target compiler, so CI on the linux target and a run on a node stay the authority ([`2026-11-06-host-execution-of-the-reader-tests.md`](./adr/2026-11-06-host-execution-of-the-reader-tests.md)).

The Python code of the host package follows a separate standard, outside the C baseline ([`2026-10-01-misra-c-2012-coding-baseline.md`](./adr/2026-10-01-misra-c-2012-coding-baseline.md)).

The status of a decision record and the status of a deviation record change under the conditions that [`record-lifecycle.md`](./record-lifecycle.md) states.

## 13. What this file does not state

- Whether a sample peer firmware is included for users with one ESP32 ([specification section 13](./fortunelabs_bolis_spec.md#13-open-items)).
- Whether a field version follows v0, or waits for demand from three users ([specification section 13](./fortunelabs_bolis_spec.md#13-open-items)).
- The split between the base at Fortunelabs HK and the v0 layer at PT Indonesia ([specification section 10](./fortunelabs_bolis_spec.md#10-entity-handling), [specification section 13](./fortunelabs_bolis_spec.md#13-open-items)).
- The trademark database checks for the name ([specification section 2](./fortunelabs_bolis_spec.md#2-name-and-identifiers), [specification section 13](./fortunelabs_bolis_spec.md#13-open-items)).
- The claim that no ready tool covers the same job. The search of 2026-12-25 reached four channels. It found tools that sweep one or two of channel, payload size, and transmit power automatically, and no tool that sweeps all three in one start into one report or labels the origin of each number. The claim stays `[borrowed]` ([specification section 13](./fortunelabs_bolis_spec.md#13-open-items), [thinkbook section 5](./fortunelabs_bolis_thinkbook.md#5-prior-work-and-the-gap)).
- The five facts of the bench spike ([specification section 13](./fortunelabs_bolis_spec.md#13-open-items), [thinkbook Part 3](./fortunelabs_bolis_thinkbook.md)). [`bench-spike.md`](./bench-spike.md) states the procedure that answers them, and [`evidence/README.md`](../evidence/README.md) states the file that carries the provenance of each number. Neither file settles a fact.
- The settle time between the last `go` reply and a `stats` command ([`2026-11-12-serial-transport-reply-timeouts.md`](./adr/2026-11-12-serial-transport-reply-timeouts.md)).
- A timebase shared across the two nodes, energy, and one-way delay. All three stay outside v0 ([specification section 4](./fortunelabs_bolis_spec.md#4-scope), [thinkbook section 7](./fortunelabs_bolis_thinkbook.md#7-firmware-component-and-control-protocol), [`2026-11-11-control-line-command-fields.md`](./adr/2026-11-11-control-line-command-fields.md)).
- A record that gates a dependency of the host package. The dependency scope record covers components of the firmware alone ([`2026-11-12-run-record-format.md`](./adr/2026-11-12-run-record-format.md), [`2026-10-01-scope-the-dependency-rule.md`](./adr/2026-10-01-scope-the-dependency-rule.md)).
