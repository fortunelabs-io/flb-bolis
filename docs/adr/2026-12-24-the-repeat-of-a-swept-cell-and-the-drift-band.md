# The repeat of a swept cell and the drift band

Date: 2026-12-24
Status: Proposed

## Context

The verification pair of 2026-12-21 and 2026-12-22 did not pass, and its evidence asked whether the drift band can carry the rule for moved loss ([`2026-12-22-the-second-run-of-the-verification-pair.md`](../../evidence/2026-12-22-the-second-run-of-the-verification-pair.md)). [`2026-11-16-the-drift-band-and-the-record-link-of-a-report.md`](./2026-11-16-the-drift-band-and-the-record-link-of-a-report.md) fixed the band as the highest baseline ratio minus the lowest. One baseline repeat of 0.0325 in run 2 therefore set a band of 0.0320, while the other 7 repeats read 0.0040 or less. That band hid a channel difference of 0.0080, and the band of run 1 was 0.0005.

A band that ignores one outlier was the direct answer. It rested on the assumption that an outlier is an error of the baseline. The same bench also produced outliers in swept cells. Channel 4 read 0.0085 in run 1 and 0.0005 in run 2. Channel 2 read 0 in run 1 and 0.0080 in run 2. Each run named a channel difference at the band of run 1, and the two runs did not agree on the channel.

The default plan of [`2026-10-01-local-one-variable-sweep.md`](./2026-10-01-local-one-variable-sweep.md) visits each swept condition once. A single cell therefore cannot show whether its loss follows its condition or the moment at which it ran. The rule for moved loss compares the lowest and the highest cell of a variable, so it selects exactly the cells that a disturbance reached.

A simulation compared the options on the cell order of the default plan. It is a model and not a run, and its script is not in the repository. Each cell drew its loss probability from the 7 lower baseline repeats of run 2. The bench with bursts added, on average, one burst per 36 cells, which raised the loss of 3 adjacent cells by 0.03 to 0.13 each. The false column states the share of 2000 simulated runs that named at least one variable while no variable had an effect. The detected column states the share of 500 simulated runs that named the channel while one channel added a loss of 0.02 on the bench with bursts.

| Visits, frames per visit, and band | False, no bursts | False, bursts | Detected, bursts |
|---|---|---|---|
| 1 visit, 2000 frames, highest minus lowest (the current rule) | 0.70 | 0.75 | 0.72 |
| 1 visit, 2000 frames, second highest minus second lowest | 0.87 | 0.94 | 0.93 |
| 2 visits, 2000 frames, highest minus lowest | 0.02 | 0.06 | 0.28 |
| 2 visits, 2000 frames, second highest minus second lowest | 0.04 | 0.15 | 0.64 |
| 2 visits, 2000 frames, no band | 0.05 | 0.28 | 1.00 |
| 2 visits, 1000 frames, second highest minus second lowest | 0.00 | 0.10 | 0.65 |
| 3 visits, 2000 frames, second highest minus second lowest | 0.00 | 0.01 | 0.45 |

A narrower band alone raised the false share, because the band is the only part of the current rule that guards against a disturbed cell. The second visit lowered the false share under every band. On a stable bench, where every cell held one loss probability of 0.002, the current rule read a false share of 0.17 and every option with 2 or 3 visits read 0.00.

The simulation has three limits. Its loss probabilities come from one run on one bench. The size and the rate of its bursts are assumptions. It treats a swept cell and a baseline cell as equally exposed to a disturbance. The standard error is at most 0.01 for a false share and 0.02 for a detected share, so the order of the options carries the argument and not the exact figures.

If nothing was decided, a report could name a variable because of one disturbed cell, and one disturbed baseline repeat could hide a variable that moved loss. A verification pair compares two such lists, so a later pair could fail or pass for the same reason.

## Alternatives considered

- Keep one visit and the current band, which names a variable without an effect in most simulated runs of a bench that varies and lets one repeat hide a variable.
- Keep one visit and change the band to a statistic that ignores an outlier, which removes the hidden variable and raises the false share.
- Run each swept cell twice and keep the current band, which gives a lower false share of the two bands and still lets one repeat hide a variable.
- Run each swept cell twice and drop the band, which detects the most and names a variable without an effect about twice as often on a bench with bursts.
- Run each swept cell twice at 1000 frames, which keeps the duration of a run and detects a channel loss of 0.0085 without bursts in 0.41 of the simulated runs, against 0.92 at 2000 frames.
- Run each swept cell three times, which gives the lowest false share, triples the duration of a run, and detects less than two visits because every visit must agree.
- Use a standard deviation or a median absolute deviation as the band, which [`2026-11-16-the-drift-band-and-the-record-link-of-a-report.md`](./2026-11-16-the-drift-band-and-the-record-link-of-a-report.md) rejected for the first, and which gives a band of 0 on run 1 for the second.
- Run each swept cell twice and use the second highest baseline ratio minus the second lowest as the band.

## Decision

**The visits.** The default plan visits each swept condition twice. The plan holds two rounds. Each round holds every swept condition once, in its own shuffled order, and the recorded seed determines both orders. The baseline cell repeats after every 5 cells, as before. Each visit sends 2000 frames per pass and is its own entry in `cells`.

**The drift band.** The drift band of one pass is the second highest `ratio` minus the second lowest `ratio` of the loss quantity of that pass, across its valid baseline cells. A pass with two or three valid baseline cells uses the highest minus the lowest. A pass with fewer than two has a band of 0. A chart shades the range between the two ratios that the band comes from.

**The rule for moved loss.** The rule compares two conditions of one variable, and each condition needs two valid visits in the pass. A variable moved loss when two conditions meet both tests:

- Every Wilson interval of the lower condition lies below every Wilson interval of the higher condition.
- The lowest ratio of the higher condition minus the highest ratio of the lower condition exceeds the drift band.

The rule reads the record and nothing else. The report names each condition that the rule excluded because it holds fewer than two valid visits.

**The grid plan.** The grid plan keeps one visit per cell and no baseline repeat. Its report names no variable.

This record amends three records, and each one keeps `Status: Accepted`:

- [`2026-10-01-local-one-variable-sweep.md`](./2026-10-01-local-one-variable-sweep.md), in the number of visits.
- [`2026-11-16-the-drift-band-and-the-record-link-of-a-report.md`](./2026-11-16-the-drift-band-and-the-record-link-of-a-report.md), in the band, the shaded range, and the rule for moved loss.
- [`2026-11-17-the-drift-band-of-a-unicast-pass.md`](./2026-11-17-the-drift-band-of-a-unicast-pass.md), in the band. The quantity that each pass reads does not change.

## Consequences

- One disturbed cell no longer names a variable, and one disturbed baseline repeat no longer sets the band.
- The default plan grows from 36 cells to 72 cells per pass, with 60 swept cells and 12 baseline repeats.
- At the fallback baseline, 4 swept cells equal the baseline condition, so the band reads 16 cells.
- A broadcast run sends about 144,000 frames, and a unicast run sends about 288,000 frames.
- A broadcast run takes about 532 s, which is twice the 266 s of each run of the pair.
- The long-run guard stays required, because it bounds one ESP-NOW session to one pass.
- The run record format does not change, because `cells` already holds repeated entries of the baseline condition.
- The rule misses more real effects on a bench with bursts than the current rule does: 0.64 against 0.72 at a loss of 0.02 in the simulation.
- The rule does not remove the false share. Two disturbed visits of one condition still name a variable.
- A report under this rule is not comparable with an earlier report, because the rule for moved loss changed.
- A record that visits each condition once names no variable under this rule, which includes both records of the failed pair.
- The verdict of the failed pair stands, because the rule of its date produced it.
- A new verification pair needs two new runs under this rule.
- The last cell of the first round and the first cell of the second round can hold one condition, with one baseline cell between them.
- `docs/design.md` sections 6 and 8 change after this record reaches `Accepted`. Thinkbook sections 8 and 10 follow in their next version.
- The change in `host/src/bolis/sweep.py` and `host/src/bolis/report.py` does not merge while this record carries `Proposed`.
- This record does not decide whether the declared fields describe the radio environment or the placement more precisely.
- Watch the first run under this rule for two visits of one condition that disagree. Frequent disagreement shows that the bench changes faster than two visits can show.
