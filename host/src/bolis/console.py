"""The terminal display of a run.

Holds the text that `bolis run` writes before the sweep and during it. The
display has three forms behind one interface:

- The live form redraws one line, and it needs a terminal.
- The plain form writes one complete line per cell, with no control character
  and no redraw, for a pipe, a log, or a screen reader.
- The quiet form writes nothing.

The display follows the run as the observer of `bolis.orchestrator`. It sends
no command to a node. It states no loss by condition, because a user who sees
loss during a sweep can stop a run whose result looks bad, and this biases the
runs that remain.

The display counts the cells from 1, as `--print-plan` does. The run record
counts them from 0.
"""

import contextlib
import math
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
from bolis.orchestrator import UNICAST
from bolis.protocol import Hello
from bolis.sweep import (
    PASS_FIXED_S,
    POWER_DBM,
    Cell,
    CellPlan,
    Variable,
    expected_pass_s,
)
from bolis.transport import BolisNodeResetError

# The silence after which the live line states that the host waits, in
# seconds. A sender replies about once per second during a pass. The liveness
# timeout of the transport still decides the pass.
STALL_S: Final = 2.0  # [proposal]

# The redraws of the live line, per second.
REDRAWS_PER_S: Final = 4  # [proposal]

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
        The variable that the cell varies with its value, all three values for
        a cell of the grid, or "baseline".
    """
    channel = f"channel {cell.channel}"
    power = format_power(cell.power_set_value)
    payload = f"payload {cell.payload_bytes} bytes"
    return {
        Variable.BASELINE: "baseline",
        Variable.CHANNEL: channel,
        Variable.POWER: power,
        Variable.PAYLOAD: payload,
        Variable.GRID: f"{channel}, {power}, {payload}",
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
        self._pass_done_s = self._pass_names.index(name) * pass_s + share * (
            pass_s - PASS_FIXED_S
        )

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


def live_line(progress: Progress, width: int) -> str:
    """Builds the live line, in the widest form that the terminal holds.

    A narrow terminal drops the condition first, then the elapsed time.

    Args:
        progress: How far the run reached.
        width: The width of the terminal, in columns.

    Returns:
        One line. A terminal below the narrowest form cuts it.
    """
    head = (
        f"Sweeping  cell {progress.cell_id + 1}/{progress.cell_count}  "
        f"{progress.percent_done}%"
    )
    elapsed = f"{format_elapsed(progress.elapsed_s)} elapsed"
    if progress.is_stalled:
        waiting = f"{head}  waiting for the sender"
        forms = [f"{waiting}  {elapsed}", waiting, "waiting for the sender"]
    else:
        left = f"{format_about(progress.left_s)} left"
        forms = [
            f"{head}  {format_condition(progress.cell)}  {elapsed}, {left}",
            f"{head}  {elapsed}, {left}",
            f"{head}  {left}",
        ]
    return next((form for form in forms if len(form) <= width), forms[-1])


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
        self._write(
            f"{_ATTENTION}Cell {cell_id + 1}: {happened}. Bolis runs {again} again."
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
                self._write(line)
        self._write_cell(all(entry["valid"] for entry in standing))

    def turn_off(self, error: Exception) -> None:
        """Ends the display after an event raised. It never raises.

        Args:
            error: What the event raised.
        """
        self.close()
        # The stream itself can be what failed, and the run needs no display.
        with contextlib.suppress(Exception):
            self._write(
                f"{_ATTENTION}The progress display stopped ({error!r}). The sweep "
                "goes on."
            )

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
    """The live form, which redraws one line below the lines that stay.

    A thread of rich redraws the line, so the elapsed time and a stall appear
    while the host waits for a reply. The thread only reads the progress, and
    the next redraw corrects a line that it built between two changes.
    """

    def __init__(self, progress: Progress, stream: TextIO) -> None:
        """Binds the live line to one run and one terminal.

        Args:
            progress: How far the run reached.
            stream: The terminal that takes every line.
        """
        super().__init__(progress, stream)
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
        """Starts the elapsed time and the live line."""
        super().start()
        self._live.start()

    def close(self) -> None:
        """Clears the live line. It never raises, because the record comes next."""
        # A terminal that is gone cannot take the last redraw, and the host
        # still writes the record of the cells that ran.
        with contextlib.suppress(Exception):
            self._live.stop()

    def _render(self) -> Text:
        """Builds the live line for one redraw."""
        return Text(
            live_line(self._progress, self._console.width),
            no_wrap=True,
            overflow="crop",
        )

    def _write_cell(self, valid: bool) -> None:
        """Leaves no line for a finished cell, because the live line states it.

        Args:
            valid: Whether every pass of the cell is valid.
        """

    def _write(self, line: str) -> None:
        """Writes one line that stays, above the live line.

        Args:
            line: The line, without a line ending.
        """
        style = "yellow" if line.startswith(_ATTENTION) else ""
        self._console.print(Text(printable(line), style=style), soft_wrap=True)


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
