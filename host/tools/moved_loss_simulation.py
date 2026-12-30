"""Simulates how often a rule for moved loss names a variable.

Decision record 2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md
compares options for the rule, and this script produces its table. The script
is a model and not a run. It reads no run record, it drives no node, and no
number that it prints is a measurement of a link.

The model takes the cell order from the rounds of the default plan. Each
cell draws a background loss from the baseline repeats of run 2 of the
verification pair of 2026-12-22. A burst raises the loss of the cells inside a
window of the run order. The model copies the window of cells 4 to 11 of that
run, where the cell at channel 8 and the cell at the power set value 80 lost no
packet.

The script is a developer tool. It sits outside `src`, so no wheel carries it.
"""

from __future__ import annotations

import argparse
import functools
import math
import os
import random
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

from bolis.record import wilson_interval
from bolis.sweep import FALLBACK_BASELINE, Cell, Variable, build_round

# The 7 lower baseline ratios of run 2
# (evidence/2026-12-22-the-second-run-of-the-verification-pair.md).
BACKGROUND_RATIOS = (0.001, 0.001, 0.0025, 0.0005, 0.002, 0.004, 0.0005)

# The ratios of the 6 cells of the window that lost packets, cells 4, 5, 6, 9,
# 10, and 11 of run 2.
BURST_RATIOS = (0.05, 0.001, 0.029, 0.067, 0.1305, 0.0325)
BURST_LENGTH_CELLS = 8

# One burst starts per 36 cells on average. The rate is an assumption, because
# one run of two held a burst.
BURST_START_PROBABILITY = 1 / 36

# A burst reaches a cell on these channels, at these power set values. Every
# loss of run 2 fell on channels 1 to 4, and the set values above 44 lost 1
# packet.
EXPOSED_CHANNEL_MAX = 4
EXPOSED_POWER_MAX = 44

PAYLOAD_LIMIT_BYTES = 1470

# The payload that loses more in a run with an effect, and the two sizes of that
# effect, as a share of frames.
EFFECT_PAYLOAD_BYTES = 250
SMALL_EFFECT_RATIO = 0.01
LARGE_EFFECT_RATIO = 0.02

SWEPT_VARIABLES = (Variable.CHANNEL, Variable.POWER, Variable.PAYLOAD)
SEED_BITS = 32

Condition = tuple[int, int, int]


@dataclass(frozen=True)
class Option:
    """One rule for moved loss.

    Attributes:
        name: The text that the table prints.
        visits: The visits of each swept condition, 1 or more.
        frames: The frames of one visit.
        trim: The baseline ratios that the band drops at each end: "none",
            "one", or "quarter".
        has_band: False for a rule that compares the intervals alone.
        is_local: True when the rule subtracts the mean of the nearest
            baseline repeats from each cell. It needs one visit.
    """

    name: str
    visits: int
    frames: int
    trim: str
    has_band: bool = True
    is_local: bool = False


OPTIONS = (
    Option("1 visit, full range", 1, 2000, "none"),
    Option("1 visit, quarter dropped", 1, 2000, "quarter"),
    Option("1 visit, nearest repeats", 1, 2000, "quarter", is_local=True),
    Option("2 visits, one dropped", 2, 2000, "one"),
    Option("2 visits, quarter dropped", 2, 2000, "quarter"),
    Option("3 visits, full range", 3, 2000, "none"),
    Option("3 visits, quarter dropped", 3, 2000, "quarter"),
    Option("3 visits, no band", 3, 2000, "quarter", has_band=False),
    Option("3 visits of 1000 frames, quarter dropped", 3, 1000, "quarter"),
    Option("4 visits of 1000 frames, quarter dropped", 4, 1000, "quarter"),
)

# The benches of the model: no burst, a burst that reaches every cell, and a
# burst that reaches the exposed cells alone.
BENCHES = ("steady", "even", "selective")


@dataclass(frozen=True)
class Result:
    """What the rule states about one simulated run.

    Attributes:
        named: The variables that changed the loss, in the order of SWEPT_VARIABLES.
        baseline_low: The lower edge of the baseline loss interval.
        baseline_high: The upper edge of the baseline loss interval.
    """

    named: tuple[Variable, ...]
    baseline_low: float
    baseline_high: float


@dataclass(frozen=True)
class Shares:
    """The shares of simulated runs that one option produced on one bench.

    Attributes:
        any_named: Runs that named a variable while none had an effect.
        payload_named: Runs that named the payload while none had an effect.
        same_list: Pairs of runs without an effect that named one list.
        pair_passes: Pairs of runs without an effect that named one list and
            whose baseline loss intervals overlap.
        small_found: Runs that named the payload at the small effect.
        large_found: Runs that named the payload at the large effect.
    """

    any_named: float
    payload_named: float
    same_list: float
    pair_passes: float
    small_found: float
    large_found: float


@functools.cache
def _interval(lost: int, total: int) -> tuple[float, float]:
    """Returns the Wilson interval of a count, from the host package."""
    return wilson_interval(lost, total)


def draw_lost(generator: random.Random, frames: int, probability: float) -> int:
    """Draws the lost packets of one cell from a binomial distribution.

    The standard library offers this draw from Python 3.12, and the host
    package supports 3.10. The draw jumps from one loss to the next.

    Args:
        generator: The source of the draws.
        frames: The frames of the cell, 0 or more.
        probability: The loss probability of one frame, 0 to below 1.

    Returns:
        The lost packets, 0 to frames.
    """
    if probability <= 0.0:
        return 0
    scale = math.log1p(-probability)
    lost = 0
    position = 0
    while True:
        position += int(math.log(1.0 - generator.random()) / scale) + 1
        if position > frames:
            return lost
        lost += 1


def baseline_edges(ratios: Sequence[float], trim: str) -> tuple[float, float]:
    """Returns the two baseline ratios that bound the drift band.

    Args:
        ratios: The baseline ratios of one pass, 4 or more.
        trim: The ratios to drop at each end: "none", "one", or "quarter".

    Returns:
        The lower edge and the upper edge, as shares of frames.
    """
    ordered = sorted(ratios)
    dropped = {"none": 0, "one": 1, "quarter": len(ordered) // 4}[trim]
    return ordered[dropped], ordered[-1 - dropped]


def _is_exposed(cell: Cell, bench: str) -> bool:
    """States whether a burst of this bench reaches the cell."""
    if bench == "even":
        return True
    return (
        cell.channel <= EXPOSED_CHANNEL_MAX
        and cell.power_set_value <= EXPOSED_POWER_MAX
    )


def _condition(cell: Cell) -> Condition:
    """Returns the condition of a cell as one key."""
    return (cell.channel, cell.power_set_value, cell.payload_bytes)


def _cell_probabilities(
    generator: random.Random, cells: Sequence[Cell], bench: str
) -> list[float]:
    """Draws the loss probability of each cell, before any effect."""
    result = [generator.choice(BACKGROUND_RATIOS) for _ in cells]
    if bench == "steady":
        return result
    for start in range(len(cells)):
        if generator.random() >= BURST_START_PROBABILITY:
            continue
        for index in range(start, min(len(cells), start + BURST_LENGTH_CELLS)):
            if _is_exposed(cells[index], bench):
                result[index] += generator.choice(BURST_RATIOS)
    return result


def _local_reference(
    index: int, baseline_indexes: Sequence[int], ratios: Sequence[float]
) -> float:
    """Returns the mean of the nearest baseline ratios around one cell."""
    before = [other for other in baseline_indexes if other < index][-1:]
    after = [other for other in baseline_indexes if other > index][:1]
    nearest = before + after
    return sum(ratios[other] for other in nearest) / len(nearest)


def _is_moved(
    conditions: Sequence[Sequence[tuple[int, float]]], frames: int, band: float
) -> bool:
    """States whether two conditions of one variable meet both tests.

    Args:
        conditions: The visits of each condition, each as the lost packets and
            the reference that the rule subtracts.
        frames: The frames of one visit.
        band: The drift band.

    Returns:
        True when every visit of one condition lies below every visit of
        another one, in its interval and by more than the band in its ratio.
    """
    edges = []
    for visits in conditions:
        lows = [_interval(lost, frames)[0] - ref for lost, ref in visits]
        highs = [_interval(lost, frames)[1] - ref for lost, ref in visits]
        ratios = [(lost / frames) - ref for lost, ref in visits]
        edges.append((min(lows), max(highs), min(ratios), max(ratios)))
    return any(
        lower[1] < higher[0] and higher[2] - lower[3] > band
        for lower in edges
        for higher in edges
    )


def simulate_run(
    generator: random.Random, option: Option, bench: str, effect_ratio: float
) -> Result:
    """Simulates one run and applies the rule to it.

    Args:
        generator: The source of the draws.
        option: The rule.
        bench: One of BENCHES.
        effect_ratio: The loss that one payload adds, 0 for no effect.

    Returns:
        The named variables and the baseline loss interval.
    """
    cells: list[Cell] = []
    for _ in range(option.visits):
        # The seed makes the order reproducible. It is not a secret, so Bandit's
        # S311 does not apply.
        order = random.Random(generator.getrandbits(SEED_BITS))  # noqa: S311
        cells.extend(build_round(FALLBACK_BASELINE, PAYLOAD_LIMIT_BYTES, order))
    baseline = _condition(
        Cell(
            FALLBACK_BASELINE.channel,
            FALLBACK_BASELINE.power_set_value,
            FALLBACK_BASELINE.payload_bytes,
            Variable.BASELINE,
        )
    )

    probabilities = _cell_probabilities(generator, cells, bench)
    for index, cell in enumerate(cells):
        if cell.payload_bytes == EFFECT_PAYLOAD_BYTES:
            probabilities[index] += effect_ratio

    lost = [draw_lost(generator, option.frames, value) for value in probabilities]
    ratios = [count / option.frames for count in lost]
    baseline_indexes = [
        index for index, cell in enumerate(cells) if _condition(cell) == baseline
    ]
    low, high = baseline_edges(
        [ratios[index] for index in baseline_indexes], option.trim
    )
    band = high - low if option.has_band else 0.0

    named: list[Variable] = []
    for variable in SWEPT_VARIABLES:
        visits: dict[Condition, list[tuple[int, float]]] = {}
        for index, cell in enumerate(cells):
            if cell.variable is not variable or _condition(cell) == baseline:
                continue
            reference = (
                _local_reference(index, baseline_indexes, ratios)
                if option.is_local
                else 0.0
            )
            visits.setdefault(_condition(cell), []).append((lost[index], reference))
        if _is_moved(list(visits.values()), option.frames, band):
            named.append(variable)
    return Result(named=tuple(named), baseline_low=low, baseline_high=high)


def simulate(option: Option, bench: str, runs: int, seed: int) -> Shares:
    """Simulates the runs of one option on one bench.

    Args:
        option: The rule.
        bench: One of BENCHES.
        runs: The runs of each share, an even number of 2 or more.
        seed: The seed of the draws.

    Returns:
        The shares of the runs.
    """
    # The seed makes the table reproducible. It is not a secret, so Bandit's
    # S311 does not apply.
    generator = random.Random(f"{seed}/{option.name}/{bench}")  # noqa: S311
    quiet = [simulate_run(generator, option, bench, 0.0) for _ in range(runs)]
    small = [
        simulate_run(generator, option, bench, SMALL_EFFECT_RATIO) for _ in range(runs)
    ]
    large = [
        simulate_run(generator, option, bench, LARGE_EFFECT_RATIO) for _ in range(runs)
    ]
    pairs = list(zip(quiet[::2], quiet[1::2], strict=True))
    same = [first.named == second.named for first, second in pairs]
    overlap = [
        max(first.baseline_low, second.baseline_low)
        <= min(first.baseline_high, second.baseline_high)
        for first, second in pairs
    ]
    return Shares(
        any_named=sum(bool(run.named) for run in quiet) / runs,
        payload_named=sum(Variable.PAYLOAD in run.named for run in quiet) / runs,
        same_list=sum(same) / len(pairs),
        pair_passes=sum(map(all, zip(same, overlap, strict=True))) / len(pairs),
        small_found=sum(Variable.PAYLOAD in run.named for run in small) / runs,
        large_found=sum(Variable.PAYLOAD in run.named for run in large) / runs,
    )


def main() -> int:
    """Prints one Markdown table per bench.

    Returns:
        The exit status, 0.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20261224)
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    args = parser.parse_args()
    if args.runs < 2 or args.runs % 2:  # noqa: PLR2004
        parser.error("--runs takes an even number of 2 or more.")

    work = [(option, bench) for bench in BENCHES for option in OPTIONS]
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        futures = [
            pool.submit(simulate, option, bench, args.runs, args.seed)
            for option, bench in work
        ]
        results = [future.result() for future in futures]

    print(f"{args.runs} runs per share, seed {args.seed}. A model, not a run.")
    for bench in BENCHES:
        print(f"\n### {bench}\n")
        print("| Rule | Any | Payload | Same list | Pair | 0.01 found | 0.02 found |")
        print("|---|---|---|---|---|---|---|")
        for (option, row_bench), shares in zip(work, results, strict=True):
            if row_bench != bench:
                continue
            print(
                f"| {option.name} | {shares.any_named:.2f} "
                f"| {shares.payload_named:.2f} | {shares.same_list:.2f} "
                f"| {shares.pair_passes:.2f} | {shares.small_found:.2f} "
                f"| {shares.large_found:.2f} |"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
