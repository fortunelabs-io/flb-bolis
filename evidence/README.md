# Evidence

This directory holds one file per bench session. A file states the numbers that the session produced and the provenance of each one, so that a reader of a number finds the board, the code, and the toolchain behind it.

A number in this repository carries `[measured]` only when a file in this directory holds its provenance. [`docs/bench-spike.md`](../docs/bench-spike.md) states the procedure that a session follows.

## The file

- Name: `YYYY-MM-DD-<short-slug>.md`, where the date is the date of the session.
- One session writes one file. A session that spans two calendar days takes the date of its first day, and the file states both dates.
- A file is never edited after the session ends. A later session writes a new file. A correction writes a new file that names the file it corrects.

## The fields

A file carries these sections, in this order.

### Provenance

| Field | Source |
|---|---|
| Session date | The calendar date of the session |
| Repository commit | The full hash of the commit that built the firmware |
| Toolchain | The ESP-IDF version and the compiler version that built the firmware |
| Board revision | The chip and the chip revision of each node, read from the `hello` reply |
| Firmware | The firmware path, the ELF SHA-256, the Bolis version, and the Bluetooth controller state of each node, read from the `hello` reply |
| Radio | The ESP-NOW version, the payload limit, and the country code of each node, read from the `hello` reply |
| Geometry | The distance, the orientation, the antenna, and the enclosure, declared for the session |

The chip, the chip revision, the ESP-IDF version, the ESP-NOW version, the payload limit, the Bolis version, the firmware path, the ELF SHA-256, the Bluetooth controller state, and the country code reach the host in the `hello` reply ([`docs/design.md` section 5.2](../docs/design.md#52-the-control-plane)).

No field holds a MAC address. A MAC address crosses the control line in the `role` command and the `role` reply alone, and no side writes one to a log, a run record, or a report ([specification section 7](../docs/fortunelabs_bolis_spec.md#7-data-handling)).

### Configuration

The channel, the power set value, the payload size, the frame budget, and the pass of every cell that the session ran. Each value carries `[configured]`.

### Observations

One subsection per question that the session answered. Each subsection states the counters that the node reported, the answer in one sentence, and the reply or the log line that the answer rests on.

### Labels

Every number in a file carries `[measured]`, `[configured]`, `[derived]`, or `[declared]` ([`2026-10-01-number-origin-labels.md`](../docs/adr/2026-10-01-number-origin-labels.md)).

- `[measured]` marks a number that a node counted or that the host timed during the session.
- `[configured]` marks a number that the session set.
- `[derived]` marks a number that one line computes from other numbers of the file, and the line states the computation.
- `[declared]` marks a number that a person stated, such as a distance of the geometry.

A number whose origin differs does not blend into a figure of this file without its derivation ([`2026-10-01-number-origin-labels.md`](../docs/adr/2026-10-01-number-origin-labels.md)).

### Answers

One row per question, with the answer and the change that the answer triggers. A change to a value that an accepted record fixed goes through a new record, because an accepted record is never edited ([`docs/record-lifecycle.md`](../docs/record-lifecycle.md)).

## What this directory does not hold

- A run record. The host writes one JSON file per run, under the directory that `--out` names ([`docs/design.md` section 7](../docs/design.md#7-the-run-record)). The evidence file states the SHA-256 of the record.
- A report. The host writes one static HTML file beside the run record ([`docs/design.md` section 8](../docs/design.md#8-the-report)). [`docs/sample-report/`](../docs/sample-report/README.md) holds the one report that the repository shows, with its record.
- A build output, a firmware image, or a MAC address.
