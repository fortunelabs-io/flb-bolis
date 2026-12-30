"""Tests for the report builder of one run.

Every case builds a run record in memory and renders it. No case opens a port
and no case reaches a network, which specification section 7 requires of the
whole package.
"""

import copy
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import pytest
from examples import (
    EXAMPLE_RUN_ID,
    configured,
    declared,
    derived,
    empty_every_pass,
    histogram,
    measured,
    receiver_counters,
    receiver_counters_without_packets,
    record,
    sender_counters,
)

from bolis.record import loss_quantity, validate_record
from bolis.report import (
    _CHART_BOTTOM,
    _CHART_HEIGHT,
    _CHART_LEFT,
    _CHART_RIGHT,
    _CHART_TOP,
    _CHART_WIDTH,
    _SQUARE_SIDE,
    BASELINE,
    CLAIM_LIMIT,
    LIMITS,
    BolisReportError,
    baseline_interval,
    cell_variable,
    drift_band,
    is_without_packets,
    moved_loss,
    percent,
    render,
    report_path,
    write_report,
)

# The fallback baseline of thinkbook section 8, which the example record uses.
BASE_CHANNEL = 1
BASE_POWER = 44
BASE_PAYLOAD = 128

RECORD_NAME = f"bolis-{EXAMPLE_RUN_ID}.json"

# The run ID of the other run of a verification pair. The report links to
# no file of that run, so this value reaches the page as text alone.
PAIR_RUN_ID = 20261205

# Two swept channels of the default plan, away from the baseline channel.
SWEPT_CHANNEL_LOW = 6
SWEPT_CHANNEL_HIGH = 11


def loss_at(ratio: float, low: float, high: float) -> dict[str, Any]:
    """Builds one loss quantity with the interval that a case needs.

    Args:
        ratio: The share of the denominator that was lost.
        low: The lower bound of the Wilson interval.
        high: The upper bound of that interval.

    Returns:
        The ratio and the two bounds.
    """
    return {
        "ratio": derived(ratio),
        "wilson_interval_low": derived(low),
        "wilson_interval_high": derived(high),
    }


# The helper carries one keyword per field of a cell condition, so a case
# states only the field it varies.
def cell(  # noqa: PLR0913
    cell_id: int,
    *,
    unicast: bool = False,
    channel: int = BASE_CHANNEL,
    power: int = BASE_POWER,
    payload: int = BASE_PAYLOAD,
    loss: dict[str, Any] | None = None,
    valid: bool = True,
) -> dict[str, Any]:
    """Builds one cell entry of a run record.

    Args:
        cell_id: The cell of this entry.
        unicast: Whether this entry is the unicast pass of its cell. A unicast
            pass states post-retry loss and a broadcast pass states
            first-attempt loss.
        channel: The channel of the condition.
        power: The transmit power set value of the condition.
        payload: The payload size of the condition, in bytes.
        loss: The loss quantity of the pass, or None for one at 0.0065.
        valid: Whether the run kept this attempt.

    Returns:
        The cell entry.
    """
    which = "unicast" if unicast else "broadcast"
    quantity = "post_retry_loss" if unicast else "first_attempt_loss"
    entry: dict[str, Any] = {
        "cell_id": cell_id,
        "pass": which,
        "valid": valid,
        "condition": {
            "channel": configured(channel),
            "power_set_value": configured(power),
            "payload_bytes": configured(payload),
            "frames": configured(2000),
        },
    }
    if valid:
        entry["read_back"] = {
            "channel": measured(channel),
            "payload_bytes": measured(payload),
            "power_set_value_read_back": measured(power),
        }
        entry["sender"] = sender_counters()
        entry["receiver"] = receiver_counters()
        entry[quantity] = loss or loss_at(0.0065, 0.0038, 0.0111)
        entry["message_loss"] = loss_at(0.0100, 0.0070, 0.0140)
    else:
        entry["invalid_reason"] = "the node fell silent."
    return entry


def visits(
    first_cell_id: int, losses: Sequence[dict[str, Any]], **condition: int
) -> list[dict[str, Any]]:
    """Builds one valid visit of one condition per loss quantity.

    Args:
        first_cell_id: The cell of the first visit.
        losses: The loss quantity of each visit.
        condition: The channel, power, or payload of the condition.

    Returns:
        The cell entries, with rising cell numbers.
    """
    return [
        cell(first_cell_id + offset, loss=loss, **condition)
        for offset, loss in enumerate(losses)
    ]


def baseline_cells(ratios: Sequence[float]) -> list[dict[str, Any]]:
    """Builds one baseline cell per ratio. The band reads the ratio alone."""
    return visits(0, [loss_at(ratio, ratio, ratio) for ratio in ratios])


# The first cell of the visits of a case. The baseline cells take the numbers
# below it.
FIRST_LOW_CELL = 40
FIRST_HIGH_CELL = 50

# Three visits of a condition with little loss and of one with more loss.
LOW_LOSSES = (
    loss_at(0.004, 0.003, 0.005),
    loss_at(0.003, 0.002, 0.004),
    loss_at(0.005, 0.004, 0.006),
)
HIGH_LOSSES = (
    loss_at(0.020, 0.018, 0.022),
    loss_at(0.030, 0.028, 0.032),
    loss_at(0.025, 0.023, 0.027),
)


def two_channels(
    low: Sequence[dict[str, Any]], high: Sequence[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Builds the visits of the two swept channels, after a narrow band."""
    return [
        *baseline_cells([0.004, 0.006]),
        *visits(FIRST_LOW_CELL, low, channel=SWEPT_CHANNEL_LOW),
        *visits(FIRST_HIGH_CELL, high, channel=SWEPT_CHANNEL_HIGH),
    ]


def with_failed_attempts(cells: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Puts one failed attempt of the same cell and pass before each entry."""
    result: list[dict[str, Any]] = []
    for entry in cells:
        failed = {key: entry[key] for key in ("cell_id", "pass", "condition")}
        reason = "the pass wrote nothing for 3.0 s."
        result += [{**failed, "valid": False, "invalid_reason": reason}, entry]
    return result


def document_with(cells: list[dict[str, Any]], **run: object) -> dict[str, Any]:
    """Builds a run record whose cells a case states.

    Args:
        cells: The cells section.
        run: Keys to replace in the run section.

    Returns:
        The record.
    """
    built = record()
    built["cells"] = cells
    built["run"].update(run)
    return built


def empty_every_pass_of(document: dict[str, Any]) -> dict[str, Any]:
    """Returns the record as a run without received packets."""
    empty_every_pass(document)
    return document


def test_a_cell_that_repeats_the_baseline_is_a_baseline_cell() -> None:
    """A cell whose condition equals the baseline marks the drift repeat."""
    baseline = record()["setup"]["baseline"]
    assert cell_variable(cell(0)["condition"], baseline) == BASELINE


def test_a_cell_that_varies_one_variable_names_it() -> None:
    """One variable away from the baseline names that variable."""
    baseline = record()["setup"]["baseline"]
    assert cell_variable(cell(1, channel=6)["condition"], baseline) == "channel"
    assert cell_variable(cell(2, power=20)["condition"], baseline) == "power_set_value"
    assert (
        cell_variable(cell(3, payload=1470)["condition"], baseline) == "payload_bytes"
    )


def test_a_cell_of_the_grid_names_no_variable() -> None:
    """A cell that varies several variables attributes loss to none of them."""
    baseline = record()["setup"]["baseline"]
    assert cell_variable(cell(4, channel=6, power=20)["condition"], baseline) is None


def test_the_drift_band_of_a_broadcast_pass_reads_first_attempt_loss() -> None:
    """Two baseline cells drop none, so the band spans both of them."""
    baseline = record()["setup"]["baseline"]
    cells = [
        cell(0, loss=loss_at(0.004, 0.003, 0.005)),
        cell(1, loss=loss_at(0.006, 0.005, 0.007)),
    ]

    assert drift_band(cells, baseline, "broadcast") == pytest.approx(0.002)


def test_the_drift_band_of_a_unicast_pass_reads_post_retry_loss() -> None:
    """A unicast pass states post-retry loss, so its band reads that quantity.

    The record of a unicast pass holds no first-attempt loss, so a band that
    read that quantity would be 0 and the drift of the bench would stop
    guarding the conclusion (decision
    2026-11-17-the-drift-band-of-a-unicast-pass.md).
    """
    baseline = record()["setup"]["baseline"]
    cells = [
        cell(0, unicast=True, loss=loss_at(0.001, 0.0005, 0.002)),
        cell(1, unicast=True, loss=loss_at(0.003, 0.002, 0.004)),
    ]

    assert drift_band(cells, baseline, "unicast") == pytest.approx(0.002)


def test_a_pass_of_one_baseline_cell_has_a_band_of_zero() -> None:
    """One cell states an interval of one point, so the band is 0."""
    baseline = record()["setup"]["baseline"]
    interval = baseline_interval([cell(0)], baseline, "broadcast")

    assert interval is not None
    assert interval.low == interval.high
    assert drift_band([cell(0)], baseline, "broadcast") == 0.0


def test_a_failed_attempt_beside_its_rerun_changes_no_report() -> None:
    """The report reads the valid attempt alone, so only the links differ."""
    cells = [
        *two_channels(LOW_LOSSES, HIGH_LOSSES),
        cell(0, unicast=True),
        cell(1, unicast=True, channel=SWEPT_CHANNEL_LOW),
    ]
    link = re.compile(r"#/cells/\d+/")

    alone = render(document_with(cells), RECORD_NAME)
    beside = render(document_with(with_failed_attempts(cells)), RECORD_NAME)

    # The cells 0 and 1 of the record are the cells 1 and 2 of a reader.
    assert re.findall(r"Send-to-callback time of cell (\d+)", alone) == ["1", "2"]
    assert link.sub("#/cells/", beside) == link.sub("#/cells/", alone)


def test_a_pass_of_no_baseline_cell_has_no_interval() -> None:
    """A pass that states no baseline loss states no interval of it."""
    baseline = record()["setup"]["baseline"]
    cells = [cell(0, channel=SWEPT_CHANNEL_LOW), cell(1, valid=False)]

    assert baseline_interval(cells, baseline, "broadcast") is None
    assert drift_band(cells, baseline, "broadcast") == 0.0
    page = render(document_with(cells), RECORD_NAME)
    assert "no valid baseline cell" in page


# The ratios of the 8 baseline cells of each run of the verification pair of
# 2026-12-21 and 2026-12-22, with the interval and the band that decision
# 2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md states for them.
@pytest.mark.parametrize(
    ("ratios", "low", "high", "band"),
    [
        ([0.0, 0.0005, 0.0, 0.0, 0.0, 0.0005, 0.0, 0.0], 0.0, 0.0, 0.0),
        (
            [0.001, 0.0325, 0.0005, 0.0025, 0.001, 0.004, 0.0005, 0.002],
            0.001,
            0.0025,
            0.0015,
        ),
    ],
)
def test_the_interval_of_the_failed_pair_matches_the_record(
    ratios: list[float], low: float, high: float, band: float
) -> None:
    """Eight baseline cells drop two at each end, so one outlier sets no edge."""
    baseline = record()["setup"]["baseline"]
    cells = baseline_cells(ratios)
    interval = baseline_interval(cells, baseline, "broadcast")

    assert interval is not None
    assert interval.low == pytest.approx(low)
    assert interval.high == pytest.approx(high)
    assert drift_band(cells, baseline, "broadcast") == pytest.approx(band)


@pytest.mark.parametrize(
    ("count", "dropped"), [(1, 0), (3, 0), (4, 1), (7, 1), (8, 2), (24, 6)]
)
def test_the_interval_drops_one_quarter_at_each_end(count: int, dropped: int) -> None:
    """The dropped count rounds down, and the edges follow it."""
    baseline = record()["setup"]["baseline"]
    ratios = [0.001 * step for step in range(count)]
    interval = baseline_interval(baseline_cells(ratios), baseline, "broadcast")

    assert interval is not None
    assert interval.cell_count == count
    assert interval.dropped == dropped
    assert interval.low == pytest.approx(ratios[dropped])
    assert interval.high == pytest.approx(ratios[-1 - dropped])


def test_an_invalid_baseline_cell_reaches_no_band() -> None:
    """The band reads the valid baseline cells of its pass."""
    baseline = record()["setup"]["baseline"]
    cells = [
        cell(0, loss=loss_at(0.004, 0.003, 0.005)),
        cell(1, valid=False),
    ]
    assert drift_band(cells, baseline, "broadcast") == 0.0


def test_a_variable_moved_loss_when_every_visit_clears_both_tests() -> None:
    """An effect that all three visits hold names its variable."""
    baseline = record()["setup"]["baseline"]
    moved = moved_loss(two_channels(LOW_LOSSES, HIGH_LOSSES), baseline, "broadcast")

    assert [entry["variable"] for entry in moved] == ["channel"]
    assert {visit["x"] for visit in moved[0]["low"]} == {SWEPT_CHANNEL_LOW}
    assert {visit["x"] for visit in moved[0]["high"]} == {SWEPT_CHANNEL_HIGH}
    # The lowest ratio of the higher condition minus the highest of the lower.
    assert moved[0]["difference"] == pytest.approx(0.015)


def test_one_disturbed_visit_names_no_variable() -> None:
    """A loss that one visit of three holds follows the moment, not the channel."""
    baseline = record()["setup"]["baseline"]
    disturbed = (LOW_LOSSES[0], loss_at(0.130, 0.116, 0.146), LOW_LOSSES[1])

    assert moved_loss(two_channels(LOW_LOSSES, disturbed), baseline, "broadcast") == []


def test_two_disturbed_visits_name_no_variable() -> None:
    """Two visits of three do not carry the rule either."""
    baseline = record()["setup"]["baseline"]
    disturbed = (HIGH_LOSSES[0], LOW_LOSSES[0], HIGH_LOSSES[1])

    assert moved_loss(two_channels(LOW_LOSSES, disturbed), baseline, "broadcast") == []


def test_a_condition_of_two_valid_visits_names_no_variable() -> None:
    """The rule excludes a condition that lost one visit."""
    baseline = record()["setup"]["baseline"]
    cells = [
        *two_channels(LOW_LOSSES, HIGH_LOSSES[:2]),
        cell(60, channel=SWEPT_CHANNEL_HIGH, valid=False),
    ]

    assert moved_loss(cells, baseline, "broadcast") == []


def test_overlapping_intervals_move_no_loss() -> None:
    """One visit whose interval reaches the other condition names no variable."""
    baseline = record()["setup"]["baseline"]
    wide = (*LOW_LOSSES[:2], loss_at(0.005, 0.004, 0.019))

    assert moved_loss(two_channels(wide, HIGH_LOSSES), baseline, "broadcast") == []


def test_a_difference_inside_the_drift_band_moves_no_loss() -> None:
    """A difference that the drift of the bench covers names no variable."""
    baseline = record()["setup"]["baseline"]
    cells = [
        *baseline_cells([0.000, 0.500]),
        *visits(FIRST_LOW_CELL, LOW_LOSSES, channel=SWEPT_CHANNEL_LOW),
        *visits(FIRST_HIGH_CELL, HIGH_LOSSES, channel=SWEPT_CHANNEL_HIGH),
    ]

    # The band is 0.5, which is wider than the difference of 0.015.
    assert drift_band(cells, baseline, "broadcast") == pytest.approx(0.5)
    assert moved_loss(cells, baseline, "broadcast") == []


def test_a_difference_equal_to_the_drift_band_moves_no_loss() -> None:
    """The difference exceeds the band, and a rounding error is no excess.

    In binary floating point, 0.02 minus 0.005 is larger than 0.0255 minus
    0.0105, although both differences are 0.015.
    """
    baseline = record()["setup"]["baseline"]
    cells = [
        *baseline_cells([0.0105, 0.0255]),
        *visits(FIRST_LOW_CELL, LOW_LOSSES, channel=SWEPT_CHANNEL_LOW),
        *visits(FIRST_HIGH_CELL, HIGH_LOSSES, channel=SWEPT_CHANNEL_HIGH),
    ]

    assert drift_band(cells, baseline, "broadcast") < 0.020 - 0.005
    assert moved_loss(cells, baseline, "broadcast") == []


def test_the_report_names_each_condition_with_too_few_valid_visits() -> None:
    """A reader learns which conditions the rule excludes, and why."""
    document = document_with(
        [
            *two_channels(LOW_LOSSES, HIGH_LOSSES[:2]),
            cell(60, channel=SWEPT_CHANNEL_HIGH, valid=False),
            cell(61, power=80, valid=False),
        ]
    )
    page = render(document, RECORD_NAME)
    paragraph = page[page.index("<h2>What changed the loss</h2>") :]

    assert "fewer than 3 valid visits" in paragraph
    assert f"<li>Channel: {SWEPT_CHANNEL_HIGH} (2).</li>" in paragraph
    assert "<li>Transmit power (units of 0.25 dBm): 80 (0).</li>" in paragraph


def test_the_report_of_a_grid_run_names_no_variable() -> None:
    """The grid visits each condition once, and the report states that once."""
    document = document_with(
        [
            cell(0, channel=SWEPT_CHANNEL_LOW, loss=LOW_LOSSES[0]),
            cell(1, channel=SWEPT_CHANNEL_HIGH, loss=HIGH_LOSSES[0]),
        ],
        plan="grid",
    )
    validate_record(document)
    page = render(document, RECORD_NAME)

    assert "this report names no variable" in page
    assert "These variables changed the loss" not in page
    assert "fewer than 3 valid visits" not in page


@pytest.mark.parametrize(
    "document",
    [
        pytest.param(document_with(two_channels(LOW_LOSSES, LOW_LOSSES)), id="default"),
        pytest.param(document_with([cell(0)]), id="too few visits"),
        pytest.param(document_with([cell(0)], plan="grid"), id="stored grid"),
    ],
)
def test_the_finding_without_packets_precedes_every_other_one(
    document: dict[str, Any],
) -> None:
    """A run without received packets reads the same for each plan and count."""
    document = copy.deepcopy(document)
    empty_every_pass(document)
    validate_record(document)

    page = render(document, RECORD_NAME)

    assert "The receiver counted no packet as received in this run" in page
    for other in (
        "changed the loss on this pass",
        "The grid plan",
        "No condition holds",
    ):
        assert other not in page


def test_a_unicast_pass_with_packets_keeps_the_present_rules() -> None:
    """The rule reads both passes of a run together."""
    document = document_with([cell(0)], mode="unicast")
    empty_every_pass(document)
    document["cells"].append(cell(0, unicast=True))

    assert not is_without_packets(document["cells"])


def test_an_invalid_attempt_does_not_change_the_finding() -> None:
    """The rule reads the valid passes, and a run needs one of them."""
    assert not is_without_packets([cell(0, valid=False)])

    document = document_with(with_failed_attempts([cell(0), cell(1)]))
    empty_every_pass(document)

    assert is_without_packets(document["cells"])


def test_the_report_states_the_claim_limit_and_the_three_limits() -> None:
    """Every report carries the claim limit and the three limits of section 4."""
    page = render(record(), RECORD_NAME)

    assert CLAIM_LIMIT in page
    for limit in LIMITS:
        assert limit in page


def test_a_run_of_no_pair_says_so_rather_than_staying_silent() -> None:
    """A null field prints a sentence, so silence cannot read as a pair."""
    document = record()
    document["run"]["verification_pair_run_id"] = None

    page = render(document, RECORD_NAME)

    assert "belongs to no verification pair" in page


def test_a_run_of_a_pair_states_the_other_run() -> None:
    """A reader of a report alone learns which run completes the result."""
    document = record()
    document["run"]["verification_pair_run_id"] = PAIR_RUN_ID

    page = render(document, RECORD_NAME)

    assert "belongs to a verification pair with run" in page
    assert str(PAIR_RUN_ID) in page


def test_the_pair_run_id_links_to_the_key_of_this_record() -> None:
    """The ID links to this record, and to no file of the other run."""
    document = record()
    document["run"]["verification_pair_run_id"] = PAIR_RUN_ID

    page = render(document, RECORD_NAME)

    assert f'href="{RECORD_NAME}#/run/verification_pair_run_id"' in page
    assert f"bolis-{PAIR_RUN_ID}.json" not in page
    assert f"bolis-{PAIR_RUN_ID}.html" not in page


def test_the_pair_run_id_carries_no_origin_label() -> None:
    """A run ID names a run rather than stating a quantity of it."""
    document = record()
    document["run"]["verification_pair_run_id"] = PAIR_RUN_ID

    page = render(document, RECORD_NAME)
    statement = page.split("belongs to a verification pair")[1].split("</p>")[0]

    assert "lbl" not in statement
    for label in ("measured", "configured", "derived", "declared"):
        assert f"[{label}]" not in statement


def test_the_report_states_no_verdict_on_the_pair() -> None:
    """The pass test reads both runs, and the builder reads one record."""
    document = record()
    document["run"]["verification_pair_run_id"] = PAIR_RUN_ID

    page = render(document, RECORD_NAME)

    assert "no verdict on the pair" in page
    assert "passed" not in page
    assert "reproduced" not in page


def test_the_report_states_the_legend_of_the_four_labels() -> None:
    """A reader of a number reads what its label means."""
    page = render(record(), RECORD_NAME)

    for label in ("measured", "configured", "derived", "declared"):
        assert f"[{label}]" in page


def test_the_report_links_a_number_to_the_key_that_states_it() -> None:
    """A number that one key states carries the JSON Pointer of that key."""
    page = render(record(), RECORD_NAME)

    assert f'href="{RECORD_NAME}#/run/seed/value"' in page
    assert f'href="{RECORD_NAME}#/setup/phy_rate_mbps/value"' in page


def test_the_drift_band_carries_its_origin_label() -> None:
    """The drift band is a number of the page, so it carries a label.

    No key of the record states the band, because the report reads the
    baseline repeats to reach it. The band therefore carries its label and no
    link (decision 2026-10-01-number-origin-labels.md).
    """
    cells = [
        cell(0, loss=loss_at(0.0100, 0.0070, 0.0140)),
        cell(1, loss=loss_at(0.0200, 0.0160, 0.0250)),
    ]
    page = render(document_with(cells), RECORD_NAME)

    assert '0.0100<span class="lbl">[derived]</span>' in page


def test_the_baseline_loss_range_links_to_the_cells_that_state_it() -> None:
    """The ends of the baseline range are ratios that two cells state."""
    cells = [
        cell(0, loss=loss_at(0.0100, 0.0070, 0.0140)),
        cell(1, loss=loss_at(0.0200, 0.0160, 0.0250)),
    ]
    page = render(document_with(cells), RECORD_NAME)

    low = f'href="{RECORD_NAME}#/cells/0/first_attempt_loss/ratio/value"'
    high = f'href="{RECORD_NAME}#/cells/1/first_attempt_loss/ratio/value"'
    assert low in page
    assert high in page


def test_every_loss_ratio_of_the_paragraph_carries_a_label() -> None:
    """No ratio reaches the paragraph as bare text.

    A reader of a report reads the origin of every quantity, so a ratio that
    carries no label would state a measurement that nobody can trace.
    """
    cells = [
        cell(0, loss=loss_at(0.0100, 0.0070, 0.0140)),
        cell(1, loss=loss_at(0.0200, 0.0160, 0.0250)),
        *visits(FIRST_LOW_CELL, LOW_LOSSES, channel=SWEPT_CHANNEL_LOW),
        *visits(FIRST_HIGH_CELL, HIGH_LOSSES, channel=SWEPT_CHANNEL_HIGH),
    ]
    page = render(document_with(cells), RECORD_NAME)
    start = page.index("<h2>What changed the loss</h2>")
    end = page.index("<h2>", start + 1)
    paragraph = page[start:end]

    assert "These variables changed the loss" in paragraph
    for match in re.finditer(r"\d+\.\d{4}", paragraph):
        rest = paragraph[match.end() :]
        carries = rest.startswith('<span class="lbl">') or rest.startswith(
            '<a class="lbl"'
        )
        assert carries, f"the ratio {match.group()} carries no origin label"


def test_the_report_escapes_the_text_that_the_user_typed() -> None:
    """The declared section holds text that Bolis did not check."""
    document = record()
    document["declared"]["distance"] = declared('2 m <script>alert("x")</script>')

    page = render(document, RECORD_NAME)

    assert "<script>" not in page
    assert "&lt;script&gt;" in page


def test_the_report_carries_no_script_and_no_network_reference() -> None:
    """The file loads nothing and runs nothing (thinkbook section 10)."""
    page = render(record(), RECORD_NAME)

    assert "<script" not in page
    assert "http://" not in page
    assert "https://" not in page
    assert "innerHTML" not in page


def test_the_report_of_a_stopped_run_states_why_it_stopped() -> None:
    """A run that stopped early still reports the cells that ran."""
    document = document_with(
        [cell(0)], status="stopped", stopped_reason="cell 1 stopped the run: silence"
    )

    page = render(document, RECORD_NAME)

    assert "stopped before the end of its plan" in page
    assert "cell 1 stopped the run" in page


def test_the_report_names_the_variables_that_moved_loss() -> None:
    """The paragraph names the variable and every visit, with no cause."""
    document = document_with(two_channels(LOW_LOSSES, HIGH_LOSSES))

    page = render(document, RECORD_NAME)
    start = page.index("<h2>What changed the loss</h2>")
    paragraph = page[start : page.index("<h2>", start + 1)]

    assert "Channel" in paragraph
    for ratio in ("0.0040", "0.0030", "0.0050", "0.0200", "0.0300", "0.0250"):
        assert ratio in paragraph
    # The paragraph names what moved and leaves the cause to the reader, so no
    # word of cause reaches it (specification section 6).
    for cause in ("because", "due to", "caused", "explains", "reason"):
        assert cause not in paragraph.lower()


def test_the_report_states_the_whole_loss_of_a_condition_without_packets() -> None:
    """A condition at which no packet arrived names its variable."""
    whole_loss = loss_quantity(2000, 2000)
    cells = two_channels(LOW_LOSSES, [whole_loss] * 3)
    for entry in cells[-3:]:
        entry["receiver"] = receiver_counters_without_packets()
        entry["message_loss"] = whole_loss
    document = document_with(cells)
    validate_record(document)

    page = render(document, RECORD_NAME)
    start = page.index("<h2>What changed the loss</h2>")
    paragraph = page[start : page.index("<h2>", start + 1)]

    # The report prints a loss as a ratio, so a loss of 100% reads as 1. Each of
    # the three visits states it, with the link to the key of the record.
    _, stated = paragraph.split(f"{SWEPT_CHANNEL_HIGH} states ")
    assert "Channel: " in paragraph
    assert stated.count('<span class="n">1<a class="lbl"') == len(cells[-3:])


def test_the_report_states_when_no_variable_moved_loss() -> None:
    """A run where nothing moved says so, rather than saying nothing."""
    page = render(document_with(two_channels(LOW_LOSSES, LOW_LOSSES)), RECORD_NAME)

    assert "No variable changed the loss" in page


def result_of(page: str) -> str:
    """Returns the section of the page that states what changed the loss."""
    start = page.index("<h2>What changed the loss</h2>")
    return page[start : page.index("<h2>", start + 1)]


@pytest.mark.parametrize(
    ("document", "headings"),
    [
        pytest.param(
            document_with(two_channels(LOW_LOSSES, HIGH_LOSSES)),
            ["Loss by variable in broadcast pass"],
            id="complete",
        ),
        pytest.param(
            document_with(
                two_channels(LOW_LOSSES, HIGH_LOSSES),
                status="stopped",
                stopped_reason="cell 60 stopped the run: silence",
            ),
            ["Loss by variable in broadcast pass"],
            id="stopped",
        ),
        pytest.param(
            document_with([cell(0), cell(0, unicast=True)], mode="unicast"),
            [
                "Loss by variable in broadcast pass",
                "Loss by variable in unicast pass",
                "Send-to-callback time",
            ],
            id="unicast",
        ),
    ],
)
def test_the_result_is_the_first_section_of_the_report(
    document: dict[str, Any], headings: list[str]
) -> None:
    """A reader meets the result before the condition and the charts."""
    page = render(document, RECORD_NAME)

    assert re.findall(r"<h2>(.*?)</h2>", page)[: 3 + len(headings)] == [
        "What changed the loss",
        "Test condition",
        "Declared geometry",
        *headings,
    ]
    # The title, the claim limit, the notice of a stopped run, and the line with
    # the times and the plan stand above the result, and nothing else does.
    above = page[page.index("<body>") : page.index("<h2>")]
    blocks = re.findall(r"<(?:h1|p)[ >].*?</(?:h1|p)>", above)
    notice = ["This run stopped"] if document["run"]["status"] == "stopped" else []
    expected = ["Bolis run", CLAIM_LIMIT, *notice, "Started "]
    assert len(blocks) == len(expected)
    for block, text in zip(blocks, expected, strict=True):
        assert text in block
    assert above == "<body>" + "".join(blocks)


@pytest.mark.parametrize(
    ("document", "finding"),
    [
        pytest.param(
            document_with(two_channels(LOW_LOSSES, HIGH_LOSSES[:2])),
            "No variable changed the loss on this pass.",
            id="not moved",
        ),
        pytest.param(
            document_with(
                [
                    *two_channels(LOW_LOSSES, HIGH_LOSSES),
                    cell(60, power=80, valid=False),
                ]
            ),
            "These variables changed the loss on this pass.",
            id="moved",
        ),
        pytest.param(
            document_with([cell(0), cell(1, channel=SWEPT_CHANNEL_LOW)]),
            "No condition holds 3 valid visits",
            id="too few visits",
        ),
        pytest.param(
            document_with([cell(0)], plan="grid"),
            "The grid plan visits each condition once",
            id="stored grid",
        ),
        pytest.param(
            empty_every_pass_of(document_with([cell(0)])),
            "The receiver counted no packet as received in this run",
            id="no packets",
        ),
    ],
)
def test_the_finding_is_the_first_sentence_of_a_pass(
    document: dict[str, Any], finding: str
) -> None:
    """The band, the interval, and the excluded conditions follow the finding."""
    result = result_of(render(document, RECORD_NAME))
    _, broadcast = result.split("<h3>The broadcast pass</h3>")

    assert broadcast.startswith(f"<p>{finding}")
    order = [
        broadcast.index(text)
        for text in (
            finding,
            "The drift band is",
            "The baseline loss interval runs",
            "The rule excludes these conditions",
        )
        if text in broadcast
    ]
    # A stored grid and a run without received packets exclude no condition.
    excludes = "this report names no variable" not in broadcast
    assert len(order) == (4 if excludes else 3)
    assert order == sorted(order)


def test_each_pass_of_a_unicast_run_starts_with_its_own_finding() -> None:
    """Two passes hold two results, and each one starts with its finding."""
    cells = two_channels(LOW_LOSSES, HIGH_LOSSES)
    cells += [cell(entry["cell_id"], unicast=True) for entry in cells]
    result = result_of(render(document_with(cells, mode="unicast"), RECORD_NAME))

    assert "<h3>The broadcast pass</h3><p>These variables changed the loss" in result
    assert "<h3>The unicast pass</h3><p>No condition holds" in result


def test_the_report_states_when_the_rule_can_judge_no_condition() -> None:
    """A record of one visit per condition reads as unjudged, not as no effect."""
    document = document_with(two_channels(LOW_LOSSES[:1], HIGH_LOSSES[:1]))
    page = render(document, RECORD_NAME)

    assert "No condition holds 3 valid visits" in page
    assert "No variable changed the loss" not in page


def test_a_record_without_a_section_builds_no_report() -> None:
    """A record that carries no cells section names the missing section."""
    document = record()
    del document["cells"]

    with pytest.raises(BolisReportError, match="cells"):
        render(document, RECORD_NAME)


def test_the_report_sits_beside_the_record_with_the_same_stem() -> None:
    """A user who copies a pair keeps both files."""
    assert report_path(Path("out"), 7).name == "bolis-7.html"


def test_write_report_writes_one_file(tmp_path: Path) -> None:
    """The writer puts the report in the directory that holds the record."""
    path = write_report(record(), tmp_path)

    assert path == tmp_path / f"bolis-{EXAMPLE_RUN_ID}.html"
    assert path.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
    assert not list(tmp_path.glob("*.part"))


def test_write_report_refuses_a_record_without_a_run_id(tmp_path: Path) -> None:
    """A record that states no run ID names no report file."""
    document = record()
    document["run"] = dict(document["run"])
    del document["run"]["run_id"]

    with pytest.raises(BolisReportError, match="run ID"):
        write_report(document, tmp_path)


def test_the_unicast_histogram_reaches_the_report() -> None:
    """Each unicast pass states its send-to-callback histogram."""
    document = document_with([cell(0, unicast=True)])
    document["cells"][0]["sender"]["send_to_callback_us_histogram"] = histogram()

    page = render(document, RECORD_NAME)

    assert "Send-to-callback time" in page
    assert "/sender/send_to_callback_us_histogram/value" in page


def test_every_mark_of_a_chart_sits_inside_its_plot_area() -> None:
    """A point or an interval outside the axes would render off the chart.

    A case that only reads the text of a page cannot see a mark that the
    viewBox clips, so this case checks the geometry of every chart.
    """
    document = document_with(
        [
            cell(0, loss=loss_at(0.004, 0.003, 0.005)),
            cell(1, loss=loss_at(0.006, 0.005, 0.007)),
            cell(2, channel=SWEPT_CHANNEL_LOW, loss=loss_at(0.0045, 0.0035, 0.0055)),
            cell(3, channel=SWEPT_CHANNEL_HIGH, loss=loss_at(0.030, 0.027, 0.033)),
        ]
    )
    page = render(document, RECORD_NAME)

    bottom = _CHART_HEIGHT - _CHART_BOTTOM
    right = _CHART_WIDTH - _CHART_RIGHT
    charts = re.findall(r'<svg class="chart".*?</svg>', page, re.S)
    assert charts

    for chart in charts:
        # The page came from render above, so the parser reads text that
        # this process produced rather than input from elsewhere.
        for element in ElementTree.fromstring(chart).iter():  # noqa: S314
            tag = element.tag.split("}")[-1]
            if tag == "circle":
                assert _CHART_TOP - 1 <= float(element.get("cy", "0")) <= bottom + 1
                assert _CHART_LEFT - 1 <= float(element.get("cx", "0")) <= right + 1
            if tag == "rect":
                assert float(element.get("height", "0")) >= 0
                # A square reads at its center, and a band at its edges.
                offset = _SQUARE_SIDE / 2 if element.get("class") == "msg" else 0
                y = float(element.get("y", "0")) + offset
                assert _CHART_TOP - 1 <= y <= bottom + 1


def chart_of(page: str, title: str) -> ElementTree.Element:
    """Returns the chart that names one title, as a parsed element."""
    found = re.search(
        rf'<svg class="chart"[^>]*aria-label="{re.escape(title)}".*?</svg>', page, re.S
    )
    assert found is not None
    # The page came from render, so the parser reads text of this process.
    return ElementTree.fromstring(found.group())  # noqa: S314


def test_the_visits_of_one_condition_share_one_position() -> None:
    """Three visits read as one condition, with one tick for its value."""
    page = render(document_with(two_channels(LOW_LOSSES, HIGH_LOSSES)), RECORD_NAME)
    chart = chart_of(page, "Channel")

    marks = [mark.get("cx") for mark in chart.iter("circle")]
    assert len(marks) == len(LOW_LOSSES) + len(HIGH_LOSSES)
    assert len(set(marks)) == len({SWEPT_CHANNEL_LOW, SWEPT_CHANNEL_HIGH})
    ticks = [tick.text for tick in chart.iter("text")]
    assert ticks.count(str(SWEPT_CHANNEL_LOW)) == 1
    assert ticks.count(str(SWEPT_CHANNEL_HIGH)) == 1


def test_the_message_loss_of_a_payload_sits_at_that_payload() -> None:
    """An open square shares the position of the points of its own payload."""
    cells = [
        *baseline_cells([0.004, 0.006]),
        *visits(FIRST_LOW_CELL, LOW_LOSSES, payload=250),
        *visits(FIRST_HIGH_CELL, HIGH_LOSSES, payload=2940),
    ]
    chart = chart_of(render(document_with(cells), RECORD_NAME), "Payload size (bytes)")

    points = {float(mark.get("cx", "0")) for mark in chart.iter("circle")}
    squares = {
        float(mark.get("x", "0")) + 3
        for mark in chart.iter("rect")
        if mark.get("class") == "msg"
    }
    assert squares == {max(points)}


def test_the_center_of_a_square_stands_at_its_message_loss() -> None:
    """A square reads at its center, as a circle does, from 0 to the highest loss.

    Each visit has one loss for its packets and its messages, so the center of
    its square and the center of its circle share one height.
    """
    losses = [loss_quantity(lost, 2000) for lost in (0, 50, 200)]
    cells = visits(FIRST_HIGH_CELL, losses, payload=2940)
    for entry, loss in zip(cells, losses, strict=True):
        entry["message_loss"] = loss
    chart = chart_of(render(document_with(cells), RECORD_NAME), "Payload size (bytes)")

    circles = [float(mark.get("cy", "0")) for mark in chart.iter("circle")]
    squares = [
        float(mark.get("y", "0")) + float(mark.get("height", "0")) / 2
        for mark in chart.iter("rect")
        if mark.get("class") == "msg"
    ]
    assert squares == pytest.approx(circles, abs=0.11)

    # The axis ends at 1.1 times the highest upper bound of the chart.
    bottom = _CHART_HEIGHT - _CHART_BOTTOM
    highest = losses[-1]["ratio"]["value"]
    top = 1.1 * losses[-1]["wilson_interval_high"]["value"]
    assert squares[0] == pytest.approx(bottom)
    assert squares[-1] == pytest.approx(
        bottom - (bottom - _CHART_TOP) * highest / top, abs=0.11
    )


def test_a_chart_shades_the_baseline_loss_interval() -> None:
    """One outlier of the baseline cells does not widen the shaded range."""
    calm = [0.004, 0.005, 0.005, 0.006]
    outlier = [0.004, 0.005, 0.006, 0.020]
    swept = visits(FIRST_HIGH_CELL, HIGH_LOSSES, channel=SWEPT_CHANNEL_HIGH)
    heights = []
    for ratios in (calm, outlier):
        page = render(document_with([*baseline_cells(ratios), *swept]), RECORD_NAME)
        bands = [
            float(mark.get("height", "0"))
            for mark in chart_of(page, "Channel").iter("rect")
            if mark.get("class") == "band"
        ]
        heights.append(bands)

    # The first interval is one point, so its chart shades nothing. The second
    # one spans 0.005 to 0.006, and the axis ends at 1.1 times 0.032.
    plot_height = _CHART_HEIGHT - _CHART_TOP - _CHART_BOTTOM
    assert heights[0] == []
    assert heights[1] == [pytest.approx(plot_height * 0.001 / 0.0352, abs=0.1)]


def test_a_message_loss_above_every_packet_loss_stays_on_the_chart() -> None:
    """The axis covers the open squares, so no message loss leaves the page."""
    cells = visits(FIRST_HIGH_CELL, HIGH_LOSSES, payload=2940)
    cells[1]["message_loss"] = loss_at(0.090, 0.080, 0.100)
    chart = chart_of(render(document_with(cells), RECORD_NAME), "Payload size (bytes)")

    squares = [
        float(mark.get("y", "0"))
        for mark in chart.iter("rect")
        if mark.get("class") == "msg"
    ]
    assert len(squares) == len(HIGH_LOSSES)
    assert min(squares) + _SQUARE_SIDE / 2 >= _CHART_TOP


@pytest.mark.parametrize(
    ("ratio", "text"),
    [
        (0.0, "0%"),
        (0.0005, "0.05%"),
        (0.0010, "0.1%"),
        (0.0025, "0.25%"),
        (1 / 1998, "0.05%"),
        (0.1, "10%"),
        (1.0, "100%"),
    ],
)
def test_a_ratio_reads_as_a_percentage(ratio: float, text: str) -> None:
    """A percentage keeps at most two decimals and no trailing zero."""
    assert percent(ratio) == text
