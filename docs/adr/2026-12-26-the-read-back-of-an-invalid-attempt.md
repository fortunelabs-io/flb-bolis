# The read-back values of an invalid attempt

Date: 2026-12-26
Status: Accepted

## Context

Each entry of `cells` in a run record is one attempt. Its `condition` section states what the host asked for. Its `read_back` section states what a node reported in its `cell` reply: the channel, the payload size, and the transmit power that the radio reports. [`2026-10-01-number-origin-labels.md`](./2026-10-01-number-origin-labels.md) reserves the label `measured` for a value that was counted or read on a node during the run.

`schema/run-record.schema.json` required `read_back` in every entry, and an attempt can fail before any `cell` reply arrives. The host filled the gap. For every invalid attempt it copied the requested values into `read_back` and labeled them `measured`, also when a reply had arrived.

A test with scripted replies reproduced the defect on 2026-12-26. The host asked for the power set value 44, and the node reported 40. The attempt then failed, and its entry stated 44 with the label `measured`. The record contradicted the node.

The run record now keeps each failed attempt beside its rerun, so each failed attempt carries such values. The 8 run records at hand on 2026-12-26 held 513 entries, and none of them was invalid `[measured]`.

[`2026-11-12-run-record-format.md`](./2026-11-12-run-record-format.md) states that a change to a rule of the format needs a new record. If nothing was decided, the first failed attempt on a bench would put a value that no node reported into a record under the label that a reader trusts most.

## Alternatives considered

- The requested values with the label `configured`, which repeats the `condition` section under a name that means a report of the node.
- A `null` value under each key, which puts the label `measured` on a value that no node read.
- A `null` in place of the section, which adds a second form of absence to a format that leaves out a key without a value.
- No `read_back` in any invalid attempt, which drops values that a node did report, and those values can explain the failure.
- A fifth label for an assumed value, which changes the label set of every number to describe a value that no reader needs.
- A `read_back` section that is optional in every entry, which accepts a valid attempt that lost its reply through a fault.
- A rise of `record_version` to 2, which makes every reader accept two versions for a rule that the stored records already meet.

## Decision

**A valid attempt.** An entry whose `valid` is true states `read_back`, as before.

**An invalid attempt.** An entry whose `valid` is false states `read_back` when the receiver accepted the `cell` command of that attempt. The section then holds the values of that reply. If no reply arrived, or if the receiver refused the command, no node reported a value, and the entry has no `read_back` section. The host never fills the section from the condition, from another attempt, or from another cell.

**The source.** `read_back` keeps its source, which is the `cell` reply of the receiver.

**The schema.** The schema requires `read_back` in a valid entry and permits it in an invalid one. A section that is present holds all three keys with the label `measured`, as before.

**The version.** `record_version` stays at 1. That version rises when a key changes meaning, moves, or leaves the format. `read_back` keeps its meaning and its place, and the host now follows that meaning.

This record amends [`2026-11-12-run-record-format.md`](./2026-11-12-run-record-format.md), which keeps `Status: Accepted`.

## Consequences

- Every value in `read_back` is a value that a node reported.
- A reader of an invalid entry checks that `read_back` is present before it reads the section.
- An absent section states that the receiver reported no value in that attempt. `invalid_reason` states what ended the attempt.
- The values state what the receiver held when it accepted `cell`. A receiver that reset later in that attempt no longer holds them.
- The report and `bolis pair` do not change, because neither one reads `read_back`.
- The schema cannot check that a value came from a node. The tests of the host check it with a reported value that differs from the requested one.
- A host from before this change refuses a record without the section, because its schema requires it. No release has shipped, so this reaches source checkouts alone.
- A record that such a host wrote can hold the copied values in an invalid entry, and nothing in that record marks them. Do not quote `read_back` from an invalid entry of such a record.
- The firmware does not change, and `proto` does not rise.
- This record does not decide whether an attempt whose counters disagree keeps those counters.
- The schema, the host, their tests, and section 7 of [`docs/design.md`](../design.md) change together, after this record reaches `Accepted`.
