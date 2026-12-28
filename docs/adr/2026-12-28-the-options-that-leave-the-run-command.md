# The options that leave the run command

Date: 2026-12-28
Status: Proposed

## Context

[`2026-11-10-run-plan-resolution.md`](./2026-11-10-run-plan-resolution.md) gave `bolis run` two options that select a plan. `--limit` selected the packet payload limit, 250 or 1470 bytes. `--plan` selected `default` or `grid`. [`2026-10-01-local-one-variable-sweep.md`](./2026-10-01-local-one-variable-sweep.md) made the full grid an option that the user selects. No bench run used `--limit 250` or `--plan grid`. A review of the source before the first release found that neither one did what [`docs/design.md`](../design.md) stated.

**The limit.** The value of `--limit` never reached a node. The `cell` command carries no payload limit, and the firmware uses `ESP_NOW_MAX_DATA_LEN_V2`, which is 1470 bytes, in every pass. The option changed the payload list alone. A message of 251 bytes therefore left in one packet, and `docs/design.md` stated that the firmware splits it at 250 bytes. That split causes the step in message loss that the payload list for 250 bytes targets. The host raised no error, and the record stated that payload list beside a measured limit of 1470 bytes.

**The grid.** The grid plan holds 968 cells `[configured]`. The host expected about 4.4 hours for one pass of each cell `[derived]`, from the airtime of the cells and 1.8 s per pass `[proposal]`. `docs/design.md` stated about 1.7 hours. The grid visits each cell once, so its report names no variable. A chart holds a cell only when the cell differs from the baseline in exactly one variable. With the fallback baseline, 8 of the 968 cells do `[derived]`. With a baseline on the grid, 27 cells do `[derived]`.

`proto` 2 has not shipped. A key that arrives before it ships costs no rise of `proto`, and a key that arrives after it ships costs version 3. If nothing was decided, the first release would offer an option that states a false condition and an option whose report leaves out most of its cells.

## Alternatives considered

- A limit key in the `cell` command before the first release, which costs no rise of `proto`. It changes the firmware and the contract that the first release fixes, and it needs its own bench evidence.
- `--limit` as it is, with a text that states its effect, which keeps a payload list whose step cannot occur.
- `--limit` with 1470 as its only value, which selects nothing.
- `--plan grid` with a report that shows every cell, which tests interactions. Specification section 4 puts that test out of scope.
- `--plan grid` as it is, with a text that states its limits, which offers a run of hours whose report charts at most 27 of 968 cells.
- `--plan` with `default` as its only value, which keeps a command that states it and selects nothing.
- Both options accepted and left out of the help text, which keeps the two defects and hides them.

## Decision

**The command.** `bolis run` accepts neither `--limit` nor `--plan`. A command line that states one of them ends with exit status 2, as every unknown option does. The help text names neither one.

**The sweep.** Every run follows the default plan, with the payload list for the limit of 1470 bytes: 14, 250, 251, 1469, 1470, 1471, 2940, and 2941 bytes.

**The host.** The host drops the code that only the two options use, which includes the builder of the grid plan.

**The stored records.** The run record format does not change, and `record_version` stays at 1. `run.plan` still permits `grid`, and a new record states `default`. The report builder still reads a record with the plan `grid`. `bolis pair` still reads a record with the payload list for 250 bytes, and it still refuses a record with the plan `grid`. The grid rule of [`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](./2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md) still governs the report of such a record.

This record amends two records, and each one keeps `Status: Accepted`:

- [`2026-11-10-run-plan-resolution.md`](./2026-11-10-run-plan-resolution.md), in `--limit` and `--plan`. Its rules for `--print-plan`, the baseline, and the seed do not change.
- [`2026-10-01-local-one-variable-sweep.md`](./2026-10-01-local-one-variable-sweep.md), in the full grid as an option. The default sweep does not change.

## Consequences

- Every option of `bolis run` that selects a condition reaches the nodes.
- A later return of `--limit` needs a key in the `cell` command and a firmware that reads it. After `proto` 2 ships, that key raises `proto` to 3.
- The host refuses a node whose `proto` differs, so that return also needs a new image on both nodes.
- A later return of `--plan grid` changes neither the control line nor the run record format. It needs a decision on what its report states.
- Bolis does not show the loss of a message that an application splits at 250 bytes. The user documentation of the first release states this limit.
- The default payload list keeps 250 and 251 bytes. In that list, both sizes travel in one packet.
- A script that states `--plan default` fails with exit status 2. No release has shipped, so this reaches source checkouts alone.
- Evidence files keep the commands that their sessions used, because an evidence file is never edited.
- A record that a run with `--limit 250` wrote states a payload list that does not match its payload limit. Do not read its message loss as the loss of a split at 250 bytes.
- The firmware does not change.
- The host, its tests, specification section 4, and sections 4 and 6 of [`docs/design.md`](../design.md) change together, after this record reaches `Accepted`.
- Thinkbook section 8 drops both options in its next version.
