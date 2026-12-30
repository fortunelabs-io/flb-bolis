"""Tests for the sample report that the repository shows.

Decision 2026-12-30-the-sample-report-of-the-repository.md places the report and
the run record of run 3 in docs/sample-report. These cases hold the record to the
hash that its evidence file states, and the page to the report builder.
"""

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from bolis.record import read_record
from bolis.report import render, write_report

SAMPLE = Path(__file__).resolve().parents[2] / "docs" / "sample-report"
RECORD = SAMPLE / "bolis-3.json"
REPORT = SAMPLE / "bolis-3.html"
NOTES = SAMPLE / "README.md"

# The run IDs of the pair that passed.
RUN_ID = 3
PAIR_RUN_ID = 4

# The hash that
# evidence/2026-12-24-the-fill-check-on-a-node-and-the-first-run-of-the-new-pair.md
# states for the record of run 3.
RECORD_SHA256 = "32217dbb077b484ffb57f932717afabd2f42037493a39f44f219728f72999cf0"

# Six pairs of hexadecimal digits, with a separator or without one.
MAC_ADDRESS = re.compile(
    r"(?<![0-9a-f])(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}(?![0-9a-f])"
    r"|(?<![0-9a-f])[0-9a-f]{12}(?![0-9a-f])",
    re.IGNORECASE,
)


def resolve(document: dict[str, Any], pointer: str) -> object:
    """Returns the value that one JSON Pointer names.

    Args:
        document: The parsed run record.
        pointer: The pointer, which starts with a slash.

    Returns:
        The value at that place of the record.
    """
    value: Any = document
    for part in pointer.split("/")[1:]:
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def test_the_record_is_the_unedited_file_of_the_run() -> None:
    """The evidence file states the hash of the record that the host wrote."""
    assert hashlib.sha256(RECORD.read_bytes()).hexdigest() == RECORD_SHA256


def test_the_record_belongs_to_the_pair_that_passed() -> None:
    """The sample shows a complete run of the pair of run 3 and run 4."""
    run = read_record(RECORD)["run"]

    assert run["run_id"] == RUN_ID
    assert run["verification_pair_run_id"] == PAIR_RUN_ID
    assert run["status"] == "complete"


def test_the_report_matches_the_report_builder() -> None:
    """The page cannot drift from the report that a run writes.

    After a change to the report, build the page again from the host directory:

        python -c "import json, pathlib; from bolis.report import write_report; \
        d = pathlib.Path('../docs/sample-report'); \
        write_report(json.loads((d / 'bolis-3.json').read_text('utf-8')), d)"
    """
    document = json.loads(RECORD.read_text(encoding="utf-8"))

    assert REPORT.read_text(encoding="utf-8") == render(document, RECORD.name)


def test_the_report_builder_writes_the_name_of_the_sample(tmp_path: Path) -> None:
    """The sample keeps the file name that the host gives a report."""
    document = json.loads(RECORD.read_text(encoding="utf-8"))

    assert write_report(document, tmp_path).name == REPORT.name


def test_every_record_link_of_the_report_opens() -> None:
    """Each link names the record beside the report and a key that it holds."""
    document = json.loads(RECORD.read_text(encoding="utf-8"))
    page = REPORT.read_text(encoding="utf-8")
    links = [link for link in re.findall(r'href="([^"]+)"', page) if link[0] != "#"]

    assert links
    for link in links:
        name, _, pointer = link.partition("#")
        assert name == RECORD.name
        assert resolve(document, pointer) is not None


def test_the_sample_holds_no_mac_address() -> None:
    """A run record and a report store no MAC address."""
    for path in (RECORD, REPORT):
        assert MAC_ADDRESS.search(path.read_text(encoding="utf-8")) is None


def test_the_pattern_finds_a_mac_address() -> None:
    """A pattern that finds nothing reads the same way as a clean file."""
    for text in ("02:00:00:aa:bb:cc", "02-00-00-AA-BB-CC", '"020000aabbcc"'):
        assert MAC_ADDRESS.search(text) is not None


def test_the_text_beside_the_report_states_the_verdict_and_its_limits() -> None:
    """The report gives no verdict on the pair, so the text beside it does."""
    page = REPORT.read_text(encoding="utf-8")
    notes = " ".join(NOTES.read_text(encoding="utf-8").split())

    assert "This report states no verdict on the pair" in page
    assert "The verification pair of run 3 and run 4 passed" in notes
    assert "2026-12-25-the-second-run-of-the-new-pair.md" in notes
    assert "no variable changed the loss" in notes
    assert "2 more lost packets" in notes
