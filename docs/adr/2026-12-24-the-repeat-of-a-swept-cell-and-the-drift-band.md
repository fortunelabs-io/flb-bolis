# The repeat of a swept cell and the drift band

Date: 2026-12-24
Status: Accepted

## Context

The verification pair of 2026-12-21 and 2026-12-22 did not pass, and its evidence asked whether the drift band can carry the rule for moved loss ([`2026-12-22-the-second-run-of-the-verification-pair.md`](../../evidence/2026-12-22-the-second-run-of-the-verification-pair.md)). [`2026-11-16-the-drift-band-and-the-record-link-of-a-report.md`](./2026-11-16-the-drift-band-and-the-record-link-of-a-report.md) fixed the band as the highest baseline ratio minus the lowest. One baseline cell of 0.0325 in run 2 therefore set a band of 0.0320, while the other 7 baseline cells read 0.0040 or less. That band hid a channel difference of 0.0080. The band of run 1 was 0.0005.

A band that ignores an outlier did not solve the problem alone, because swept cells hold outliers too. Channel 4 read 0.0085 in run 1 and 0.0005 in run 2. Channel 2 read 0 in run 1 and 0.0080 in run 2. The loss of run 2 also followed the run order. Cells 4 to 11 sent 22% of the packets and held 620 of the 829 lost packets, and the three payloads with the highest loss ran inside that window. The payloads of 1469 bytes and 1470 bytes differ by 1 byte. The first ran outside the window and lost 0.0190, and the second ran inside it and lost 0.1305. The run record of run 2 states these counts, and its SHA-256 is `c26a7a59ebb469d54131f6d3443a3597fb97f2939db8346e49993f63cc34ec46`.

The default plan of [`2026-10-01-local-one-variable-sweep.md`](./2026-10-01-local-one-variable-sweep.md) visits each swept condition once. One visit cannot show whether a loss follows the condition or the moment at which the cell ran. The rule compares the lowest cell and the highest cell of a variable, so it selects the cells that a disturbance reached.

[`2026-10-01-reproducibility-verification.md`](./2026-10-01-reproducibility-verification.md) requires that the baseline loss intervals of the two runs overlap, and it did not define the interval of a run. A run holds several baseline cells, and each one holds its own Wilson interval.

A simulation compared the options. It is a model and not a run. [`host/tools/moved_loss_simulation.py`](../../host/tools/moved_loss_simulation.py) holds it, and the table comes from its default options: 2000 runs per share and seed 20261224. Each cell draws its background loss from the 7 lower baseline cells of run 2. A burst covers 8 adjacent cells and starts once per 36 cells on average. The first figure of each pair comes from a bench where a burst reaches every cell. The second figure comes from a bench where a burst reaches only channels 1 to 4 at a power set value of 44 or less, which are the conditions that lost packets in the window of run 2.

| Visits, frames per visit, and baseline cells that the band drops at each end | Names a variable without an effect | Two runs name one list | Finds a payload loss of 0.01 | Finds a payload loss of 0.02 |
|---|---|---|---|---|
| 1 visit, 2000 frames, none dropped (the current rule) | 0.73, 0.64 | 0.15, 0.19 | 0.66, 0.67 | 0.68, 0.65 |
| 1 visit, 2000 frames, one quarter dropped | 0.96, 0.95 | 0.33, 0.21 | 0.97, 0.97 | 0.97, 0.97 |
| 1 visit, 2000 frames, nearest baseline cells as the reference | 0.99, 0.99 | 0.57, 0.58 | 0.97, 0.98 | 0.98, 0.98 |
| 2 visits, 2000 frames, one dropped | 0.15, 0.09 | 0.72, 0.84 | 0.34, 0.34 | 0.37, 0.35 |
| 2 visits, 2000 frames, one quarter dropped | 0.40, 0.30 | 0.39, 0.50 | 0.84, 0.84 | 0.88, 0.86 |
| 3 visits, 2000 frames, none dropped | 0.00, 0.00 | 1.00, 1.00 | 0.05, 0.05 | 0.07, 0.06 |
| 3 visits, 2000 frames, one quarter dropped | 0.07, 0.05 | 0.86, 0.90 | 0.70, 0.71 | 0.85, 0.85 |
| 3 visits, 2000 frames, no band | 0.11, 0.07 | 0.80, 0.86 | 0.82, 0.81 | 0.99, 0.99 |
| 3 visits, 1000 frames, one quarter dropped | 0.07, 0.04 | 0.87, 0.91 | 0.23, 0.24 | 0.80, 0.80 |

On a bench without bursts, the current rule named a variable without an effect in 0.71 of the runs, and every option with 3 visits did so in 0.00.

The simulation has three limits. Its background loss comes from one run on one bench. The rate of its bursts is an assumption. On the second bench a burst depends on the channel and on the power, so a rule that names either one there is not always wrong. The standard error of a share is at most 0.02, so the order of the options carries the argument and not the exact figures.

If nothing was decided, one disturbed cell could name a variable, and one disturbed baseline cell could hide one. A verification pair compares two such lists, so a later pair could pass or fail for the same reason. Two readers could also compute two baseline loss intervals from one record.

## Alternatives considered

For the visits:

- Keep one visit of each swept condition, which names a variable without an effect in most simulated runs under every band.
- Visit each condition twice, which lets one window that crosses the two rounds reach both visits.
- Visit each condition three times at 1000 frames, which takes half the time of 2000 frames and finds a loss of 0.01 in about one run of four.
- Visit each condition three times at 2000 frames.

For the drift band:

- Keep the highest baseline ratio minus the lowest, which finds almost no effect on a bench with bursts at 3 visits.
- Drop one baseline cell at each end, which a burst defeats when it reaches two baseline cells.
- Drop the band and compare the intervals alone, which finds more effects, names more false variables, and leaves the report with no statement of drift.
- Use a standard deviation, which [`2026-11-16-the-drift-band-and-the-record-link-of-a-report.md`](./2026-11-16-the-drift-band-and-the-record-link-of-a-report.md) rejected, because it rests on a distribution that no source states.
- Drop one quarter of the baseline cells at each end.

For the run order:

- Use the nearest baseline cells as a reference local in time, which fails when a disturbance changes between adjacent cells. Baseline cell 5 of run 2 read 0.0010 between cell 4 at 0.0500 and cell 6 at 0.0290.
- Separate the visits of one condition across the run order.

For the baseline loss interval:

- The span from the lowest baseline ratio to the highest, which one outlier sets. It gives 0 to 0.0005 for run 1 and 0.0005 to 0.0325 for run 2.
- A pooled Wilson interval over the baseline counts, which assumes one loss probability for every baseline cell, and the drift band exists because that assumption fails. It gives 0.00003 to 0.00046 and 0.00447 to 0.00677.
- A union of the Wilson intervals of the baseline cells, which one outlier sets and which is the widest of the readings. It gives 0 to 0.00283 and 0.00009 to 0.04121.
- The span of the baseline ratios that the drift band keeps.

## Decision

**The visits.** The default plan visits each swept condition three times. The plan holds three rounds. Each round holds every swept condition once, in its own shuffled order, and the recorded seed determines the three orders. The baseline cell repeats after every 5 cells, as before. Each visit sends 2000 frames per pass and is its own entry in `cells`.

**The baseline loss interval.** Sort the ratios of the valid baseline cells of one pass, where $n$ is their count. Drop the $\lfloor n / 4 \rfloor$ lowest ratios and the $\lfloor n / 4 \rfloor$ highest ratios. The baseline loss interval of the pass runs from the lowest remaining ratio to the highest remaining ratio. Each pass reads the loss quantity that [`2026-11-17-the-drift-band-of-a-unicast-pass.md`](./2026-11-17-the-drift-band-of-a-unicast-pass.md) names for it.

**The drift band.** The drift band of a pass is the width of its baseline loss interval. A pass with fewer than two valid baseline cells has a band of 0. A pass with no valid baseline cell has no baseline loss interval, and a pair that holds such a pass does not pass. A chart shades the baseline loss interval.

**The rule for moved loss.** The rule compares two conditions of one variable in one pass, and each condition needs three valid visits. A variable moved loss when two conditions meet both tests:

- Every Wilson interval of the lower condition lies below every Wilson interval of the higher condition.
- The lowest ratio of the higher condition minus the highest ratio of the lower condition exceeds the drift band.

A cell at the baseline condition counts as a baseline cell, as before. It enters the rule through the drift band, and it is not one of the compared conditions. The rule reads the record and nothing else. The report names each condition that holds fewer than three valid visits, because the rule excludes it.

**The run order.** The three rounds separate a variable from a window of the run order. The second round lies between the first visit and the third visit of each condition, so a window reaches all three visits only when it is longer than one round. The baseline cells state the drift of the whole run, and they do not serve as a reference local in time.

**The pass test of a pair.** A pair passes when three conditions hold:

- Each run holds three valid visits of every swept condition of the default plan.
- The baseline loss intervals of the two runs overlap.
- The lists of variables that moved loss are identical.

A pair that misses the first condition does not pass. Two empty lists are identical only when both runs meet the first condition.

**The grid plan.** The grid plan keeps one visit per cell and no baseline repeat. Its report names no variable.

**The failed pair.** The pair of run 1 and run 2 does not pass under these rules:

| Quantity | Run 1 | Run 2 | Result |
|---|---|---|---|
| Visits of each swept condition | 1 | 1 | Fails, because the rule needs 3 |
| Baseline loss interval | 0 to 0 | 0.0010 to 0.0025 | No overlap |
| Drift band | 0 | 0.0015 | |
| Variables that moved loss | None, because every condition is excluded | None, because every condition is excluded | Not compared |

If the rule accepted one visit, run 1 would name channel and transmit power, and run 2 would name channel, transmit power, and payload. The pair would still not pass.

**The outlier of run 2.** The baseline cell of 0.0325 does not move the band. The 8 baseline cells of run 2 drop 2 at each end, so the band stays 0.0015 for every value of that cell at or above 0.0025.

This record amends four records, and each one keeps `Status: Accepted`:

- [`2026-10-01-local-one-variable-sweep.md`](./2026-10-01-local-one-variable-sweep.md), in the number of visits.
- [`2026-10-01-reproducibility-verification.md`](./2026-10-01-reproducibility-verification.md), in the baseline loss interval and in the first condition of the pass test.
- [`2026-11-16-the-drift-band-and-the-record-link-of-a-report.md`](./2026-11-16-the-drift-band-and-the-record-link-of-a-report.md), in the band, the shaded range, and the rule for moved loss.
- [`2026-11-17-the-drift-band-of-a-unicast-pass.md`](./2026-11-17-the-drift-band-of-a-unicast-pass.md), in the band. The quantity that each pass reads does not change.

## Consequences

- One disturbed cell no longer names a variable, and one disturbed baseline cell no longer sets the band.
- The default plan grows from 36 cells to 108 cells per pass, with 90 swept cells and 18 baseline repeats.
- At the fallback baseline, 6 swept cells equal the baseline condition, so the band reads 24 cells and drops 6 at each end.
- A broadcast run sends about 216,000 frames, and a unicast run sends about 432,000 frames.
- A broadcast run takes about 798 s, which is three times the 266 s of each run of the pair.
- The run alone exceeds the placeholder of `<10>` minutes that specification section 5 states for the user flow, so that value needs a new figure.
- The long-run guard stays required, because it bounds one ESP-NOW session to one pass.
- The run record format does not change, because `cells` already holds repeated entries of the baseline condition.
- The rule does not remove every false variable. A disturbance that reaches all three visits of one condition still names a variable.
- The rule does not separate a variable from a disturbance that depends on that variable, such as an interferer on one channel.
- The overlap test rejects more pairs than before, because the interval no longer stretches to an outlier.
- A condition that loses one visit leaves the list and fails the pair, because the host reruns an invalid cell once.
- A report under this rule is not comparable with an earlier report, because the rule for moved loss changed.
- A new verification pair needs two new runs under this rule.
- `docs/design.md` sections 6, 8, and 9 change after this record reaches `Accepted`. Thinkbook sections 8 and 10 follow in their next version.
- The change in `host/src/bolis/sweep.py` and `host/src/bolis/report.py` does not merge while this record carries `Proposed`.
- This record does not decide how a pair of unicast runs combines its two passes.
- This record does not decide whether the declared fields describe the radio environment or the placement more precisely.
- Watch the first run under this rule for visits of one condition that disagree. Frequent disagreement shows that the bench changes faster than three visits can show.
