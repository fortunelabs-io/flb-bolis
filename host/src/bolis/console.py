"""The terminal display of a run.

Holds the text of `bolis` without a command, the list of the serial ports, and
the form of every error. It also holds the text that `bolis run` writes before
the sweep, during it, and at its end. The display of the sweep has three forms
behind one interface:

- The live form redraws one line and a progress bar below it, and it needs a
  terminal.
- The plain form writes one complete line per cell, with no control character
  and no redraw, for a pipe, a log, or a screen reader.
- The quiet form writes nothing.

The display follows the run as the observer of `bolis.orchestrator`. It sends
no command to a node. It states no loss by condition, because a user who sees
loss during a sweep can stop a run whose result looks bad, and this biases the
runs that remain.

The display counts the cells from 1, as `--print-plan` does. The run record
counts them from 0.

The text at the end states the result that `bolis.report` computes, so the
terminal and the report of one run cannot disagree.
"""

import contextlib
import math
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Final, TextIO

from rich.console import Console
from rich.live import Live
from rich.text import Text

from bolis import BolisError
from bolis.orchestrator import UNICAST, BolisNodeResetError
from bolis.protocol import Hello
from bolis.report import (
    PASS_QUANTITY,
    QUANTITY_TITLES,
    Finding,
    PassResult,
    is_without_packets,
    other_packets,
    pass_result,
    passes_of,
    percent,
)
from bolis.sweep import (
    PASS_FIXED_S,
    POWER_DBM,
    VISITS_PER_CONDITION,
    Cell,
    CellPlan,
    Variable,
    expected_pass_s,
)
from bolis.transport import UsbPort

# The silence after which the live line states that the host waits, in
# seconds. A sender replies about once per second during a pass. The liveness
# timeout of the transport still decides the pass.
STALL_S: Final = 2.0  # [proposal]

# The redraws of the live lines, per second.
REDRAWS_PER_S: Final = 4  # [proposal]

# The positions of the progress bar between its brackets.
BAR_POSITIONS: Final = 30  # [proposal]

# The weight of the model against the measured pace, in seconds. The first
# cells of a run state little about its pace, so the estimate starts at the
# model and moves to the measured pace as the elapsed time outgrows this value.
PACE_PRIOR_S: Final = 60.0  # [proposal]

# The seconds below one minute appear in steps of this size.
_SECONDS_STEP: Final = 10

_S_PER_MIN: Final = 60
_MIN_PER_H: Final = 60

# The mark of a line that asks for attention. The text of the line states the
# same without it, so the color of the line repeats the mark alone.
_ATTENTION: Final = "! "

# The colors of the display. Each one repeats what the text states, so a reader
# who sees no color loses nothing.
_GOOD: Final = "green"
_LOOK: Final = "yellow"
_BAD: Final = "red"
_CONDITION: Final = "cyan"

# The color of the line that states how a command ended, by the words that
# start the line. The first match decides.
_END_COLORS: Final = (
    ("Success: ", _GOOD),
    ("Failed: ", _BAD),
    ("Stopped by the user", _LOOK),
    ("bolis: stopped by the user", _LOOK),
    ("bolis: ", _BAD),
)

# What the live line states while the host waits for a reply.
_WAITING: Final = "waiting for the sender"

# The name of each variable inside a sentence.
_VARIABLE_NAMES: Final = {
    "channel": "channel",
    "power_set_value": "transmit power",
    "payload_bytes": "payload size",
}


# The letters slant in their shape, because a terminal without an italic font
# ignores the italic style.
_LOGO: Final = r"""
    ____  ____  __    _________
   / __ )/ __ \/ /   /  _/ ___/
  / __  / / / / /    / / \__ \
 / /_/ / /_/ / /____/ / ___/ /
/_____/\____/_____/___//____/
""".strip("\n")
# A light navy blue, which a dark and a light terminal both show. The darker
# #000080 has a contrast of 1.3 to 1 on black.
_LOGO_COLOR: Final = "#3B5BDB"
_LOGO_ORIGIN: Final = "by-Fortunelabs"

_START: Final = """
Bolis measures frame loss between two ESP32 boards over ESP-NOW.

  1. Connect two boards by USB.
  2. Write the firmware:   bolis flash /dev/ttyUSB0 /dev/ttyUSB1
  3. Sweep the link:       bolis run /dev/ttyUSB0 /dev/ttyUSB1
  4. Open the report that step 3 names.

Run "bolis <command> --help" for every option.
""".strip("\n")

# The ports that a command on two boards needs.
_PORT_COUNT: Final = 2


class Form(Enum):
    """The three forms of the display."""

    LIVE = "live"
    PLAIN = "plain"
    QUIET = "quiet"


@dataclass(frozen=True)
class RunHeader:
    """What the display states before the first cell.

    Attributes:
        run_id: The run ID of the run.
        sender_port: The serial port of the sender.
        sender: The hello reply of the sender.
        receiver_port: The serial port of the receiver.
        receiver: The hello reply of the receiver.
        plan: The cells of the run.
        pass_names: The passes of each cell, in their order.
        out: The directory that the record and the report go into.
        has_geometry: Whether the user declared any part of the geometry.
    """

    run_id: int
    sender_port: str
    sender: Hello
    receiver_port: str
    receiver: Hello
    plan: CellPlan
    pass_names: Sequence[str]
    out: Path
    has_geometry: bool


def choose_form(
    *, plain: bool, quiet: bool, stream: TextIO, environ: Mapping[str, str]
) -> Form:
    """Chooses the form of the display.

    Args:
        plain: Whether the user passed --plain.
        quiet: Whether the user passed --quiet.
        stream: The stream that the display writes to.
        environ: The environment variables of the process.

    Returns:
        The quiet form on request, the live form on a terminal that redraws a
        line, and the plain form everywhere else.
    """
    if quiet:
        return Form.QUIET
    if plain or not stream.isatty() or environ.get("TERM") == "dumb":
        return Form.PLAIN
    return Form.LIVE


def show_end(
    lines: Sequence[str],
    stream: TextIO,
    environ: Mapping[str, str],
    *,
    plain: bool = False,
) -> None:
    """Writes the lines that end a command, without the control characters.

    The first line has a color when it states a success, a failure, or a stop
    by the user. The other lines have none.

    Args:
        lines: The lines, without a line ending.
        stream: The stream that takes the lines.
        environ: The environment variables of the process.
        plain: Whether the user passed --plain.
    """
    form = choose_form(plain=plain, quiet=False, stream=stream, environ=environ)
    for index, line in enumerate(lines):
        color = next(
            (color for start, color in _END_COLORS if line.startswith(start)), None
        )
        if index > 0 or color is None or form is not Form.LIVE:
            print(printable(line), file=stream)
            continue
        # rich reads NO_COLOR itself.
        console = Console(file=stream, highlight=False)
        console.print(Text(printable(line), style=color), soft_wrap=True)


def format_power(power_set_value: int) -> str:
    """Formats a transmit power in dBm, with the set value beside it.

    Args:
        power_set_value: One of the set values that the radio quantizes to.

    Returns:
        The power, such as "11 dBm (set 44)".
    """
    return f"{POWER_DBM[power_set_value]} dBm (set {power_set_value})"


def format_condition(cell: Cell) -> str:
    """Names the condition under test of one cell.

    Args:
        cell: The cell of the plan.

    Returns:
        The variable that the cell varies with its value, or "baseline".
    """
    return {
        Variable.BASELINE: "baseline",
        Variable.CHANNEL: f"channel {cell.channel}",
        Variable.POWER: format_power(cell.power_set_value),
        Variable.PAYLOAD: f"payload {cell.payload_bytes} bytes",
    }[cell.variable]


def format_elapsed(elapsed_s: float) -> str:
    """Formats an elapsed time as a clock reads it.

    Args:
        elapsed_s: The time, 0 s or more.

    Returns:
        The time as minutes and seconds, such as "5:12", with the hours in
        front from one hour on.
    """
    minutes, seconds = divmod(int(elapsed_s), _S_PER_MIN)
    hours, minutes = divmod(minutes, _MIN_PER_H)
    if hours:
        return f"{hours}:{minutes:02}:{seconds:02}"
    return f"{minutes}:{seconds:02}"


def format_duration(duration_s: float) -> str:
    """Formats a measured duration in words.

    Args:
        duration_s: The duration, 0 s or more.

    Returns:
        The duration, such as "13 min 36 s", with the hours in front from one
        hour on.
    """
    minutes, seconds = divmod(round(duration_s), _S_PER_MIN)
    hours, minutes = divmod(minutes, _MIN_PER_H)
    if hours:
        return f"{hours} h {minutes} min {seconds} s"
    if minutes:
        return f"{minutes} min {seconds} s"
    return f"{seconds} s"


def format_about(duration_s: float) -> str:
    """Formats an estimated duration without a precision that it does not have.

    Args:
        duration_s: The estimate, 0 s or more.

    Returns:
        The estimate in whole minutes, such as "about 9 min" or "about 1 h 40
        min", or in steps of 10 s below one minute.
    """
    seconds = max(1, math.ceil(duration_s / _SECONDS_STEP)) * _SECONDS_STEP
    if seconds < _S_PER_MIN:
        return f"about {seconds} s"
    hours, minutes = divmod(max(1, round(duration_s / _S_PER_MIN)), _MIN_PER_H)
    if hours == 0:
        return f"about {minutes} min"
    return f"about {hours} h {minutes} min" if minutes else f"about {hours} h"


def printable(line: str) -> str:
    """Replaces every character that is not printable.

    A line can hold text that a node reported or that the user typed, and a
    control character in it would reach the terminal.

    Args:
        line: One line of the display.

    Returns:
        The line with a question mark in place of each such character.
    """
    return "".join(character if character.isprintable() else "?" for character in line)


class Progress:
    """How far a run reached, and how long the rest of it takes.

    The percentage and the time left follow the expected duration of each cell
    and not the count of cells, because a cell of long frames takes many times
    the time of a cell of short ones.
    """

    def __init__(
        self,
        plan: CellPlan,
        pass_names: Sequence[str],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Computes the expected duration of every cell of a plan.

        Args:
            plan: The cells of the run.
            pass_names: The passes of each cell, in their order.
            clock: The reader of a monotonic clock, in seconds.
        """
        self._plan = plan
        self._pass_names = tuple(pass_names)
        self._clock = clock
        self._pass_s = [expected_pass_s(cell, plan) for cell in plan.cells]
        self.expected_s = sum(self._pass_s) * len(self._pass_names)
        self._started_at = clock()
        self._finished_s = 0.0
        self._pass_done_s = 0.0
        self.pass_left_s = 0.0
        # The instant of the last reply of the cell that runs, or None between
        # two cells.
        self._reply_at: float | None = None
        self.cell_id = 0

    @property
    def cell(self) -> Cell:
        """Returns the cell that runs, or the last one that ran."""
        return self._plan.cells[self.cell_id]

    @property
    def cell_count(self) -> int:
        """Returns the count of cells of the plan."""
        return len(self._plan.cells)

    def start(self) -> None:
        """Starts the elapsed time of the sweep."""
        self._started_at = self._clock()

    def start_cell(self, cell_id: int) -> None:
        """Moves to a cell.

        Args:
            cell_id: The cell, counting from 0.
        """
        self.cell_id = cell_id
        self._pass_done_s = 0.0
        self.pass_left_s = self._pass_s[cell_id] - PASS_FIXED_S
        self._reply_at = self._clock()

    def advance_pass(self, name: str, frames_sent: int | None) -> None:
        """Moves inside a cell, after a reply of the sender.

        Args:
            name: The pass that runs.
            frames_sent: The frames of the pass that the sender counted, or
                None when the reply states no count.
        """
        self._reply_at = self._clock()
        if frames_sent is None:
            return
        share = min(frames_sent / self._plan.frames_per_cell, 1.0)
        pass_s = self._pass_s[self.cell_id]
        frames_s = pass_s - PASS_FIXED_S
        self._pass_done_s = self._pass_names.index(name) * pass_s + share * frames_s
        self.pass_left_s = (1.0 - share) * frames_s

    def finish_cell(self) -> None:
        """Counts the whole cell as done."""
        self._finished_s += self._pass_s[self.cell_id] * len(self._pass_names)
        self._pass_done_s = 0.0
        self._reply_at = None

    @property
    def elapsed_s(self) -> float:
        """Returns the time since the sweep started, in seconds."""
        return self._clock() - self._started_at

    @property
    def _done_s(self) -> float:
        """Returns the expected duration of the work that is done, in seconds."""
        return min(self._finished_s + self._pass_done_s, self.expected_s)

    @property
    def percent_done(self) -> int:
        """Returns the share of the expected duration that is done, 0 to 100."""
        # A tolerance absorbs the rounding of the sum, so the last cell of a
        # run reaches 100.
        return int(100 * self._done_s / self.expected_s + 1e-6)

    @property
    def left_s(self) -> float:
        """Estimates the time left from the model and the measured pace."""
        done_s = self._done_s
        pace = (self.elapsed_s + PACE_PRIOR_S) / (done_s + PACE_PRIOR_S)
        return (self.expected_s - done_s) * pace

    @property
    def is_stalled(self) -> bool:
        """Returns whether the cell that runs wrote nothing for STALL_S."""
        reply_at = self._reply_at
        return reply_at is not None and self._clock() - reply_at >= STALL_S


def show_start(stream: TextIO, environ: Mapping[str, str]) -> None:
    """Shows what Bolis does and the steps of a first run.

    The logo appears on a terminal alone, because it states nothing that the
    text below it does not state.

    Args:
        stream: The stream that takes the text.
        environ: The environment variables of the process.
    """
    if stream.isatty() and environ.get("TERM") != "dumb":
        # rich reads NO_COLOR itself.
        console = Console(file=stream, highlight=False)
        console.print(Text(_LOGO, style=f"bold {_LOGO_COLOR}"), no_wrap=True)
        console.print(Text(_LOGO_ORIGIN, style="bold white"))
        console.print()
    print(_START, file=stream)


def port_lines(ports: Sequence[UsbPort]) -> list[str]:
    """Builds the list of the USB serial ports of this machine.

    Args:
        ports: The ports, in the order of the list.

    Returns:
        The lines, which state it when no port exists.
    """
    if not ports:
        return ["This machine has no USB serial port."]
    width = max(len(port.device) for port in ports)
    return [
        "USB serial ports on this machine:",
        *(f"  {port.device:<{width}}   {port.description}" for port in ports),
    ]


def missing_ports_lines(
    command: str, typed_port: str | None, ports: Sequence[UsbPort]
) -> list[str]:
    """Builds the answer to a command that names fewer than two ports.

    Args:
        command: The command, such as run.
        typed_port: The one port that the user named, or None.
        ports: The USB serial ports of this machine.

    Returns:
        The lines, with a command to copy when the machine has two ports.
    """
    lines = [
        f"bolis {command} needs two serial ports: the sender, then the receiver.",
        "",
        *port_lines(ports),
        "",
    ]
    devices = [port.device for port in ports]
    if len(devices) < _PORT_COUNT:
        missing = "the second board" if devices else "both boards"
        return [
            *lines,
            f"Connect {missing} by USB, and run the command again. If a connected",
            "board is not in the list, use a USB cable that carries data.",
        ]
    if typed_port in devices:
        # The port that the user named stays the sender.
        devices.remove(typed_port)
        devices.insert(0, typed_port)
    if len(devices) > _PORT_COUNT:
        lines.append("If your boards use other ports, replace the two in this command.")
    return [*lines, f"Try:  bolis {command} {devices[0]} {devices[1]}"]


def error_lines(error: BolisError, ports: Sequence[UsbPort] | None = None) -> list[str]:
    """Builds the lines of an error in the order that a user needs them.

    The order is what failed, what Bolis did with the data, what the user can
    do, and what the system reported.

    Args:
        error: The error.
        ports: The USB serial ports of this machine, for an error about a port,
            or None.

    Returns:
        The lines. An error without the last three parts is one line.
    """
    lines = [f"bolis: {error.message}"]
    if error.outcome:
        lines.append(error.outcome)
    if error.action:
        lines += error.action.splitlines()
    if ports is not None:
        lines += ["", *port_lines(ports), ""]
    if error.detail:
        lines.append(error.detail)
    return lines


def header_lines(header: RunHeader, expected_s: float) -> list[str]:
    """Builds the lines that the display states before the first cell.

    Args:
        header: The nodes, the plan, and the output directory of the run.
        expected_s: The expected duration of the sweep, in seconds.

    Returns:
        The lines, in their order.
    """
    plan = header.plan
    frames = f"{plan.frames_per_cell} frames"
    if len(header.pass_names) > 1:
        frames = f"{frames} per pass"
    baseline = (
        f"channel {plan.baseline.channel}, "
        f"{format_power(plan.baseline.power_set_value)}, "
        f"{plan.baseline.payload_bytes} bytes"
    )
    lines = [
        f"Bolis run {header.run_id}",
        _node_line("Sender", header.sender_port, header.sender),
        _node_line("Receiver", header.receiver_port, header.receiver),
        f"  {'Baseline':<11}{baseline}",
        f"  {'Plan':<11}{len(plan.cells)} cells of {frames}, "
        f"{' and '.join(header.pass_names)}, seed {plan.seed}",
        f"  {'Time':<11}{format_about(expected_s)}",
        f"  {'Output':<11}{header.out}",
        "",
    ]
    if not header.has_geometry:
        lines += [
            f"{_ATTENTION}No geometry is declared, so this run cannot join a "
            "verification pair.",
            '  To declare it, press Ctrl-C now and add --distance "20 cm".',
            "",
        ]
    return [*lines, "Do not move the boards during the sweep.", ""]


def _node_line(role: str, port: str, hello: Hello) -> str:
    """Builds the line of one node in the header."""
    return (
        f"  {role:<11}{port}   {hello.chip}, Bolis {hello.bolis_version}, "
        f"ESP-IDF {hello.idf_version}"
    )


def live_lines(progress: Progress, width: int) -> list[str]:
    """Builds the live line and the progress bar below it.

    A terminal that is too narrow for the bar shows no bar.

    Args:
        progress: How far the run reached.
        width: The width of the terminal, in columns.

    Returns:
        The live line, and the bar when the terminal holds it.
    """
    # The sweep moves the progress while the redraw thread reads it. One read
    # serves both lines, so they state the same percentage.
    percent_done = progress.percent_done
    lines = [_live_line(progress, percent_done, width)]
    bar = progress_bar(percent_done)
    if len(bar) <= width:
        lines.append(bar)
    return lines


def progress_bar(percent_done: int) -> str:
    """Draws a percentage as a bar.

    The bar rounds down, so it is full only at 100 percent.

    Args:
        percent_done: The share that is done, 0 to 100.

    Returns:
        The bar, with "#" for the finished part and "-" for the rest.
    """
    finished = BAR_POSITIONS * percent_done // 100
    return f"[{'#' * finished}{'-' * (BAR_POSITIONS - finished)}]"


def color_live_lines(lines: Sequence[str], condition: str, *, has_event: bool) -> Text:
    """Colors the live line and the bar, without a change to their text.

    Args:
        lines: The lines, as `live_lines` builds them.
        condition: The condition under test, as the live line states it.
        has_event: Whether a permanent line above them asks for attention.

    Returns:
        The lines as one text for rich.
    """
    line, *bars = lines
    text = Text("\n".join(lines), no_wrap=True, overflow="crop")
    is_waiting = _WAITING in line
    state = _LOOK if has_event or is_waiting else _GOOD
    if is_waiting:
        text.stylize(_LOOK, 0, len(line))
    share = re.search(r"\d+%", line)
    if share is not None:
        text.stylize(state, *share.span())
    # A narrow terminal drops the condition from the line.
    start = line.find(condition)
    if start >= 0:
        text.stylize(_CONDITION, start, start + len(condition))
    for bar in bars:
        # The line ending and the bracket stand before the finished part.
        finished = len(line) + 2
        text.stylize(state, finished, finished + bar.count("#"))
    return text


def _live_line(progress: Progress, percent_done: int, width: int) -> str:
    """Builds the live line, in the widest form that the terminal holds.

    A narrow terminal drops the condition first, then the elapsed time. Each
    form that fits beside the bar states the percentage, so the bar is never
    the only place that states the progress.

    Args:
        progress: How far the run reached.
        percent_done: The percentage that the bar shows, 0 to 100.
        width: The width of the terminal, in columns.

    Returns:
        One line. A terminal below the narrowest form cuts it.
    """
    head = (
        f"Sweeping  cell {progress.cell_id + 1}/{progress.cell_count}  {percent_done}%"
    )
    elapsed = f"{format_elapsed(progress.elapsed_s)} elapsed"
    if progress.is_stalled:
        forms = [
            f"{head}  {_WAITING}  {elapsed}",
            f"{head}  {_WAITING}",
            f"{percent_done}%  {_WAITING}",
            _WAITING,
        ]
    else:
        left = f"{format_about(progress.left_s)} left"
        forms = [
            f"{head}  {format_condition(progress.cell)}  {elapsed}, {left}",
            f"{head}  {elapsed}, {left}",
            f"{head}  {left}",
        ]
    return next((form for form in forms if len(form) <= width), forms[-1])


@dataclass(frozen=True)
class RunEnd:
    """What the terminal states after a sweep, beside the run record.

    Attributes:
        cell_count: The count of cells of the plan.
        finished_count: The count of cells that ran every pass.
        duration_s: The duration of the sweep, in seconds.
        record: The file of the run record.
        report: The file of the report.
        pair_record: The record of the other run of the pair, or None when the
            run names no other run or when the output directory does not hold
            its record.
    """

    cell_count: int
    finished_count: int
    duration_s: float
    record: Path
    report: Path
    pair_record: Path | None


def result_lines(document: Mapping[str, Any], end: RunEnd) -> list[str]:
    """Builds the lines that end a complete run.

    Args:
        document: The run record, as `write_record` wrote it.
        end: What the terminal states beside the record.

    Returns:
        The lines, in their order.
    """
    cells = document["cells"]
    results = {
        name: pass_result(
            cells, document["setup"]["baseline"], name, document["run"]["plan"]
        )
        for name in passes_of(cells)
    }
    # A run without a result on any pass failed, although its sweep ended.
    has_result = any(
        result.finding not in {Finding.TOO_FEW_VISITS, Finding.NO_PACKETS}
        for result in results.values()
    )
    lines = [
        f"{'Success' if has_result else 'Failed'}: the sweep finished in "
        f"{format_duration(end.duration_s)}. "
        f"{_count_valid_cells(cells)} of {end.cell_count} cells are valid.",
        "",
    ]
    if not results:
        lines += ["Result: none, because no cell is valid.", ""]
    for name, result in results.items():
        if len(results) > 1:
            quantity = QUANTITY_TITLES[PASS_QUANTITY[name]]
            lines.append(f"{name.capitalize()} pass, {quantity}")
        lines += [f"Result: {_finding_text(result)}", *_result_rows(result), ""]
    if not is_without_packets(cells):
        return [*lines, *_file_lines(end), "", *_next_lines(document["run"], end)]
    return [
        *lines,
        *_other_packet_lines(cells),
        *_file_lines(end),
        "",
        "Next: check the antenna of each board and the distance between the boards.",
        "Then start the run again.",
    ]


def stopped_lines(end: RunEnd, interrupted_cell_id: int | None) -> list[str]:
    """Builds the lines that end a run that stopped before the end of its plan.

    Args:
        end: What the terminal states beside the record.
        interrupted_cell_id: The cell in which the user stopped the run,
            counting from 0, or None when an error stopped it.

    Returns:
        The lines, in their order.
    """
    stopped = (
        ""
        if interrupted_cell_id is None
        else f"Stopped by the user in cell {interrupted_cell_id + 1}. "
    )
    return [
        f"{stopped}{end.finished_count} of {end.cell_count} cells are saved.",
        *_file_lines(end),
        "This run is incomplete. Use a complete run for a verification pair.",
    ]


def _count_valid_cells(cells: Sequence[Mapping[str, Any]]) -> int:
    """Counts the cells whose every pass is valid."""
    # The last attempt of a pass is the one that stands.
    standing = {(entry["cell_id"], entry["pass"]): entry["valid"] for entry in cells}
    invalid = {cell_id for (cell_id, _name), valid in standing.items() if not valid}
    return len({cell_id for cell_id, _name in standing} - invalid)


def _other_packet_lines(cells: Sequence[Mapping[str, Any]]) -> list[str]:
    """Builds the lines that state the packets outside packets_received.

    The counts cover the whole run, so they stand below the last pass.
    """
    counts = other_packets(cells)
    if not counts:
        return []
    return [
        "Over all valid passes, the receiver counted these packets, which do not",
        "count as received.",
        *(f"  {title}  {count} [derived]" for title, count in counts),
        "",
    ]


def _finding_text(result: PassResult) -> str:
    """States in one sentence which variables changed the loss on one pass."""
    if result.finding is Finding.NO_PACKETS:
        return "none, because the receiver counted no packet as received."
    if result.finding is Finding.TOO_FEW_VISITS:
        return f"none, because no condition holds {VISITS_PER_CONDITION} valid visits."
    if result.finding is Finding.NOT_MOVED:
        return "no variable changed the loss."
    names = [_VARIABLE_NAMES[entry["variable"]] for entry in result.moved]
    return f"{_join(names)} changed the loss."


def _join(names: Sequence[str]) -> str:
    """Joins one, two, or three names into one phrase."""
    if len(names) <= 2:  # noqa: PLR2004
        return " and ".join(names)
    return f"{', '.join(names[:-1])}, and {names[-1]}"


def _result_rows(result: PassResult) -> list[str]:
    """Builds the numbers below the result of one pass, in aligned columns."""
    lines = []
    if result.finding is Finding.NOT_MOVED:
        lines = [
            "  No two conditions of one variable stayed apart in all "
            f"{VISITS_PER_CONDITION} visits by more",
            "  than the drift band.",
        ]
    rows = []
    for entry in result.moved:
        for side in ("high", "low"):
            ratios = [visit["ratio"] for visit in entry[side]]
            condition = _format_value(entry["variable"], int(entry[side][0]["x"]))
            rows.append((f"Loss at {condition}", _format_range(ratios)))
    interval = result.interval
    if interval is None:
        rows.append(("Baseline loss interval", "none, because no baseline is valid"))
    else:
        rows += [
            ("Baseline loss interval", _format_range([interval.low, interval.high])),
            ("Drift band", f"{percent(interval.width)} [derived]"),
        ]
    width = max(len(name) for name, _value in rows)
    return [*lines, *(f"  {name:<{width}}  {value}" for name, value in rows)]


def _format_range(ratios: Sequence[float]) -> str:
    """Formats the lowest and the highest of some loss ratios, in percent."""
    return f"{percent(min(ratios))} to {percent(max(ratios))} [derived]"


def _format_value(variable: str, value: int) -> str:
    """Formats the value of one variable with its unit."""
    if variable == "power_set_value":
        return format_power(value)
    return f"channel {value}" if variable == "channel" else f"{value} bytes"


def _file_lines(end: RunEnd) -> list[str]:
    """Builds the lines that name the two files of a run."""
    return [f"Report  {end.report}", f"Record  {end.record}"]


def _next_lines(run: Mapping[str, Any], end: RunEnd) -> list[str]:
    """Builds the lines that state the next step after a complete run.

    `bolis pair` judges two broadcast runs that name each other, so the step to
    a pair appears for a broadcast run alone.
    """
    if run["mode"] == UNICAST:
        return ["Next: open the report."]
    pair_run_id = run["verification_pair_run_id"]
    if pair_run_id is None:
        return [
            "Next: open the report. To check that a result repeats, make two runs that",
            "name each other with --run-id and --pair, on two days (UTC).",
        ]
    if end.pair_record is not None:
        return [
            "Next: open the report. Then judge the pair:",
            f"  bolis pair {end.record} {end.pair_record}",
        ]
    return [
        f"Next: open the report. The pair also needs run {pair_run_id}. If it did not",
        "run yet, place both boards again and start it on a later day (UTC) with",
        f"--run-id {pair_run_id} --pair {run['run_id']}.",
    ]


class RunDisplay:
    """The plain form of the display, and the base of the other two.

    Every event reaches the progress first and the terminal second. An event
    that raises turns the display off through the orchestrator.
    """

    def __init__(self, progress: Progress, stream: TextIO) -> None:
        """Binds the display to one run.

        Args:
            progress: How far the run reached.
            stream: The stream that takes every line.
        """
        self._progress = progress
        self._stream = stream

    def introduce(self, header: RunHeader) -> None:
        """States the run before its first cell.

        Args:
            header: The nodes, the plan, and the output directory of the run.
        """
        for line in header_lines(header, self._progress.expected_s):
            self._write(line)

    def start(self) -> None:
        """Starts the elapsed time of the sweep."""
        self._progress.start()

    def close(self) -> None:
        """Ends the display. It never raises, because the record comes next."""

    def state_stopping(self) -> None:
        """Answers the first Ctrl-C of a sweep. It never raises."""
        self._write_safely(
            "Stopping. Bolis saves the finished cells. Press Ctrl-C again to exit now."
        )

    def state_waiting(self) -> None:
        """States that Bolis waits for the pass that the sender still runs.

        It never raises.
        """
        progress = self._progress
        self._write_safely(
            f"The sender ends cell {progress.cell_id + 1} in "
            f"{format_about(progress.pass_left_s)}. Bolis waits, so the next run can "
            "start."
        )

    def state_ready(self) -> None:
        """States that the wait for the sender ended. It never raises."""
        self._write_safely("Both boards are ready for the next run.")

    def cell_started(self, cell_id: int) -> None:
        """Moves the display to a cell.

        Args:
            cell_id: The cell, 0 to 32767.
        """
        self._progress.start_cell(cell_id)

    def pass_progress(self, cell_id: int, name: str, frames_sent: int | None) -> None:
        """Moves the display inside a cell.

        Args:
            cell_id: The cell, 0 to 32767.
            name: The pass, broadcast or unicast.
            frames_sent: The frames that the sender counted so far, or None.
        """
        del cell_id
        self._progress.advance_pass(name, frames_sent)

    def pass_retried(self, cell_id: int, name: str, error: BolisError) -> None:
        """States that a pass failed and that Bolis runs it again.

        Args:
            cell_id: The cell, 0 to 32767.
            name: The pass, broadcast or unicast.
            error: What invalidated the attempt.
        """
        self._progress.advance_pass(name, 0)
        happened = (
            "a node started again"
            if isinstance(error, BolisNodeResetError)
            else "the sender stopped replying"
        )
        again = "the unicast pass" if name == UNICAST else "the cell"
        self._write_event(
            f"{_ATTENTION}Cell {cell_id + 1}: {happened}. Bolis runs {again} again.",
            _LOOK,
        )

    def cell_finished(self, cell_id: int, entries: Sequence[Mapping[str, Any]]) -> None:
        """States what a cell leaves behind, and moves past it.

        A failed attempt that a rerun replaced leaves no line here, because
        the retry already left one.

        Args:
            cell_id: The cell, 0 to 32767.
            entries: One entry per attempt, as the run record holds them.
        """
        self._progress.finish_cell()
        # The last attempt of a pass is the one that stands.
        standing = {entry["pass"]: entry for entry in entries}.values()
        for entry in standing:
            line = _entry_line(cell_id, entry)
            if line is not None:
                self._write_event(line, _LOOK if entry["valid"] else _BAD)
        self._write_cell(all(entry["valid"] for entry in standing))

    def turn_off(self, error: Exception) -> None:
        """Ends the display after an event raised. It never raises.

        Args:
            error: What the event raised.
        """
        self.close()
        self._write_safely(
            f"{_ATTENTION}The progress display stopped ({error!r}). The sweep goes on."
        )

    def _write_event(self, line: str, color: str) -> None:
        """Writes the line of a pass that needs attention.

        Args:
            line: The line, without a line ending.
            color: The color of the line, which the live form alone shows.
        """
        del color
        self._write(line)

    def _write_safely(self, line: str) -> None:
        """Writes one complete line, and drops it when the stream fails.

        Args:
            line: The line, without a line ending.
        """
        # The stream itself can be what failed, and the run needs no display.
        with contextlib.suppress(Exception):
            self._write(line)

    def _write_cell(self, valid: bool) -> None:
        """Writes the line of a finished cell.

        Args:
            valid: Whether every pass of the cell is valid.
        """
        progress = self._progress
        parts = [
            f"cell {progress.cell_id + 1}/{progress.cell_count} done",
            "valid" if valid else "invalid",
            format_condition(progress.cell),
            f"{format_elapsed(progress.elapsed_s)} elapsed",
        ]
        if progress.cell_id + 1 < progress.cell_count:
            parts.append(f"{format_about(progress.left_s)} left")
        self._write(", ".join(parts))

    def _write(self, line: str) -> None:
        """Writes one complete line and flushes it.

        Args:
            line: The line, without a line ending.
        """
        print(printable(line), file=self._stream, flush=True)


def _entry_line(cell_id: int, entry: Mapping[str, Any]) -> str | None:
    """Builds the line of a pass that needs attention.

    Args:
        cell_id: The cell, 0 to 32767.
        entry: The entry of the pass, as the run record holds it.

    Returns:
        The line for an invalid pass and for a pass with 0 received packets, or
        None for every other pass.
    """
    start = f"{_ATTENTION}Cell {cell_id + 1}"
    if not entry["valid"]:
        return (
            f"{start} is invalid: {entry['invalid_reason']} Bolis leaves it out "
            "of the result."
        )
    if entry["receiver"]["packets_received"]["value"] == 0:
        sent = entry["sender"]["packets_sent"]["value"]
        return (
            f"{start}: the receiver got 0 of {sent} packets. Bolis keeps the cell "
            "in the result."
        )
    return None


class QuietDisplay(RunDisplay):
    """The quiet form, which writes nothing."""

    def _write(self, line: str) -> None:
        """Drops the line.

        Args:
            line: The line that another form writes.
        """


class LiveDisplay(RunDisplay):
    """The live form, which redraws two lines below the lines that stay.

    The live line stands above the progress bar. A thread of rich redraws both,
    so the elapsed time and a stall appear while the host waits for a reply. The
    thread only reads the progress, and the next redraw corrects a line that it
    built between two changes.
    """

    def __init__(self, progress: Progress, stream: TextIO) -> None:
        """Binds the live lines to one run and one terminal.

        Args:
            progress: How far the run reached.
            stream: The terminal that takes every line.
        """
        super().__init__(progress, stream)
        self._has_event = False
        # rich reads NO_COLOR itself. Its highlighter would color each number,
        # so it stays off.
        self._console = Console(file=stream, force_terminal=True, highlight=False)
        self._live = Live(
            console=self._console,
            get_renderable=self._render,
            refresh_per_second=REDRAWS_PER_S,
            transient=True,
            redirect_stdout=False,
            redirect_stderr=False,
        )

    def start(self) -> None:
        """Starts the elapsed time and the live lines."""
        super().start()
        self._live.start()

    def close(self) -> None:
        """Clears the live lines. It never raises, because the record comes next."""
        # A terminal that is gone cannot take the last redraw, and the host
        # still writes the record of the cells that ran.
        with contextlib.suppress(Exception):
            self._live.stop()

    def _render(self) -> Text:
        """Builds the live line and the bar for one redraw."""
        lines = live_lines(self._progress, self._console.width)
        condition = format_condition(self._progress.cell)
        return color_live_lines(lines, condition, has_event=self._has_event)

    def _write_event(self, line: str, color: str) -> None:
        """Writes the line in its color, and changes the color of the bar.

        Args:
            line: The line, without a line ending.
            color: The color of the line.
        """
        self._has_event = True
        self._print(line, color)

    def _write_cell(self, valid: bool) -> None:
        """Leaves no line for a finished cell, because the live line states it.

        Args:
            valid: Whether every pass of the cell is valid.
        """

    def _write(self, line: str) -> None:
        """Writes one line that stays, above the live lines.

        Args:
            line: The line, without a line ending.
        """
        self._print(line, _LOOK if line.startswith(_ATTENTION) else "")

    def _print(self, line: str, color: str) -> None:
        """Writes one line that stays, in one color.

        Args:
            line: The line, without a line ending.
            color: The color of the line, or an empty text for none.
        """
        self._console.print(Text(printable(line), style=color), soft_wrap=True)


def build_display(
    form: Form, plan: CellPlan, pass_names: Sequence[str], stream: TextIO
) -> RunDisplay:
    """Builds the display of one run.

    Args:
        form: The form of the display.
        plan: The cells of the run.
        pass_names: The passes of each cell, in their order.
        stream: The stream that the display writes to.

    Returns:
        The display, which the orchestrator takes as its observer.
    """
    kinds = {
        Form.LIVE: LiveDisplay,
        Form.PLAIN: RunDisplay,
        Form.QUIET: QuietDisplay,
    }
    return kinds[form](Progress(plan, pass_names), stream)
