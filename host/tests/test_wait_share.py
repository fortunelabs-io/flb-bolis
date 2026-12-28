"""Tests for the wait share of a broadcast pass.

Decision 2026-12-24-the-radio-environment-of-a-run.md defines the wait share
and states its value on each channel of run 1 and run 2, which tests/data
holds. No case opens a port and no case reaches a network.
"""

import copy
import re
from pathlib import Path
from typing import Any

import pytest
from examples import configured, histogram, record

from bolis.pair import format_verdict, judge_pair
from bolis.record import read_record
from bolis.report import (
    HISTOGRAM_BINS,
    WAIT_SHARE_LIMITS,
    WAIT_SHARE_POINTER,
    WAIT_SHARE_TITLE,
    BolisReportError,
    drift_band,
    moved_loss,
    render,
    wait_share,
)
from bolis.sweep import PAYLOAD_LIMIT_BYTES_V1, PAYLOAD_LIMIT_BYTES_V2

DATA = Path(__file__).parent / "data"
RUN_1 = DATA / "bolis-1.json"
RUN_2 = DATA / "bolis-2.json"

# The baseline power set value and payload, which every row of the channel
# table of the decision holds.
BASE_POWER = 44
BASE_PAYLOAD_BYTES = 128

# The lowest and the highest wait share of each channel in that table, for run 1
# and for run 2. Channel 1 holds 8 cells, and every other channel holds one.
CHANNEL_TABLE = {
    1: ((0.059, 0.196), (0.106, 0.169)),
    2: ((0.302, 0.302), (0.117, 0.117)),
    3: ((0.093, 0.093), (0.069, 0.069)),
    4: ((0.098, 0.098), (0.094, 0.094)),
    5: ((0.136, 0.136), (0.088, 0.088)),
    6: ((0.110, 0.110), (0.096, 0.096)),
    7: ((0.012, 0.012), (0.022, 0.022)),
    8: ((0.013, 0.013), (0.028, 0.028)),
    9: ((0.003, 0.003), (0.083, 0.083)),
    10: ((0.049, 0.049), (0.045, 0.045)),
    11: ((0.117, 0.117), (0.100, 0.100)),
}

# The table states three decimal places, so a share lies within half a unit of
# the last place. The small part covers a share that sits on that edge.
TABLE_TOLERANCE = 0.0005 + 1e-9

# The drift band of run 1 and of run 2 before the report stated a wait share.
DRIFT_BANDS = ((RUN_1, 0.0), (RUN_2, 0.0015))

BROADCAST = "broadcast"

# The limits that the decision requires beside the wait share.
LIMIT_COUNT = 4


def value_of(section: dict[str, Any], key: str) -> int:
    """Returns the whole number that one labelled entry holds."""
    return int(section[key]["value"])


def share_of(cell: dict[str, Any], limit_bytes: int) -> float | None:
    """Computes the wait share of one cell of a record."""
    return wait_share(
        cell["sender"]["send_to_callback_us_histogram"]["value"],
        value_of(cell["read_back"], "payload_bytes"),
        limit_bytes,
    )


def counts_in(**bins: int) -> list[int]:
    """Builds a histogram with the given counts, such as bin_5=3."""
    counts = [0] * HISTOGRAM_BINS
    for name, count in bins.items():
        counts[int(name.removeprefix("bin_"))] = count
    return counts


def table_rows(page: str) -> list[list[str]]:
    """Returns the visible text of each data row of the wait share table."""
    section = page.split('<h2 id="wait-share">', 1)[1].split("</table>", 1)[0]
    rows = re.findall(r"<tr>(.*?)</tr>", section, flags=re.S)
    return [
        [
            re.sub(r"<[^>]+>", " ", item).strip()
            for item in re.findall(r"<td>(.*?)</td>", row, flags=re.S)
        ]
        for row in rows[1:]
    ]


@pytest.mark.parametrize("channel", CHANNEL_TABLE)
@pytest.mark.parametrize(("run", "path"), [(0, RUN_1), (1, RUN_2)])
def test_the_wait_share_matches_the_channel_table_of_the_record(
    run: int, path: Path, channel: int
) -> None:
    """The function gives each value that the decision states for the pair."""
    document = read_record(path)
    limit = value_of(document["firmware"], "payload_limit_bytes")
    shares = [
        share_of(cell, limit)
        for cell in document["cells"]
        if value_of(cell["read_back"], "channel") == channel
        and value_of(cell["read_back"], "power_set_value_read_back") == BASE_POWER
        and value_of(cell["read_back"], "payload_bytes") == BASE_PAYLOAD_BYTES
    ]
    low, high = CHANNEL_TABLE[channel][run]

    stated = [share for share in shares if share is not None]
    assert len(stated) == (8 if channel == 1 else 1)
    assert min(stated) == pytest.approx(low, abs=TABLE_TOLERANCE)
    assert max(stated) == pytest.approx(high, abs=TABLE_TOLERANCE)


# The airtime of 128 bytes is 1560 us, in bin 5. A 1471-byte message above
# L = 1470 divides into frames of 736 and 735 bytes, and 6536 us falls in bin 7.
# A 251-byte message above L = 250 divides into frames of 126 and 125 bytes, and
# 1544 us falls in bin 5, while one frame of 251 bytes takes 2600 us, in bin 6.
@pytest.mark.parametrize(
    ("payload_bytes", "limit_bytes", "floor"),
    [
        (14, PAYLOAD_LIMIT_BYTES_V2, 4),
        (128, PAYLOAD_LIMIT_BYTES_V2, 5),
        (251, PAYLOAD_LIMIT_BYTES_V2, 6),
        (251, PAYLOAD_LIMIT_BYTES_V1, 5),
        (1470, PAYLOAD_LIMIT_BYTES_V2, 8),
        (1471, PAYLOAD_LIMIT_BYTES_V2, 7),
    ],
)
def test_the_bin_of_the_largest_frame_does_not_count(
    payload_bytes: int, limit_bytes: int, floor: int
) -> None:
    """A frame counts as one that waited only above the bin of its airtime."""
    counts = [0] * HISTOGRAM_BINS
    counts[floor] = 3
    counts[floor + 1] = 1

    assert wait_share(counts, payload_bytes, limit_bytes) == pytest.approx(0.25)


def test_the_last_bin_counts() -> None:
    """The highest bin holds every longer time, so the share includes it."""
    counts = counts_in(bin_5=1, bin_15=1)

    share = wait_share(counts, BASE_PAYLOAD_BYTES, PAYLOAD_LIMIT_BYTES_V2)

    assert share == pytest.approx(0.5)


def test_an_empty_histogram_has_no_wait_share() -> None:
    """A pass that counted no callback states no share, and not a share of 0."""
    counts = [0] * HISTOGRAM_BINS

    assert wait_share(counts, BASE_PAYLOAD_BYTES, PAYLOAD_LIMIT_BYTES_V2) is None


def test_a_histogram_of_another_width_is_refused() -> None:
    """The bin of an airtime has a meaning on the 16-bin scale alone."""
    with pytest.raises(BolisReportError, match="15 bins"):
        wait_share([1] * 15, BASE_PAYLOAD_BYTES, PAYLOAD_LIMIT_BYTES_V2)


@pytest.mark.parametrize("path", [RUN_1, RUN_2])
def test_the_report_states_each_broadcast_pass_in_run_order(path: Path) -> None:
    """Each row states the loss and the wait share of its own cell."""
    document = read_record(path)
    limit = value_of(document["firmware"], "payload_limit_bytes")

    page = render(document, path.name)
    rows = table_rows(page)

    assert len(rows) == len(document["cells"])
    for index, (row, cell) in enumerate(zip(rows, document["cells"], strict=True)):
        number, _condition, loss, share = row
        assert number == str(cell["cell_id"] + 1)
        ratio = cell["first_attempt_loss"]["ratio"]["value"]
        assert loss.split()[0] == ("0" if ratio == 0 else f"{ratio:.4f}")
        assert share.split() == [f"{share_of(cell, limit):.4f}", "[derived]"]
        pointer = f"#/cells/{index}/sender/send_to_callback_us_histogram/value"
        assert f'href="{path.name}{pointer}"' in page


def test_the_report_states_the_four_limits_of_the_wait_share() -> None:
    """The limits stand beside the table, and the page leads to it."""
    page = render(read_record(RUN_1), RUN_1.name)
    section = page.split('<h2 id="wait-share">', 1)[1]

    assert len(WAIT_SHARE_LIMITS) == LIMIT_COUNT
    for limit in WAIT_SHARE_LIMITS:
        assert limit in section
    assert WAIT_SHARE_POINTER in page
    assert section.startswith(WAIT_SHARE_TITLE)


def test_a_pass_with_an_empty_histogram_states_none() -> None:
    """The row keeps its loss and states no share."""
    document = record()
    document["cells"][0]["sender"]["send_to_callback_us_histogram"] = histogram()

    rows = table_rows(render(document, "bolis-1.json"))

    assert [row[3] for row in rows] == ["none"]


def test_a_unicast_pass_and_an_invalid_pass_have_no_row() -> None:
    """The time of a unicast pass also holds each retry, so it has no share."""
    document = record()
    broadcast = document["cells"][0]
    unicast = copy.deepcopy(broadcast)
    loss = unicast.pop("first_attempt_loss")
    unicast.update({"pass": "unicast", "post_retry_loss": loss})
    invalid = {key: broadcast[key] for key in ("cell_id", "pass", "condition")}
    invalid |= {"valid": False, "invalid_reason": "the node fell silent."}
    document["cells"] = [invalid, broadcast, unicast]

    assert len(table_rows(render(document, "bolis-1.json"))) == 1


def test_a_run_without_a_broadcast_pass_has_no_table() -> None:
    """A report shows no empty section, and no sentence that leads to one."""
    document = record()
    document["cells"] = []

    page = render(document, "bolis-1.json")

    assert WAIT_SHARE_TITLE not in page


def test_a_cell_of_the_grid_states_each_variable() -> None:
    """A cell that varies several variables names all three of them."""
    document = record()
    document["cells"][0]["condition"]["channel"] = configured(6)
    document["cells"][0]["condition"]["power_set_value"] = configured(80)

    condition = table_rows(render(document, "bolis-1.json"))[0][1]

    for text in ("Channel: ", "Transmit power", "Payload size"):
        assert text in condition


@pytest.mark.parametrize(("path", "band"), DRIFT_BANDS)
def test_the_wait_share_changes_no_rule(path: Path, band: float) -> None:
    """The moved-loss list and the band keep the values that they had."""
    document = read_record(path)
    arguments = (document["cells"], document["setup"]["baseline"], BROADCAST)

    assert moved_loss(*arguments) == []
    assert drift_band(*arguments) == pytest.approx(band)


def test_the_wait_share_changes_no_verdict() -> None:
    """A pair whose every frame waited gets the verdict of the bench records."""
    records = [read_record(RUN_1), read_record(RUN_2)]
    before = format_verdict(judge_pair(*records))
    for document in records:
        for cell in document["cells"]:
            entry = cell["sender"]["send_to_callback_us_histogram"]
            entry["value"] = counts_in(bin_15=sum(entry["value"]))
            limit = value_of(document["firmware"], "payload_limit_bytes")
            assert share_of(cell, limit) == pytest.approx(1.0)

    verdict = judge_pair(*records)

    assert format_verdict(verdict) == before
    assert not verdict.passed
    assert not verdict.intervals_overlap
    assert verdict.lists_identical is None
