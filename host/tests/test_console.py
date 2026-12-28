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
from test_report import (
    HIGH_LOSSES,
    LOW_LOSSES,
    document_with,
    two_channels,
    with_failed_attempts,
)
from test_report import cell as cell_entry

from bolis import BolisError
from bolis.console import (
    BAR_POSITIONS,
    STALL_S,
    Form,
    LiveDisplay,
    Progress,
    QuietDisplay,
    RunDisplay,
    RunEnd,
    RunHeader,
    build_display,
    choose_form,
    color_live_lines,
    error_lines,
    format_about,
    format_condition,
    format_duration,
    format_elapsed,
    format_power,
    header_lines,
    live_lines,
    missing_ports_lines,
    printable,
    progress_bar,
    result_lines,
    show_end,
    show_start,
    stopped_lines,
)
from bolis.orchestrator import BolisNodeResetError
from bolis.protocol import Hello
from bolis.report import render
from bolis.sweep import (
    PASS_FIXED_S,
    Cell,
    CellPlan,
    Variable,
    build_grid_plan,
    build_plan,
    expected_pass_s,
)
from bolis.transport import BolisPassSilentError, UsbPort

LIMIT = 1470
FRAMES = 2000
TERMINAL_COLUMNS = 80
BROADCAST = ("broadcast",)
BOTH_PASSES = ("broadcast", "unicast")
HALF_OF_CELLS = 54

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
COLOR = re.compile(r"\x1b\[[0-9;]*m")
COLORED = re.compile(r"\x1b\[(3[0-7])m(.*?)\x1b\[0m", re.DOTALL)
GREEN, YELLOW, RED, CYAN = "32", "33", "31", "36"
# One control sequence of a terminal, one control character, or plain text.
TERMINAL_PART = re.compile(r"\x1b\[([?0-9;]*)([A-Za-z])|([\r\n])|([^\x1b\r\n]+)")
BAR = re.compile(rf"\[[#-]{{{BAR_POSITIONS}}}\]")
# The bar and its two brackets.
BAR_COLUMNS = BAR_POSITIONS + 2


# The output directory of the cases. Windows prints it with backslashes, so an
# expected text takes the path from here and never states it.
OUT = Path("/home/user/bolis-runs")
REPORT = OUT / "bolis-3.html"
RECORD = OUT / "bolis-3.json"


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


def screen_of(output: str) -> list[str]:
    """Returns the lines that a terminal shows after it took an output.

    It follows the sequences that the live form writes. Any other sequence
    fails the case, because the screen would then be wrong without a sign.
    """
    rows = [""]
    row = column = 0
    end = 0
    for part in TERMINAL_PART.finditer(output):
        assert part.start() == end, repr(output[end : part.start()])
        end = part.end()
        argument, command, control, text = part.groups()
        if text is not None:
            line = rows[row].ljust(column)
            rows[row] = line[:column] + text + line[column + len(text) :]
            column += len(text)
        elif control == "\r":
            column = 0
        elif control == "\n":
            row, column = row + 1, 0
            if row == len(rows):
                rows.append("")
        elif command == "K" and argument == "2":
            rows[row] = ""
        elif command == "A":
            row = max(0, row - int(argument or 1))
        else:
            # A color, or the cursor that hides and appears.
            assert command in "mhl", part.group()
    assert end == len(output), repr(output[end:])
    return [line.rstrip() for line in rows if line.strip()]


def colored_parts(output: str) -> list[tuple[str, str]]:
    """Returns each colored part of an output, as its color code and its text."""
    return COLORED.findall(output)


def first_line(progress: Progress, width: int) -> str:
    """Returns the live line, which stands above the bar."""
    return live_lines(progress, width)[0]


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
            out=OUT,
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
        f"  Output     {OUT}",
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

    line = first_line(progress, TERMINAL_COLUMNS)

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
        line = first_line(progress, TERMINAL_COLUMNS)
        assert len(line) <= TERMINAL_COLUMNS
        assert format_condition(cell) in line
        clock.now_s += expected_pass_s(cell, cells)
        progress.finish_cell()


def test_a_narrow_terminal_drops_the_condition_and_then_the_elapsed_time() -> None:
    """The time left stays longest, because it answers the first question."""
    progress = Progress(plan(), BROADCAST, FakeClock())
    progress.start_cell(0)
    condition = format_condition(plan().cells[0])
    widest = first_line(progress, TERMINAL_COLUMNS)

    middle = first_line(progress, len(widest) - 1)
    narrow = first_line(progress, len(middle) - 1)

    assert condition not in middle
    assert "elapsed" in middle
    assert "elapsed" not in narrow
    assert narrow.endswith("left")


def test_a_line_of_the_grid_fits_80_columns() -> None:
    """A grid cell names three values, so its condition leaves the line first."""
    cells = build_grid_plan(None, LIMIT, seed=1)
    progress = Progress(cells, BROADCAST, FakeClock())
    progress.start_cell(len(cells.cells) - 1)

    line = first_line(progress, TERMINAL_COLUMNS)

    assert len(line) <= TERMINAL_COLUMNS
    assert "elapsed" in line


def test_a_silent_sender_shows_on_the_live_line() -> None:
    """The line states the wait after STALL_S and drops it with the next reply."""
    clock = FakeClock()
    progress = Progress(plan(), BROADCAST, clock)
    progress.start_cell(0)
    clock.now_s += STALL_S - 0.1
    assert "waiting" not in first_line(progress, TERMINAL_COLUMNS)

    clock.now_s += 0.1
    line = first_line(progress, TERMINAL_COLUMNS)
    assert "waiting for the sender" in line
    assert len(line) <= TERMINAL_COLUMNS

    progress.advance_pass("broadcast", 100)
    assert "waiting" not in first_line(progress, TERMINAL_COLUMNS)

    progress.finish_cell()
    clock.now_s += STALL_S
    assert "waiting" not in first_line(progress, TERMINAL_COLUMNS)


def test_the_bar_shows_the_percentage_of_the_live_line() -> None:
    """Both lines state one percentage in every cell of the default plan."""
    clock = FakeClock()
    cells = plan()
    progress = Progress(cells, BROADCAST, clock)
    progress.start()
    seen = set()
    for cell_id, cell in enumerate(cells.cells):
        progress.start_cell(cell_id)
        for frames_sent in (0, FRAMES // 2, FRAMES):
            progress.advance_pass("broadcast", frames_sent)
            line, bar = live_lines(progress, TERMINAL_COLUMNS)
            stated = re.search(r"  (\d+)%  ", line)
            assert stated is not None
            assert bar == progress_bar(int(stated.group(1)))
            seen.add(bar)
        clock.now_s += expected_pass_s(cell, cells)
        progress.finish_cell()

    # The bar passes through each of its positions, the empty bar included.
    assert len(seen) >= BAR_POSITIONS


@pytest.mark.parametrize(
    ("percent_done", "finished"),
    [(0, 0), (3, 0), (4, 1), (38, 11), (50, 15), (99, 29), (100, 30)],
)
def test_the_bar_rounds_down_and_is_full_only_at_100(
    percent_done: int, finished: int
) -> None:
    """A full bar states a finished sweep, so 99 percent leaves a position."""
    bar = progress_bar(percent_done)

    assert bar == "[" + "#" * finished + "-" * (BAR_POSITIONS - finished) + "]"
    assert len(bar) == BAR_COLUMNS


@pytest.mark.parametrize("silence_s", [0.0, STALL_S])
def test_a_narrow_terminal_shows_no_bar_and_no_bar_stands_alone(
    silence_s: float,
) -> None:
    """The live line states the percentage at every width that holds the bar."""
    clock = FakeClock()
    progress = Progress(plan(), BROADCAST, clock)
    progress.start_cell(len(plan().cells) - 1)
    progress.advance_pass("broadcast", FRAMES)
    clock.now_s += silence_s

    for width in range(1, TERMINAL_COLUMNS + 1):
        line, *bars = live_lines(progress, width)
        assert len(bars) == (1 if width >= BAR_COLUMNS else 0)
        if bars:
            # The terminal cuts a line that is longer than its width.
            assert f"{progress.percent_done}%" in line[:width]


@pytest.mark.parametrize(
    ("error", "happened"),
    [
        (BolisPassSilentError(3, 3.0, 700), "the sender stopped replying"),
        (BolisNodeResetError("receiver", "stats"), "a node started again"),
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


def test_the_live_form_redraws_its_lines_and_clears_them() -> None:
    """The thread draws the live lines, and the end of the run erases them."""
    text = live_output()

    assert "Sweeping  cell 1/108" in text
    assert text.count("Bolis runs the cell again.") == 1
    assert BAR.search(text) is not None
    # The display erases the lines and shows the cursor again.
    assert "\x1b[2K" in text.rsplit("Sweeping", 1)[1]
    assert text.rfind("\x1b[?25h") > text.rfind("\x1b[?25l")


def test_an_event_leaves_no_copy_of_the_live_lines() -> None:
    """An event line stands above one live line and one bar."""
    stream = io.StringIO()
    display, _clock = display_of(LiveDisplay, stream)
    display.start()
    try:
        for cell_id in range(3):
            display.cell_started(cell_id)
            display.pass_retried(
                cell_id, "broadcast", BolisPassSilentError(3, 3.0, 700)
            )
            display.cell_finished(cell_id, [entry(received=0)])
        # The redraw thread can write at the same time, so the case ends it
        # before it reads the screen. The output up to that point stays.
        running = stream.getvalue()
    finally:
        display.close()

    during = screen_of(running)
    assert [line[:8] for line in during[:-2]] == [
        "! Cell 1",
        "! Cell 1",
        "! Cell 2",
        "! Cell 2",
        "! Cell 3",
        "! Cell 3",
    ]
    assert during[-2].startswith("Sweeping  cell ")
    assert BAR.fullmatch(during[-1])
    # The end of the sweep clears both lines and keeps the events.
    assert screen_of(stream.getvalue()) == during[:-2]


@pytest.mark.parametrize("kind", [RunDisplay, QuietDisplay])
def test_the_plain_and_the_quiet_form_show_no_bar(kind: type[RunDisplay]) -> None:
    """A log and a screen reader get no drawing."""
    stream = io.StringIO()
    display, _clock = display_of(kind, stream)
    display.start()
    for cell_id in range(len(plan().cells)):
        display.cell_started(cell_id)
        display.pass_progress(cell_id, "broadcast", FRAMES)
        display.cell_finished(cell_id, [entry()])
    display.close()

    assert BAR.search(stream.getvalue()) is None


def test_color_repeats_the_text_and_no_color_turns_it_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A line that asks for attention carries a mark, so it needs no color."""
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.delenv("NO_COLOR", raising=False)
    assert colored_parts(live_output())

    monkeypatch.setenv("NO_COLOR", "1")
    text = live_output()
    assert COLOR.search(text) is None
    assert "! Cell 1: the sender stopped replying." in text


def last_redraw(
    kind: str, monkeypatch: pytest.MonkeyPatch
) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Runs half of a sweep with one event, and returns the colored parts.

    The first list holds the events, and the second one the last redraw.
    """
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.delenv("NO_COLOR", raising=False)
    stream = io.StringIO()
    display, clock = display_of(LiveDisplay, stream)
    display.start()
    for cell_id in range(HALF_OF_CELLS):
        display.cell_started(cell_id)
        if kind == "retried" and cell_id == 1:
            display.pass_retried(
                cell_id, "broadcast", BolisPassSilentError(3, 3.0, 700)
            )
        display.cell_finished(
            cell_id,
            [
                entry(
                    valid=kind != "invalid" or cell_id != 1,
                    received=0 if kind == "empty" and cell_id == 1 else FRAMES,
                )
            ],
        )
    display.cell_started(HALF_OF_CELLS)
    if kind == "silent":
        clock.now_s += STALL_S
    # The end of the display redraws the lines once more, with this state.
    display.close()
    head, tail = stream.getvalue().rsplit("Sweeping", 1)
    # A color that starts before the first word belongs to the redraw.
    redraw = head[head.rfind("\n") + 1 :] + "Sweeping" + tail
    events = [part for part in colored_parts(head) if part[1].startswith("! ")]
    return events, colored_parts(redraw)


@pytest.mark.parametrize(
    ("kind", "event", "state"),
    [
        ("good", None, GREEN),
        ("retried", YELLOW, YELLOW),
        ("empty", YELLOW, YELLOW),
        ("invalid", RED, YELLOW),
    ],
)
def test_the_live_lines_show_the_state_of_the_sweep_in_color(
    monkeypatch: pytest.MonkeyPatch, kind: str, event: str | None, state: str
) -> None:
    """The percentage and the bar are green until a line asks for attention."""
    events, redraw = last_redraw(kind, monkeypatch)

    assert [code for code, _text in events] == ([] if event is None else [event])
    condition = format_condition(plan().cells[HALF_OF_CELLS])
    percent_part, condition_part, bar_part = redraw
    assert percent_part[0] == state
    assert re.fullmatch(r"\d+%", percent_part[1])
    assert condition_part == (CYAN, condition)
    assert bar_part[0] == state
    assert set(bar_part[1]) == {"#"}


def test_a_silent_sender_turns_the_live_lines_yellow(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The color changes together with the text that states the wait."""
    _events, redraw = last_redraw("silent", monkeypatch)

    assert {code for code, _text in redraw} == {YELLOW}
    assert "waiting for the sender" in "".join(text for _code, text in redraw)


def test_the_colors_change_no_text_at_any_width() -> None:
    """A narrow terminal drops parts of the lines, and the colors follow them."""
    progress = Progress(plan(), BROADCAST, FakeClock())
    for cell_id in range(HALF_OF_CELLS):
        progress.start_cell(cell_id)
        progress.finish_cell()
    for width in range(1, TERMINAL_COLUMNS + 1):
        lines = live_lines(progress, width)
        text = color_live_lines(lines, format_condition(progress.cell), has_event=False)
        assert text.plain == "\n".join(lines)


def test_no_color_and_a_pipe_leave_the_end_without_color(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The end of a command states the same words without a color."""
    lines = ["Success: the sweep finished.", "Failed: not the first line."]
    for is_terminal, environ, has_color in (
        (True, {"TERM": "xterm-256color"}, True),
        (True, {"TERM": "dumb"}, False),
        (True, {"TERM": "xterm-256color", "NO_COLOR": "1"}, False),
        (False, {"TERM": "xterm-256color"}, False),
    ):
        monkeypatch.delenv("NO_COLOR", raising=False)
        for name, value in environ.items():
            monkeypatch.setenv(name, value)
        stream = Terminal(is_terminal=is_terminal)
        show_end(lines, stream, environ)
        output = stream.getvalue()
        assert COLOR.sub("", output) == "\n".join(lines) + "\n"
        assert colored_parts(output) == ([(GREEN, lines[0])] if has_color else [])


def test_a_failure_of_the_stream_raises_from_no_closing_call() -> None:
    """The host writes the record after the display ends, so no end raises."""
    for kind in (RunDisplay, LiveDisplay):
        stream = io.StringIO()
        display, _clock = display_of(kind, stream)
        display.start()
        stream.close()
        display.turn_off(ValueError("broken"))
        display.close()
        display.state_stopping()
        display.state_waiting()
        display.state_ready()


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


def run_end(*, pair_record: Path | None = None) -> RunEnd:
    """Builds what the terminal states beside the record of a default run."""
    return RunEnd(
        cell_count=108,
        finished_count=40,
        duration_s=816.2,
        record=RECORD,
        report=REPORT,
        pair_record=pair_record,
    )


def shown(document: dict[str, Any], *, pair_record: Path | None = None) -> str:
    """Returns the end of a complete run, and checks that it fits a terminal."""
    lines = result_lines(document, run_end(pair_record=pair_record))
    # A command stays on one line, so a user can copy it.
    text = [line for line in lines if not line.startswith("  bolis pair ")]
    assert max(len(line) for line in text) <= TERMINAL_COLUMNS
    return "\n".join(lines)


def test_the_end_of_a_run_reads_as_the_specification_states() -> None:
    """The end holds the result, the baseline loss, the files, and one next step."""
    document = document_with(two_channels(LOW_LOSSES, LOW_LOSSES), mode="broadcast")

    assert shown(document) == (
        "Success: the sweep finished in 13 min 36 s. 8 of 108 cells are valid.\n"
        "\n"
        "Result: no variable moved loss.\n"
        "  No two conditions of one variable stayed apart in all 3 visits by more\n"
        "  than the drift band.\n"
        "  Baseline loss interval  0.4% to 0.6% [derived]\n"
        "  Drift band              0.2% [derived]\n"
        "\n"
        f"Report  {REPORT}\n"
        f"Record  {RECORD}\n"
        "\n"
        "Next: open the report. To check that a result repeats, make two runs that\n"
        "name each other with --run-id and --pair, on two days (UTC)."
    )


def test_the_end_of_a_run_names_each_variable_that_moved_loss() -> None:
    """The result names the variable, its two conditions, and their loss."""
    text = shown(document_with(two_channels(LOW_LOSSES, HIGH_LOSSES)))

    assert "Result: channel moved loss.\n" in text
    assert "  Loss at channel 11      2% to 3% [derived]\n" in text
    assert "  Loss at channel 6       0.3% to 0.5% [derived]\n" in text
    assert "stayed apart" not in text


@pytest.mark.parametrize(
    ("cells", "run", "terminal", "report"),
    [
        pytest.param(
            two_channels(LOW_LOSSES, HIGH_LOSSES),
            {},
            "Result: channel moved loss.",
            "These variables moved loss",
            id="moved",
        ),
        pytest.param(
            two_channels(LOW_LOSSES, LOW_LOSSES),
            {},
            "Result: no variable moved loss.",
            "No variable moved loss",
            id="not moved",
        ),
        pytest.param(
            two_channels(LOW_LOSSES[:1], HIGH_LOSSES[:1]),
            {},
            "Result: none, because no condition holds 3 valid visits.",
            "No condition holds 3 valid visits",
            id="too few visits",
        ),
        pytest.param(
            two_channels(LOW_LOSSES, HIGH_LOSSES),
            {"plan": "grid"},
            "Result: none, because the grid plan visits each condition once.",
            "grid plan",
            id="grid",
        ),
    ],
)
def test_the_terminal_and_the_report_state_one_result(
    cells: list[dict[str, Any]], run: dict[str, object], terminal: str, report: str
) -> None:
    """Each case of the rule reads the same in both places."""
    document = document_with(cells, **run)
    text = shown(document)
    page = render(document, "bolis-3.json")
    start = page.index("<h2>What moved loss</h2>")
    paragraph = page[start : page.index("<h2>", start + 1)]

    assert terminal in text
    assert report in paragraph
    # Too few valid visits leave no result, so that run failed.
    outcome = "Failed: " if "3 valid visits." in terminal else "Success: "
    assert text.startswith(outcome)
    # The terminal states percent, and the report states the ratio.
    numbers = re.findall(r"([0-9.]+)%", text)
    assert numbers
    for number in numbers:
        assert f">{float(number) / 100:.4f}<" in paragraph


def test_the_end_of_a_unicast_run_states_one_result_per_pass() -> None:
    """Each pass has its own loss quantity, so each one has its own result."""
    cells = two_channels(LOW_LOSSES, HIGH_LOSSES)
    cells += [cell_entry(entry["cell_id"], unicast=True) for entry in cells]

    text = shown(document_with(cells, mode="unicast"))

    broadcast, unicast = text.split("Unicast pass, ")
    assert "Broadcast pass, " in broadcast
    assert "Result: channel moved loss." in broadcast
    assert "Result: none, because no condition" in unicast
    assert "8 of 108 cells are valid" in text
    assert text.endswith("Next: open the report.")


def test_the_count_of_valid_cells_reads_the_last_attempt_of_each_pass() -> None:
    """A rerun that ended well makes its cell valid, and a failed pass does not."""
    cells = with_failed_attempts([cell_entry(0), cell_entry(1)])
    cells += [cell_entry(2), cell_entry(2, unicast=True, valid=False)]
    cells += [cell_entry(3, valid=False)]

    assert "2 of 108 cells are valid" in shown(document_with(cells))


def test_a_run_without_a_valid_cell_states_no_result() -> None:
    """The end names no variable and no interval without a valid cell."""
    text = shown(document_with([cell_entry(0, valid=False)]))

    assert text.startswith("Failed: the sweep finished in ")
    assert "Result: none, because no cell is valid." in text
    assert "%" not in text


def test_a_run_without_a_valid_baseline_states_no_interval() -> None:
    """The rule still reads the swept cells, and the interval says none."""
    cells = two_channels(LOW_LOSSES, HIGH_LOSSES)[2:]

    text = shown(document_with(cells))

    assert "Baseline loss interval  none, because no baseline is valid" in text
    assert "Drift band" not in text


def test_the_next_step_of_a_pair_follows_the_other_run() -> None:
    """The end names the command that comes next for each half of a pair."""
    document = document_with(
        two_channels(LOW_LOSSES, LOW_LOSSES),
        run_id=3,
        mode="broadcast",
        verification_pair_run_id=4,
    )
    waiting = shown(document)
    assert "The pair also needs run 4." in waiting
    assert "--run-id 4 --pair 3." in waiting

    other = OUT / "bolis-4.json"
    judged = shown(document, pair_record=other)
    assert judged.endswith(f"Then judge the pair:\n  bolis pair {RECORD} {other}")


def test_the_end_of_a_stopped_run_states_what_is_saved() -> None:
    """A stopped run counts its finished cells and names both files."""
    lines = stopped_lines(run_end(), interrupted_cell_id=40)

    assert lines == [
        "Stopped by the user in cell 41. 40 of 108 cells are saved.",
        f"Report  {REPORT}",
        f"Record  {RECORD}",
        "This run is incomplete. Use a complete run for a verification pair.",
    ]
    assert stopped_lines(run_end(), None)[0] == "40 of 108 cells are saved."


def test_the_wait_for_the_sender_states_the_rest_of_its_pass() -> None:
    """The line names the cell and the time that its frames still take."""
    stream = io.StringIO()
    display, _clock = display_of(RunDisplay, stream)
    cells = plan().cells
    cell_id = max(range(len(cells)), key=lambda index: cells[index].payload_bytes)
    display.start()
    display.cell_started(cell_id)
    left = expected_pass_s(cells[cell_id], plan()) - PASS_FIXED_S
    display.pass_progress(cell_id, "broadcast", FRAMES // 2)

    display.state_waiting()

    line = stream.getvalue().splitlines()[-1]
    assert line == (
        f"The sender ends cell {cell_id + 1} in {format_about(left / 2)}. Bolis "
        "waits, so the next run can start."
    )
    assert len(line) <= TERMINAL_COLUMNS


@pytest.mark.parametrize(
    ("duration_s", "text"),
    [
        (0.4, "0 s"),
        (59.6, "1 min 0 s"),
        (816.2, "13 min 36 s"),
        (7265.0, "2 h 1 min 5 s"),
    ],
)
def test_a_duration_reads_in_words(duration_s: float, text: str) -> None:
    """The end of a run states a measured time to the second."""
    assert format_duration(duration_s) == text


START = """\
Bolis measures frame loss between two ESP32 boards over ESP-NOW.

  1. Connect two boards by USB.
  2. Write the firmware:   bolis flash /dev/ttyUSB0 /dev/ttyUSB1
  3. Sweep the link:       bolis run /dev/ttyUSB0 /dev/ttyUSB1
  4. Open the report that step 3 names.

Run "bolis <command> --help" for every option.
"""

# One line of the logo that holds no other text.
LOGO_LINE = "/_____/\\____/_____/___//____/"
# Bold light navy blue, as a terminal with 24-bit color takes it.
NAVY_BLUE = "\x1b[1;38;2;59;91;219m"


@pytest.mark.parametrize(
    ("is_terminal", "term"), [(False, "xterm-256color"), (True, "dumb")]
)
def test_the_start_text_stands_alone_without_a_terminal(
    *, is_terminal: bool, term: str
) -> None:
    """A pipe and a simple terminal get the text and no logo."""
    stream = Terminal(is_terminal=is_terminal)

    show_start(stream, {"TERM": term})

    assert stream.getvalue() == START


def test_the_start_shows_the_logo_on_a_terminal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The logo is light navy blue, and NO_COLOR removes the color."""
    # On Windows, rich asks the console of the process for its colors and reads
    # no variable, so the result would depend on the machine that runs the case.
    monkeypatch.setattr("rich.console.WINDOWS", False)
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setenv("COLORTERM", "truecolor")
    monkeypatch.delenv("NO_COLOR", raising=False)
    stream = Terminal(is_terminal=True)
    show_start(stream, {"TERM": "xterm-256color"})
    text = stream.getvalue()
    assert f"{NAVY_BLUE}{LOGO_LINE}" in text
    assert "by-Fortunelabs" in text
    assert text.endswith(START)

    monkeypatch.setenv("NO_COLOR", "1")
    stream = Terminal(is_terminal=True)
    show_start(stream, {"TERM": "xterm-256color"})
    assert LOGO_LINE in stream.getvalue()
    assert NAVY_BLUE not in stream.getvalue()


def usb_ports(count: int) -> list[UsbPort]:
    """Builds the ports of some boards."""
    return [UsbPort(f"/dev/ttyUSB{index}", "USB Serial") for index in range(count)]


def test_missing_ports_read_as_the_specification_states() -> None:
    """The answer lists the ports and ends with a command to copy."""
    assert missing_ports_lines("run", None, usb_ports(2)) == [
        "bolis run needs two serial ports: the sender, then the receiver.",
        "",
        "USB serial ports on this machine:",
        "  /dev/ttyUSB0   USB Serial",
        "  /dev/ttyUSB1   USB Serial",
        "",
        "Try:  bolis run /dev/ttyUSB0 /dev/ttyUSB1",
    ]


@pytest.mark.parametrize(
    ("typed", "count", "expected"),
    [
        ("/dev/ttyUSB1", 2, "Try:  bolis run /dev/ttyUSB1 /dev/ttyUSB0"),
        ("/dev/ttyUSB2", 3, "Try:  bolis run /dev/ttyUSB2 /dev/ttyUSB0"),
        ("/dev/absent", 2, "Try:  bolis run /dev/ttyUSB0 /dev/ttyUSB1"),
    ],
)
def test_a_port_that_the_user_named_stays_the_sender(
    typed: str, count: int, expected: str
) -> None:
    """The command to copy keeps a named port that this machine has."""
    lines = missing_ports_lines("run", typed, usb_ports(count))

    assert lines[-1] == expected
    assert any("use other ports" in line for line in lines) == (count > 2)  # noqa: PLR2004


@pytest.mark.parametrize(
    ("count", "listed", "missing"),
    [
        (0, "This machine has no USB serial port.", "Connect both boards by USB"),
        (1, "  /dev/ttyUSB0   USB Serial", "Connect the second board by USB"),
    ],
)
def test_fewer_than_two_boards_draw_no_command(
    count: int, listed: str, missing: str
) -> None:
    """A command with an absent port would fail, so the answer asks for a cable."""
    lines = missing_ports_lines("flash", None, usb_ports(count))
    text = "\n".join(lines)

    assert listed in lines
    assert missing in text
    assert "Try:" not in text
    assert max(len(line) for line in lines) <= TERMINAL_COLUMNS


def test_an_error_states_its_parts_in_one_order() -> None:
    """The order is what failed, the data, the next step, and the system."""
    error = BolisError(
        "the port did not open.",
        outcome="Bolis wrote no file.",
        action="Check the cable.\nRun the command again.",
        detail="The system reported: denied",
    )

    assert error_lines(error) == [
        "bolis: the port did not open.",
        "Bolis wrote no file.",
        "Check the cable.",
        "Run the command again.",
        "The system reported: denied",
    ]
    listed = error_lines(error, usb_ports(1))
    assert "  /dev/ttyUSB0   USB Serial" in listed
    assert listed[-1] == "The system reported: denied"
    assert error_lines(BolisError("one part.")) == ["bolis: one part."]
    # A run record holds the text of the error, and it needs no advice.
    assert str(error) == "the port did not open. The system reported: denied"
