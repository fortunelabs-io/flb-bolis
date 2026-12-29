"""Tests for the verdict of a verification pair.

The failing pair is run 1 and run 2 of the bench, which tests/data holds. The
passing pair is synthetic, because no pair has passed on a bench. No case opens
a port and no case reaches a network.
"""

import copy
import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from examples import (
    configured,
    declared,
    derived,
    empty_every_pass,
    receiver_counters_without_packets,
    record,
)

from bolis.cli import main
from bolis.pair import BolisPairError, format_verdict, judge_pair
from bolis.record import (
    BolisRecordError,
    loss_quantity,
    read_record,
    validate_record,
)
from bolis.sweep import build_plan, payload_bytes_for_limit

DATA = Path(__file__).parent / "data"
RUN_1 = DATA / "bolis-1.json"
RUN_2 = DATA / "bolis-2.json"

# The hashes that evidence/2026-12-24-the-correction-of-the-second-run.md states.
RECORD_SHA256 = {
    RUN_1: "ea567018ecc494f9cbd3d1d9654e6a1ba7f9fc30b42f19f2cda1693ab5d68cf6",
    RUN_2: "c26a7a59ebb469d54131f6d3443a3597fb97f2939db8346e49993f63cc34ec46",
}

# The values that decision
# 2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md states for the
# failed pair.
RUN_1_INTERVAL = (0.0, 0.0)
RUN_2_INTERVAL = (0.0010, 0.0025)

# The default plan at the fallback baseline sweeps 10 channels, 10 power set
# values, and 8 payloads away from the baseline condition.
SWEPT_CONDITIONS = 28

EXIT_NOT_PASSED = 3

# The synthetic pair loses packets on this channel.
LOSSY_CHANNEL = 11

# A power set value away from the baseline, for a condition at which no packet
# arrives.
DEAD_POWER_SET_VALUE = 8

Edit = Callable[[dict[str, Any]], None]


def loss_near(ratio: float) -> dict[str, Any]:
    """Builds one loss quantity with a narrow interval around the ratio.

    Args:
        ratio: The share of the denominator that was lost.

    Returns:
        The ratio and the two bounds.
    """
    return {
        "ratio": derived(ratio),
        "wilson_interval_low": derived(max(ratio - 0.001, 0.0)),
        "wilson_interval_high": derived(ratio + 0.001),
    }


def run_record(
    run_id: int,
    pair_run_id: int,
    day: str,
    *,
    baseline_loss: float = 0.001,
    payload_limit_bytes: int = 1470,
) -> dict[str, Any]:
    """Builds the record of a full default plan that names one variable.

    Every cell states the baseline loss, except that LOSSY_CHANNEL loses 0.05.

    Args:
        run_id: The run ID of this run.
        pair_run_id: The run ID of the other run of the pair.
        day: The day on which the run started, in UTC.
        baseline_loss: The loss ratio of every other cell.
        payload_limit_bytes: The packet payload limit that the payload list
            follows, 250 or 1470.

    Returns:
        The record.
    """
    document = record()
    document["run"].update(
        run_id=run_id,
        verification_pair_run_id=pair_run_id,
        started_at=f"{day}T09:00:00Z",
        ended_at=f"{day}T09:13:00Z",
    )
    document["setup"]["payload_list_bytes"]["value"] = list(
        payload_bytes_for_limit(payload_limit_bytes)
    )
    template = document["cells"][0]
    document["cells"] = []
    plan = build_plan(None, payload_limit_bytes, seed=run_id)
    for cell_id, planned in enumerate(plan.cells):
        entry = copy.deepcopy(template)
        entry["cell_id"] = cell_id
        entry["condition"].update(
            channel=configured(planned.channel),
            power_set_value=configured(planned.power_set_value),
            payload_bytes=configured(planned.payload_bytes),
        )
        lossy = planned.channel == LOSSY_CHANNEL
        entry["first_attempt_loss"] = loss_near(0.05 if lossy else baseline_loss)
        document["cells"].append(entry)
    return document


def passing_pair() -> tuple[dict[str, Any], dict[str, Any]]:
    """Builds the two records of a pair that meets all three conditions."""
    return run_record(7, 8, "2026-12-28"), run_record(8, 7, "2026-12-29")


def lose_every_packet(document: dict[str, Any]) -> None:
    """Empties every visit of the condition at DEAD_POWER_SET_VALUE."""
    for entry in document["cells"]:
        if entry["condition"]["power_set_value"]["value"] == DEAD_POWER_SET_VALUE:
            sent = entry["sender"]["packets_sent"]["value"]
            entry["receiver"] = receiver_counters_without_packets()
            entry["first_attempt_loss"] = loss_quantity(sent, sent)
            entry["message_loss"] = loss_quantity(sent, sent)


def drop_condition(document: dict[str, Any], variable: str, value: int) -> None:
    """Removes every entry of one condition, as a stopped run leaves it."""
    document["cells"] = [
        entry
        for entry in document["cells"]
        if entry["condition"][variable]["value"] != value
    ]


@pytest.mark.parametrize("path", [RUN_1, RUN_2])
def test_the_bench_record_is_unedited(path: Path) -> None:
    """Each record of the failed pair carries the hash that evidence states."""
    assert hashlib.sha256(path.read_bytes()).hexdigest() == RECORD_SHA256[path]


def test_run_1_and_run_2_do_not_pass() -> None:
    """The failed pair gives the verdict that the decision record states."""
    verdict = judge_pair(read_record(RUN_1), read_record(RUN_2))

    assert not verdict.passed
    assert not verdict.visits_met
    assert not verdict.intervals_overlap
    assert verdict.lists_identical is None
    for run, expected in (
        (verdict.first, RUN_1_INTERVAL),
        (verdict.second, RUN_2_INTERVAL),
    ):
        assert run.interval is not None
        assert (run.interval.low, run.interval.high) == pytest.approx(expected)
        assert run.moved == ()
        assert run.condition_count == SWEPT_CONDITIONS
        assert len(run.short_conditions) == SWEPT_CONDITIONS
        assert {entry.visits for entry in run.short_conditions} == {1}


def test_a_pair_that_meets_the_three_conditions_passes() -> None:
    """A pair with equal lists, overlapping intervals, and full visits passes."""
    verdict = judge_pair(*passing_pair())

    assert verdict.passed
    assert verdict.first.moved == verdict.second.moved == ("channel",)
    assert verdict.first.short_conditions == ()


def test_a_stored_pair_with_the_list_for_250_bytes_gets_a_verdict() -> None:
    """No run writes that payload list, and a stored record can state it."""
    first = run_record(7, 8, "2026-12-28", payload_limit_bytes=250)
    second = run_record(8, 7, "2026-12-29", payload_limit_bytes=250)
    for document in (first, second):
        validate_record(document)

    verdict = judge_pair(first, second)

    assert verdict.passed
    # The baseline payload of 128 bytes is a size of that list, so it is not a
    # swept condition.
    assert verdict.first.condition_count == SWEPT_CONDITIONS - 1


def test_the_order_of_the_records_does_not_change_the_verdict() -> None:
    """The start time decides the first run, not the order of the arguments."""
    first, second = passing_pair()

    assert judge_pair(first, second) == judge_pair(second, first)


def test_a_condition_that_a_run_never_reached_fails_the_pair() -> None:
    """A condition without an entry counts as zero visits, from the plan."""
    first, second = passing_pair()
    drop_condition(second, "payload_bytes", 2941)

    verdict = judge_pair(first, second)

    assert not verdict.passed
    assert verdict.lists_identical is None
    assert [
        (entry.variable, entry.value, entry.visits)
        for entry in verdict.second.short_conditions
    ] == [("payload_bytes", 2941, 0)]


def test_an_invalid_visit_does_not_count() -> None:
    """A condition with two valid visits and one invalid visit is too short."""
    first, second = passing_pair()
    entry = next(
        entry
        for entry in first["cells"]
        if entry["condition"]["channel"]["value"] == LOSSY_CHANNEL
    )
    entry["valid"] = False
    del entry["first_attempt_loss"]

    verdict = judge_pair(first, second)

    assert not verdict.passed
    assert [entry.visits for entry in verdict.first.short_conditions] == [2]


def test_a_failed_attempt_beside_its_rerun_changes_no_verdict() -> None:
    """The pass test reads the valid attempt of a cell and not the failed one."""
    first, second = passing_pair()
    expected = format_verdict(judge_pair(first, second))
    for entry in list(first["cells"]):
        failed = copy.deepcopy(entry)
        failed["valid"] = False
        del failed["first_attempt_loss"]
        del failed["read_back"]
        first["cells"].insert(first["cells"].index(entry), failed)

    verdict = judge_pair(first, second)

    assert verdict.passed
    assert format_verdict(verdict) == expected


def test_intervals_apart_fail_the_pair() -> None:
    """Two baseline loss intervals that do not overlap fail the pair alone."""
    verdict = judge_pair(
        run_record(7, 8, "2026-12-28"),
        run_record(8, 7, "2026-12-29", baseline_loss=0.004),
    )

    assert not verdict.passed
    assert verdict.visits_met
    assert not verdict.intervals_overlap
    assert verdict.lists_identical is True


def test_the_verdict_compares_the_ratios_and_not_the_rounded_text() -> None:
    """Two intervals that print one percentage and do not overlap fail the pair."""
    verdict = judge_pair(
        run_record(7, 8, "2026-12-28", baseline_loss=0.00101),
        run_record(8, 7, "2026-12-29", baseline_loss=0.00102),
    )

    assert not verdict.intervals_overlap
    assert not verdict.passed
    printed = format_verdict(verdict)
    for run_id in (7, 8):
        assert f"Run {run_id}: 0.1% [derived] to 0.1% [derived]" in printed


def test_different_lists_fail_the_pair() -> None:
    """Two lists that differ fail the pair alone."""
    first, second = passing_pair()
    for entry in second["cells"]:
        entry["first_attempt_loss"] = loss_near(0.001)

    verdict = judge_pair(first, second)

    assert not verdict.passed
    assert verdict.visits_met
    assert verdict.intervals_overlap
    assert verdict.lists_identical is False


def test_a_run_without_a_valid_baseline_cell_fails_the_pair() -> None:
    """A run with no baseline loss interval does not pass."""
    first, second = passing_pair()
    second["cells"] = [
        entry
        for entry in second["cells"]
        if any(
            entry["condition"][name]["value"] != value
            for name, value in (
                ("channel", 1),
                ("power_set_value", 44),
                ("payload_bytes", 128),
            )
        )
    ]

    verdict = judge_pair(first, second)

    assert verdict.second.interval is None
    assert not verdict.intervals_overlap
    assert not verdict.passed
    assert "no interval" in format_verdict(verdict)


@pytest.mark.parametrize("empty_runs", [(7,), (8,), (7, 8)])
def test_a_run_without_packets_fails_the_pair(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], empty_runs: tuple[int, ...]
) -> None:
    """The command exits with status 3 and names each run without packets."""
    paths = []
    for document in passing_pair():
        run_id = document["run"]["run_id"]
        if run_id in empty_runs:
            empty_every_pass(document)
        path = tmp_path / f"bolis-{run_id}.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        paths.append(path)

    # The read checks each record against the schema.
    verdict = judge_pair(*(read_record(path) for path in paths))

    # The visits are complete, so they are not what fails the pair.
    assert verdict.visits_met
    assert verdict.lists_identical is None
    assert not verdict.passed
    assert main(["pair", *map(str, paths)]) == EXIT_NOT_PASSED
    printed = capsys.readouterr().out
    assert "run 7 and run 8 does not pass." in printed
    for run_id in (7, 8):
        reason = (
            f"Reason: the receiver of run {run_id} counted no packet as received.\n"
        )
        assert (reason in printed) == (run_id in empty_runs)
    assert "not compared, because a run counted no packet as received." in printed


def test_a_pair_with_packets_states_no_reason() -> None:
    """The text of every other pair does not change."""
    for pair in (passing_pair(), (read_record(RUN_1), read_record(RUN_2))):
        printed = format_verdict(judge_pair(*pair))
        assert "Reason:" not in printed
        assert "no packet" not in printed


def _grid(document: dict[str, Any]) -> None:
    document["run"]["plan"] = "grid"


def _unicast(document: dict[str, Any]) -> None:
    document["run"]["mode"] = "unicast"


def _no_pair(document: dict[str, Any]) -> None:
    document["run"]["verification_pair_run_id"] = None


def _wrong_pair(document: dict[str, Any]) -> None:
    document["run"]["verification_pair_run_id"] = 9


def _other_baseline(document: dict[str, Any]) -> None:
    document["setup"]["baseline"]["channel"] = configured(6)


def _other_payloads(document: dict[str, Any]) -> None:
    document["setup"]["payload_list_bytes"]["value"] = [14, 128]


def _other_geometry(document: dict[str, Any]) -> None:
    document["declared"]["distance"] = declared("3 m")


def _same_day(document: dict[str, Any]) -> None:
    document["run"]["started_at"] = "2026-12-28T23:59:59Z"


@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        (_grid, "grid plan"),
        (_unicast, "unicast mode"),
        (_no_pair, "names no other run"),
        (_wrong_pair, "names run 9"),
        (_other_baseline, "different baseline"),
        (_other_payloads, "different payload list"),
        (_other_geometry, "differs in distance"),
        (_same_day, "later day"),
    ],
)
def test_records_that_form_no_pair_get_no_verdict(edit: Edit, reason: str) -> None:
    """Two records that are not a pair raise an error that states why."""
    first, second = passing_pair()
    edit(second)

    with pytest.raises(BolisPairError, match=reason):
        judge_pair(first, second)


def test_one_record_twice_gets_no_verdict() -> None:
    """A record is not the other run of its own pair."""
    first, _ = passing_pair()

    with pytest.raises(BolisPairError, match="as the other run"):
        judge_pair(first, first)


def test_a_pair_that_declares_no_geometry_gets_no_verdict() -> None:
    """Two empty declared sections state no geometry to compare."""
    first, second = passing_pair()
    for document in (first, second):
        for key in document["declared"]:
            document["declared"][key] = declared("")

    with pytest.raises(BolisPairError, match="no geometry"):
        judge_pair(first, second)


def test_a_payload_list_of_no_plan_gets_no_verdict() -> None:
    """A payload list outside both plans leaves the conditions unknown."""
    first, second = passing_pair()
    _other_payloads(first)
    _other_payloads(second)

    with pytest.raises(BolisPairError, match="belongs to no default plan"):
        judge_pair(first, second)


def test_the_command_prints_the_verdict_of_the_failed_pair(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The bolis pair command prints the verdict and exits with status 3."""
    assert main(["pair", str(RUN_1), str(RUN_2)]) == EXIT_NOT_PASSED

    printed = capsys.readouterr().out
    assert "the pair of run 1 and run 2 does not pass." in printed
    assert (
        "Run 1: 0% [derived] to 0% [derived], with a drift band of 0% [derived]."
        in printed
    )
    assert (
        "Run 2: 0.1% [derived] to 0.25% [derived], with a drift band of "
        "0.15% [derived]." in printed
    )
    assert printed.count("28 [derived] of 28 [configured]") == len(RECORD_SHA256)
    assert printed.count(": none.") == len(RECORD_SHA256)


def test_the_command_exits_with_zero_for_a_passing_pair(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The bolis pair command exits with status 0 for a pair that passes."""
    paths = []
    for document in passing_pair():
        path = tmp_path / f"bolis-{document['run']['run_id']}.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        paths.append(str(path))

    assert main(["pair", *paths]) == 0

    printed = capsys.readouterr().out
    assert "run 7 and run 8 passes." in printed
    assert "  Run 7: Channel." in printed


def test_the_command_names_the_variable_of_a_condition_without_packets(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Both lists name the variable of a condition that lost every packet."""
    paths = []
    for document in passing_pair():
        lose_every_packet(document)
        path = tmp_path / f"bolis-{document['run']['run_id']}.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        paths.append(path)

    # The read checks each record against the schema.
    verdict = judge_pair(*(read_record(path) for path in paths))

    assert verdict.passed
    assert verdict.first.moved == verdict.second.moved
    assert set(verdict.first.moved) == {"channel", "power_set_value"}
    assert main(["pair", *map(str, paths)]) == 0
    assert "run 7 and run 8 passes." in capsys.readouterr().out


def test_the_command_refuses_a_record_paired_with_itself(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """An error exits with status 1, which differs from a failed pair."""
    assert main(["pair", str(RUN_1), str(RUN_1)]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "as the other run of its pair" in captured.err


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (None, "cannot read the record"),
        ("{", "holds no JSON"),
        ("[]", "holds no JSON object"),
        ("{}", "does not meet the schema"),
    ],
)
def test_a_file_that_holds_no_record_is_refused(
    tmp_path: Path, text: str | None, reason: str
) -> None:
    """A file that is absent or malformed raises an error that names it."""
    path = tmp_path / "bolis-7.json"
    if text is not None:
        path.write_text(text, encoding="utf-8")

    with pytest.raises(BolisRecordError, match=reason) as caught:
        read_record(path)
    assert "bolis-7.json" in str(caught.value)
