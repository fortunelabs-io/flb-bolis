# The RSSI of a pass that received no packet

Date: 2026-12-26
Status: Accepted

## Context

[`2026-11-13-the-receiving-loop-of-a-pass.md`](./2026-11-13-the-receiving-loop-of-a-pass.md) states that a pass that received no packet states no RSSI. The firmware follows that rule. The `stats` reply of such a pass carries no `rssi_min_dbm`, no `rssi_mean_dbm`, and no `rssi_max_dbm`.

The host did not follow it. `schema/run-record.schema.json` required the three keys in every receiver section, and the host read them from every `stats` reply without a check. A pass with 0 received packets therefore raised a `KeyError`. The sweep keeps the finished cells when a Bolis exception stops it, and a `KeyError` is not one. The host wrote no record, and every finished cell was lost.

A test with scripted replies reproduced this failure on 2026-12-26. No bench run has met it, because every pass of runs 1 to 4 received at least 1739 packets `[measured]`. A sweep meets it at a condition where the link fails.

[`2026-11-12-run-record-format.md`](./2026-11-12-run-record-format.md) states that a change to a rule of the format needs a new record. If nothing was decided, the change that removes the failure would fix by accident how every stored record states a pass that lost every packet.

## Alternatives considered

- A `null` value under each key, which puts the label `measured` on a value that no node read.
- A placeholder number, such as 0 or -128, which a reader cannot separate from a value that a node read.
- An invalid pass, which states no loss, so the result cannot name the variable that moved loss the most and a verification pair with that condition cannot pass.
- Three keys that are optional on every pass, which accepts a reply that lost its RSSI through a fault.
- A new key that counts the packets behind the three values, which costs version 2 of the format and repeats `packets_received`.
- A run that stops at such a pass and keeps the finished cells, which ends the sweep at the condition with the largest loss.
- A rise of `record_version` to 2, which makes every reader accept two versions for a rule that every stored record already meets.

## Decision

**The keys.** A receiver section states `rssi_min_dbm`, `rssi_mean_dbm`, and `rssi_max_dbm` when its `packets_received` is 1 or more. It states none of the three when its `packets_received` is 0. The absent key follows the rule that [`2026-11-13-loss-quantities-in-a-cell.md`](./2026-11-13-loss-quantities-in-a-cell.md) applies to a ratio whose denominator is zero. The schema enforces both halves of the rule.

**The validity.** A pass that ran to its end and received 0 packets is valid. If the sender sent packets, a broadcast pass states a `first_attempt_loss` ratio of 1. The report and `bolis pair` read that ratio as they read any other.

**The version.** `record_version` stays at 1. That version rises when a key changes meaning, moves, or leaves the format. The three keys keep their meaning and their place. No earlier host could write a record of such a pass, so every stored record meets this rule without a change.

**The check of a reply.** The host checks the rule when it reads the `stats` reply, before the pass enters the record. A reply that breaks the rule, or that lacks another counter of its node, stops the run, and the host keeps the record of the cells that ran. A check at the write alone would refuse the whole record after the sweep.

This record amends [`2026-11-12-run-record-format.md`](./2026-11-12-run-record-format.md), which keeps `Status: Accepted`.

## Consequences

- A sweep continues after a condition at which the link fails, and the result can name the variable behind it.
- A reader of a record reads `packets_received` before it reads an RSSI.
- A host from before this change refuses a record that holds such a pass, because its schema requires the three keys. No release has shipped, so this reaches source checkouts alone.
- The firmware does not change, and `proto` does not rise.
- The schema, the host, their tests, and section 7 of [`docs/design.md`](../design.md) change together, after this record reaches `Accepted`.
- A record states that a pass received 0 packets, and it does not state the cause. Watch the first bench run that holds such a pass, because a receiver that stopped listening and a link that lost every packet can produce the same counters.
