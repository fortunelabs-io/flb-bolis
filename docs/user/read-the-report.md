[Home](./README.md) | [Quickstart](./quickstart.md) | [Hardware and bench setup](./hardware.md) | [CLI reference](./cli-reference.md) | [Read the report](./read-the-report.md) | [Troubleshooting](./troubleshooting.md)

# Read the report

The result is the first sentence below the heading "What moved loss": it names each variable that moved loss, or it states that no variable did.

Two facts limit how far you can trust the result. It holds for your two boards in one position and at one baseline. One run does not show that the result repeats, and [a second run](#verify-a-result) can test that.

Three limits apply to every report:

- The results apply to a rate of 1 Mbps `[configured]`.
- The conclusions hold at the baseline of this run.
- The sweep does not test interactions between the variables.

## Results

| Report text | Meaning |
|---|---|
| "These variables moved loss on this pass." | [A variable moved loss](#a-variable-moved-loss) |
| "No variable moved loss on this pass." | [No variable moved loss](#no-variable-moved-loss), which is a valid result |
| "The receiver counted no packet as received in this run" | [No packet arrived](#no-packet-arrived), so the run has no result |
| "This run stopped before the end of its plan." | [The run stopped](#the-run-stopped), so the result is not complete |

## A variable moved loss

A **variable** is the channel, the transmit power, or the payload size. A **value** is one state of a variable, such as channel 8. This example is a part of the report of [run 4119056689](../../evidence/2026-12-28-the-run-options-and-a-lost-cable.md), which had a baseline of channel 6, 15 dBm, and 250 bytes `[configured]`:

> These variables moved loss on this pass.
>
> - Channel: 8 states 0 `[derived]`, 0 `[derived]`, and 0 `[derived]`. 1 states 0.0255 `[derived]`, 0.0170 `[derived]`, and 0.0065 `[derived]`.
>
> The drift band is 0.0010 `[derived]` of first-attempt loss, from 27 baseline cells.
>
> The baseline loss interval runs from 0 `[derived]` to 0.0010 `[derived]`. It drops 6 of those cells at each end.

The paragraphs below explain this example, and their numbers have the same labels.

**Result.** The channel moved loss. Channel 8 lost no packet, and channel 1 lost packets each time. The report names the two channels with the largest difference.

**Numbers.** A loss of 0.0255 is 2.55%, so 51 `[derived]` of 2000 `[measured]` packets did not arrive. The terminal shows the same loss as a percentage. Each channel has three numbers, because Bolis visits each value three times during the sweep.

**Baseline loss interval.** Bolis measures the baseline many times during the sweep. The loss changes a little each time, even though every variable stays the same. The interval shows the usual range of this loss. Bolis omits the lowest quarter and the highest quarter of the baseline cells, so a few unusual cells do not change the interval.

**Drift band.** The drift band is the width of that interval. It shows how much the loss changes while every variable stays the same. A difference that is not larger than the drift band does not count.

**Rule.** A variable moved loss only if two of its values differ in all three visits, and by more than the drift band. In the example, the lowest loss of channel 1 is 0.0065, the highest loss of channel 8 is 0, and the drift band is 0.0010. [The decision record](../adr/2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md) states the full rule.

### Chart

The report draws one chart for each variable. This chart belongs to the same example:

![A chart of the first-attempt loss for the channels 1 to 5 and 7 to 11, with three points for each channel. The three points of channel 1 are above the shaded range. One point of channel 3 is as high as channel 1, and its other two points are lower. All points of channels 8, 9, and 10 are at zero.](./figures/channel-chart.svg)

- **Each point** is one visit. The vertical axis shows the loss, from 0 to 0.0379 in this chart.
- **The vertical line** through a point is the 95% interval of that visit. A shorter line shows a more exact loss.
- **The shaded range** is the baseline loss interval.
- **A missing value** is the baseline itself. This run had channel 6 as its baseline, so the shaded range shows the loss of channel 6.

Channel 3 shows why Bolis makes three visits. One visit of channel 3 lost as much as channel 1, and the other two lost less. A single visit can mislead you.

In the chart of the payload size, open squares show the loss of whole messages. A message larger than 1470 bytes needs more than one packet, and it is lost if one of its packets is lost.

### Recommended action

At this baseline, channel 8 lost fewer packets than channel 1. No second run tested this result, so do not base a product decision on it. The report also does not state why channel 1 lost packets. If a result matters to you, [verify the result](#verify-a-result).

## No variable moved loss

This is a valid result. It states that no variable changed the loss by more than the drift band. This example is a part of [the sample report](https://fortunelabs-io.github.io/flb-bolis/bolis-3.html):

> No variable moved loss on this pass.
>
> The drift band is 0.0005 `[derived]` of first-attempt loss, from 24 baseline cells.
>
> The baseline loss interval runs from 0 `[derived]` to 0.0005 `[derived]`. It drops 6 of those cells at each end.

**Result.** At this baseline and in this position, the channel, the transmit power, and the payload size did not move loss.

**Usual loss.** The link can still lose packets. The baseline loss interval shows the usual loss of the link. If the interval is high, the link loses packets at every value.

A second run repeated this result on a later day. [The page of the sample report](../sample-report/README.md) states both runs and the limits of the result.

## No packet arrived

If the receiver counted no packet as received, the run has no result. No bench run has shown this state. This example is an illustration: the report builder wrote it from the data of a real run with every count of received packets set to 0.

> The receiver counted no packet as received in this run, so this report names no variable.
>
> The drift band is 0 `[derived]` of first-attempt loss, from 24 baseline cells.
>
> The baseline loss interval runs from 1 `[derived]` to 1 `[derived]`. It drops 6 of those cells at each end.

A loss of 1 is 100%. Here, a drift band of 0 means only that every cell lost every packet. [Troubleshooting](./troubleshooting.md#no-packet-arrived) states what to do.

## The run stopped

A run that stopped early keeps the cells that finished. This example is a part of the report of [run 2055572668](../../evidence/2026-12-28-the-run-options-and-a-lost-cable.md), a test of a disconnected USB cable:

> This run stopped before the end of its plan. Reason: cell 67 stopped the run: the host lost the serial port of a board.

Below it, the section "What moved loss" states:

> No condition holds 3 valid visits, so the rule cannot name a variable on this pass.

**Result.** This run has no result. Bolis finished 66 of 108 cells `[measured]`, so no value had its three visits. If a run stops later, some values have three visits, and the report then names the values that it omits.

Correct the cause that the report states. Then start a new run. Do not use a stopped run for a comparison.

## Other report sections

| Section | Content |
|---|---|
| Test condition | The firmware, the baseline, and the fixed settings of the run |
| Declared geometry | Your own description of the bench. Bolis did not check it |
| Loss by variable | One chart for each variable |
| Send-to-callback time | Only in a unicast run: how long each packet took until its acknowledgment, with the retries |
| Coverage and limits | The three limits, and the other run of the pair if the run has one |
| Origin labels | The meaning of the four labels |
| The broadcast passes in run order | Every cell in the order of the sweep, with its loss and its wait share |

The **wait share** is the share of packets that took longer to send than the packet itself needs on the air. It states what the sender sensed. It does not state who used the channel or whether that was WiFi. If two cells have different payload sizes, do not compare their wait shares.

A unicast run has two results, one for each pass. **First-attempt loss** counts every packet that did not arrive the first time. **Post-retry loss** counts the packets that the radio did not deliver after all its retries.

## Labels

Every number in a report has a label that states where the number comes from:

| Label | Meaning |
|---|---|
| `[measured]` | A board counted it or read it during the run |
| `[configured]` | Bolis set it before the run |
| `[derived]` | Bolis computed it from measured values |
| `[declared]` | You typed it, and Bolis did not check it |

In the report, a label is also a link to the run record. These pages use one more label: `[proposal]` marks a design value that no bench run has confirmed.

## Verify a result

Make two runs on two days. Then compare them with `bolis pair`. The two runs are a **verification pair**.

1. Choose two run IDs, such as 101 and 102.
2. Start the first run. It names its own ID, the ID of the second run, and the position of the boards:

   ```bash
   bolis run /dev/ttyUSB0 /dev/ttyUSB1 --run-id 101 --pair 102 --distance "20 cm"
   ```

3. Remove both boards. Then place them again in the same position.
4. On a later day in UTC, start the second run with the two IDs exchanged and the same description:

   ```bash
   bolis run /dev/ttyUSB0 /dev/ttyUSB1 --run-id 102 --pair 101 --distance "20 cm"
   ```

5. Compare the two records:

   ```bash
   bolis pair bolis-101.json bolis-102.json
   ```

The verdict is the first line:

```text
Verdict: the pair of run 101 and run 102 passes.
```

The pair passes if three conditions hold:

- Each run has three valid visits of every value.
- The baseline loss intervals of the two runs overlap.
- Both runs name the same variables, or both name none.

A pair that passes shows that the result repeated with these boards, in this position, on another day. It does not show that the result holds for other boards or in another place. A pair that does not pass does not show the reason. The position, the radio environment, or both can have changed.

## Compare two reports

You can compare two reports if all of these conditions hold:

- **Both runs are complete.** Neither report states that its run stopped or that no packet arrived.
- **The baseline is the same.** Compare the channel, the transmit power, and the payload size in the section "Test condition".
- **The mode is the same.** Compare the same kind of loss. First-attempt loss and post-retry loss are different quantities.
- **The position is the same.** Both reports declare it. If you want to test another position or another enclosure, change that one thing only.

Even then, a difference between two reports has more than one possible cause, because Bolis does not control the radio environment. Repeat both runs before you trust the difference.

Next step: if your result matters for a decision, [verify the result](#verify-a-result).
