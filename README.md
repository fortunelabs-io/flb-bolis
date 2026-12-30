# Bolis

Bolis is a bench tool for ESP-NOW. It consists of firmware for two ESP32-S3 boards and a host CLI. The firmware sweeps the ESP-NOW link between the two boards. The host CLI writes one report that shows which variable changes the frame loss near your configuration: the channel, the transmit power, or the payload size.

## User guide

- [Quickstart](docs/user/quickstart.md) takes you from two boards to your first report.
- [Home](docs/user/README.md) states what Bolis needs, what its result covers, and its known limits. It links to every page of the guide.

If you have a result or a problem to report, see [Report a problem](docs/user/troubleshooting.md#report-a-problem).

## Status

Bolis is a pre-release. It is not on PyPI yet, and no package carries the firmware. To use it before the first release, [install it from source](host/README.md#installation-from-source).

Bench runs on two ESP32-S3 boards have completed, and [`evidence/`](evidence/README.md) holds the evidence of each one.

## Sample report

[Open the report of a real run](https://fortunelabs-io.github.io/flb-bolis/bolis-3.html). In this run, no variable changed the loss. A second run on a later day gave the same result, so the verification pair passed. The result holds for that bench only. [The page of the sample](docs/sample-report/README.md) states the limits and links to the evidence and the run record.

## Layout

| Path | Contents |
|---|---|
| `components/bolis/` | The ESP-IDF component `fortunelabs-io/bolis`, with the `bol_` prefix |
| `components/bolis/examples/bench/` | The example project for source builds and for the prebuilt images |
| `host/` | The Python package `bolis`, with `pyproject.toml`, `src/bolis/`, and `tests/` |
| `schema/` | The JSON Schema of the run record format |
| `docs/` | The specification, the design, the Doxygen configuration, and the MISRA compliance files |
| `docs/user/` | The user guide |
| `docs/site/` | The configuration of the site that shows the user guide |
| `evidence/` | The evidence of the bench runs |
| `tools/` | The developer scripts of the repository |
| `CHANGELOG.md` | The limits of the first release, and the changes of each version |
| `docs/adr/` | The decision records |
| `docs/sample-report/` | The sample report and its run record |
| `docs/record-lifecycle.md` | The status lifecycle of a decision record and of a deviation record |
