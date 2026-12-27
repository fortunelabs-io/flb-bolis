# The pilot of the weaker pair

This file holds the pilot that chooses the geometry of a verification pair in which a variable moves loss. The passes of the pilot do not enter the pair.

The section "The rule" was committed before the first pass of the pilot. The commit history of this file shows the order.

## The rule

The pilot aims at transmit power. The power set value of 8 had the highest loss of the swept power set values in the second run of the last pair ([`2026-12-25-the-second-run-of-the-new-pair.md`](./2026-12-25-the-second-run-of-the-new-pair.md)).

**The passes.** Each distance has three rounds. Each round holds one broadcast pass at each of the power set values 8, 44, and 80 `[configured]`, on channel 1 with a payload of 128 bytes and 2000 frames `[configured]`. The order of the three values rotates from one round to the next. The rounds start 270 s apart `[configured]`, which is about one third of the duration of a run of the default plan. Loss on this bench arrives in windows of time, so three adjacent passes can all fall into one window.

**The test.** A distance qualifies when both conditions hold for the first-attempt loss:

- Each of the three passes at the power set value of 8 loses at least 0.05 `[proposal]`.
- Each of the three passes at the power set value of 80 loses at most 0.001 `[proposal]`.

The test reads each pass and not the mean, because the rule for moved loss needs all three visits of a condition to agree ([`2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md`](../docs/adr/2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md)). The passes at the power set value of 44 have no limit. They state the loss at the baseline of the pair.

**The distances.** The pilot starts at 20 cm and doubles the distance after each distance that does not qualify, for as long as the bench has space. Each distance gets one set of three rounds. The first distance that qualifies is the geometry of the pair, and the pilot stops there.

**An invalid pass.** The host runs an invalid pass again once, as it does in a run. If the second attempt is also invalid, the distance does not qualify.

**No geometry.** If no distance qualifies, the pair does not start, and this file states why.

**The evidence.** This file states every pass of the pilot, which includes the passes at a distance that did not qualify.
