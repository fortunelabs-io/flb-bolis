"""The verdict of a verification pair.

A result counts as reproduced when a verification pair of two runs passes
(decision 2026-10-01-reproducibility-verification.md). This module reads the
two run records and computes the three conditions of the pass test (decision
2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md). A pair that holds a
run without received packets does not pass, whatever the three conditions state
(decision 2026-12-29-a-run-without-received-packets.md). The module takes the
baseline loss interval, the visits, and the variables that changed the loss from
bolis.report, so a verdict and a report cannot state two values for one
record.

The verdict reads the two records and nothing else. The order of the arguments
does not change it, because the start time of each run decides which run is the
first one.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from bolis import BolisError
from bolis.report import (
    BASELINE,
    PASS_QUANTITY,
    QUANTITY_TITLES,
    RATIO_TOLERANCE,
    VARIABLE_TITLES,
    VARIABLES,
    BaselineInterval,
    baseline_interval,
    cell_variable,
    condition_visits,
    is_without_packets,
    moved_loss,
    percent,
)
from bolis.sweep import (
    PAYLOAD_LIMIT_BYTES_V1,
    PAYLOAD_LIMIT_BYTES_V2,
    VISITS_PER_CONDITION,
    Baseline,
    build_plan,
    payload_bytes_for_limit,
)

# The pass that the verdict reads. No record decides how a pair of unicast runs
# combines its two passes, so a verdict covers broadcast runs alone. The value
# names a radio pass and no secret, so Bandit's S105 does not apply.
PAIR_PASS = "broadcast"  # noqa: S105

# The plan that the pass test names. A grid run visits each cell once and holds
# no baseline repeat, so it cannot meet the test.
PAIR_PLAN = "default"

# The characters of an RFC 3339 timestamp that state its date.
_DATE_LENGTH = 10


class BolisPairError(BolisError):
    """Raised when two run records do not form a pair that a verdict covers."""


@dataclass(frozen=True)
class ShortCondition:
    """One swept condition that holds too few valid visits.

    Attributes:
        variable: The variable that the condition varies, one of VARIABLES.
        value: The value of that variable, in the unit of the variable.
        visits: The valid visits of the condition, 0 or more.
    """

    variable: str
    value: int
    visits: int


@dataclass(frozen=True)
class PairRun:
    """What the pass test reads from one run of a pair.

    Attributes:
        run_id: The run ID.
        started_at: The start of the run, in UTC and in RFC 3339 form.
        interval: The baseline loss interval, or None for a run with no valid
            baseline cell.
        condition_count: The swept conditions of the plan, without the
            baseline condition.
        short_conditions: Each swept condition of the plan that holds fewer
            than VISITS_PER_CONDITION valid visits.
        moved: The variables that changed the loss, in the order of VARIABLES.
        is_without_packets: Whether the receiver counted no packet as received
            in any valid pass of the run.
    """

    run_id: int
    started_at: str
    interval: BaselineInterval | None
    condition_count: int
    short_conditions: tuple[ShortCondition, ...]
    moved: tuple[str, ...]
    is_without_packets: bool


@dataclass(frozen=True)
class PairVerdict:
    """The verdict of a verification pair, with its three conditions.

    Attributes:
        first: The run that started first.
        second: The run that started on a later day.
        visits_met: Whether each run holds enough valid visits of every swept
            condition.
        intervals_overlap: Whether the two baseline loss intervals overlap. A
            run without an interval makes this False.
        lists_identical: Whether the two runs name the same variables, or None
            when the lists are not comparable. That holds when visits_met is
            False or when a run counted no packet as received.
    """

    first: PairRun
    second: PairRun
    visits_met: bool
    intervals_overlap: bool
    lists_identical: bool | None

    @property
    def passed(self) -> bool:
        """Returns whether the pair meets all three conditions."""
        return self.visits_met and self.intervals_overlap and bool(self.lists_identical)


def _plan_conditions(setup: Mapping[str, Any]) -> list[tuple[str, int]]:
    """Returns every swept condition that the default plan of a run holds.

    The conditions come from the plan and not from the cells of the record,
    because a stopped run states no entry for a condition that it never
    reached. A swept cell at the baseline condition counts as a baseline cell,
    so it is not one of them.

    Args:
        setup: The setup section of the record.

    Returns:
        One pair of variable and value per condition, in rising order of the
        value inside each variable.

    Raises:
        BolisPairError: The payload list of the record belongs to no plan.
    """
    payload_list = tuple(setup["payload_list_bytes"]["value"])
    limits = [
        limit
        for limit in (PAYLOAD_LIMIT_BYTES_V1, PAYLOAD_LIMIT_BYTES_V2)
        if payload_bytes_for_limit(limit) == payload_list
    ]
    if not limits:
        raise BolisPairError(
            f"the payload list {list(payload_list)} belongs to no default plan of "
            f"this version, so the swept conditions of the run are unknown."
        )
    baseline = setup["baseline"]
    # The set of conditions does not depend on the order of the cells, so any
    # seed builds it.
    plan = build_plan(
        Baseline(**{name: int(baseline[name]["value"]) for name in VARIABLES}),
        limits[0],
        seed=0,
    )
    found: set[tuple[str, int]] = set()
    for cell in plan.cells:
        condition = {name: {"value": getattr(cell, name)} for name in VARIABLES}
        variable = cell_variable(condition, baseline)
        if variable is not None and variable != BASELINE:
            found.add((variable, getattr(cell, variable)))
    return sorted(found, key=lambda item: (VARIABLES.index(item[0]), item[1]))


def _read_run(document: Mapping[str, Any]) -> PairRun:
    """Computes what the pass test reads from one record."""
    cells = document["cells"]
    baseline = document["setup"]["baseline"]
    visits = {
        variable: condition_visits(cells, baseline, PAIR_PASS, variable)
        for variable in VARIABLES
    }
    conditions = _plan_conditions(document["setup"])
    counts = [
        ShortCondition(variable, value, len(visits[variable].get(value, [])))
        for variable, value in conditions
    ]
    return PairRun(
        run_id=document["run"]["run_id"],
        started_at=document["run"]["started_at"],
        interval=baseline_interval(cells, baseline, PAIR_PASS),
        condition_count=len(conditions),
        short_conditions=tuple(
            entry for entry in counts if entry.visits < VISITS_PER_CONDITION
        ),
        moved=tuple(
            entry["variable"] for entry in moved_loss(cells, baseline, PAIR_PASS)
        ),
        is_without_packets=is_without_packets(cells),
    )


def _require_pair(first: Mapping[str, Any], second: Mapping[str, Any]) -> None:
    """Checks that two records form a verification pair that a verdict covers.

    Args:
        first: The record of the run that started first.
        second: The record of the other run.

    Raises:
        BolisPairError: The records do not form such a pair.
    """
    for document in (first, second):
        run = document["run"]
        if run["plan"] != PAIR_PLAN:
            raise BolisPairError(
                f"run {run['run_id']} used the {run['plan']} plan. The pass test "
                f"needs the {PAIR_PLAN} plan."
            )
        if run["mode"] != PAIR_PASS:
            raise BolisPairError(
                f"run {run['run_id']} ran in {run['mode']} mode. No decision "
                f"record states how a pair combines two passes, so a verdict "
                f"covers {PAIR_PASS} runs alone."
            )

    for document, other in ((first, second), (second, first)):
        run_id = document["run"]["run_id"]
        pair_run_id = document["run"]["verification_pair_run_id"]
        other_run_id = other["run"]["run_id"]
        if run_id == other_run_id or pair_run_id != other_run_id:
            named = "no other run" if pair_run_id is None else f"run {pair_run_id}"
            raise BolisPairError(
                f"run {run_id} names {named} as the other run of its pair, and "
                f"the other record holds run {other_run_id}."
            )

    for key, name in (("baseline", "baseline"), ("payload_list_bytes", "payload list")):
        if first["setup"][key] != second["setup"][key]:
            raise BolisPairError(f"the two runs used a different {name}.")

    if first["declared"] != second["declared"]:
        differs = [
            key
            for key in first["declared"]
            if first["declared"][key] != second["declared"][key]
        ]
        raise BolisPairError(
            f"the declared geometry of the two runs differs in {', '.join(differs)}."
        )
    if not any(entry["value"] for entry in first["declared"].values()):
        raise BolisPairError(
            "the two runs declare no geometry, and a pair needs the same declared "
            "geometry."
        )

    # Every timestamp of a record is in UTC, so two readers in two time zones
    # read the same two days.
    days = [
        document["run"]["started_at"][:_DATE_LENGTH] for document in (first, second)
    ]
    if days[0] == days[1]:
        raise BolisPairError(
            f"both runs started on {days[0]} in UTC. The second run of a pair "
            f"starts on a later day."
        )


def _overlap(first: BaselineInterval | None, second: BaselineInterval | None) -> bool:
    """Returns whether two baseline loss intervals share at least one value."""
    if first is None or second is None:
        return False
    return max(first.low, second.low) - min(first.high, second.high) <= RATIO_TOLERANCE


def judge_pair(one: Mapping[str, Any], other: Mapping[str, Any]) -> PairVerdict:
    """Computes the verdict of one verification pair.

    Args:
        one: The record of one run, which meets the schema of the format.
        other: The record of the other run, which meets the schema as well.

    Returns:
        The verdict and its three conditions.

    Raises:
        BolisPairError: The two records do not form a verification pair that a
            verdict covers.
    """
    first, second = sorted(
        (one, other), key=lambda document: str(document["run"]["started_at"])
    )
    _require_pair(first, second)
    first_run = _read_run(first)
    second_run = _read_run(second)
    visits_met = not first_run.short_conditions and not second_run.short_conditions
    # A run without received packets can name no variable, so its empty list
    # equals no other list.
    comparable = visits_met and not (
        first_run.is_without_packets or second_run.is_without_packets
    )
    return PairVerdict(
        first=first_run,
        second=second_run,
        visits_met=visits_met,
        intervals_overlap=_overlap(first_run.interval, second_run.interval),
        lists_identical=first_run.moved == second_run.moved if comparable else None,
    )


def _format_visits(run: PairRun) -> list[str]:
    """Formats the first condition of the pass test for one run."""
    lines = [
        f"  Run {run.run_id}: {len(run.short_conditions)} [derived] of "
        f"{run.condition_count} [configured] swept conditions hold too few visits."
    ]
    for variable in VARIABLES:
        shown = [
            f"{entry.value} ({entry.visits})"
            for entry in run.short_conditions
            if entry.variable == variable
        ]
        if shown:
            lines.append(f"    {VARIABLE_TITLES[variable]}: {', '.join(shown)}")
    return lines


def _format_interval(run: PairRun) -> str:
    """Formats the baseline loss interval of one run, in percent."""
    if run.interval is None:
        return f"  Run {run.run_id}: no valid baseline cell, so no interval."
    return (
        f"  Run {run.run_id}: {percent(run.interval.low)} [derived] to "
        f"{percent(run.interval.high)} [derived], with a drift band of "
        f"{percent(run.interval.width)} [derived]."
    )


def _format_moved(run: PairRun) -> str:
    """Formats the variables that changed the loss in one run."""
    names = ", ".join(VARIABLE_TITLES[variable] for variable in run.moved)
    return f"  Run {run.run_id}: {names or 'none'}."


def format_verdict(verdict: PairVerdict) -> str:
    """Formats the verdict of a pair as the text that the command prints.

    Args:
        verdict: The verdict to format.

    Returns:
        The verdict, the three conditions, and what each run states for them,
        with no trailing newline.
    """
    runs = (verdict.first, verdict.second)
    met = {True: "met", False: "not met"}
    if verdict.lists_identical is not None:
        lists = met[verdict.lists_identical]
    elif verdict.visits_met:
        lists = "not compared, because a run counted no packet as received"
    else:
        lists = "not compared, because a run holds too few visits"
    lines = [
        f"Verdict: the pair of run {verdict.first.run_id} and run "
        f"{verdict.second.run_id} {'passes' if verdict.passed else 'does not pass'}.",
        *(
            f"Reason: the receiver of run {run.run_id} counted no packet as received."
            for run in runs
            if run.is_without_packets
        ),
        "",
        *(f"Run {run.run_id} started at {run.started_at}." for run in runs),
        "",
        f"Condition 1, {VISITS_PER_CONDITION} [configured] valid visits of every "
        f"swept condition: {met[verdict.visits_met]}.",
    ]
    for run in runs:
        lines.extend(_format_visits(run))
    if not verdict.visits_met:
        lines.append(
            "  Each value above is [configured]. The count of valid visits in "
            "parentheses is [derived]."
        )
    lines.extend(
        [
            "",
            f"Condition 2, the baseline loss intervals of "
            f"{QUANTITY_TITLES[PASS_QUANTITY[PAIR_PASS]]} overlap: "
            f"{met[verdict.intervals_overlap]}.",
            *(_format_interval(run) for run in runs),
            "",
            f"Condition 3, the lists of variables that changed the loss are identical: "
            f"{lists}.",
            *(_format_moved(run) for run in runs),
            "",
            "The records do not state whether both nodes were removed and placed "
            "again between the runs, so this command does not check it.",
        ]
    )
    return "\n".join(lines)
