# Bolis

Bolis is a bench tool for ESP-NOW. It consists of firmware for two ESP32 nodes and a host CLI. The firmware sweeps the ESP-NOW link between the two nodes. The host CLI writes one report that shows which variable moves frame loss near the configuration of the user.

Status: pre-release. The firmware component owns the radio and answers all five commands of the control line: `hello`, `role`, `cell`, `go`, and `stats`. It sends the frames of a pass, counts the frames it receives, and speaks contract version 2. The host package holds the control line codec, the serial transport, the firmware flasher, the sweep plan, the orchestrator, and the run record writer. `bolis run --print-plan` prints a plan without touching a node, and `bolis run` sweeps the link and writes one run record and one static HTML report beside it. `bolis pair` reads the two records of a verification pair and prints its verdict. `bolis flash` reads the image manifest and stops, because a checkout carries no prebuilt image.

## A sample report

[Open the report of a real run](https://fortunelabs-io.github.io/flb-bolis/bolis-3.html). In this run, no variable moved loss. A second run on a later day gave the same result, so the verification pair passed. The result holds for one bench, one pair of ESP32-S3 nodes, and one baseline, and its margin is narrow. [The page of the sample](docs/sample-report/README.md) states the limits and links to the evidence and the run record.

## Layout

Each row names the purpose of a directory. The status line above states which parts exist today.

| Path | Contents |
|---|---|
| `components/bolis/` | The ESP-IDF component `fortunelabs-io/bolis`, with the `bol_` prefix |
| `components/bolis/examples/bench/` | The example project for source builds and for the prebuilt images |
| `host/` | The Python package `bolis`, with `pyproject.toml`, `src/bolis/`, and `tests/` |
| `schema/` | The JSON Schema of the run record format |
| `docs/` | The Doxygen configuration and the MISRA compliance files |
| `CHANGELOG.md` | The limits of the first release, and the changes of each version |
| `docs/adr/` | The decision records |
| `docs/sample-report/` | The sample report and its run record |
| `docs/record-lifecycle.md` | The status lifecycle of a decision record and of a deviation record |
