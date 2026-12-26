# The reset of a node during a run

Date: 2026-12-26
Status: Proposed

## Context

[`2026-11-12-serial-transport-reply-timeouts.md`](./2026-11-12-serial-transport-reply-timeouts.md) stated how the host learns of a reset. A `hello` banner that arrives while a command is outstanding names the reset, and the run then marks the cell invalid and reruns it once. Thinkbook section 11 and section 10 of [`docs/design.md`](../design.md) stated the same detection, and the host implemented it. The firmware wrote no banner. `components/bolis/src/bol_console.c` wrote a `hello` reply for a `hello` command alone, and no record stated which `seq` a banner carries.

A reset therefore reached the host in two other forms:

- A sender that reset during a pass fell silent, and the host ran the cell again.
- A receiver that reset during a pass lost its cell, and it refused `stats` with `ESP_ERR_INVALID_STATE`. The host read that refusal as an error, and the run stopped.

The records also stated no response to a rerun that ends in a reset. The host kept the pass invalid and continued. It sent the next `cell` to a node that held no role, the node refused it, and the run stopped with a reason that did not name the reset.

The source of both sides shows this behavior. A model of a node with the state rules of `components/bolis/src/bol_node.c` reproduced it against the host on 2026-12-26. The same model tested a banner. If the opening of a port reset a node, its banner stopped the run before the first cell. If both nodes reset in one pass, the banner of the second node ended the rerun. No bench run has tested a reset.

If nothing was decided, the change that repairs the receiver case would fix by accident a `seq` value in the wire contract and the response to a second reset.

## Alternatives considered

- A `hello` banner with the reserved `seq` 4294967295, which is the detection that the accepted record names. It needs new firmware, a rule for the banner of an ordinary start, and an exchange that separates the banner of a second node from a new reset. If the host does not read that banner, the refusal is the only signal that remains.
- A banner with `seq` 0, which the host cannot separate from the reply to its first command.
- A banner without `seq`, or under a new reply name, which changes the wire contract.
- A banner and a refusal together, which gives one event two rules.
- An identifier of each start in every reply, which spends bytes of the `stats` reply, the widest line of the contract, on a fact that a refusal states already.
- Every silent pass read as a reset, which hides a node that stalled.
- A run that stops when the rerun ends in a reset, which ends the sweep at the condition that resets the node and loses every cell after it.

## Decision

**The signal.** A node states its reset when it refuses a command. `role` gives a node its role, and `cell` gives it its cell and its pass. A reset clears all three. Until the host sends them again, the node answers `cell`, `go`, and `stats` with `ok` set to false and `err` set to `ESP_ERR_INVALID_STATE`. The firmware already answers this way. On these three commands, that code means that the node does not hold the state that the command needs, and it has no other meaning.

The host sends a node its role before its cell, and its cell before `go` and `stats`, and it reads the reply to each command. During a run, only a reset removes that state, so the host reads this refusal as a reset. It marks the pass invalid and runs it again once, as thinkbook section 11 states.

**No banner.** A node writes no control line that no command asked for, so no `seq` value is reserved. A start before the run needs no rule, whether the node got power or the opening of its port reset it. The host sends `hello` and `role` first, and neither command needs a state.

**A silent pass.** Silence does not name its cause. After a silent `go`, the host sends `stats` for that pass to the sender, and it reads one of three results:

- The sender refuses with `ESP_ERR_INVALID_STATE`. The attempt ended in a reset.
- The sender gives any other reply. The attempt ended in silence.
- The sender gives no reply to `stats` or to its one retry. The attempt ended in silence, the run stops, and the host keeps the partial record.

**The roles after a failed attempt.** After an attempt that ended in a reset or in silence, the host sends `role` to both nodes before the next `cell`, with the run ID of the run. This rule holds before a rerun and before the next pass. `role` needs no state, so a second node that reset in the same pass takes its role as the first one does. Two nodes that reset in one pass cost one rerun.

**A rerun that ends in a reset.** The pass stays invalid, the record holds both attempts, and the run continues with the next pass. A refusal is a reply, so the node runs and can measure the next condition. A node that does not start again gives no reply to `role`, and that timeout stops the run. A rerun that ends in silence stops the run, as before.

**The contract version.** `proto` stays at 2. No key, no command, and no reply changes.

This record amends [`2026-11-12-serial-transport-reply-timeouts.md`](./2026-11-12-serial-transport-reply-timeouts.md), which keeps `Status: Accepted`. It replaces two of its statements. A refusal names a reset, and a `hello` banner does not. A silent rerun stops the run only when the sender did not reset.

## Consequences

- A receiver that resets during a pass costs one rerun, and the run continues.
- The firmware does not change, so a node needs no new image.
- A node that reset refuses `stats`, so no counter of an interrupted pass enters the record as a valid result.
- The host learns of a receiver reset after the pass ends, because it sends the receiver no command during a pass.
- A reset between two passes reaches the host at the next `cell`, and it costs that pass its first attempt.
- A swept condition that loses a visit to two resets leaves the list of [`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](./2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md). The report names that condition, and a verification pair with that run does not pass.
- A run that loses passes this way still states `complete`. Watch for a run with few valid passes, because a weak supply can reset a node at every condition.
- A node that needs longer to start than the short timeout and its one retry stops the run. No run has measured that time. The first bench test of this rule measures it.
- A reset that cuts a control line in two still stops the run, because the host refuses a control line that it cannot parse.
- A refusal does not state why the node reset. A key for that reason needs its own record.
- A firmware change that returns `ESP_ERR_INVALID_STATE` from `cell`, `go`, or `stats` for another cause breaks this rule and needs a new record.
- The host drops its check for a banner. The host, its tests, and section 10 of [`docs/design.md`](../design.md) change together, after this record reaches `Accepted`.
- Thinkbook section 11 states the refusal in place of the banner in its next version.
