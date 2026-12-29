# Bolis host package

The Python package `bolis` on PyPI. It holds the CLI, the flasher, the control line codec, and the sweep plan. It supports Python 3.10 and later.

The package sends nothing off the machine of the user (specification section 7).

## Development setup

Run every command in this section from the `host/` directory.

A system Python may resolve to the Python environment of an ESP-IDF checkout, which carries neither `pytest` nor `mypy`. Create a virtual environment for the host package instead, and install the package into it in editable mode with the `dev` extra:

```
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
```

`.gitignore` excludes `.venv/`. Activate the environment, then run the checks that the root `CLAUDE.md` names:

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

`tools/bench_session.py` drives one bench spike session over the control line and writes its observations as JSON. The CLI offers `flash`, `run`, and `pair`, and a spike needs one command at a time with its own frame budget, so the script sends `hello`, `role`, `cell`, `go`, and `stats` in the order that [`docs/bench-spike.md`](../docs/bench-spike.md) section 3 states. It needs two flashed nodes on two serial ports.

```
.venv/bin/python tools/bench_session.py /dev/ttyUSB0 /dev/ttyUSB1 \
    --out observations.json --run-id 20261204
```

The first port takes the sender role. `--facts` selects the facts to run, such as `--facts 1,3`, which skips the pass of fact 2 that crosses 78,000 frames and takes about two and a half minutes. `--channel`, `--power`, `--payload`, and `--frames` set the condition of each cell.

The script writes no evidence file. A number carries `[measured]` only when a file in [`evidence/`](../evidence/) states its provenance, and a person writes that file ([`evidence/README.md`](../evidence/README.md)). No output of the script holds a MAC address.

`tools/moved_loss_simulation.py` compares options for the rule for moved loss on a simulated bench, and it produces the table of [`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](../docs/adr/2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md). It needs no node and it reads no run record. It is a model, so no number that it prints is a measurement of a link.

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
