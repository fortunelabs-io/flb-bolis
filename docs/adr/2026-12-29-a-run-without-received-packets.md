# A run without received packets

Date: 2026-12-29
Status: Proposed

## Context

Two nodes that do not hear each other complete a sweep. The sender sends every frame, the receiver counts 0 packets, and every pass is valid under [`2026-12-26-the-rssi-of-a-pass-without-packets.md`](./2026-12-26-the-rssi-of-a-pass-without-packets.md). Every condition then states a loss ratio of 1. The Wilson intervals of all conditions overlap, so the rule for moved loss of [`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](./2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md) names no variable.

A check on 2026-12-29 used `main` at `f6e7b0a` and copies of the records of runs 3 and 4, with each `packets_received` changed to 0 and each ratio changed to 1. The copies are not measurements.

| Input | Output of the host |
|---|---|
| The end of one such run | `Success`, "no variable moved loss", and a baseline loss interval of 100% to 100% `[derived]` |
| A pair of two such runs | The pair passes |
| A pair of one such run and one normal run | The pair does not pass, and the only condition that fails is the overlap of the intervals |

The first condition of the pass test counts valid visits. It does not show that a run without packets could name no variable. During the sweep, each cell with 0 received packets leaves one line. With `--quiet`, the command prints no such line.

No bench run has met this state. The 17 run records of the bench up to 2026-12-29 hold no valid pass with 0 received packets `[derived]`.

`packets_received` does not count every packet that reached the receiver. `foreign_packets`, `corrupt_packets`, and `dropped_packets` count the others. A corrupt packet matched the run, the cell, and the pass. A count of 0 in `packets_received` therefore does not show that no packet arrived.

If nothing was decided, the first release would state a success to a user whose two boards do not hear each other, and a pair of two such runs would count as reproduced.

## Alternatives considered

For the runs that the rule covers:

- Keep the present rules and rely on the lines of the sweep, which `--quiet` removes and which the report and a pair do not state.
- Apply the rule to a run whose loss exceeds a threshold, which also covers a run with a few received packets. No source gives a value for that threshold.
- Apply the rule to each pass alone, which fails a unicast run whose other pass received packets and holds a result.
- Mark each pass with 0 received packets as invalid, which reverses `2026-12-26-the-rssi-of-a-pass-without-packets.md` and hides the condition that lost the most.
- Stop the sweep after the first cells without packets, which loses the conditions at which the link can return.
- Apply the rule to a run in which no valid pass counted a received packet.

For the text:

- State that no packet arrived, which is false when one of the other three counters is above 0.
- Name a cause, such as an absent antenna, which the counters cannot separate from another cause.
- State that the receiver counted no packet as received, and state each of the other three counters that is above 0.

For the exit status of `bolis pair`:

- Status 1, which states that the two records have no verdict. The two records form a pair, and the test can read both.
- Status 3, which states that the pair does not pass.

For the exit status of `bolis run`:

- Status 1, which states that an error stopped the run. No error stopped it.
- A new status, which separates this run from a run with too few valid visits. That run also states `Failed` and exits with status 0.
- Status 0, because the sweep reached the end of its plan.

For the run record:

- A new key that states the finding, which repeats what `packets_received` states and changes the format.
- No change to the format.

## Decision

**The run without received packets.** A run is a run without received packets when it holds at least one valid pass and `packets_received` is 0 in every valid pass. The rule reads the broadcast passes and the unicast passes together. If one valid pass counted 1 packet or more, the present rules apply without a change. If a run holds no valid pass, the present rules apply as well.

**The finding.** The host states one finding for such a run: the receiver counted no packet as received. This finding precedes the test of the visits and the rule for moved loss, so the host names no variable. One function of the report builder computes the finding. The terminal, the report, and `bolis pair` read it from that function. The finding names no cause.

**The other counters.** If `foreign_packets`, `corrupt_packets`, or `dropped_packets` is above 0 in a valid pass, the terminal and the report state its sum over the valid passes with the label `[derived]`. A counter with a sum of 0 adds no text.

**The end of the run.** The first line of a complete run states `Failed`. The result states the finding. The next step tells the user to check the antenna of each board and the distance between the boards, and then to start the run again. It does not offer a verification pair. `bolis run` exits with status 0.

**The report.** The report states the finding in the paragraph of each pass, in place of the sentence about moved loss. This applies to a complete run, to a stopped run, and to a stored record with the plan `grid`. The charts, the baseline loss interval, and the drift band stay, because they state what the record holds.

**The pair.** A pair that holds a run without received packets does not pass. `bolis pair` exits with status 3 and names each such run and the finding as the reason. It does not compare the two lists of variables, because such a run can name none. The checks that decide whether two records form a pair come first and do not change. The output for every other pair does not change.

**The format.** No key changes, so `record_version` stays at 1 and `proto` stays at 2.

This record amends three records, and each one keeps `Status: Accepted`:

- [`2026-12-26-the-rssi-of-a-pass-without-packets.md`](./2026-12-26-the-rssi-of-a-pass-without-packets.md), in the sentence that the report and `bolis pair` read a ratio of 1 as they read any other. That sentence stays true for a run in which one valid pass counted a packet. The validity of a pass does not change.
- [`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](./2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md), in the pass test of a pair, which gains this condition, and in the rule for moved loss, which does not apply to such a run.
- [`2026-10-01-reproducibility-verification.md`](./2026-10-01-reproducibility-verification.md), in the pass test of a pair.

## Consequences

- A user whose two boards do not hear each other reads `Failed` in the first line at the end of the run, also with `--quiet`.
- No pair with a run without received packets passes.
- One received packet in one valid pass keeps the present rules. A copy of run 3 with one normal cell and 107 cells without packets still states `Success`. A limit for such a run needs a value from a source or from bench runs, and it needs a new record.
- A script that reads only the exit status of `bolis run` does not learn of this state. It reads the first line of the output or the run record.
- A report that the host builds again from a stored record can state this finding where an earlier report named no variable. No stored record of the bench meets the rule.
- A sweep without packets still runs to the end of its plan.
- The firmware, the schema, and the run record format do not change.
- The host, its tests, and sections 4, 8, and 9 of [`docs/design.md`](../design.md) change together, after this record reaches `Accepted`.
- The change to the host does not merge while this record carries `Proposed`.
- Watch the first bench run that meets the rule. The text and the advice come from no such run.
