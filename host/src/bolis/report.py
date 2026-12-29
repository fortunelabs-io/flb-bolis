"""The report builder of one run.

The builder reads one run record and writes one static HTML file (thinkbook
section 10, specification section 6). The file loads nothing from a network:
every style sits inline and every chart is inline SVG. The builder writes no
script, so no value of a record reaches a page through innerHTML.

Every number of the report carries its origin label and a link to the key of
the run record that states it (decision 2026-10-01-number-origin-labels.md and
decision 2026-11-16-the-drift-band-and-the-record-link-of-a-report.md).
"""

import html
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from bolis import BolisError
from bolis.sweep import VISITS_PER_CONDITION, airtime_us, largest_frame_bytes

# The claim limit of specification section 4. Every report states it. The
# sentence states the scope of a run. The three limits below state what the
# scope rules out, so the claim limit states no negative of its own.
CLAIM_LIMIT = (
    "This report states how one configuration behaves under controlled conditions."
)

# The three limits that every report states (specification section 4).
LIMITS = (
    "The results apply to a PHY rate of 1 Mbps.",
    "The conclusions hold at the baseline of this run.",
    "The sweep does not test interactions between the variables.",
)

# The legend of the four origin labels (decision 2026-10-01-number-origin-labels.md).
LABEL_LEGEND = (
    ("measured", "A value that a node counted or read during the run."),
    ("configured", "A value that Bolis set before the run."),
    ("derived", "A value computed only from measured values."),
    ("declared", "Text that the user typed and that Bolis did not check."),
)

# The three variables that a sweep varies (specification section 4).
VARIABLES = ("channel", "power_set_value", "payload_bytes")

# The heading of the chart of each variable, with the unit of its axis.
VARIABLE_TITLES = {
    "channel": "Channel",
    "power_set_value": "Transmit power (units of 0.25 dBm)",
    "payload_bytes": "Payload size (bytes)",
}

# The loss quantity that each pass states (decision
# 2026-11-13-loss-quantities-in-a-cell.md). The drift band of a pass reads the
# quantity of that pass (decision 2026-11-17-the-drift-band-of-a-unicast-pass.md).
PASS_QUANTITY = {
    "broadcast": "first_attempt_loss",
    "unicast": "post_retry_loss",
}

# The name that each loss quantity carries in the report.
QUANTITY_TITLES = {
    "first_attempt_loss": "first-attempt loss",
    "post_retry_loss": "post-retry loss",
    "message_loss": "message loss",
}

# The marker of a cell whose condition equals the baseline, including every
# drift repeat (thinkbook section 8).
BASELINE = "baseline"

# The name of the grid plan in the run section. That plan visits each condition
# once and names no variable.
GRID_PLAN = "grid"

# The bins of every histogram (decision 2026-11-11-control-line-command-fields.md).
HISTOGRAM_BINS = 16

# Bin 0 of the send-to-callback histogram ends below this value, and each later
# bin doubles the edge (decision 2026-11-13-the-sending-loop-of-a-pass.md).
HISTOGRAM_FIRST_EDGE_US = 64

# The baseline loss interval drops one part in this many of the baseline cells
# at each end (decision
# 2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md).
BASELINE_TRIM_DIVISOR = 4

# Two shares of frames closer than this value are equal. A ratio is a count
# over about 2000 packets, so two different ratios differ by far more, and a
# rounding error of the subtraction stays far below it.
RATIO_TOLERANCE = 1e-9

# The counters of a receiver that hold packets outside packets_received, with the
# name that the terminal and the report state. A corrupt packet and a dropped
# packet reached the node, so a packets_received of 0 does not show that no packet
# arrived (decision 2026-12-29-a-run-without-received-packets.md).
OTHER_PACKET_TITLES = {
    "foreign_packets": "Foreign packets",
    "corrupt_packets": "Corrupt packets",
    "dropped_packets": "Dropped packets",
}

# The sentence that explains the shaded range of every chart.
SHADED_RANGE = (
    "The shaded range is the baseline loss interval, and its width is the drift band."
)

# What the wait share is, and the four limits that the report states with it
# (decision 2026-12-24-the-radio-environment-of-a-run.md).
WAIT_SHARE_MEANING = (
    "The wait share is the share of frames whose send callback came in a "
    "histogram bin above the bin that holds the airtime of the largest frame of "
    "the pass. Compare two wait shares only at one payload size."
)
WAIT_SHARE_LIMITS = (
    "The wait share states what the sender sensed during the pass.",
    "It does not measure the total use of the channel.",
    "It names no source, and it does not state whether that source is WiFi.",
    "It does not state what reached the receiver.",
)

# The heading of the wait share table, and the sentence that leads to it.
WAIT_SHARE_TITLE = "The broadcast passes in run order"
WAIT_SHARE_ANCHOR = "wait-share"
WAIT_SHARE_POINTER = (
    f'<p>The table <a href="#{WAIT_SHARE_ANCHOR}">{WAIT_SHARE_TITLE}</a> states '
    "the loss and the wait share of each broadcast pass.</p>"
)

# The geometry of one chart, in the units of its viewBox.
_CHART_WIDTH = 640
_CHART_HEIGHT = 260
_CHART_LEFT = 72
_CHART_RIGHT = 16
_CHART_TOP = 16
_CHART_BOTTOM = 44

# The side of the square of a message loss, in units of the viewBox.
_SQUARE_SIDE = 6

# A histogram carries the width of a chart, so one font size renders at the
# same height on both. A viewBox narrower than a chart scales its text up.
_HISTOGRAM_HEIGHT = 160


class BolisReportError(BolisError):
    """Raised when a run record does not carry what a report needs."""


def _text(value: object) -> str:
    """Escapes one value of a record for the body of the report.

    Every string of a record reaches the page through this function, because a
    declared entry holds text that the user typed and Bolis did not check.

    Args:
        value: The value to escape.

    Returns:
        The value as text that carries no markup.
    """
    return html.escape(str(value), quote=True)


def _value(entry: Mapping[str, Any]) -> float:
    """Returns the number that one labelled entry of a record holds.

    Args:
        entry: The entry, which holds a value and a label.

    Returns:
        The value of that entry.

    Raises:
        BolisReportError: The entry holds no number.
    """
    value = entry.get("value")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise BolisReportError(
            f"the record holds {value!r} where a report needs a number."
        )
    return float(value)


def _digits(value: float) -> str:
    """Formats one number for the page.

    A loss ratio sits near zero, so a share keeps four decimal places. A whole
    number keeps none.

    Args:
        value: The number to format.

    Returns:
        The number as text.
    """
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.4f}"


def percent(ratio: float) -> str:
    """Formats one loss ratio as a percentage for the terminal.

    The text rounds the ratio, so a comparison reads the ratio and never this
    text.

    Args:
        ratio: The share that was lost, 0 to 1.

    Returns:
        The percentage with its sign, with at most two decimal places and no
        trailing zero, such as 0.05% for a ratio of 0.0005.
    """
    digits = f"{ratio * 100:.2f}".rstrip("0").rstrip(".")
    return f"{digits}%"


def _sentence_case(text: str) -> str:
    """Raises the first letter of one phrase and leaves the rest alone.

    A unit such as dBm keeps its case, because only the first letter moves.

    Args:
        text: The phrase to raise.

    Returns:
        The phrase with its first letter in upper case.
    """
    return f"{text[:1].upper()}{text[1:]}"


def labelled(entry: Mapping[str, Any], pointer: str, record_name: str) -> str:
    """Renders one labelled number with its origin label and its record link.

    Args:
        entry: The entry of the record, which holds a value and a label.
        pointer: The JSON Pointer of the key that states the value.
        record_name: The file name of the run record.

    Returns:
        The number, its label, and a link to the key of the record.
    """
    label = _text(entry.get("label", ""))
    href = f"{_text(record_name)}#{_text(pointer)}"
    return (
        f'<span class="n">{_text(_digits(_value(entry)))}'
        f'<a class="lbl" href="{href}">[{label}]</a></span>'
    )


def verification_pair(run: Mapping[str, Any], record_name: str) -> str:
    """Renders the verification pair statement of a report.

    A run that belongs to a pair states the other run of it. A run that
    belongs to no pair states that as a sentence, so a reader cannot read
    silence as a pair. The statement carries no verdict, because the pass test
    reads both runs and the builder reads one record (decision
    2026-11-18-the-verification-pair-in-a-report.md).

    The pair run ID carries no origin label, because a run ID names a run
    rather than stating a quantity of it. It links to the key of this record
    that holds it, and to no file of the other run.

    Args:
        run: The run section of the record.
        record_name: The file name of the run record of this run.

    Returns:
        One paragraph for the coverage and limits section.
    """
    pair_run_id = run.get("verification_pair_run_id")
    if pair_run_id is None:
        return "<p>This run belongs to no verification pair.</p>"

    href = f"{_text(record_name)}#{_text('/run/verification_pair_run_id')}"
    return (
        f"<p>This run belongs to a verification pair with run "
        f'<a href="{href}">{_text(_digits(pair_run_id))}</a>. '
        f"This report states no verdict on the pair, because the pass test "
        f"reads both runs of the pair and this report reads one record.</p>"
    )


def labelled_no_link(value: float, label: str) -> str:
    """Renders one labelled number that no single key of the record states.

    The report reads several keys to reach this number, so no JSON Pointer
    names it and the number carries its origin label alone. A number that one
    key states carries a link as well, through `labelled`.

    Args:
        value: The number to render.
        label: The origin label of the number, one of the four of decision
            2026-10-01-number-origin-labels.md.

    Returns:
        The number and its label.
    """
    return (
        f'<span class="n">{_text(_digits(value))}'
        f'<span class="lbl">[{_text(label)}]</span></span>'
    )


def cell_variable(
    condition: Mapping[str, Any], baseline: Mapping[str, Any]
) -> str | None:
    """Returns the variable that one cell varies away from the baseline.

    Args:
        condition: The condition of the cell.
        baseline: The baseline condition of the run.

    Returns:
        BASELINE when the cell repeats the baseline, the name of the one
        variable that differs, or None when several differ. A cell of the full
        grid varies several variables at once, so it attributes loss to none of
        them (thinkbook section 8).
    """
    differs = [
        name for name in VARIABLES if _value(condition[name]) != _value(baseline[name])
    ]
    if not differs:
        return BASELINE
    if len(differs) == 1:
        return differs[0]
    return None


def _pass_cells(
    cells: Sequence[Mapping[str, Any]], pass_name: str
) -> list[tuple[int, Mapping[str, Any]]]:
    """Returns every valid cell of one pass, with its index in the record."""
    return [
        (index, cell)
        for index, cell in enumerate(cells)
        if cell.get("pass") == pass_name and cell.get("valid") is True
    ]


def baseline_points(
    cells: Sequence[Mapping[str, Any]],
    baseline: Mapping[str, Any],
    pass_name: str,
) -> list[tuple[int, float]]:
    """Returns the cell and the loss ratio of each baseline repeat of one pass.

    The ratios come from the loss quantity that the pass states, which the
    drift band of that pass reads. The cell of each ratio names the key of the
    record that states it, so a report links the ratio to that key.

    Args:
        cells: The cells section of the record.
        baseline: The baseline condition of the run.
        pass_name: The pass, broadcast or unicast.

    Returns:
        One pair of cell and ratio per valid baseline cell of that pass that
        states the quantity.
    """
    quantity = PASS_QUANTITY[pass_name]
    points: list[tuple[int, float]] = []
    for index, cell in _pass_cells(cells, pass_name):
        if cell_variable(cell["condition"], baseline) != BASELINE:
            continue
        loss = cell.get(quantity)
        if isinstance(loss, Mapping):
            points.append((index, _value(loss["ratio"])))
    return points


@dataclass(frozen=True)
class BaselineInterval:
    """The baseline loss interval of one pass.

    Attributes:
        low_cell: The index in the record of the cell that states the lower
            edge.
        low: The lower edge, as a share of frames.
        high_cell: The index in the record of the cell that states the upper
            edge.
        high: The upper edge, as a share of frames.
        cell_count: The valid baseline cells of the pass, 1 or more.
        dropped: The cells that the interval drops at each end, 0 or more.
    """

    low_cell: int
    low: float
    high_cell: int
    high: float
    cell_count: int
    dropped: int

    @property
    def width(self) -> float:
        """Returns the drift band of the pass, as a share of frames."""
        return self.high - self.low


def baseline_interval(
    cells: Sequence[Mapping[str, Any]],
    baseline: Mapping[str, Any],
    pass_name: str,
) -> BaselineInterval | None:
    """Returns the baseline loss interval of one pass.

    The interval sorts the ratios of the valid baseline cells, drops one
    quarter of them at each end, rounded down, and spans the ratios that
    remain (decision
    2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md).

    Args:
        cells: The cells section of the record.
        baseline: The baseline condition of the run.
        pass_name: The pass, broadcast or unicast.

    Returns:
        The interval, or None for a pass with no valid baseline cell.
    """
    points = baseline_points(cells, baseline, pass_name)
    if not points:
        return None
    ordered = sorted(points, key=lambda point: point[1])
    dropped = len(ordered) // BASELINE_TRIM_DIVISOR
    low_cell, low = ordered[dropped]
    high_cell, high = ordered[-1 - dropped]
    return BaselineInterval(
        low_cell=low_cell,
        low=low,
        high_cell=high_cell,
        high=high,
        cell_count=len(ordered),
        dropped=dropped,
    )


def drift_band(
    cells: Sequence[Mapping[str, Any]],
    baseline: Mapping[str, Any],
    pass_name: str,
) -> float:
    """Returns the drift band of one pass, as a width.

    The band is the width of the baseline loss interval of that pass. A pass
    with fewer than two valid baseline cells has a band of 0 (decision
    2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md).

    Args:
        cells: The cells section of the record.
        baseline: The baseline condition of the run.
        pass_name: The pass, broadcast or unicast.

    Returns:
        The width of the band, as a share of frames.
    """
    interval = baseline_interval(cells, baseline, pass_name)
    return 0.0 if interval is None else interval.width


def _histogram_bin(time_us: int) -> int:
    """Returns the bin of the send-to-callback histogram that holds one time."""
    edge_us = HISTOGRAM_FIRST_EDGE_US
    position = 0
    while position < HISTOGRAM_BINS - 1 and time_us >= edge_us:
        edge_us *= 2
        position += 1
    return position


def wait_share(
    counts: Sequence[int], payload_bytes: int, payload_limit_bytes: int
) -> float | None:
    """Computes the wait share of one broadcast pass.

    The wait share is the count of every bin above the bin that holds the
    airtime of the largest frame of the pass, divided by the count of all bins
    (decision 2026-12-24-the-radio-environment-of-a-run.md). A wait that ends
    inside the bin of that airtime does not count, so the share is a lower
    bound.

    Args:
        counts: The 16 bins of `send_to_callback_us_histogram`.
        payload_bytes: The payload size that the receiver read back, in bytes.
            It is 1 or more.
        payload_limit_bytes: The packet payload limit L, 250 or 1470.

    Returns:
        The share of frames that waited, 0 to 1, or None for an empty
        histogram.

    Raises:
        BolisReportError: The histogram does not hold 16 bins.
    """
    if len(counts) != HISTOGRAM_BINS:
        raise BolisReportError(
            f"the record holds a histogram of {len(counts)} bins where a report "
            f"needs {HISTOGRAM_BINS}."
        )
    total = sum(counts)
    if total == 0:
        return None
    frame_bytes = largest_frame_bytes(payload_bytes, payload_limit_bytes)
    floor = _histogram_bin(airtime_us(frame_bytes))
    return sum(counts[floor + 1 :]) / total


def _points(
    cells: Sequence[Mapping[str, Any]],
    baseline: Mapping[str, Any],
    pass_name: str,
    variable: str,
    quantity: str,
) -> list[dict[str, Any]]:
    """Collects the points of one chart, in the order of the variable."""
    found: list[dict[str, Any]] = []
    for index, cell in _pass_cells(cells, pass_name):
        if cell_variable(cell["condition"], baseline) != variable:
            continue
        loss = cell.get(quantity)
        if not isinstance(loss, Mapping):
            continue
        found.append(
            {
                "index": index,
                "x": _value(cell["condition"][variable]),
                "ratio": _value(loss["ratio"]),
                "low": _value(loss["wilson_interval_low"]),
                "high": _value(loss["wilson_interval_high"]),
            }
        )
    found.sort(key=lambda point: point["x"])
    return found


def condition_visits(
    cells: Sequence[Mapping[str, Any]],
    baseline: Mapping[str, Any],
    pass_name: str,
    variable: str,
) -> dict[float, list[dict[str, Any]]]:
    """Groups the valid visits of each condition of one variable.

    A condition that the pass visited and that holds no valid visit keeps its
    key with an empty list, so a reader learns that the rule excludes it.

    Args:
        cells: The cells section of the record.
        baseline: The baseline condition of the run.
        pass_name: The pass, broadcast or unicast.
        variable: One of VARIABLES.

    Returns:
        The valid visits of each value of the variable, in rising order of the
        value. Each visit holds its index in the record, its value, its ratio,
        and the two bounds of its Wilson interval.
    """
    values = sorted(
        _value(cell["condition"][variable])
        for cell in cells
        if cell.get("pass") == pass_name
        and cell_variable(cell["condition"], baseline) == variable
    )
    visits: dict[float, list[dict[str, Any]]] = {value: [] for value in values}
    for point in _points(
        cells, baseline, pass_name, variable, PASS_QUANTITY[pass_name]
    ):
        visits[point["x"]].append(point)
    return visits


def moved_loss(
    cells: Sequence[Mapping[str, Any]],
    baseline: Mapping[str, Any],
    pass_name: str,
) -> list[dict[str, Any]]:
    """Names the variables that moved loss on one pass.

    The rule compares two conditions of one variable, and each one needs
    VISITS_PER_CONDITION valid visits. A variable moved loss when every Wilson
    interval of the lower condition lies below every one of the higher
    condition, and the lowest ratio of the higher condition minus the highest
    ratio of the lower condition exceeds the drift band of that pass. Both
    tests read the record and nothing else, so two readers of one record name
    the same variables (decision
    2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md).

    Args:
        cells: The cells section of the record.
        baseline: The baseline condition of the run.
        pass_name: The pass, broadcast or unicast.

    Returns:
        One entry per variable that moved loss. Each entry names the variable,
        the visits of the lower and of the higher condition, and the
        difference that the second test read. When several pairs of conditions
        meet both tests, the entry holds the pair with the largest difference.
    """
    band = drift_band(cells, baseline, pass_name)
    moved: list[dict[str, Any]] = []

    for variable in VARIABLES:
        conditions = [
            visits
            for visits in condition_visits(
                cells, baseline, pass_name, variable
            ).values()
            if len(visits) >= VISITS_PER_CONDITION
        ]
        best: dict[str, Any] | None = None
        for lower in conditions:
            for higher in conditions:
                separated = max(visit["high"] for visit in lower) < min(
                    visit["low"] for visit in higher
                )
                difference = min(visit["ratio"] for visit in higher) - max(
                    visit["ratio"] for visit in lower
                )
                exceeds = difference > band and not math.isclose(
                    difference, band, rel_tol=0.0, abs_tol=RATIO_TOLERANCE
                )
                if not separated or not exceeds:
                    continue
                if best is None or difference > best["difference"]:
                    best = {
                        "variable": variable,
                        "low": lower,
                        "high": higher,
                        "difference": difference,
                    }
        if best is not None:
            moved.append(best)
    return moved


def _axis_maximum(points: Sequence[Mapping[str, Any]], band_high: float) -> float:
    """Returns the top of the vertical axis of one chart."""
    highest = max([point["high"] for point in points] + [band_high], default=0.0)
    if highest <= 0.0:
        return 1.0
    return highest * 1.1


def _chart(
    title: str,
    points: Sequence[Mapping[str, Any]],
    band_low: float,
    band_high: float,
    extra: Sequence[Mapping[str, Any]] = (),
) -> str:
    """Draws one chart as inline SVG, with no script and no external asset.

    Args:
        title: The heading of the horizontal axis.
        points: The points of the loss quantity of this pass. The visits of one
            condition share one horizontal position.
        band_low: The lower edge of the baseline loss interval, which the chart
            shades.
        band_high: The upper edge of that interval.
        extra: A second series, such as the message loss of a payload chart.

    Returns:
        The chart as one SVG element.
    """
    top = _axis_maximum([*points, *extra], band_high)
    plot_width = _CHART_WIDTH - _CHART_LEFT - _CHART_RIGHT
    plot_height = _CHART_HEIGHT - _CHART_TOP - _CHART_BOTTOM

    def y_of(ratio: float) -> float:
        return _CHART_TOP + plot_height * (1.0 - (ratio / top))

    values = sorted({point["x"] for point in points})
    step = plot_width / float(max(len(values) - 1, 1))
    x_of = {
        value: _CHART_LEFT + (step * position if len(values) > 1 else plot_width / 2.0)
        for position, value in enumerate(values)
    }

    parts: list[str] = [
        f'<svg class="chart" viewBox="0 0 {_CHART_WIDTH} {_CHART_HEIGHT}" '
        f'role="img" aria-label="{_text(title)}">'
    ]

    if band_high > band_low:
        height = y_of(band_low) - y_of(band_high)
        parts.append(
            f'<rect class="band" x="{_CHART_LEFT}" y="{y_of(band_high):.1f}" '
            f'width="{plot_width}" height="{height:.1f}"></rect>'
        )

    parts.append(
        f'<line class="axis" x1="{_CHART_LEFT}" y1="{_CHART_TOP}" '
        f'x2="{_CHART_LEFT}" y2="{_CHART_TOP + plot_height}"></line>'
        f'<line class="axis" x1="{_CHART_LEFT}" y1="{_CHART_TOP + plot_height}" '
        f'x2="{_CHART_LEFT + plot_width}" y2="{_CHART_TOP + plot_height}"></line>'
    )
    parts.append(
        f'<text class="tick" x="{_CHART_LEFT - 8}" y="{_CHART_TOP + 4}" '
        f'text-anchor="end">{_text(_digits(top))}</text>'
        f'<text class="tick" x="{_CHART_LEFT - 8}" '
        f'y="{_CHART_TOP + plot_height}" text-anchor="end">0</text>'
    )

    for value, x in x_of.items():
        parts.append(
            f'<text class="tick" x="{x:.1f}" '
            f'y="{_CHART_TOP + plot_height + 16}" text-anchor="middle">'
            f"{_text(_digits(value))}</text>"
        )

    for point in points:
        x = x_of[point["x"]]
        parts.append(
            f'<line class="iv" x1="{x:.1f}" y1="{y_of(point["high"]):.1f}" '
            f'x2="{x:.1f}" y2="{y_of(point["low"]):.1f}"></line>'
            f'<circle class="pt" cx="{x:.1f}" cy="{y_of(point["ratio"]):.1f}" '
            f'r="3"></circle>'
        )

    for point in extra:
        x = x_of[point["x"]]
        parts.append(
            f'<rect class="msg" x="{x - _SQUARE_SIDE / 2:.1f}" '
            f'y="{y_of(point["ratio"]) - _SQUARE_SIDE / 2:.1f}" '
            f'width="{_SQUARE_SIDE}" height="{_SQUARE_SIDE}"></rect>'
        )

    parts.append(
        f'<text class="axis-title" x="{_CHART_LEFT + (plot_width / 2):.0f}" '
        f'y="{_CHART_HEIGHT - 8}" text-anchor="middle">{_text(title)}</text>'
        "</svg>"
    )
    return "".join(parts)


def _histogram(counts: Sequence[Any], title: str) -> str:
    """Draws one histogram of BOL_HISTOGRAM_BINS bins as inline SVG."""
    values = [float(count) for count in counts]
    top = max(values, default=0.0) or 1.0
    width = _CHART_WIDTH
    height = _HISTOGRAM_HEIGHT
    bar = width / float(max(len(values), 1))
    parts = [
        f'<svg class="hist" viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{_text(title)}">'
    ]
    for position, value in enumerate(values):
        bar_height = (height - 18) * (value / top)
        parts.append(
            f'<rect class="bar" x="{position * bar:.1f}" '
            f'y="{height - 18 - bar_height:.1f}" width="{bar - 1:.1f}" '
            f'height="{bar_height:.1f}"></rect>'
        )
    parts.append(
        f'<text class="tick" x="0" y="{height - 4}">bin 0</text>'
        f'<text class="tick" x="{width}" y="{height - 4}" text-anchor="end">'
        f"bin {len(values) - 1}</text></svg>"
    )
    return "".join(parts)


_STYLE = """
:root { color-scheme: light dark; }
body { font-family: system-ui, sans-serif; line-height: 1.5; margin: 0 auto;
       max-width: 52rem; padding: 2rem 1rem; }
h1 { font-size: 1.5rem; } h2 { font-size: 1.15rem; margin-top: 2rem; }
h3 { font-size: 1rem; margin-bottom: 0.25rem; }
table { border-collapse: collapse; width: 100%; }
th, td { border-bottom: 1px solid #8884; padding: 0.3rem 0.4rem;
         text-align: left; vertical-align: top; }
td { overflow-wrap: anywhere; }
.n { white-space: nowrap; }
.lbl { font-size: 0.75em; margin-left: 0.25rem; text-decoration: none;
       color: inherit; opacity: 0.65; }
a.lbl:hover, a.lbl:focus { text-decoration: underline; opacity: 1; }
.chart, .hist { width: 100%; height: auto; }
.axis { stroke: currentColor; stroke-width: 1; }
.tick, .axis-title { fill: currentColor; font-size: 11px; }
.iv { stroke: currentColor; stroke-width: 2; }
.pt { fill: currentColor; }
.band { fill: currentColor; opacity: 0.12; }
.msg { fill: none; stroke: currentColor; stroke-width: 1.5; }
.bar { fill: currentColor; opacity: 0.65; }
.limits li { margin-bottom: 0.25rem; }
.legend dt { font-weight: 600; margin-top: 0.4rem; }
.note { border-left: 3px solid #8886; margin: 1rem 0; padding: 0.25rem 0.75rem; }
"""


def _condition_rows(
    setup: Mapping[str, Any],
    firmware: Mapping[str, Any],
    run: Mapping[str, Any],
    record_name: str,
) -> str:
    """Builds the rows of the test condition table."""
    rows = [
        ("Firmware path", _text(firmware["firmware_path"])),
        ("ELF SHA-256", _text(firmware["elf_sha256"])),
        ("ESP-IDF version", _text(firmware["idf_version"])),
        (
            "ESP-NOW version",
            labelled(
                firmware["espnow_version"],
                "/firmware/espnow_version/value",
                record_name,
            ),
        ),
        (
            "Packet payload limit (bytes)",
            labelled(
                firmware["payload_limit_bytes"],
                "/firmware/payload_limit_bytes/value",
                record_name,
            ),
        ),
        (
            "PHY rate (Mbps)",
            labelled(setup["phy_rate_mbps"], "/setup/phy_rate_mbps/value", record_name),
        ),
        ("Country code", _text(setup["country_code"])),
        ("Run mode", _text(run["mode"])),
        ("Power save", _text(setup["power_save"])),
        ("Bluetooth controller", _text(setup["bluetooth_controller"])),
        ("Baseline source", _text(setup["baseline_source"])),
    ]
    for name in VARIABLES:
        # Only the first letter falls, so a unit such as dBm keeps its case.
        title = VARIABLE_TITLES[name]
        rows.append(
            (
                f"Baseline {title[:1].lower()}{title[1:]}",
                labelled(
                    setup["baseline"][name],
                    f"/setup/baseline/{name}/value",
                    record_name,
                ),
            )
        )
    return "".join(f"<tr><th>{key}</th><td>{value}</td></tr>" for key, value in rows)


def _declared_rows(declared: Mapping[str, Any], record_name: str) -> str:
    """Builds the rows of the declared geometry table."""
    rows = []
    for key in sorted(declared):
        entry = declared[key]
        value = _text(entry.get("value", ""))
        label = _text(entry.get("label", "declared"))
        href = f"{_text(record_name)}#{_text(f'/declared/{key}/value')}"
        shown = value or "<em>not stated</em>"
        rows.append(
            f"<tr><th>{_text(key)}</th><td>{shown}"
            f'<a class="lbl" href="{href}">[{label}]</a></td></tr>'
        )
    return "".join(rows)


def _short_conditions(
    cells: Sequence[Mapping[str, Any]],
    baseline: Mapping[str, Any],
    pass_name: str,
) -> str:
    """Names each condition that the rule for moved loss excludes."""
    items = []
    for variable in VARIABLES:
        short = [
            f"{_text(_digits(value))} ({len(visits)})"
            for value, visits in condition_visits(
                cells, baseline, pass_name, variable
            ).items()
            if len(visits) < VISITS_PER_CONDITION
        ]
        if short:
            items.append(
                f"<li>{_text(VARIABLE_TITLES[variable])}: {', '.join(short)}.</li>"
            )
    if not items:
        return ""
    return (
        f"<p>The rule excludes these conditions, because each one holds fewer than "
        f"{VISITS_PER_CONDITION} valid visits. The count of valid visits sits in "
        f"parentheses.</p><ul>" + "".join(items) + "</ul>"
    )


class Finding(Enum):
    """What the rule for moved loss states about one pass."""

    MOVED = "moved"
    NOT_MOVED = "not moved"
    TOO_FEW_VISITS = "too few visits"
    GRID = "grid"
    NO_PACKETS = "no packets"


@dataclass(frozen=True)
class PassResult:
    """The result of one pass, which the report and the terminal both state.

    Attributes:
        interval: The baseline loss interval, or None for a pass with no valid
            baseline cell.
        finding: What the rule for moved loss states about the pass.
        moved: The variables that moved loss, as `moved_loss` returns them. The
            list is empty for every finding other than MOVED.
    """

    interval: BaselineInterval | None
    finding: Finding
    moved: list[dict[str, Any]]


def is_without_packets(cells: Sequence[Mapping[str, Any]]) -> bool:
    """Returns whether a run is a run without received packets.

    The rule reads every pass of the run together (decision
    2026-12-29-a-run-without-received-packets.md).

    Args:
        cells: The cells section of the record.

    Returns:
        True when the run holds at least one valid pass and the receiver counted
        0 received packets in every valid pass.
    """
    counts = [
        _value(cell["receiver"]["packets_received"])
        for cell in cells
        if cell.get("valid") is True
    ]
    return bool(counts) and not any(counts)


def other_packets(cells: Sequence[Mapping[str, Any]]) -> list[tuple[str, int]]:
    """Returns the packets that a receiver counted outside packets_received.

    Args:
        cells: The cells section of the record.

    Returns:
        The title and the sum over the valid passes of each counter of
        OTHER_PACKET_TITLES whose sum is above 0.
    """
    sums = [
        (
            title,
            sum(
                int(_value(cell["receiver"][key]))
                for cell in cells
                if cell.get("valid") is True
            ),
        )
        for key, title in OTHER_PACKET_TITLES.items()
    ]
    return [(title, count) for title, count in sums if count > 0]


def pass_result(
    cells: Sequence[Mapping[str, Any]],
    baseline: Mapping[str, Any],
    pass_name: str,
    plan: str,
) -> PassResult:
    """Computes the result of one pass.

    A run without received packets gives that finding for each of its passes,
    before the plan, the visits, and the rule for moved loss.

    Args:
        cells: The cells section of the record, with every pass of the run.
        baseline: The baseline condition of the run.
        pass_name: The pass, broadcast or unicast.
        plan: The plan of the run, default or grid.

    Returns:
        The baseline loss interval and what the rule for moved loss states.
    """
    interval = baseline_interval(cells, baseline, pass_name)
    if is_without_packets(cells):
        return PassResult(interval, Finding.NO_PACKETS, [])
    if plan == GRID_PLAN:
        return PassResult(interval, Finding.GRID, [])
    if not any(
        len(visits) >= VISITS_PER_CONDITION
        for variable in VARIABLES
        for visits in condition_visits(cells, baseline, pass_name, variable).values()
    ):
        return PassResult(interval, Finding.TOO_FEW_VISITS, [])
    moved = moved_loss(cells, baseline, pass_name)
    return PassResult(interval, Finding.MOVED if moved else Finding.NOT_MOVED, moved)


def passes_of(cells: Sequence[Mapping[str, Any]]) -> list[str]:
    """Returns the passes that hold at least one valid cell, in their order.

    Args:
        cells: The cells section of the record.

    Returns:
        The names of the passes.
    """
    return [name for name in PASS_QUANTITY if _pass_cells(cells, name)]


def _visits(
    visits: Sequence[Mapping[str, Any]], quantity: str, record_name: str
) -> str:
    """Renders one condition with the ratio of each of its visits."""
    shown = [
        labelled(
            {"value": visit["ratio"], "label": "derived"},
            f"/cells/{visit['index']}/{quantity}/ratio/value",
            record_name,
        )
        for visit in visits
    ]
    ratios = ", ".join(shown[:-1]) + f", and {shown[-1]}"
    return f"{_text(_digits(visits[0]['x']))} states {ratios}"


def _finding(result: PassResult, quantity: str, record_name: str) -> str:
    """States what the rule for moved loss found on one pass.

    Args:
        result: The result of the pass.
        quantity: The loss quantity of the pass.
        record_name: The file name of the run record.

    Returns:
        One paragraph, and the list of the variables that moved loss if the
        pass has one.
    """
    if result.finding is Finding.MOVED:
        items = "".join(
            f"<li>{_text(VARIABLE_TITLES[entry['variable']])}: "
            f"{_visits(entry['low'], quantity, record_name)}. "
            f"{_visits(entry['high'], quantity, record_name)}.</li>"
            for entry in result.moved
        )
        return f"<p>These variables moved loss on this pass.</p><ul>{items}</ul>"
    sentences = {
        Finding.NOT_MOVED: "No variable moved loss on this pass.",
        Finding.TOO_FEW_VISITS: (
            f"No condition holds {VISITS_PER_CONDITION} valid visits, so the rule "
            "cannot name a variable on this pass."
        ),
        Finding.GRID: (
            "The grid plan visits each condition once, so this report names no "
            "variable."
        ),
        Finding.NO_PACKETS: (
            "The receiver counted no packet as received in this run, so this "
            "report names no variable."
        ),
    }
    return f"<p>{sentences[result.finding]}</p>"


def _paragraph(
    cells: Sequence[Mapping[str, Any]],
    baseline: Mapping[str, Any],
    pass_name: str,
    record_name: str,
    plan: str,
) -> str:
    """Builds the paragraph that names the variables that moved loss.

    The finding comes first. The drift band, the baseline loss interval, and
    the excluded conditions follow it.

    Args:
        cells: The cells section of the record.
        baseline: The baseline condition of the run.
        pass_name: The pass, broadcast or unicast.
        record_name: The file name of the run record.
        plan: The plan of the run, default or grid.

    Returns:
        The heading and the paragraphs of this pass.
    """
    quantity = PASS_QUANTITY[pass_name]
    result = pass_result(cells, baseline, pass_name, plan)
    interval = result.interval
    lines = [
        f"<h3>The {_text(pass_name)} pass</h3>",
        _finding(result, quantity, record_name),
    ]
    if interval is None:
        lines.append(
            "<p>This pass holds no valid baseline cell, so it has no baseline "
            "loss interval.</p>"
        )
    else:
        edges = [
            labelled(
                {"value": ratio, "label": "derived"},
                f"/cells/{index}/{quantity}/ratio/value",
                record_name,
            )
            for index, ratio in (
                (interval.low_cell, interval.low),
                (interval.high_cell, interval.high),
            )
        ]
        lines.append(
            f"<p>The drift band is {labelled_no_link(interval.width, 'derived')} of "
            f"{_text(QUANTITY_TITLES[quantity])}, from {interval.cell_count} baseline "
            f"cells.</p>"
            f"<p>The baseline loss interval runs from {edges[0]} to {edges[1]}. It "
            f"drops {interval.dropped} of those cells at each end.</p>"
        )

    # The rule judges no condition of these two findings, so it excludes none.
    if result.finding not in (Finding.NO_PACKETS, Finding.GRID):
        lines.append(_short_conditions(cells, baseline, pass_name))
    return "".join(lines)


def _other_packets(cells: Sequence[Mapping[str, Any]]) -> str:
    """Builds the list of the other packets of a run without received packets."""
    counts = other_packets(cells) if is_without_packets(cells) else []
    if not counts:
        return ""
    return (
        "<p>Over all valid passes of this run, the receiver counted these packets, "
        "which do not count as received.</p><ul>"
        + "".join(
            f"<li>{_text(title)}: {labelled_no_link(count, 'derived')}.</li>"
            for title, count in counts
        )
        + "</ul>"
    )


def _charts(
    cells: Sequence[Mapping[str, Any]],
    setup: Mapping[str, Any],
    pass_name: str,
    payload_limit_bytes: float,
) -> str:
    """Builds one chart per swept variable of one pass.

    Args:
        cells: The cells section of the record.
        setup: The setup section, which holds the baseline.
        pass_name: The pass, broadcast or unicast.
        payload_limit_bytes: The packet payload limit L. The payload chart adds
            message loss for a payload above it (thinkbook section 10).

    Returns:
        The charts of this pass.
    """
    baseline = setup["baseline"]
    quantity = PASS_QUANTITY[pass_name]
    interval = baseline_interval(cells, baseline, pass_name)
    band_low = interval.low if interval else 0.0
    band_high = interval.high if interval else 0.0
    sections: list[str] = []

    for variable in VARIABLES:
        points = _points(cells, baseline, pass_name, variable, quantity)
        if not points:
            continue
        extra: list[dict[str, Any]] = []
        note = ""
        if variable == "payload_bytes":
            message_points = _points(
                cells, baseline, pass_name, variable, "message_loss"
            )
            extra = [
                point for point in message_points if point["x"] > payload_limit_bytes
            ]
            if extra:
                note = "<p>The open squares state message loss.</p>"
        sections.append(
            f"<h3>{_text(VARIABLE_TITLES[variable])}</h3>"
            f"<p>{_text(_sentence_case(QUANTITY_TITLES[quantity]))}.</p>"
            + _chart(VARIABLE_TITLES[variable], points, band_low, band_high, extra)
            + note
        )
    if not sections:
        return (
            f"<p>This run states no cell of a swept variable on the "
            f"{_text(pass_name)} pass.</p>"
        )
    return f"<p>{SHADED_RANGE}</p>" + "".join(sections)


def _histograms(cells: Sequence[Mapping[str, Any]], record_name: str) -> str:
    """Builds the send-to-callback histogram of every unicast pass."""
    sections: list[str] = []
    for index, cell in _pass_cells(cells, "unicast"):
        sender = cell.get("sender")
        if not isinstance(sender, Mapping):
            continue
        entry = sender.get("send_to_callback_us_histogram")
        if not isinstance(entry, Mapping):
            continue
        counts = entry.get("value")
        if not isinstance(counts, list):
            continue
        href = (
            f"{_text(record_name)}"
            f"#{_text(f'/cells/{index}/sender/send_to_callback_us_histogram/value')}"
        )
        # A cell ID counts from 0, and every text for a reader counts from 1.
        number = cell["cell_id"] + 1
        sections.append(
            f"<h3>Cell {_text(number)}"
            f'<a class="lbl" href="{href}">[{_text(entry.get("label", ""))}]</a></h3>'
            + _histogram(counts, f"Send-to-callback time of cell {number}")
        )
    if not sections:
        return ""
    return (
        "<h2>Send-to-callback time</h2><p>One histogram per unicast pass. The "
        "16 bins double in width.</p>" + "".join(sections)
    )


def _condition_text(
    index: int,
    condition: Mapping[str, Any],
    baseline: Mapping[str, Any],
    record_name: str,
) -> str:
    """Renders the condition of one cell by the variables that it varies.

    A cell of the grid varies several variables, so its text states all three.
    """
    variable = cell_variable(condition, baseline)
    if variable == BASELINE:
        return "Baseline"
    names = VARIABLES if variable is None else (variable,)
    return "<br>".join(
        f"{_text(VARIABLE_TITLES[name])}: "
        + labelled(
            condition[name], f"/cells/{index}/condition/{name}/value", record_name
        )
        for name in names
    )


def _wait_shares(
    cells: Sequence[Mapping[str, Any]],
    baseline: Mapping[str, Any],
    payload_limit_bytes: int,
    record_name: str,
) -> str:
    """Builds the table of the loss and the wait share of each broadcast pass.

    The record lists its cells in run order, and the table keeps that order. It
    marks no row and names no cause (decision
    2026-12-24-the-radio-environment-of-a-run.md). An invalid pass states no
    counters and no loss, so it has no row.

    Args:
        cells: The cells section of the record.
        baseline: The baseline condition of the run.
        payload_limit_bytes: The packet payload limit L, 250 or 1470.
        record_name: The file name of the run record.

    Returns:
        The section, or an empty text for a run with no valid broadcast pass.
    """
    quantity = PASS_QUANTITY["broadcast"]
    rows = []
    for index, cell in _pass_cells(cells, "broadcast"):
        share = wait_share(
            cell["sender"]["send_to_callback_us_histogram"]["value"],
            int(_value(cell["read_back"]["payload_bytes"])),
            payload_limit_bytes,
        )
        # No key of the record states the share, so its link leads to the
        # histogram that it comes from.
        shown = (
            "none"
            if share is None
            else labelled(
                {"value": share, "label": "derived"},
                f"/cells/{index}/sender/send_to_callback_us_histogram/value",
                record_name,
            )
        )
        loss = labelled(
            cell[quantity]["ratio"],
            f"/cells/{index}/{quantity}/ratio/value",
            record_name,
        )
        condition = _condition_text(index, cell["condition"], baseline, record_name)
        # A cell ID counts from 0, and every text for a reader counts from 1.
        rows.append(
            f"<tr><td>{_text(cell['cell_id'] + 1)}</td><td>{condition}</td>"
            f"<td>{loss}</td><td>{shown}</td></tr>"
        )
    return wait_share_section("".join(rows)) if rows else ""


def wait_share_section(rows: str) -> str:
    """Builds the wait share section around the rows of its table.

    The mockup shows the same section, so both pages state one text.

    Args:
        rows: The table rows, as HTML with every value escaped.

    Returns:
        The heading, the meaning, the four limits, and the table.
    """
    limits = "".join(f"<li>{_text(limit)}</li>" for limit in WAIT_SHARE_LIMITS)
    loss_title = _text(_sentence_case(QUANTITY_TITLES[PASS_QUANTITY["broadcast"]]))
    return (
        f'<h2 id="{WAIT_SHARE_ANCHOR}">{WAIT_SHARE_TITLE}</h2>'
        f'<p>{_text(WAIT_SHARE_MEANING)}</p><ul class="limits">{limits}</ul>'
        f"<table><tr><th>Cell</th><th>Condition</th><th>{loss_title}</th>"
        f"<th>Wait share</th></tr>{rows}</table>"
    )


def render(document: Mapping[str, Any], record_name: str) -> str:
    """Builds the report of one run record.

    Args:
        document: The run record, as `write_record` wrote it.
        record_name: The file name of that record, which every link uses.

    Returns:
        One static HTML page.

    Raises:
        BolisReportError: The record carries no section that a report needs.
    """
    for section in ("run", "firmware", "nodes", "setup", "declared", "cells"):
        if section not in document:
            raise BolisReportError(
                f"the record states no {section} section, so no report follows."
            )

    run = document["run"]
    setup = document["setup"]
    cells = document["cells"]
    passes = passes_of(cells)

    stopped = ""
    if run.get("status") != "complete":
        stopped = (
            f'<p class="note">This run stopped before the end of its plan. '
            f"Reason: {_text(run.get('stopped_reason', 'none stated'))}</p>"
        )

    body = [
        f"<h1>Bolis run {_text(run['run_id'])}</h1>",
        f"<p>{_text(CLAIM_LIMIT)}</p>",
        stopped,
        f"<p>Started {_text(run['started_at'])}, ended {_text(run['ended_at'])}. "
        f"Plan {_text(run['plan'])}, mode {_text(run['mode'])}, Bolis "
        f"{_text(run['bolis_version'])}. Seed "
        f"{labelled(run['seed'], '/run/seed/value', record_name)}.</p>",
        # The result comes first, so a reader meets it on the first screen.
        "<h2>What moved loss</h2>",
        *(
            _paragraph(
                cells, setup["baseline"], pass_name, record_name, str(run["plan"])
            )
            for pass_name in passes
        ),
        _other_packets(cells),
        "<h2>Test condition</h2><table>"
        + _condition_rows(setup, document["firmware"], run, record_name)
        + "</table>",
        "<h2>Declared geometry</h2><table>"
        + _declared_rows(document["declared"], record_name)
        + "</table>",
    ]

    payload_limit_bytes = _value(document["firmware"]["payload_limit_bytes"])
    for pass_name in passes:
        body.append(f"<h2>Loss by variable in {_text(pass_name)} pass</h2>")
        body.append(_charts(cells, setup, pass_name, payload_limit_bytes))

    body.append(_histograms(cells, record_name))

    # The table holds one row per pass, so it sits at the end of the page, and
    # the limits lead to it.
    wait_shares = _wait_shares(
        cells, setup["baseline"], int(payload_limit_bytes), record_name
    )

    body.append(
        '<h2>Coverage and limits</h2><ul class="limits">'
        + "".join(f"<li>{_text(limit)}</li>" for limit in LIMITS)
        + "</ul>"
        # The pair sits beside the limits and outside the three of
        # specification section 4, which that list holds.
        + verification_pair(run, record_name)
        + (WAIT_SHARE_POINTER if wait_shares else "")
    )
    body.append(
        '<h2>Origin labels</h2><dl class="legend">'
        + "".join(
            f"<dt>[{_text(name)}]</dt><dd>{_text(meaning)}</dd>"
            for name, meaning in LABEL_LEGEND
        )
        + "</dl>"
        + wait_shares
        + f'<p>Run record: <a href="{_text(record_name)}">{_text(record_name)}</a></p>'
    )

    return (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Bolis run {_text(run['run_id'])}</title>"
        f"<style>{_STYLE}</style></head><body>" + "".join(body) + "</body></html>\n"
    )


def report_path(directory: Path, run_id: int) -> Path:
    """Returns the path of the report of one run.

    Args:
        directory: The directory that the host writes into.
        run_id: The run ID of this run.

    Returns:
        The path, beside the record and with the same stem.
    """
    return directory / f"bolis-{run_id}.html"


def write_report(document: Mapping[str, Any], directory: Path) -> Path:
    """Writes the report of one run beside its record.

    Args:
        document: The run record, as `write_record` wrote it.
        directory: The directory that holds the record of this run.

    Returns:
        The path of the report that the host wrote.

    Raises:
        BolisReportError: The record carries no section that a report needs, or
            the report did not reach the file.
    """
    run_id = document.get("run", {}).get("run_id")
    if not isinstance(run_id, int) or isinstance(run_id, bool):
        raise BolisReportError(f"the run ID is {run_id!r}, which names no report file.")

    path = report_path(directory, run_id)
    page = render(document, f"bolis-{run_id}.json")
    temporary = path.with_name(f"{path.name}.part")
    try:
        temporary.write_text(page, encoding="utf-8")
        temporary.replace(path)
    except OSError as error:
        temporary.unlink(missing_ok=True)
        raise BolisReportError(
            f"the host did not write the report {path}.",
            action="Check that the disk has free space before the next run.",
            detail=f"The system reported: {error}",
        ) from error
    return path
