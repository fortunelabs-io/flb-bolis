# The stated run ID and the pair link of a run

Date: 2026-12-04
Status: Proposed

## Context

The run record format required `verification_pair_run_id` in the `run` section of every record, and the field held the run ID of the other run of a verification pair ([`2026-11-12-run-record-format.md`](./2026-11-12-run-record-format.md)). `host/src/bolis/orchestrator.py` wrote `null` into that field on every run, and `bolis run` carried no option that set it. A pair of runs therefore produced two records that named no pair.

Thinkbook section 9 and [`docs/design.md`](../design.md) section 9 stated that the `run` section of each record links to the other run of the pair. Both records of a pair carry the link, not one of them.

[`2026-11-12-frame-header-encoding.md`](./2026-11-12-frame-header-encoding.md) stated that the host draws the run ID with `random.getrandbits(32)` before a run starts, and that it draws again when the value matches a record of the directory it writes to. The host therefore learned the run ID of a run at the moment that run started. The first run of a pair could not name a run that had not started, and its record was written before the second run existed.

`host/tools/bench_session.py` already took the run ID as a required option, and the first bench session ran with the run ID 20261204 `[configured]` ([`evidence/2026-12-04-the-first-bench-session.md`](../../evidence/2026-12-04-the-first-bench-session.md)). A stated run ID had reached hardware through a developer script, and the CLI offered no way to state one.

WP-0009 runs the verification pair, which is the fifth fact of the bench spike. A pair costs two calendar days at the least, because the second run starts on a later calendar day ([`2026-10-01-reproducibility-verification.md`](./2026-10-01-reproducibility-verification.md)).

If nothing was decided, the pair would spend those two days and write two records that contradict the design, and a correction would cost a second pair.

## Alternatives considered

- Add `--pair` to the second run alone and leave the first record at `null`, which contradicts the rule that the record of each run links to the other run.
- Add `--pair` to the second run and write the pair ID into the first record afterward with a developer script, which edits a record that a bench session already produced.
- Let the user state the run ID of each run beside the pair, so each record carries the link when the host writes it.
- Derive the run ID from the clock of the host, which removes the draw and still leaves the first run unable to name the second.
- Hold the first run inside the host until the second run ends and write both records then, which needs state that outlives two invocations and two calendar days.
- Carry a pair identifier that is not a run ID, which adds a key to a format whose field inventory the run record format record settled.

## Decision

**The options.** `bolis run` accepts `--run-id <id>` and `--pair <id>`. Each one takes an unsigned integer of 32 bits, which is the range that a run ID already holds.

**The draw.** A run that states no `--run-id` draws the value as [`2026-11-12-frame-header-encoding.md`](./2026-11-12-frame-header-encoding.md) states. A run that states `--run-id` uses the stated value, and the host refuses a value that a record of the output directory already names. The uniqueness check of that record therefore covers a stated value and a drawn value alike.

**The amendment.** This record amends the run ID clause of [`2026-11-12-frame-header-encoding.md`](./2026-11-12-frame-header-encoding.md). The draw stays the behavior of a run that states no ID, and the reason that record gave for it stands: the value needs uniqueness across runs and holds no secret. A stated value is a value that the user gave, and the host derives it from no device, so [specification section 7](../fortunelabs_bolis_spec.md#7-data-handling) holds. The amended record stays `Accepted` and is not edited, as [`docs/adr/README.md`](./README.md) states for an amendment.

**The pair.** `--pair` states the run ID of the other run of the pair, and the host writes that value into `verification_pair_run_id`. A run that states no `--pair` writes `null`.

**The crossed values.** The two runs of a pair state crossed values. The first run states its own ID and the ID that the second run will take, and the second run states the reverse. Both IDs are therefore chosen before the first run starts.

**No existence check.** The host does not check that a pair ID names a record it can read. The second run of a pair starts on a later calendar day, and its record can sit in another directory, so a check would refuse the first run of every pair.

**The refusals.** The host refuses a value outside 0 to 4294967295 in either option. The host refuses a `--pair` equal to the run ID of the same run, because a run is not the other run of its own pair.

## Consequences

- Each record of a pair carries the link to the other run when the host writes it, so no record is edited after a bench session produced it.
- A verification pair needs both run IDs chosen before the first run starts.
- The host accepts a pair ID that names no record, so a mistyped digit produces a link that resolves to nothing. [`2026-11-18-the-verification-pair-in-a-report.md`](./2026-11-18-the-verification-pair-in-a-report.md) already asks a reader to watch a pair ID whose record the user does not hold.
- A stated run ID reaches the `role` command, the frame header, the record, and the file name as one value, which the run record format record requires.
- The uniqueness check reads the output directory alone, so a stated value can repeat a record that sits in another directory, and the host does not see that repeat.
- A run that states neither option behaves as it did before this record.
- A run ID carries whatever meaning the user gave it, such as a date, and no part of Bolis reads that meaning.
- The CLI and `host/tools/bench_session.py` agree after this record, because the developer script already takes a stated run ID.
- Watch whether this record counts as an amendment of the frame header encoding record or as a change to it. The draw stays in place for a run that states no ID, and the clause that made the draw the only path no longer holds. An amendment adds to an accepted record. A change needs a superseding record instead, and this point is open until the status line of this record settles it.
