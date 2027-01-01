# Bolis

Bolis is a bench tool for ESP-NOW. It sweeps the link between two ESP32-S3 boards and writes one report that shows which variable changes the frame loss: the channel, the transmit power, or the payload size.

This package holds the `bolis` command. It supports Python 3.10 and later, and it sends nothing off your computer.

## Installation

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install bolis
```

[Release status](https://github.com/fortunelabs-io/flb-bolis/blob/main/docs/user/README.md#release-status) states whether Bolis is on PyPI. To use Bolis without PyPI, follow [Installation from source](#installation-from-source).

## Use

Connect two boards by USB. Then run each command without ports:

```bash
bolis flash
bolis run
```

Each command lists the USB serial ports and prints the full command to copy. `bolis flash` writes the firmware to both boards. `bolis run` sweeps the link, and then writes one HTML report and one JSON run record. `bolis pair` compares the run records of two runs.

## User guide

- [Quickstart](https://github.com/fortunelabs-io/flb-bolis/blob/main/docs/user/quickstart.md): the steps from two boards to your first report
- [Hardware and bench setup](https://github.com/fortunelabs-io/flb-bolis/blob/main/docs/user/hardware.md): the supported boards and their placement
- [CLI reference](https://github.com/fortunelabs-io/flb-bolis/blob/main/docs/user/cli-reference.md): every command and every option
- [Read the report](https://github.com/fortunelabs-io/flb-bolis/blob/main/docs/user/read-the-report.md): the result and its limits
- [Troubleshooting](https://github.com/fortunelabs-io/flb-bolis/blob/main/docs/user/troubleshooting.md): the messages of Bolis and the action for each one

## Installation from source

1. Install the commands:

    ```bash
    git clone https://github.com/fortunelabs-io/flb-bolis.git
    cd flb-bolis
    python3 -m venv host/.venv
    . host/.venv/bin/activate
    pip install ./host
    ```

2. Build the firmware. `bolis flash` does not work here, because a checkout carries no prebuilt image. In a terminal with ESP-IDF v5.5 or later active, run these commands from the `flb-bolis` directory:

    ```bash
    idf.py -C components/bolis/examples/bench set-target esp32s3
    idf.py -C components/bolis/examples/bench build
    ```

3. Write the firmware to each board. Replace the port with the port of the board:

    ```bash
    idf.py -C components/bolis/examples/bench -p /dev/ttyUSB0 flash
    idf.py -C components/bolis/examples/bench -p /dev/ttyUSB1 flash
    ```

4. Go back to the terminal of step 1. Then continue with [step 4 of Quickstart](https://github.com/fortunelabs-io/flb-bolis/blob/main/docs/user/quickstart.md#4-start-the-sweep).

[The README of the bench example](https://github.com/fortunelabs-io/flb-bolis/blob/main/components/bolis/examples/bench/README.md) states the LED settings of the firmware.

## Development setup

Run every command in this section from the `host/` directory.

A system Python may resolve to the Python environment of an ESP-IDF checkout, which carries neither `pytest` nor `mypy`. Create a virtual environment for the host package instead, and install the package into it in editable mode with the `dev` extra:

```
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
```

`.gitignore` excludes `.venv/`. Activate the environment, then run the checks:

```
. .venv/bin/activate
ruff check .
ruff format --check .
mypy --strict src/bolis tools
pytest
```

`tools/prep test` runs `pytest` from this environment as part of the local test stage. Create the environment before that stage, or it reports `SKIP` with the command above.

`tools/prep lint` runs the first three commands as part of the local lint stage, and `mise run lint-python` runs them on their own. Both read `mypy` from this environment. The lint stage fails when the environment is absent, because a stage that ran no check must not report a pass.

## Copies in the package

A build reads no file above `host/`, so the package carries two copies. A test fails when a copy differs from its source.

| Source | Copy |
|---|---|
| `schema/run-record.schema.json` | `host/src/bolis/schema/run-record.schema.json` |
| `LICENSE` | `host/LICENSE` |

Change the source, then copy it:

```
cp ../schema/run-record.schema.json src/bolis/schema/run-record.schema.json
cp ../LICENSE LICENSE
```

## Developer scripts

`tools/` holds the scripts that a developer runs against a bench. The packaging scope of `pyproject.toml` is `src`, so no wheel carries them. `ruff` reaches them because it runs over this whole directory, and `mypy` names them beside the package, so a script here meets the same standard as the package.

`tools/bench_session.py` drives one bench spike session over the control line and writes its observations as JSON. The CLI offers `flash`, `run`, and `pair`, and a spike needs one command at a time with its own frame budget, so the script sends `hello`, `role`, `cell`, `go`, and `stats` in the order that [`docs/bench-spike.md`](https://github.com/fortunelabs-io/flb-bolis/blob/main/docs/bench-spike.md) section 3 states. It needs two flashed nodes on two serial ports.

```
.venv/bin/python tools/bench_session.py /dev/ttyUSB0 /dev/ttyUSB1 \
    --out observations.json --run-id 20261204
```

The first port takes the sender role. `--facts` selects the facts to run, such as `--facts 1,3`, which skips the pass of fact 2 that crosses 78,000 frames and takes about two and a half minutes. `--channel`, `--power`, `--payload`, and `--frames` set the condition of each cell.

The script writes no evidence file. A number carries `[measured]` only when a file in [`evidence/`](https://github.com/fortunelabs-io/flb-bolis/blob/main/evidence/) states its provenance, and no script writes that file ([`evidence/README.md`](https://github.com/fortunelabs-io/flb-bolis/blob/main/evidence/README.md)). No output of the script holds a MAC address.

`tools/moved_loss_simulation.py` compares, on a simulated bench, options for the rule that decides whether a variable changed the loss. It produces the table of [`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](https://github.com/fortunelabs-io/flb-bolis/blob/main/docs/adr/2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md). It needs no node and it reads no run record. It is a model, so no number that it prints is a measurement of a link.

```
.venv/bin/python tools/moved_loss_simulation.py
```

`--runs` and `--seed` set the size and the seed of the simulation. The defaults produce the table of the record.

`tools/loss_reference.py` computes the loss and its Wilson interval with statsmodels and writes `tests/data/loss-reference.json`. The host tests compare the package with that file. The script imports nothing from `bolis`, and neither the package nor its `dev` extra depends on statsmodels. Run the script in an environment of its own:

```
python3 -m venv <directory>
<directory>/bin/pip install statsmodels==0.15.0
<directory>/bin/python tools/loss_reference.py
```

The file states the version of statsmodels that computed it. Never edit the file by hand and never write values of Bolis into it.

`tools/check_links.py` checks the links between the files of the repository. It reports each link that names an absent file or an absent heading. It opens no network connection and needs the standard library alone.

```
.venv/bin/python tools/check_links.py
```

`tools/build_site.py` builds the site of the [user pages](https://github.com/fortunelabs-io/flb-bolis/blob/main/docs/user/README.md), which the Pages workflow publishes. `docs/site/` holds its configuration. To change the site, change a page in `docs/user/`. The script needs Zensical and Python 3.11 or later, so run it in an environment of its own:

```
python3 -m venv <directory>
<directory>/bin/pip install -r ../docs/site/requirements.txt
<directory>/bin/python tools/build_site.py <output directory>
```

`tools/draw_figures.py` draws the two figures of [Hardware and bench setup](https://github.com/fortunelabs-io/flb-bolis/blob/main/docs/user/hardware.md). To change a figure, change the script and run it again. The script needs fontTools, which the `dev` extra does not install, and a variable font file of Inter 4. Run it in an environment of its own:

```
python3 -m venv <directory>
<directory>/bin/pip install fonttools
<directory>/bin/python tools/draw_figures.py <font file>
```

`tools/extract_chart.py` copies one chart of a report into an SVG file that stands alone. [Read the report](https://github.com/fortunelabs-io/flb-bolis/blob/main/docs/user/read-the-report.md) shows such a chart.

```
.venv/bin/python tools/extract_chart.py <run record> broadcast channel <output file>
```
