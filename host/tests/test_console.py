"""Tests for the terminal display of a run.

Every case runs with no serial port, no node, and a clock that the case moves.
The live form writes to a text buffer that stands for a terminal.
"""

import io
import re
import time
from pathlib import Path
from typing import Any

import pytest

from bolis import BolisError
from bolis.console import (
    STALL_S,
    Form,
    LiveDisplay,
    Progress,
    QuietDisplay,
    RunDisplay,
    RunHeader,
    build_display,
    choose_form,
    format_about,
    format_condition,
    format_elapsed,
    format_power,
    header_lines,
    live_line,
    printable,
)
from bolis.protocol import Hello
from bolis.sweep import (
    PASS_FIXED_S,
    Cell,
    CellPlan,
    Variable,
    build_grid_plan,
    build_plan,
    expected_pass_s,
)
from bolis.transport import BolisNodeResetError, BolisPassSilentError

LIMIT = 1470
FRAMES = 2000
TERMINAL_COLUMNS = 80
BROADCAST = ("broadcast",)
BOTH_PASSES = ("broadcast", "unicast")

# The wall clock of run 3, which
# evidence/2026-12-24-the-fill-check-on-a-node-and-the-first-run-of-the-new-pair.md
# states, and the tolerances of the estimate.
BENCH_RUN_S = 816.0
TOTAL_TOLERANCE = 0.2
HALF_TOLERANCE = 0.1
HALF = 0.5

HELLO = Hello(
    chip="esp32s3",
    chip_revision=2,
    idf_version="v5.5.4",
    espnow_version=2,
    payload_limit_bytes=LIMIT,
    bolis_version="0.1.0",
    firmware_path="prebuilt",
    elf_sha256="ab" * 32,
    bluetooth_controller="disabled",
    country_code="01",
)

# A control character other than the line ending.
CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f]")
COLOR = re.compile(r"\x1b\[[0-9;]*3[0-7][0-9;]*m")


class FakeClock:
    """A monotonic clock that a case moves."""

    def __init__(self) -> None:
        """Starts the clock away from zero, as a real one does."""
        self.now_s = 1000.0

    def __call__(self) -> float:
        """Returns the present instant, in seconds."""
        return self.now_s


class Terminal(io.StringIO):
    """A text buffer that states whether it is a terminal."""

    def __init__(self, *, is_terminal: bool) -> None:
        """Holds what isatty answers."""
        super().__init__()
        self._is_terminal = is_terminal

    def isatty(self) -> bool:
        """Returns whether the buffer stands for a terminal."""
        return self._is_terminal


def plan() -> CellPlan:
    """Builds the default plan with one fixed order."""
    return build_plan(None, LIMIT, seed=614541017)


def entry(*, valid: bool = True, received: int = 1990) -> dict[str, Any]:
    """Builds the part of a cell entry that the display reads."""
    if not valid:
        return {
            "pass": "broadcast",
            "valid": False,
            "invalid_reason": "the pass wrote nothing for 3.0 s.",
        }
    return {
        "pass": "broadcast",
        "valid": True,
        "sender": {"packets_sent": {"value": FRAMES}},
        "receiver": {"packets_received": {"value": received}},
    }


def header(*, has_geometry: bool = True, passes: tuple[str, ...] = BROADCAST) -> str:
    """Builds the text that the display states before the first cell."""
    lines = header_lines(
        RunHeader(
            run_id=3,
            sender_port="/dev/ttyUSB0",
            sender=HELLO,
            receiver_port="/dev/ttyUSB1",
            receiver=HELLO,
            plan=plan(),
            pass_names=passes,
            out=Path("/home/user/bolis-runs"),
            has_geometry=has_geometry,
        ),
        BENCH_RUN_S,
    )
    return "\n".join(lines)


def display_of(
    kind: type[RunDisplay], stream: io.StringIO, passes: tuple[str, ...] = BROADCAST
) -> tuple[RunDisplay, FakeClock]:
    """Builds one form of the display with a clock that the case moves."""
    clock = FakeClock()
    return kind(Progress(plan(), passes, clock), stream), clock


@pytest.mark.parametrize(
    ("plain", "quiet", "is_terminal", "term", "expected"),
    [
        (False, False, True, "xterm-256color", Form.LIVE),
        (False, False, True, None, Form.LIVE),
        (False, False, True, "dumb", Form.PLAIN),
        (False, False, False, "xterm-256color", Form.PLAIN),
        (True, False, True, "xterm-256color", Form.PLAIN),
        (False, True, True, "xterm-256color", Form.QUIET),
    ],
)
def test_the_form_follows_the_options_and_the_terminal(
    *, plain: bool, quiet: bool, is_terminal: bool, term: str | None, expected: Form
) -> None:
    """Only a terminal that redraws a line gets the live form."""
    environ = {} if term is None else {"TERM": term}
    stream = Terminal(is_terminal=is_terminal)

    assert (
        choose_form(plain=plain, quiet=quiet, stream=stream, environ=environ)
        is expected
    )


def test_the_header_states_the_run_before_its_first_cell() -> None:
    """The header holds both nodes, the baseline, the plan, the time, and --out."""
    text = header()

    for line in (
        "Bolis run 3",
        "  Sender     /dev/ttyUSB0   esp32s3, Bolis 0.1.0, ESP-IDF v5.5.4",
        "  Receiver   /dev/ttyUSB1   esp32s3, Bolis 0.1.0, ESP-IDF v5.5.4",
        "  Baseline   channel 1, 11 dBm (set 44), 128 bytes",
        "  Plan       108 cells of 2000 frames, broadcast, seed 614541017",
        "  Time       about 14 min",
        "  Output     /home/user/bolis-runs",
        "Do not move the boards during the sweep.",
    ):
        assert line in text.split("\n")
    assert "geometry" not in text


def test_the_header_warns_about_an_empty_geometry() -> None:
    """The warning arrives while the user can still start again."""
    text = header(has_geometry=False)

    assert "! No geometry is declared" in text
    assert "--distance" in text


def test_the_header_of_a_unicast_run_names_both_passes() -> None:
    """A unicast run sends its frames once per pass."""
    assert "2000 frames per pass, broadcast and unicast" in header(passes=BOTH_PASSES)


def test_the_expected_duration_agrees_with_the_bench() -> None:
    """The model of the default plan stays near the run that took 816 s."""
    expected_s = Progress(plan(), BROADCAST).expected_s

    assert expected_s == pytest.approx(BENCH_RUN_S, rel=TOTAL_TOLERANCE)
    assert Progress(plan(), BOTH_PASSES).expected_s == pytest.approx(2 * expected_s)


@pytest.mark.parametrize("pace", [0.8, 1.0, 1.2, 1.5])
def test_the_time_left_corrects_itself_with_the_measured_pace(pace: float) -> None:
    """At half of a run, a bench slower than the model still gets a fair estimate."""
    clock = FakeClock()
    cells = plan()
    progress = Progress(cells, BROADCAST, clock)
    durations_s = [pace * expected_pass_s(cell, cells) for cell in cells.cells]
    total_s = sum(durations_s)

    progress.start()
    elapsed_s = 0.0
    for cell_id, duration_s in enumerate(durations_s):
        progress.start_cell(cell_id)
        clock.now_s += duration_s
        elapsed_s += duration_s
        progress.finish_cell()
        if elapsed_s >= HALF * total_s:
            break

    assert abs(progress.left_s - (total_s - elapsed_s)) <= HALF_TOLERANCE * total_s


def test_the_percentage_follows_airtime_and_not_the_count_of_cells() -> None:
    """A cell of long frames moves the percentage further than a short one."""
    cells = plan()
    moved: dict[int, int] = {}
    for payload in (14, LIMIT):
        cell_id = next(
            index
            for index, cell in enumerate(cells.cells)
            if cell.payload_bytes == payload
        )
        progress = Progress(cells, BROADCAST, FakeClock())
        progress.start_cell(cell_id)
        progress.finish_cell()
        moved[payload] = progress.percent_done

    assert moved == {14: 0, LIMIT: 3}


def test_the_percentage_moves_inside_a_cell_and_ends_at_100() -> None:
    """A reply of the sender moves the percentage, and the last cell ends it."""
    cells = plan()
    progress = Progress(cells, BOTH_PASSES, FakeClock())
    seen = [progress.percent_done]
    for cell_id in range(len(cells.cells)):
        progress.start_cell(cell_id)
        for name in BOTH_PASSES:
            for frames_sent in (FRAMES // 2, None, FRAMES):
                progress.advance_pass(name, frames_sent)
                seen.append(progress.percent_done)
        progress.finish_cell()
        seen.append(progress.percent_done)

    assert seen == sorted(seen)
    assert (seen[0], seen[-1]) == (0, 100)


def test_the_live_line_reads_as_the_specification_states() -> None:
    """The live line holds the cell, the percentage, the condition, and the time."""
    clock = FakeClock()
    cells = plan()
    progress = Progress(cells, BROADCAST, clock)
    progress.start()
    for cell_id in range(41):
        progress.start_cell(cell_id)
        clock.now_s += expected_pass_s(cells.cells[cell_id], cells)
        progress.finish_cell()
    progress.start_cell(41)

    line = live_line(progress, TERMINAL_COLUMNS)

    assert re.fullmatch(
        r"Sweeping  cell 42/108  \d+%  \S.*\S  \d+:\d\d elapsed, about \d+ min left",
        line,
    )
    assert format_condition(cells.cells[41]) in line


def test_every_live_line_of_the_default_plan_keeps_its_condition_in_80_columns() -> (
    None
):
    """No cell of the default plan drops a part of the line at 80 columns."""
    clock = FakeClock()
    cells = plan()
    progress = Progress(cells, BROADCAST, clock)
    progress.start()
    for cell_id, cell in enumerate(cells.cells):
        progress.start_cell(cell_id)
        line = live_line(progress, TERMINAL_COLUMNS)
        assert len(line) <= TERMINAL_COLUMNS
        assert format_condition(cell) in line
        clock.now_s += expected_pass_s(cell, cells)
        progress.finish_cell()


def test_a_narrow_terminal_drops_the_condition_and_then_the_elapsed_time() -> None:
    """The time left stays longest, because it answers the first question."""
    progress = Progress(plan(), BROADCAST, FakeClock())
    progress.start_cell(0)
    condition = format_condition(plan().cells[0])
    widest = live_line(progress, TERMINAL_COLUMNS)

    middle = live_line(progress, len(widest) - 1)
    narrow = live_line(progress, len(middle) - 1)

    assert condition not in middle
    assert "elapsed" in middle
    assert "elapsed" not in narrow
    assert narrow.endswith("left")


def test_a_line_of_the_grid_fits_80_columns() -> None:
    """A grid cell names three values, so its condition leaves the line first."""
    cells = build_grid_plan(None, LIMIT, seed=1)
    progress = Progress(cells, BROADCAST, FakeClock())
    progress.start_cell(len(cells.cells) - 1)

    line = live_line(progress, TERMINAL_COLUMNS)

    assert len(line) <= TERMINAL_COLUMNS
    assert "elapsed" in line


def test_a_silent_sender_shows_on_the_live_line() -> None:
    """The line states the wait after STALL_S and drops it with the next reply."""
    clock = FakeClock()
    progress = Progress(plan(), BROADCAST, clock)
    progress.start_cell(0)
    clock.now_s += STALL_S - 0.1
    assert "waiting" not in live_line(progress, TERMINAL_COLUMNS)

    clock.now_s += 0.1
    line = live_line(progress, TERMINAL_COLUMNS)
    assert "waiting for the sender" in line
    assert len(line) <= TERMINAL_COLUMNS

    progress.advance_pass("broadcast", 100)
    assert "waiting" not in live_line(progress, TERMINAL_COLUMNS)

    progress.finish_cell()
    clock.now_s += STALL_S
    assert "waiting" not in live_line(progress, TERMINAL_COLUMNS)


@pytest.mark.parametrize(
    ("error", "happened"),
    [
        (BolisPassSilentError(3, 3.0, 700), "the sender stopped replying"),
        (BolisNodeResetError(3), "a node started again"),
    ],
)
def test_a_retried_pass_leaves_one_line(error: BolisError, happened: str) -> None:
    """The line states what happened and what Bolis does next."""
    stream = io.StringIO()
    display, _clock = display_of(RunDisplay, stream)

    display.cell_started(16)
    display.pass_retried(16, "broadcast", error)

    assert stream.getvalue() == f"! Cell 17: {happened}. Bolis runs the cell again.\n"


def test_a_retried_unicast_pass_names_the_pass() -> None:
    """The host runs the unicast pass again and not the whole cell."""
    stream = io.StringIO()
    display, _clock = display_of(RunDisplay, stream, BOTH_PASSES)

    display.cell_started(0)
    display.pass_retried(0, "unicast", BolisPassSilentError(3, 3.0, 700))

    assert "Bolis runs the unicast pass again." in stream.getvalue()


@pytest.mark.parametrize(
    ("left", "expected"),
    [
        (
            entry(valid=False),
            "! Cell 1 is invalid: the pass wrote nothing for 3.0 s. Bolis leaves "
            "it out of the result.",
        ),
        (
            entry(received=0),
            "! Cell 1: the receiver got 0 of 2000 packets. Bolis keeps the cell in "
            "the result.",
        ),
    ],
)
@pytest.mark.parametrize("kind", [RunDisplay, LiveDisplay])
def test_a_cell_that_needs_attention_leaves_one_line(
    kind: type[RunDisplay], left: dict[str, Any], expected: str
) -> None:
    """An invalid cell and a cell with 0 received packets each leave a line."""
    stream = io.StringIO()
    display, _clock = display_of(kind, stream)

    display.cell_started(0)
    display.cell_finished(0, [left])

    assert stream.getvalue().count(expected) == 1


@pytest.mark.parametrize(
    ("rerun_is_valid", "state", "attention_lines"),
    [(True, "valid", 0), (False, "invalid", 1)],
)
def test_the_last_attempt_of_a_pass_decides_its_cell(
    rerun_is_valid: bool, state: str, attention_lines: int
) -> None:
    """A failed attempt that a rerun replaced leaves no line of its own."""
    stream = io.StringIO()
    display, _clock = display_of(RunDisplay, stream)

    display.cell_started(0)
    display.cell_finished(0, [entry(valid=False), entry(valid=rerun_is_valid)])

    text = stream.getvalue()
    assert f"cell 1/108 done, {state}, " in text
    assert text.count("is invalid") == attention_lines


def test_the_display_states_no_loss_of_a_cell() -> None:
    """A user who sees loss during a sweep can stop a run that looks bad."""
    texts = []
    for received in (1990, 1):
        stream = io.StringIO()
        display, _clock = display_of(RunDisplay, stream)
        display.cell_started(0)
        display.cell_finished(0, [entry(received=received)])
        texts.append(stream.getvalue())

    assert texts[0] == texts[1]


def test_the_plain_form_writes_one_complete_line_per_cell() -> None:
    """The plain form holds no control character, and each line stands alone."""
    stream = io.StringIO()
    display, clock = display_of(RunDisplay, stream)
    cells = plan().cells

    display.start()
    for cell_id in range(len(cells)):
        display.cell_started(cell_id)
        display.pass_progress(cell_id, "broadcast", FRAMES)
        clock.now_s += PASS_FIXED_S
        display.cell_finished(cell_id, [entry(valid=cell_id != 1)])
    display.close()

    text = stream.getvalue()
    assert CONTROL.search(text) is None
    lines = [line for line in text.splitlines() if not line.startswith("!")]
    assert len(lines) == len(cells)
    assert re.fullmatch(
        r"cell 1/108 done, valid, .+, 0:01 elapsed, about \d+ min left", lines[0]
    )
    assert lines[1].startswith("cell 2/108 done, invalid, ")
    assert lines[-1].endswith(" elapsed")


def test_the_quiet_form_writes_nothing() -> None:
    """The quiet form drops the header, the events, and the progress."""
    stream = io.StringIO()
    display, _clock = display_of(QuietDisplay, stream)

    display.start()
    display.cell_started(0)
    display.pass_retried(0, "broadcast", BolisPassSilentError(3, 3.0, 700))
    display.cell_finished(0, [entry(received=0)])
    display.turn_off(ValueError("broken"))

    assert stream.getvalue() == ""


def live_output() -> str:
    """Runs the live form through one cell and returns what the terminal got."""
    stream = io.StringIO()
    display, _clock = display_of(LiveDisplay, stream)
    display.start()
    display.cell_started(0)
    display.pass_retried(0, "broadcast", BolisPassSilentError(3, 3.0, 700))
    # The redraw thread runs on the wall clock, so the case waits for it.
    deadline = time.monotonic() + 5.0
    while "Sweeping" not in stream.getvalue() and time.monotonic() < deadline:
        time.sleep(0.01)
    display.cell_finished(0, [entry()])
    display.close()
    return stream.getvalue()


def test_the_live_form_redraws_one_line_and_clears_it() -> None:
    """The thread draws the live line, and the end of the run erases it."""
    text = live_output()

    assert "Sweeping  cell 1/108" in text
    assert text.count("Bolis runs the cell again.") == 1
    # The display erases the line and shows the cursor again.
    assert "\x1b[2K" in text.rsplit("Sweeping", 1)[1]
    assert text.rfind("\x1b[?25h") > text.rfind("\x1b[?25l")


def test_color_repeats_the_text_and_no_color_turns_it_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A line that asks for attention carries a mark, so it needs no color."""
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.delenv("NO_COLOR", raising=False)
    assert COLOR.search(live_output()) is not None

    monkeypatch.setenv("NO_COLOR", "1")
    text = live_output()
    assert COLOR.search(text) is None
    assert "! Cell 1: the sender stopped replying." in text


def test_a_failure_of_the_stream_raises_from_no_closing_call() -> None:
    """The host writes the record after the display ends, so no end raises."""
    for kind in (RunDisplay, LiveDisplay):
        stream = io.StringIO()
        display, _clock = display_of(kind, stream)
        display.start()
        stream.close()
        display.turn_off(ValueError("broken"))
        display.close()


def test_a_control_character_reaches_no_terminal() -> None:
    """A node or a path can hold an escape sequence, and the display drops it."""
    assert printable("esp32\x1b[2J\r\n") == "esp32?[2J??"


@pytest.mark.parametrize(
    ("form", "kind"),
    [
        (Form.LIVE, LiveDisplay),
        (Form.PLAIN, RunDisplay),
        (Form.QUIET, QuietDisplay),
    ],
)
def test_each_form_has_one_display(form: Form, kind: type[RunDisplay]) -> None:
    """The three forms share one interface."""
    assert type(build_display(form, plan(), BROADCAST, io.StringIO())) is kind


@pytest.mark.parametrize(
    ("elapsed_s", "text"), [(0.0, "0:00"), (312.9, "5:12"), (3725.0, "1:02:05")]
)
def test_an_elapsed_time_reads_as_a_clock(elapsed_s: float, text: str) -> None:
    """The hours appear from one hour on."""
    assert format_elapsed(elapsed_s) == text


@pytest.mark.parametrize(
    ("duration_s", "text"),
    [
        (0.0, "about 10 s"),
        (41.0, "about 50 s"),
        (50.1, "about 1 min"),
        (540.0, "about 9 min"),
        (816.0, "about 14 min"),
        (3600.0, "about 1 h"),
        (6000.0, "about 1 h 40 min"),
    ],
)
def test_an_estimate_states_no_seconds_above_one_minute(
    duration_s: float, text: str
) -> None:
    """The text of an estimate claims no precision that it does not have."""
    assert format_about(duration_s) == text


# The mapping of esp_wifi_set_max_tx_power in esp_wifi.h of ESP-IDF v5.5.
@pytest.mark.parametrize(
    ("set_value", "dbm"),
    [
        (8, 2),
        (20, 5),
        (28, 7),
        (34, 8),
        (44, 11),
        (52, 13),
        (56, 14),
        (60, 15),
        (66, 16),
        (72, 18),
        (80, 20),
    ],
)
def test_a_power_states_dbm_with_the_set_value(set_value: int, dbm: int) -> None:
    """The set value stays beside the power, because --power takes it."""
    assert format_power(set_value) == f"{dbm} dBm (set {set_value})"


@pytest.mark.parametrize(
    ("variable", "text"),
    [
        (Variable.BASELINE, "baseline"),
        (Variable.CHANNEL, "channel 6"),
        (Variable.POWER, "11 dBm (set 44)"),
        (Variable.PAYLOAD, "payload 2940 bytes"),
        (Variable.GRID, "channel 6, 11 dBm (set 44), payload 2940 bytes"),
    ],
)
def test_a_condition_names_the_variable_under_test(
    variable: Variable, text: str
) -> None:
    """A cell names the variable that it varies, and a grid cell names all."""
    assert format_condition(Cell(6, 44, 2940, variable)) == text
