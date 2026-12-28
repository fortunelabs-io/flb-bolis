"""The bolis flash, bolis run, and bolis pair commands.

The command surface follows specification section 5 and thinkbook section 6:
bolis flash <port> <port> writes the firmware image to both nodes, and bolis
run <port> <port> [options] sweeps the link and writes one report.

bolis run --print-plan resolves the baseline, builds the cell plan, prints it,
and returns 0 (decision 2026-11-10-run-plan-resolution.md). Without that flag,
bolis run builds the same plan, gives each node its role, runs every cell, and
writes one run record and one report into the directory that --out names. A run
that loses a node, or that the user interrupts with Ctrl-C, keeps the cells
that ran and states why it stopped.

bolis flash writes the image to both nodes through the esptool Python API,
then reads the hello reply of each node over the control line transport. That
reply is the check that proves what runs on a node
(decision 2026-11-10-firmware-image-carriage.md).

bolis without a command prints what Bolis does and the steps of a first run.
bolis flash and bolis run without two ports list the USB serial ports.

bolis pair reads the records of the two runs of a verification pair and prints
the verdict of the pair (decision
2026-12-24-the-repeat-of-a-swept-cell-and-the-drift-band.md). It opens no port.
"""

import argparse
import contextlib
import os
import random
import signal
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NoReturn, cast

from bolis import BolisError, __version__, advise
from bolis.protocol import Hello, parse_hello, require_same_firmware
from bolis.record import RUN_ID_MAX
from bolis.sweep import (
    CHANNEL_MAX,
    CHANNEL_MIN,
    FALLBACK_CHANNEL,
    FALLBACK_PAYLOAD_BYTES,
    FALLBACK_POWER_SET_VALUE,
    PAYLOAD_LIMIT_BYTES_V1,
    PAYLOAD_LIMIT_BYTES_V2,
    PAYLOAD_MIN_BYTES,
    POWER_SET_VALUES,
    Baseline,
    Cell,
    CellPlan,
    build_grid_plan,
    build_plan,
)

# The exit status of a command whose arguments are wrong or missing, which
# argparse uses as well.
EXIT_USAGE = 2

# The exit status of bolis pair for a pair that does not pass. It differs from
# the status 1 of an error and from the status 2 of argparse, so a script tells
# a failed pair from a pair that has no verdict.
EXIT_PAIR_NOT_PASSED = 3

# The exit status of a command that Ctrl-C ended. A shell states the same
# status, 128 plus the number of the signal, for a program that the signal
# ended.
EXIT_INTERRUPTED = 130

MODE_CHOICES = ("broadcast", "unicast")
DEFAULT_MODE = "broadcast"

# The five entries of the declared section of thinkbook section 9, in the
# order the record states them. The schema requires every key and accepts
# empty text, so a user who declares nothing still writes a valid record. A
# verification pair needs the geometry, so the run prints a note before its
# first cell when the whole section is empty (decision
# 2026-10-01-reproducibility-verification.md).
DECLARED_KEYS = ("distance", "orientation", "antenna", "enclosure", "surroundings")

# The power-save mode of both nodes. The component always disables power save,
# because a node in modem sleep does not receive ESP-NOW data (thinkbook
# section 4), so the host states the value rather than asking a node for it.
POWER_SAVE = "none"

# The two plans of thinkbook section 8. The default plan varies one variable
# at a time; the grid plan visits every combination.
PLAN_CHOICES = ("default", "grid")
DEFAULT_PLAN = "default"

# The packet payload limit L that --limit selects (thinkbook section 8). The
# v2.0 limit is the default (decision 2026-11-10-run-plan-resolution.md).
PAYLOAD_LIMIT_CHOICES = (PAYLOAD_LIMIT_BYTES_V1, PAYLOAD_LIMIT_BYTES_V2)
DEFAULT_PAYLOAD_LIMIT_BYTES = PAYLOAD_LIMIT_BYTES_V2

# The width of the generated shuffle seed, in bits. The run command generates
# the seed and accepts no seed option, so one cell order never repeats across
# runs by accident (decision 2026-11-10-run-plan-resolution.md).
SEED_BITS = 32

# Every number that a plan states is [configured]: Bolis set it before the
# run, and no node measured it (decision 2026-10-01-number-origin-labels.md).
# A value computed from a [configured] input carries the label of that input,
# which covers the cell count and the frames per cell.
CONFIGURED = "[configured]"

# A value that a node counted or read during the run carries this label
# (decision 2026-10-01-number-origin-labels.md).
MEASURED = "[measured]"


# What the user can do when a node stops working and no error states more.
CHECK_BOARDS = (
    "Check the USB cables and the power of both boards, and start the run again."
)

# Where a user reports an error that Bolis does not expect. The host opens no
# page (specification section 7).
ISSUES_URL = "https://github.com/fortunelabs-io/flb-bolis/issues"


class BolisValidationError(BolisError):
    """Raised when a value that the user typed fails validation."""


class _Parser(argparse.ArgumentParser):
    """A parser that answers a wrong argument in two lines.

    argparse prints the usage of the command first, which holds every option
    and moves the error out of sight.
    """

    def error(self, message: str) -> NoReturn:
        """Prints what is wrong and where the options stand, and exits.

        Args:
            message: What argparse found.
        """
        self.exit(EXIT_USAGE, f"{self.prog}: {message}\n{help_hint(self.prog)}\n")


def help_hint(prog: str) -> str:
    """Returns the line that names the help of a command.

    Args:
        prog: The command as the user types it, such as bolis run.

    Returns:
        The line.
    """
    return f'Run "{prog} --help" for every option.'


@dataclass(frozen=True)
class FlashArgs:
    """The validated arguments of the flash command."""

    sender_port: str
    receiver_port: str


@dataclass(frozen=True)
class RunArgs:
    """The validated arguments of the run command.

    Attributes:
        sender_port: The serial port of the sender node.
        receiver_port: The serial port of the receiver node.
        user_baseline: The baseline that the user configured, or None when the
            user gave no channel, no transmit power, and no payload size.
        payload_limit_bytes: The packet payload limit L, 250 or 1470.
        plan: One of PLAN_CHOICES.
        mode: One of MODE_CHOICES.
        print_plan: Whether to print the plan and return 0.
        out: The directory that the host writes the run record and the report
            into.
        declared_text: The five entries of the declared section, by key. Bolis
            checks none of them.
        run_id: The run ID that the user stated, or None to draw one.
        pair_run_id: The run ID of the other run of the verification pair, or
            None when this run belongs to no pair.
        plain: Whether the progress uses one complete line per cell.
        quiet: Whether the command prints the result and the errors alone.
    """

    sender_port: str
    receiver_port: str
    user_baseline: Baseline | None
    payload_limit_bytes: int
    plan: str
    mode: str
    print_plan: bool
    out: Path
    declared_text: Mapping[str, str]
    run_id: int | None
    pair_run_id: int | None
    plain: bool
    quiet: bool


def validate_channel(value: int) -> int:
    """Checks that a channel falls inside the range the default country code allows.

    Args:
        value: The channel number that the user typed.

    Returns:
        The same channel number, unchanged.

    Raises:
        BolisValidationError: The value sits outside the range CHANNEL_MIN to
            CHANNEL_MAX.
    """
    if not (CHANNEL_MIN <= value <= CHANNEL_MAX):
        raise BolisValidationError(
            f"the channel is {value}. The default country code allows "
            f"{CHANNEL_MIN} to {CHANNEL_MAX}."
        )
    return value


def validate_run_id_option(value: int, option: str) -> int:
    """Checks that a stated run ID falls inside the range a run ID holds.

    Args:
        value: The value that the user typed.
        option: The option that carried it, such as --run-id, for the message.

    Returns:
        The same value, unchanged.

    Raises:
        BolisValidationError: The value sits outside 0 to RUN_ID_MAX.
    """
    if not 0 <= value <= RUN_ID_MAX:
        raise BolisValidationError(
            f"{option} is {value}. A run ID holds 0 to {RUN_ID_MAX}, which is "
            f"an unsigned integer of 32 bits."
        )
    return value


def validate_pair_differs(run_id: int, pair_run_id: int | None) -> None:
    """Checks that a run does not name itself as the other run of its pair.

    A verification pair holds two runs, so a record that links to its own run
    states no pair (record
    docs/adr/2026-12-04-the-stated-run-id-and-the-pair-link.md).

    Args:
        run_id: The run ID of this run, stated or drawn.
        pair_run_id: The run ID that --pair stated, or None.

    Raises:
        BolisValidationError: The pair ID equals the run ID of this run.
    """
    if pair_run_id is not None and pair_run_id == run_id:
        raise BolisValidationError(
            f"--pair is {pair_run_id}, which is the run ID of this run. A "
            f"verification pair holds two runs, so state the run ID of the "
            f"other run."
        )


def validate_power_set_value(value: int) -> int:
    """Checks that a transmit power value matches one of the quantized set values.

    Args:
        value: The power set value that the user typed.

    Returns:
        The same power set value, unchanged.

    Raises:
        BolisValidationError: The value is not a member of POWER_SET_VALUES.
    """
    if value not in POWER_SET_VALUES:
        allowed = ", ".join(str(set_value) for set_value in POWER_SET_VALUES)
        raise BolisValidationError(
            f"the power set value is {value}. The radio quantizes to one of: {allowed}."
        )
    return value


def validate_payload_bytes(value: int) -> int:
    """Checks that a payload size meets the minimum the data frame header needs.

    Args:
        value: The payload size, in bytes, that the user typed.

    Returns:
        The same payload size, in bytes, unchanged.

    Raises:
        BolisValidationError: The value is below PAYLOAD_MIN_BYTES.
    """
    if value < PAYLOAD_MIN_BYTES:
        raise BolisValidationError(
            f"the payload is {value} bytes. The data frame header needs "
            f"{PAYLOAD_MIN_BYTES} bytes, so the payload cannot be smaller."
        )
    return value


def validate_distinct_ports(sender_port: str, receiver_port: str) -> None:
    """Checks that the sender port and the receiver port name two different devices.

    Args:
        sender_port: The serial port of the sender node.
        receiver_port: The serial port of the receiver node.

    Raises:
        BolisValidationError: The two ports are equal.
    """
    if sender_port == receiver_port:
        raise BolisValidationError(
            f"the sender port and the receiver port are both {sender_port!r}. "
            "Bolis needs two distinct ports, one per node."
        )


def resolve_user_baseline(
    channel: int | None, power_set_value: int | None, payload_bytes: int | None
) -> Baseline | None:
    """Builds the baseline that the user configured, or None for the fallback.

    A baseline option that the user omits takes its fallback value. A plan
    carries the fallback baseline only when the user gives no channel, no
    transmit power, and no payload size (decision
    2026-11-10-run-plan-resolution.md). This function validates each value
    that the user typed and leaves a fallback value unchecked, because the
    fallback values of thinkbook section 8 are inside every range.

    Args:
        channel: The channel the user typed, or None.
        power_set_value: The transmit power set value the user typed, or None.
        payload_bytes: The payload size, in bytes, the user typed, or None.

    Returns:
        The baseline, with a fallback value in place of each omitted option,
        or None when the user omitted all three options.

    Raises:
        BolisValidationError: A value that the user typed sits outside its
            valid range.
    """
    if channel is None and power_set_value is None and payload_bytes is None:
        return None
    return Baseline(
        channel=FALLBACK_CHANNEL if channel is None else validate_channel(channel),
        power_set_value=(
            FALLBACK_POWER_SET_VALUE
            if power_set_value is None
            else validate_power_set_value(power_set_value)
        ),
        payload_bytes=(
            FALLBACK_PAYLOAD_BYTES
            if payload_bytes is None
            else validate_payload_bytes(payload_bytes)
        ),
    )


def build_parser() -> argparse.ArgumentParser:
    """Builds the argument parser for the bolis command line.

    Returns:
        A parser with the flash and run subcommands attached.
    """
    parser = _Parser(prog="bolis", description="A bench tool for ESP-NOW.")
    parser.add_argument("--version", action="version", version=f"bolis {__version__}")
    # A command line without a command prints the steps of a first run.
    subparsers = parser.add_subparsers(dest="command", required=False)

    flash_parser = subparsers.add_parser(
        "flash", help="Write the firmware image to both nodes."
    )
    _add_ports(flash_parser)

    run_parser = subparsers.add_parser(
        "run", help="Sweep the link and write one report."
    )
    _add_ports(run_parser)
    # Each baseline option defaults to None, not to its fallback value. The
    # plan carries the fallback baseline only when all three are absent, and a
    # fallback default would make a typed baseline and an absent baseline
    # arrive here as the same three integers.
    run_parser.add_argument(
        "--channel",
        type=int,
        default=None,
        help=(
            f"The baseline channel, {CHANNEL_MIN} to {CHANNEL_MAX}. "
            f"The fallback is {FALLBACK_CHANNEL}."
        ),
    )
    run_parser.add_argument(
        "--power",
        dest="power_set_value",
        type=int,
        default=None,
        help=(
            "The baseline transmit power set value. The fallback is "
            f"{FALLBACK_POWER_SET_VALUE}."
        ),
    )
    run_parser.add_argument(
        "--payload",
        dest="payload_bytes",
        type=int,
        default=None,
        help=(
            "The baseline payload size, in bytes. The fallback is "
            f"{FALLBACK_PAYLOAD_BYTES}."
        ),
    )
    run_parser.add_argument(
        "--limit",
        dest="payload_limit_bytes",
        type=int,
        choices=PAYLOAD_LIMIT_CHOICES,
        default=DEFAULT_PAYLOAD_LIMIT_BYTES,
        help=(
            "The packet payload limit L, in bytes. The default is "
            f"{DEFAULT_PAYLOAD_LIMIT_BYTES}."
        ),
    )
    run_parser.add_argument(
        "--plan",
        choices=PLAN_CHOICES,
        default=DEFAULT_PLAN,
        help=(
            "Visit every combination with grid. The default varies one "
            "variable at a time."
        ),
    )
    run_parser.add_argument(
        "--mode",
        choices=MODE_CHOICES,
        default=DEFAULT_MODE,
        help="Add the unicast pass with unicast. The default is broadcast.",
    )
    run_parser.add_argument(
        "--print-plan",
        dest="print_plan",
        action="store_true",
        help="Print the resolved cell plan and exit without touching a node.",
    )
    run_parser.add_argument(
        "--run-id",
        dest="run_id",
        type=int,
        default=None,
        help=(
            f"The run ID of this run, 0 to {RUN_ID_MAX}. The host draws one "
            "when you state none, and it refuses a value that a record of the "
            "output directory already names."
        ),
    )
    run_parser.add_argument(
        "--pair",
        dest="pair_run_id",
        type=int,
        default=None,
        help=(
            "The run ID of the other run of the verification pair. The two "
            "runs of a pair state crossed values, so both IDs are chosen "
            "before the first run starts."
        ),
    )
    run_parser.add_argument(
        "--out",
        default=None,
        help=(
            "The directory that the run record goes into. The default is the "
            "working directory."
        ),
    )
    output_form = run_parser.add_mutually_exclusive_group()
    output_form.add_argument(
        "--plain",
        action="store_true",
        help=(
            "Write one complete line per cell and redraw nothing. This is the "
            "default when the output is not a terminal."
        ),
    )
    output_form.add_argument(
        "--quiet",
        action="store_true",
        help="Print the result and the errors alone.",
    )
    for key in DECLARED_KEYS:
        run_parser.add_argument(
            f"--{key}",
            default="",
            help=(
                f"The {key} of the bench, as you describe it. Bolis does not "
                "check it, and the record states it as declared."
            ),
        )

    pair_parser = subparsers.add_parser(
        "pair", help="Print the verdict of a verification pair from its two records."
    )
    pair_parser.add_argument("record", help="The run record of one run of the pair.")
    pair_parser.add_argument("other_record", help="The run record of the other run.")

    return parser


def _add_ports(parser: argparse.ArgumentParser) -> None:
    """Adds the two serial ports of a command.

    A command without its ports answers with the ports of this machine, so
    argparse does not stop it first. The usage text still shows both ports as
    necessary, which nargs="?" would not do.

    Args:
        parser: The parser of the command.
    """
    for role in ("sender", "receiver"):
        port = parser.add_argument(
            f"{role}_port", help=f"The serial port of the {role} node."
        )
        port.required = False


def _state_missing_ports(parsed: argparse.Namespace) -> int:
    """Answers a command that names fewer than two ports.

    Args:
        parsed: The arguments of the command.

    Returns:
        The exit status of a command with missing arguments.
    """
    from bolis.console import missing_ports_lines  # noqa: PLC0415
    from bolis.transport import list_usb_ports  # noqa: PLC0415

    typed_port = cast("str | None", parsed.sender_port)
    _print_lines(missing_ports_lines(parsed.command, typed_port, list_usb_ports()))
    return EXIT_USAGE


def _print_lines(lines: Sequence[str], *, plain: bool = False) -> None:
    """Writes lines to stderr, without the control characters of a device.

    Args:
        lines: The lines, without a line ending.
        plain: Whether the user passed --plain, which turns the color off.
    """
    from bolis.console import show_end  # noqa: PLC0415

    show_end(lines, sys.stderr, os.environ, plain=plain)


def _parse_flash_args(parsed: argparse.Namespace) -> FlashArgs:
    sender_port = cast(str, parsed.sender_port)
    receiver_port = cast(str, parsed.receiver_port)
    validate_distinct_ports(sender_port, receiver_port)
    return FlashArgs(sender_port=sender_port, receiver_port=receiver_port)


def _parse_run_args(parsed: argparse.Namespace) -> RunArgs:
    sender_port = cast(str, parsed.sender_port)
    receiver_port = cast(str, parsed.receiver_port)
    validate_distinct_ports(sender_port, receiver_port)
    user_baseline = resolve_user_baseline(
        cast("int | None", parsed.channel),
        cast("int | None", parsed.power_set_value),
        cast("int | None", parsed.payload_bytes),
    )
    out = cast("str | None", parsed.out)
    run_id = cast("int | None", parsed.run_id)
    pair_run_id = cast("int | None", parsed.pair_run_id)
    if run_id is not None:
        validate_run_id_option(run_id, "--run-id")
    if pair_run_id is not None:
        validate_run_id_option(pair_run_id, "--pair")
    return RunArgs(
        sender_port=sender_port,
        receiver_port=receiver_port,
        user_baseline=user_baseline,
        payload_limit_bytes=cast(int, parsed.payload_limit_bytes),
        plan=cast(str, parsed.plan),
        mode=cast(str, parsed.mode),
        print_plan=cast(bool, parsed.print_plan),
        # The host writes into the working directory when the user gives no
        # --out (decision 2026-11-12-run-record-format.md).
        out=Path.cwd() if out is None else Path(out),
        declared_text={key: cast(str, getattr(parsed, key)) for key in DECLARED_KEYS},
        run_id=run_id,
        pair_run_id=pair_run_id,
        plain=cast(bool, parsed.plain),
        quiet=cast(bool, parsed.quiet),
    )


def generate_seed() -> int:
    """Generates the shuffle seed of one run.

    The run command generates the seed and accepts no seed option (decision
    2026-11-10-run-plan-resolution.md).

    Returns:
        A seed of SEED_BITS bits.
    """
    # The seed makes the cell order of one run reproducible from its record.
    # It is not a secret, so Bandit's S311 does not apply (coding-standard.md).
    # getrandbits does not raise S311, so this line carries no suppression,
    # unlike the shuffle in bolis.sweep.
    return random.getrandbits(SEED_BITS)


def build_cell_plan(args: RunArgs, seed: int) -> CellPlan:
    """Builds the cell plan that the run arguments select.

    Args:
        args: The validated arguments of the run command.
        seed: The seed that shuffles the cell order.

    Returns:
        The cell plan of the selected plan kind.

    Raises:
        BolisSweepError: The baseline or the payload limit sits outside the
            range that the sweep covers.
    """
    builder = build_grid_plan if args.plan == "grid" else build_plan
    return builder(args.user_baseline, args.payload_limit_bytes, seed)


def format_plan(plan: CellPlan, plan_name: str, mode: str) -> str:
    """Formats a cell plan as the text that --print-plan writes.

    Every number carries the label `[configured]`. The output states no MAC
    address, which follows specification section 7. It is not the report:
    specification section 6 governs the report, and this text carries no
    chart, no interval, and no link to a run record.

    Args:
        plan: The cell plan to format.
        plan_name: One of PLAN_CHOICES, which names the plan kind.
        mode: One of MODE_CHOICES, which names the send mode of the run.

    Returns:
        The plan as text, with one line per cell and no trailing newline.
    """
    baseline_source = "fallback" if plan.is_fallback_baseline else "user"
    lines = [
        "bolis run plan",
        "",
        f"Plan: {plan_name}",
        f"Mode: {mode}",
        f"Baseline source: {baseline_source}",
        f"Baseline channel: {plan.baseline.channel} {CONFIGURED}",
        f"Baseline power set value: {plan.baseline.power_set_value} {CONFIGURED}",
        f"Baseline payload: {plan.baseline.payload_bytes} bytes {CONFIGURED}",
        f"Payload limit: {plan.payload_limit_bytes} bytes {CONFIGURED}",
        f"Shuffle seed: {plan.seed} {CONFIGURED}",
        f"Frames per cell: {plan.frames_per_cell} {CONFIGURED}",
        f"Cells: {len(plan.cells)} {CONFIGURED}",
        "",
        (
            "Cells, in the order one pass visits them. Every number below is "
            f"{CONFIGURED}."
        ),
        "",
    ]
    lines.extend(
        f"{index:>5}  channel {cell.channel:>2}  "
        f"power {cell.power_set_value:>2}  "
        f"payload {cell.payload_bytes:>4} bytes  {cell.variable.value}"
        for index, cell in enumerate(plan.cells, start=1)
    )
    return "\n".join(lines)


def format_node(role: str, port: str, hello: Hello) -> str:
    """States the condition that one node reported in its hello reply.

    Every value here is `[measured]`: a node read it and reported it
    (decision 2026-10-01-number-origin-labels.md).

    Args:
        role: The role that the node takes, sender or receiver.
        port: The serial port of the node.
        hello: The test condition that the node reported.

    Returns:
        One line per node.
    """
    return (
        f"{role} on {port}: {hello.chip} revision {hello.chip_revision} "
        f"{MEASURED}, ESP-IDF {hello.idf_version} {MEASURED}, ESP-NOW version "
        f"{hello.espnow_version} {MEASURED}, payload limit "
        f"{hello.payload_limit_bytes} bytes {MEASURED}, Bolis "
        f"{hello.bolis_version} {MEASURED}, {hello.firmware_path} firmware, "
        f"Bluetooth controller {hello.bluetooth_controller}."
    )


def _print_progress(line: str) -> None:
    # esptool writes its own output between two of these lines, so each line
    # leaves the buffer at once and the order on the screen stays correct.
    print(line, flush=True)


def _run_flash(parsed: argparse.Namespace) -> int:
    if parsed.receiver_port is None:
        return _state_missing_ports(parsed)
    args = _parse_flash_args(parsed)
    # The flasher imports esptool, which costs more to import than the rest of
    # this package. The run command needs neither, so the import sits here
    # rather than at the top of the file.
    from bolis import transport  # noqa: PLC0415
    from bolis.flasher import flash_pair  # noqa: PLC0415

    sender, receiver = flash_pair(
        args.sender_port,
        args.receiver_port,
        transport.read_hello_line,
        show_progress=_print_progress,
    )
    print(format_node("sender", args.sender_port, sender))
    print(format_node("receiver", args.receiver_port, receiver))
    print("Both nodes run the image that this package carries.")
    return 0


def utc_now() -> str:
    """Returns the present instant in the form that a run record states.

    Returns:
        The instant in UTC, in RFC 3339 form with a Z suffix and whole
        seconds.
    """
    stamp = datetime.now(tz=timezone.utc).replace(microsecond=0)
    return stamp.isoformat().replace("+00:00", "Z")


def condition_of(cell: Cell, plan: CellPlan) -> dict[str, int]:
    """Builds the condition that one cell of a plan sends.

    Args:
        cell: The cell of the plan.
        plan: The plan that holds the frame budget of every cell.

    Returns:
        The channel, the transmit power, the payload size, and the frames.
    """
    return {
        "channel": cell.channel,
        "power_set_value": cell.power_set_value,
        "payload_bytes": cell.payload_bytes,
        "frames": plan.frames_per_cell,
    }


@dataclass
class SweepEnd:
    """What a sweep left, whether it reached the end of its plan or stopped.

    Attributes:
        entries: One list of attempt entries per cell that ran, in run order.
        finished_count: The count of cells that ran every pass.
        stopped_cell_id: The cell in which the sweep stopped, counting from 0,
            or None when the sweep reached the end of its plan.
        error: What stopped the sweep, or None when the user interrupted it
            and when the sweep reached the end of its plan.
    """

    entries: list[Any] = field(default_factory=list)
    finished_count: int = 0
    stopped_cell_id: int | None = None
    error: BolisError | None = None

    @property
    def is_interrupted(self) -> bool:
        """Returns whether the user interrupted the sweep."""
        return self.stopped_cell_id is not None and self.error is None

    @property
    def stopped_reason(self) -> str | None:
        """Returns why the sweep stopped, as the run record states it.

        The text counts the cell from 1, as the terminal does.
        """
        if self.stopped_cell_id is None:
            return None
        cell = f"cell {self.stopped_cell_id + 1}"
        if self.error is None:
            return f"the user interrupted the run in {cell}."
        return f"{cell} stopped the run: {self.error}"


@contextlib.contextmanager
def _hold_interrupt() -> Iterator[None]:
    """Holds a Ctrl-C until the block ends, and raises it then.

    The record and the report are the product of a run that took minutes at a
    bench, so no Ctrl-C reaches the host while it writes them.

    Yields:
        Nothing.
    """
    if signal.getsignal(signal.SIGINT) is not signal.default_int_handler:
        # The caller of this process ignores the signal or handles it itself.
        yield
        return

    held = False

    def hold(_number: int, _frame: object) -> None:
        nonlocal held
        held = True

    signal.signal(signal.SIGINT, hold)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, signal.default_int_handler)
    if held:
        raise KeyboardInterrupt


def _sweep(
    runner: Any,  # noqa: ANN401
    plan: CellPlan,
    mode: str,
) -> SweepEnd:
    """Runs every cell of a plan and reports how the sweep ended.

    A run that loses a node keeps the cells that ran, because the record of a
    partial run still states what the bench measured
    (decision 2026-11-12-serial-transport-reply-timeouts.md). It also keeps
    the attempts that ended in the cell in which it stopped, because a record
    that drops an attempt cannot be audited (decision
    2026-11-12-run-record-format.md). An interruption keeps the same entries,
    and it drops the attempt that it cut.

    Args:
        runner: The orchestrator of this run.
        plan: The cells to run, in the order the plan states.
        mode: The run mode, broadcast or unicast.

    Returns:
        The entries of every cell that ran, and what stopped the sweep.
    """
    # The orchestrator imports pyserial, so it loads here as it does in
    # _run_run.
    from bolis.orchestrator import (  # noqa: PLC0415
        BolisCellInterruptedError,
        BolisCellStoppedError,
    )

    end = SweepEnd()
    for cell_id, cell in enumerate(plan.cells):
        try:
            end.entries.append(runner.run_cell(cell_id, condition_of(cell, plan), mode))
            end.finished_count += 1
        except BolisCellStoppedError as error:
            end.entries.append(error.entries)
            end.stopped_cell_id = cell_id
            if not isinstance(error, BolisCellInterruptedError):
                end.error = error
            return end
        except KeyboardInterrupt:
            end.stopped_cell_id = cell_id
            return end
    return end


def _run_run(parsed: argparse.Namespace) -> int:
    if parsed.receiver_port is None:
        return _state_missing_ports(parsed)
    args = _parse_run_args(parsed)
    plan = build_cell_plan(args, generate_seed())
    if args.print_plan:
        print(format_plan(plan, args.plan, args.mode))
        return 0

    # The record module lands here rather than at the top, because
    # --print-plan writes no file.
    from bolis.record import (  # noqa: PLC0415
        load_schema,
        prepare_directory,
        record_path,
        resolve_run_id,
    )

    # A run that the host cannot record is a run that wasted a bench, so the
    # schema and the directory are checked before the first cell
    # (decision 2026-11-12-run-record-format.md).
    load_schema()
    prepare_directory(args.out)
    run_id = resolve_run_id(args.out, args.run_id)
    # The directory holds no record of this run ID before the run, so a record
    # that stands there after an error belongs to this run.
    parsed.record = record_path(args.out.resolve(), run_id)
    # The check covers a stated ID and a drawn one, because a run is not the
    # other run of its own pair whichever way its ID arrived. It runs before
    # the first port opens, so a typed pair costs no bench time.
    validate_pair_differs(run_id, args.pair_run_id)

    try:
        return _run_on_nodes(args, plan, run_id)
    except KeyboardInterrupt:
        if not parsed.record.exists():
            _print_lines(
                ["Stopped by the user. Bolis wrote no file."], plain=args.plain
            )
        return EXIT_INTERRUPTED


@dataclass(frozen=True)
class BenchRun:
    """What the host holds about a run beside its options and its cells.

    Attributes:
        run_id: The run ID.
        started_at: The start, in RFC 3339 form with a Z suffix.
        ended_at: The end, in RFC 3339 form with a Z suffix.
        duration_s: The duration of the sweep, in seconds.
        sender: The condition that the sender stated.
        receiver: The condition that the receiver stated.
    """

    run_id: int
    started_at: str
    ended_at: str
    duration_s: float
    sender: Hello
    receiver: Hello


def _run_on_nodes(args: RunArgs, plan: CellPlan, run_id: int) -> int:
    """Runs one plan on both nodes, and saves and states what it left.

    Args:
        args: The parsed options of bolis run.
        plan: The cells to run.
        run_id: The run ID of this run.

    Returns:
        The exit status of bolis run.

    Raises:
        KeyboardInterrupt: The user pressed Ctrl-C before the first cell, or
            while the host wrote the files.
    """
    # These modules land here rather than at the top, because --print-plan
    # touches no port and the transport imports pyserial.
    from bolis import transport  # noqa: PLC0415
    from bolis.console import RunHeader, build_display, choose_form  # noqa: PLC0415
    from bolis.orchestrator import Orchestrator, pass_names  # noqa: PLC0415

    # The progress goes to stderr, so a user who sends the result to a file
    # still sees it.
    names = pass_names(args.mode)
    form = choose_form(
        plain=args.plain, quiet=args.quiet, stream=sys.stderr, environ=os.environ
    )
    display = build_display(form, plan, names, sys.stderr)

    with (
        contextlib.closing(transport.open_serial_port(args.sender_port)) as sender_port,
        contextlib.closing(
            transport.open_serial_port(args.receiver_port)
        ) as receiver_port,
    ):
        sender_line = transport.Transport(sender_port)
        receiver_line = transport.Transport(receiver_port)
        sender = _read_hello(sender_line, "sender", args)
        receiver = _read_hello(receiver_line, "receiver", args)
        with advise(f"To run a sweep, {_flash_advice(args)}"):
            require_same_firmware(sender, receiver)
        display.introduce(
            RunHeader(
                run_id=run_id,
                sender_port=args.sender_port,
                sender=sender,
                receiver_port=args.receiver_port,
                receiver=receiver,
                plan=plan,
                pass_names=names,
                out=args.out.resolve(),
                has_geometry=any(args.declared_text.values()),
            )
        )

        started_at = utc_now()
        runner = Orchestrator(sender_line, receiver_line, observer=display)
        with advise(CHECK_BOARDS):
            runner.assign_roles(run_id)
        start_s = time.monotonic()
        display.start()
        try:
            end = _sweep(runner, plan, args.mode)
            with _hold_interrupt():
                duration_s = time.monotonic() - start_s
                display.close()
                if end.is_interrupted:
                    display.state_stopping()
                bench_run = BenchRun(
                    run_id=run_id,
                    started_at=started_at,
                    ended_at=utc_now(),
                    duration_s=duration_s,
                    sender=sender,
                    receiver=receiver,
                )
                _save_run(args, plan, bench_run, end)
        finally:
            display.close()

        if not end.is_interrupted:
            return 0 if end.error is None else 1
        # The files stand and the end is stated before the wait, so a second
        # Ctrl-C loses nothing and needs no further line.
        if sender_line.is_pass_open:
            with contextlib.suppress(KeyboardInterrupt):
                display.state_waiting()
                sender_line.wait_for_pass_end()
                display.state_ready()
        return EXIT_INTERRUPTED


def _flash_advice(args: RunArgs) -> str:
    """Returns the advice to write the firmware to both boards."""
    return (
        "write the firmware of this Bolis version to both boards:\n"
        f"  bolis flash {args.sender_port} {args.receiver_port}"
    )


def _read_hello(
    line: Any,  # noqa: ANN401
    role: str,
    args: RunArgs,
) -> Hello:
    """Asks a board for its hello reply, and names the board that fails.

    Args:
        line: The transport of the board.
        role: The role of the board, sender or receiver.
        args: The parsed options of bolis run.

    Returns:
        The hello reply.

    Raises:
        BolisPortLostError: The port stopped working.
        BolisError: The board did not answer, or its reply does not meet the
            contract of this host.
    """
    from bolis.transport import (  # noqa: PLC0415
        BolisPortLostError,
        BolisTimeoutError,
    )

    port = args.sender_port if role == "sender" else args.receiver_port
    try:
        return parse_hello(line.command("hello"))
    except BolisPortLostError:
        raise
    except BolisTimeoutError as error:
        # The sender answers nothing until the longest pass ends, which holds
        # about 25 s of airtime.
        raise BolisError(
            f"the {role} on {port} did not answer.",
            action=(
                "If a run on this board stopped in the last 30 s, wait and start the "
                f"run again.\nOtherwise, {_flash_advice(args)}"
            ),
            detail=f"The host reported: {error}",
        ) from error
    except BolisError as error:
        raise BolisError(
            f"this host cannot use the {role} on {port}.",
            action=f"To use this board, {_flash_advice(args)}",
            detail=f"The host reported: {error}",
        ) from error


def _save_run(args: RunArgs, plan: CellPlan, run: BenchRun, end: SweepEnd) -> None:
    """Writes the record and the report of a run, and prints how it ended.

    A run that the user interrupted before its first cell finished writes no
    file.

    Args:
        args: The parsed options of bolis run.
        plan: The plan that the run followed.
        run: What the host holds about the run.
        end: What the sweep left.
    """
    from bolis.console import (  # noqa: PLC0415
        RunEnd,
        result_lines,
        show_end,
        stopped_lines,
    )
    from bolis.orchestrator import (  # noqa: PLC0415
        Bench,
        build_cells,
        build_declared,
        build_firmware,
        build_nodes,
        build_run,
        build_setup,
    )
    from bolis.record import record_path, write_record  # noqa: PLC0415
    from bolis.report import write_report  # noqa: PLC0415

    if end.stopped_cell_id is not None and end.error is not None:
        # The terminal counts the cells from 1.
        _print_lines(
            [
                f"Failed: the run stopped in cell {end.stopped_cell_id + 1}, because "
                f"{end.error.message}"
            ],
            plain=args.plain,
        )
    if end.is_interrupted and end.finished_count == 0:
        _print_lines(
            ["Stopped by the user. No cell finished, so Bolis wrote no file."],
            plain=args.plain,
        )
        return

    bench = Bench(
        country_code=run.sender.country_code,
        power_save=POWER_SAVE,
        declared_text=args.declared_text,
    )
    document = {
        "run": build_run(
            run.run_id,
            started_at=run.started_at,
            ended_at=run.ended_at,
            bolis_version=run.sender.bolis_version,
            mode=args.mode,
            plan_name=args.plan,
            seed=plan.seed,
            stopped_reason=end.stopped_reason,
            pair_run_id=args.pair_run_id,
        ),
        "firmware": build_firmware(run.sender),
        "nodes": build_nodes(run.sender, run.receiver),
        "setup": build_setup(plan, bench, run.sender.bluetooth_controller),
        "declared": build_declared(bench),
        "cells": build_cells(end.entries),
    }
    # The paths are absolute, so they work from another directory as well.
    out = args.out.resolve()
    record = write_record(document, out)
    # The report reads the record that the host just wrote, so a reader of one
    # holds the other beside it.
    report = write_report(document, out)

    pair_record = (
        None if args.pair_run_id is None else record_path(out, args.pair_run_id)
    )
    run_end = RunEnd(
        cell_count=len(plan.cells),
        finished_count=end.finished_count,
        duration_s=run.duration_s,
        record=record,
        report=report,
        pair_record=(
            pair_record if pair_record is not None and pair_record.exists() else None
        ),
    )
    lines = (
        result_lines(document, run_end)
        if end.stopped_cell_id is None
        else stopped_lines(run_end, end.stopped_cell_id if end.is_interrupted else None)
    )
    show_end(lines, sys.stdout, os.environ, plain=args.plain)
    if end.error is not None:
        # The files stand above, so what to do next comes after them, and the
        # text of the system comes last.
        _print_lines([end.error.action or CHECK_BOARDS])
        if end.error.detail:
            _print_lines([end.error.detail])


def _run_pair(parsed: argparse.Namespace) -> int:
    # The flash command and the run command read no pair, so the import sits
    # here beside the imports of the other commands.
    from bolis.pair import format_verdict, judge_pair  # noqa: PLC0415
    from bolis.record import read_record  # noqa: PLC0415

    verdict = judge_pair(
        read_record(Path(cast(str, parsed.record))),
        read_record(Path(cast(str, parsed.other_record))),
    )
    print(format_verdict(verdict))
    return 0 if verdict.passed else EXIT_PAIR_NOT_PASSED


def _state_error(parsed: argparse.Namespace, error: Exception) -> int:
    """Prints the error that ended a command.

    Args:
        parsed: The arguments of the command.
        error: What ended the command.

    Returns:
        EXIT_USAGE for a value that the user typed, and 1 for every other
        error.
    """
    from bolis.console import error_lines  # noqa: PLC0415
    from bolis.transport import BolisPortError, list_usb_ports  # noqa: PLC0415

    # Only bolis run has the option.
    plain = bool(getattr(parsed, "plain", False))
    if isinstance(error, BolisValidationError):
        # Nothing started, so the lines state no data.
        _print_lines(
            [f"bolis: {error}", help_hint(f"bolis {parsed.command}")], plain=plain
        )
        return EXIT_USAGE

    if not isinstance(error, BolisError):
        error = BolisError(
            "an error that Bolis does not expect stopped the command.",
            action=f"Report it with the last line of this text: {ISSUES_URL}",
            detail=f"{type(error).__name__}: {error}",
        )
    if parsed.command == "run" and not error.outcome:
        record = cast("Path | None", getattr(parsed, "record", None))
        error.outcome = (
            f"The run record is saved: {record}"
            if record is not None and record.exists()
            else "Bolis wrote no file."
        )
    ports = list_usb_ports() if isinstance(error, BolisPortError) else None
    _print_lines(error_lines(error, ports), plain=plain)
    return 1


def main(argv: Sequence[str] | None = None) -> int:
    """Parses the command line, runs the chosen command, and returns the exit status.

    Args:
        argv: The argument vector to parse. None reads sys.argv.

    Returns:
        0 on success. EXIT_PAIR_NOT_PASSED when bolis pair reads a pair that
        does not pass. EXIT_INTERRUPTED when Ctrl-C ended the command.
        EXIT_USAGE when an argument is wrong or missing. 1 when an error
        stopped the command.
    """
    parser = build_parser()
    parsed = parser.parse_args(argv)
    if parsed.command is None:
        # The console imports rich, which --print-plan and --version do without.
        from bolis.console import show_start  # noqa: PLC0415

        show_start(sys.stdout, os.environ)
        return 0
    handlers: dict[str, Callable[[argparse.Namespace], int]] = {
        "flash": _run_flash,
        "run": _run_run,
        "pair": _run_pair,
    }
    try:
        return handlers[parsed.command](parsed)
    except KeyboardInterrupt:
        plain = bool(getattr(parsed, "plain", False))
        _print_lines(["bolis: stopped by the user."], plain=plain)
        return EXIT_INTERRUPTED
    # The CLI entry point is the one place that catches a broad exception, so a
    # user sees one message instead of a traceback (coding-standard.md).
    except Exception as error:  # noqa: BLE001
        return _state_error(parsed, error)


if __name__ == "__main__":
    raise SystemExit(main())
