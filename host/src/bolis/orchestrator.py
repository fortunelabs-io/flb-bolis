"""The orchestrator of one run.

Drives the control protocol over two transports and builds the run record
document that `bolis.record` writes. Thinkbook section 7 states the order:
the host sets the receiver first, so it listens on the new channel before the
first frame leaves the sender, and a settle time after the pass catches late
frames before the receiver reports.

The host sends `role` to the receiver before the sender, because the MAC
address of the receiver reaches the sender as `peer_mac`
(record docs/adr/2026-11-11-control-line-command-fields.md). That address
stays in memory. No message, log, or record of this module states it
(specification section 7).

A node that resets, or a pass that falls silent, invalidates the attempt, and
the host runs that pass once more (thinkbook section 11). A node that reset
refuses the next cell, go, or stats command, and the host reads that refusal as
the reset. After a silent pass, the host asks the sender for its counters to
separate a reset from silence. It sends both roles again before the next cell.
A rerun that ends in a reset leaves the pass invalid, and the run goes on
(record docs/adr/2026-12-26-the-reset-of-a-node-during-a-run.md). A rerun that
falls silent stops the run, and so does a command that draws no reply inside its
retry budget
(record docs/adr/2026-11-12-serial-transport-reply-timeouts.md). The host keeps
the record of every attempt that ended, and the attempts of the cell in which
the run stopped are part of it
(record docs/adr/2026-11-12-run-record-format.md).

The host checks each reply that it copies into the record when it reads the
reply: the cell reply of the receiver, the last go reply, and the stats reply
of each node. A reply that lacks a key, that holds a value which the schema
refuses, or whose RSSI does not agree with its count of received packets, stops
the run without a rerun, and the host keeps the cells that ran
(records docs/adr/2026-11-12-run-record-format.md and
docs/adr/2026-12-26-the-rssi-of-a-pass-without-packets.md).

An observer follows the run, such as the display of `bolis.console`. It sends
nothing to a node, so a run with an observer and a run without one send the
same commands. A failure inside the observer turns the observer off, and the
run goes on.
"""

import contextlib
import math
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final, Protocol

from bolis import BolisError
from bolis.protocol import BolisNodeError, Hello, Reply
from bolis.record import (
    configured,
    configured_list,
    declared,
    loss_quantity,
    measured,
    measured_list,
)
from bolis.sweep import CellPlan, payload_bytes_for_limit
from bolis.transport import BolisPassSilentError, Transport, read_frames_sent

# The pause between the reply that ends a pass and the stats command that
# follows it, in seconds. Thinkbook section 7 states that a settle time
# catches late frames before the receiver reports, and it states no value.
SETTLE_S: Final = 0.5  # [proposal]

# One attempt of a cell, and one rerun of an attempt that the run
# invalidated (thinkbook section 11).
CELL_ATTEMPTS: Final = 2

# The two nodes, as an error names them.
SENDER: Final = "sender"
RECEIVER: Final = "receiver"

# The code of a node that does not hold the state that a cell, go, or stats
# command needs. The host sends that state first, so only a reset removes it
# (record docs/adr/2026-12-26-the-reset-of-a-node-during-a-run.md).
STATE_LOST_CODE: Final = "ESP_ERR_INVALID_STATE"

# The two passes, in the order that a unicast run sends them (decision
# 2026-10-01-loss-metric-and-send-mode.md).
BROADCAST: Final = "broadcast"
UNICAST: Final = "unicast"

# The keys that the record copies from the cell reply of the receiver.
READ_BACK_KEYS: Final = ("channel", "payload_bytes", "power_set_value_read_back")

# The key that the record copies from the last go reply of a pass.
FRAMES_SENT: Final = "frames_sent"

# The bins of every histogram that a node reports (record
# docs/adr/2026-11-11-control-line-command-fields.md).
HISTOGRAM_BINS: Final = 16

# The counters that a sender states in its stats reply, and that the record
# holds under the same names.
SENDER_COUNTERS: Final = (
    "messages_sent",
    "packets_sent",
    "callback_ok",
    "callback_failed",
    "no_mem_events",
    "rejected_lines",
)

# The other keys of a sender stats reply. SEND_ERRORS holds one object per
# error code, and each object carries SEND_ERROR_CODE and SEND_ERROR_COUNT.
CALLBACK_HISTOGRAM: Final = "send_to_callback_us_histogram"
SEND_ERRORS: Final = "send_errors"
SEND_ERROR_CODE: Final = "err"
SEND_ERROR_COUNT: Final = "count"

# The counters that a receiver states in its stats reply. dropped_packets
# states the packets that the node itself did not process, which record
# docs/adr/2026-11-13-the-receiving-loop-of-a-pass.md separates from a frame
# that the link lost.
RECEIVER_COUNTERS: Final = (
    "packets_received",
    "duplicates",
    "foreign_packets",
    "messages_complete",
    "messages_incomplete",
    "corrupt_packets",
    "dropped_packets",
    "rejected_lines",
)

# The other counter that a receiver states in every stats reply.
LOSS_RUN_HISTOGRAM: Final = "loss_run_length_histogram"

# The counters of a receiver that hold a value rather than a count. A receiver
# states them only for a pass that received a packet.
RECEIVER_LEVELS: Final = ("rssi_min_dbm", "rssi_mean_dbm", "rssi_max_dbm")


class BolisRunError(BolisError):
    """Raised when a run cannot continue and the host keeps a partial record."""


class BolisNodeResetError(BolisError):
    """Raised when a node refuses a command because it lost its state.

    The pass is invalid, and the host runs it again once (thinkbook section
    11). A node that reset holds no role and no cell, so the host sends both
    again before that rerun.

    Attributes:
        node: The node that reset, sender or receiver.
        command: The command that the node refused.
    """

    def __init__(self, node: str, command: str) -> None:
        """Builds the error from the refusal that states the reset.

        Args:
            node: The node that reset, sender or receiver.
            command: The command that the node refused.
        """
        super().__init__(
            f"the {node} started again: it refused the {command!r} command with "
            f"{STATE_LOST_CODE}."
        )
        self.node = node
        self.command = command


@contextlib.contextmanager
def _reset_named(node: str, command: str) -> Iterator[None]:
    """Reads the refusal of one command as a reset of the node.

    Args:
        node: The node that takes the command, sender or receiver.
        command: The command, which is cell, go, or stats. No other command
            needs a state, so the code has this meaning on these three alone.

    Yields:
        Nothing. The body sends the command.

    Raises:
        BolisNodeResetError: The node does not hold the state that the command
            needs.
    """
    try:
        yield
    except BolisNodeError as refusal:
        if refusal.err != STATE_LOST_CODE:
            raise
        raise BolisNodeResetError(node, command) from refusal


class BolisCellStoppedError(BolisRunError):
    """Raised when a run stops inside a cell.

    Each attempt is one entry of the run record (record
    docs/adr/2026-11-12-run-record-format.md), so the error carries the
    attempts of the cell that ended before the run stopped.

    Attributes:
        entries: One entry per attempt that ended, in the order that the
            attempts ran. The list is empty when none ended.
    """

    def __init__(
        self,
        reason: str,
        entries: list[dict[str, Any]],
        *,
        action: str = "",
        detail: str = "",
    ) -> None:
        """Builds the error from what stopped the run.

        Args:
            reason: What stopped the run.
            entries: One entry per attempt of the cell that ended.
            action: What the user can do.
            detail: What the system or a node reported.
        """
        super().__init__(reason, action=action, detail=detail)
        self.entries = entries


class BolisCellInterruptedError(BolisCellStoppedError):
    """Raised when the user interrupts a run inside a cell.

    The attempt that ran has no entry, because it did not end.
    """


@dataclass(frozen=True)
class Bench:
    """What the user declared about the bench, and what Bolis set on it.

    Attributes:
        country_code: The country setting of the radio.
        power_save: The power-save mode that the component applied.
        declared_text: The five entries of the declared section of thinkbook
            section 9, by key. Bolis checks none of them.
    """

    country_code: str
    power_save: str
    declared_text: Mapping[str, str]


def pass_names(mode: str) -> tuple[str, ...]:
    """Returns the passes that each cell of a run holds.

    Args:
        mode: The run mode, broadcast or unicast.

    Returns:
        The passes, in the order that a cell runs them.
    """
    return (BROADCAST,) if mode == BROADCAST else (BROADCAST, UNICAST)


class RunObserver(Protocol):
    """What follows the progress of a run and changes nothing of it."""

    def cell_started(self, cell_id: int) -> None:
        """Reports that a cell starts, before its first command.

        Args:
            cell_id: The cell, 0 to 32767.
        """

    def pass_progress(self, cell_id: int, name: str, frames_sent: int | None) -> None:
        """Reports one reply of the sender during a pass, or at its end.

        Args:
            cell_id: The cell, 0 to 32767.
            name: The pass, broadcast or unicast.
            frames_sent: The frames that the sender counted so far, or None
                when the reply states no count.
        """

    def pass_retried(self, cell_id: int, name: str, error: BolisError) -> None:
        """Reports that a pass failed and that the host runs it again.

        Args:
            cell_id: The cell, 0 to 32767.
            name: The pass, broadcast or unicast.
            error: What invalidated the attempt.
        """

    def cell_finished(self, cell_id: int, entries: Sequence[Mapping[str, Any]]) -> None:
        """Reports the entries of a cell that ran every pass.

        A cell in which the run stops reports none, because the run states
        why it stopped.

        Args:
            cell_id: The cell, 0 to 32767.
            entries: One entry per attempt, as the run record holds them. The
                last entry of a pass is the attempt that stands.
        """

    def turn_off(self, error: Exception) -> None:
        """Ends the observation after an event raised. It never raises.

        Args:
            error: What the event raised.
        """


def _sleep(seconds: float) -> None:
    """Waits for the settle time of thinkbook section 7.

    Args:
        seconds: The time to wait.
    """
    # time.sleep loads here rather than at the top of the module, so a test
    # case replaces this one function and waits for nothing.
    import time  # noqa: PLC0415

    time.sleep(seconds)


class Orchestrator:
    """Runs one plan over a pair of nodes and builds its record."""

    def __init__(
        self,
        sender: Transport,
        receiver: Transport,
        sleep: Callable[[float], None] = _sleep,
        settle_s: float = SETTLE_S,
        observer: RunObserver | None = None,
    ) -> None:
        """Binds the orchestrator to one pair of nodes.

        Args:
            sender: The transport of the node that takes the sender role.
            receiver: The transport of the node that takes the receiver role.
            sleep: The waiter of the settle time, which takes seconds.
            settle_s: The settle time after a pass, in seconds.
            observer: What follows the progress of the run, or None.
        """
        self._sender = sender
        self._receiver = receiver
        self._sleep = sleep
        self._settle_s = settle_s
        self._observer = observer
        # A node that reset holds no role, so the host sends the run ID again.
        self._run_id: int | None = None
        # An attempt that failed raises the flag, and it can be the last one of
        # its pass, so the flag outlives the pass and the cell.
        self._must_send_roles = False

    def _notify(self, event: Callable[[RunObserver], None]) -> None:
        """Sends one event to the observer, and turns off one that fails.

        Args:
            event: The call that states the event.
        """
        observer = self._observer
        if observer is None:
            return
        try:
            event(observer)
        # A display is not worth a bench run, so any failure of it ends the
        # display alone. This is the one broad catch outside the CLI entry
        # point.
        except Exception as error:  # noqa: BLE001
            self._observer = None
            observer.turn_off(error)

    def assign_roles(self, run_id: int) -> None:
        """Gives each node its role and the run ID that it stamps on a frame.

        The receiver answers first, and its MAC address reaches the sender as
        `peer_mac`. That address stays in memory.

        Args:
            run_id: The run ID of this run, 0 to 4294967295.

        Raises:
            BolisRunError: A node stated no MAC address in its role reply.
        """
        self._run_id = run_id
        reply = self._receiver.command("role", {"role": "receiver", "run_id": run_id})
        peer_mac = reply.fields.get("mac")
        if not isinstance(peer_mac, str):
            raise BolisRunError("the receiver stated no MAC address in its role reply.")
        self._sender.command(
            "role", {"role": "sender", "run_id": run_id, "peer_mac": peer_mac}
        )
        self._must_send_roles = False

    def run_cell(
        self, cell_id: int, condition: Mapping[str, int], mode: str
    ) -> list[dict[str, Any]]:
        """Runs one cell and returns one entry per attempt of it.

        Args:
            cell_id: The cell, 0 to 32767.
            condition: The channel, the power set value, the payload size,
                and the frames of this cell.
            mode: The run mode, broadcast or unicast.

        Returns:
            One entry per attempt, in the order that the attempts ran. A pass
            that the host ran again holds the failed attempt first.

        Raises:
            BolisCellStoppedError: The run cannot continue. The error carries
                the entries of the attempts that ended.
            BolisCellInterruptedError: The user interrupted the cell. The error
                carries the entries of the attempts that ended.
        """
        self._notify(lambda observer: observer.cell_started(cell_id))
        entries: list[dict[str, Any]] = []
        try:
            for name in pass_names(mode):
                self._attempt_pass(cell_id, condition, name, entries)
            self._notify(lambda observer: observer.cell_finished(cell_id, entries))
        except BolisError as error:
            raise BolisCellStoppedError(
                error.message, entries, action=error.action, detail=error.detail
            ) from error
        except KeyboardInterrupt as error:
            raise BolisCellInterruptedError(
                "the user interrupted the run.", entries
            ) from error
        return entries

    def _attempt_pass(
        self,
        cell_id: int,
        condition: Mapping[str, int],
        name: str,
        entries: list[dict[str, Any]],
    ) -> None:
        """Runs one pass, and runs it again once when the run invalidates it.

        A rerun that ends in a reset leaves the pass invalid and raises
        nothing, because a refusal is a reply and the node can measure the next
        condition (record
        docs/adr/2026-12-26-the-reset-of-a-node-during-a-run.md).

        Args:
            cell_id: The cell, 0 to 32767.
            condition: The condition of this cell.
            name: The pass, broadcast or unicast.
            entries: The entries of this cell. Each attempt that ends adds one,
                so an attempt stays in the list when a later one raises.

        Raises:
            BolisPassSilentError: The rerun of the pass fell silent.
            BolisTimeoutError: A node answered neither a command nor its retry.
            BolisRunError: The cell, go, or stats reply of a node is faulty,
                and no rerun starts.
        """
        for attempt in range(CELL_ATTEMPTS):
            # Each attempt starts with no reply, so a rerun never states the
            # values of the attempt before it (record
            # docs/adr/2026-12-26-the-read-back-of-an-invalid-attempt.md).
            read_back: Mapping[str, Any] | None = None
            try:
                if self._must_send_roles:
                    self._assign_roles_again()
                # The receiver listens on the new channel before the first
                # frame leaves the sender (thinkbook section 7).
                with _reset_named(RECEIVER, "cell"):
                    reply = self._receiver.command(
                        "cell", _cell_fields(cell_id, condition, name)
                    ).fields
                # The check comes before the sender takes a command, so a
                # faulty reply costs no pass and reaches no entry.
                _check_cell_reply(reply)
                read_back = reply
                entries.append(self._one_pass(cell_id, condition, name, read_back))
                return
            except (BolisNodeResetError, BolisPassSilentError) as error:
                self._must_send_roles = True
                failure, stop = self._name_failure(cell_id, name, error)
                entries.append(
                    self._invalid_entry(
                        cell_id, condition, name, str(failure), read_back
                    )
                )
                if stop is not None:
                    raise stop from error
                if attempt + 1 < CELL_ATTEMPTS:
                    self._report_retry(cell_id, name, failure)
                elif isinstance(failure, BolisPassSilentError):
                    raise

    def _name_failure(
        self, cell_id: int, name: str, error: BolisError
    ) -> tuple[BolisError, BolisError | None]:
        """Separates a reset of the sender from silence after a failed attempt.

        Silence does not name its cause, so the host asks the sender for the
        counters of the pass. Any reply other than the refusal of a reset
        states silence, so the host does not check its counters.

        Args:
            cell_id: The cell, 0 to 32767.
            name: The pass, broadcast or unicast.
            error: What ended the attempt.

        Returns:
            What invalidated the attempt, and the error that stops the run, or
            None when the run can go on.
        """
        if not isinstance(error, BolisPassSilentError):
            return error, None
        try:
            with _reset_named(SENDER, "stats"):
                self._sender.command("stats", {"cell_id": cell_id, "pass": name})
        except BolisNodeResetError as reset:
            return reset, None
        except BolisNodeError:
            return error, None
        except BolisError as stop:
            # The sender is out of reach, so a rerun cannot start. The attempt
            # ended before this command, so its entry still stands.
            return error, stop
        return error, None

    def _assign_roles_again(self) -> None:
        """Gives each node the role of this run again, after a failed attempt.

        A node that reset holds no role, and it refuses a cell without one. The
        other node can have reset in the same pass, so both nodes take their
        roles. A node that kept its role takes the same role again.

        Raises:
            BolisRunError: The run assigned no role before its first cell.
        """
        if self._run_id is None:
            raise BolisRunError(
                "the host assigned no role before this cell, so it cannot run the "
                "cell again."
            )
        self.assign_roles(self._run_id)

    def _report_retry(self, cell_id: int, name: str, error: BolisError) -> None:
        """Tells the observer that a pass runs again.

        Args:
            cell_id: The cell, 0 to 32767.
            name: The pass, broadcast or unicast.
            error: What invalidated the attempt.
        """
        self._notify(lambda observer: observer.pass_retried(cell_id, name, error))

    def _report_progress(self, cell_id: int, name: str, reply: Reply) -> None:
        """Tells the observer how far a pass reached.

        Args:
            cell_id: The cell, 0 to 32767.
            name: The pass, broadcast or unicast.
            reply: One reply of the go command of this pass.
        """
        frames_sent = read_frames_sent(reply)
        self._notify(
            lambda observer: observer.pass_progress(cell_id, name, frames_sent)
        )

    def _one_pass(
        self,
        cell_id: int,
        condition: Mapping[str, int],
        name: str,
        read_back: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Runs the pass of an armed receiver, and reads both counter sets.

        Args:
            cell_id: The cell, 0 to 32767.
            condition: The condition of this cell.
            name: The pass, broadcast or unicast.
            read_back: The fields of the cell reply of the receiver.

        Returns:
            The entry of this pass.

        Raises:
            BolisNodeResetError: A node refused a command, because it reset.
            BolisPassSilentError: The sender stopped replying during the pass.
            BolisRunError: The last go reply, or the stats reply of a node, is
                faulty.
        """
        with _reset_named(SENDER, "cell"):
            self._sender.command("cell", _cell_fields(cell_id, condition, name))

        with _reset_named(SENDER, "go"):
            done = self._sender.run_pass(
                {"cell_id": cell_id, "pass": name, "frames": condition["frames"]},
                on_progress=lambda reply: self._report_progress(cell_id, name, reply),
            )
        _check_go_reply(done.fields)
        self._report_progress(cell_id, name, done)
        self._sleep(self._settle_s)

        query = {"cell_id": cell_id, "pass": name}
        with _reset_named(RECEIVER, "stats"):
            receiver_stats = self._receiver.command("stats", query).fields
        _check_receiver_stats(receiver_stats)
        with _reset_named(SENDER, "stats"):
            sender_stats = self._sender.command("stats", query).fields
        _check_sender_stats(sender_stats)

        return self._build_entry(
            cell_id,
            condition,
            name,
            read_back=read_back,
            done=done.fields,
            sender=sender_stats,
            receiver=receiver_stats,
        )

    def _invalid_entry(
        self,
        cell_id: int,
        condition: Mapping[str, int],
        name: str,
        reason: str,
        read_back: Mapping[str, Any] | None,
    ) -> dict[str, Any]:
        """Builds the entry of an attempt that the run invalidated.

        Such an attempt states no loss quantity and no counters. It states its
        read-back values only when the receiver reported them, because the
        host never fills that section from the condition (record
        docs/adr/2026-12-26-the-read-back-of-an-invalid-attempt.md).

        Args:
            cell_id: The cell, 0 to 32767.
            condition: The condition of this cell.
            name: The pass, broadcast or unicast.
            reason: What invalidated the attempt.
            read_back: The fields of the cell reply of the receiver, or None
                when the receiver reported no value in this attempt.

        Returns:
            The entry of the invalidated attempt.
        """
        entry: dict[str, Any] = {
            "cell_id": cell_id,
            "pass": name,
            "valid": False,
            "invalid_reason": reason,
            "condition": _condition_section(condition),
        }
        if read_back is not None:
            entry["read_back"] = _read_back_section(read_back)
        return entry

    # The seven arguments are the cell, its condition, its pass, and the
    # fields of the four replies that one pass produces. A type that bundled
    # the replies would name a bag that no other function takes.
    def _build_entry(  # noqa: PLR0913
        self,
        cell_id: int,
        condition: Mapping[str, int],
        name: str,
        *,
        read_back: Mapping[str, Any],
        done: Mapping[str, Any],
        sender: Mapping[str, Any],
        receiver: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Builds the entry of a pass that ran to its end.

        Args:
            cell_id: The cell, 0 to 32767.
            condition: The condition that the host asked for.
            name: The pass, broadcast or unicast.
            read_back: The fields of the cell reply of the receiver.
            done: The fields of the go reply that stated done.
            sender: The fields of the stats reply of the sender.
            receiver: The fields of the stats reply of the receiver.

        Returns:
            The entry of this pass.
        """
        entry: dict[str, Any] = {
            "cell_id": cell_id,
            "pass": name,
            "valid": True,
            "condition": _condition_section(condition),
            "read_back": _read_back_section(read_back),
            "sender": _sender_section(sender, done),
            "receiver": _receiver_section(receiver),
        }

        quantities = _loss_sections(name, sender, receiver)
        if quantities is None:
            return self._invalid_entry(
                cell_id,
                condition,
                name,
                "the receiver counted more packets than the sender sent.",
                read_back,
            )
        entry.update(quantities)
        return entry


def _cell_fields(
    cell_id: int, condition: Mapping[str, int], name: str
) -> dict[str, Any]:
    """Builds the fields of the cell command, which both nodes take.

    The command carries the pass and the frame budget, so a receiver arms
    before the first frame and closes the pass after it (record
    docs/adr/2026-11-16-the-arm-and-finish-of-a-receiver-pass.md). The frame
    budget here and the one on the go command state one value.

    Args:
        cell_id: The cell, 0 to 32767.
        condition: The condition of this cell.
        name: The pass, broadcast or unicast.

    Returns:
        The fields of the cell command.
    """
    return {
        "cell_id": cell_id,
        "channel": condition["channel"],
        "power_set_value": condition["power_set_value"],
        "payload_bytes": condition["payload_bytes"],
        "pass": name,
        "frames": condition["frames"],
    }


def _condition_section(condition: Mapping[str, int]) -> dict[str, Any]:
    """Labels the condition that the host asked for.

    Args:
        condition: The channel, the power set value, the payload size, and
            the frames of one cell.

    Returns:
        The condition section of a cell entry.
    """
    return {
        "channel": configured(condition["channel"]),
        "power_set_value": configured(condition["power_set_value"]),
        "payload_bytes": configured(condition["payload_bytes"]),
        "frames": configured(condition["frames"]),
    }


def _read_back_section(reply: Mapping[str, Any]) -> dict[str, Any]:
    """Labels the values that the receiver reported in its cell reply.

    Args:
        reply: The fields of the cell reply of the receiver, which
            `_check_cell_reply` accepted.

    Returns:
        The read-back section of a cell entry.
    """
    return {name: measured(reply[name]) for name in READ_BACK_KEYS}


def _is_count(value: object) -> bool:
    """Returns whether a value is a counter of a node.

    Python counts a boolean as an integer, and a counter is not one. A number
    with a decimal point is no counter either, because a node writes none.

    Args:
        value: The value under one key of a reply.

    Returns:
        True for a whole number of 0 or more.
    """
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_level(value: object) -> bool:
    """Returns whether a value is an RSSI of a node.

    The JSON reader of Python accepts NaN and an infinite number. JSON holds
    neither of them, so a record that states one is a file that another reader
    refuses.

    Args:
        value: The value under one key of a reply.

    Returns:
        True for a finite number of either sign.
    """
    if isinstance(value, float):
        return math.isfinite(value)
    return isinstance(value, int) and not isinstance(value, bool)


def _is_histogram(value: object) -> bool:
    """Returns whether a value is a histogram of a node.

    Args:
        value: The value under one key of a reply.

    Returns:
        True for a list that holds one counter per bin.
    """
    return (
        isinstance(value, list)
        and len(value) == HISTOGRAM_BINS
        and all(_is_count(count) for count in value)
    )


def _is_object_list(value: object) -> bool:
    """Returns whether a value is a list that holds objects alone.

    Args:
        value: The value under one key of a reply.

    Returns:
        True for a list of objects, and for an empty list.
    """
    return isinstance(value, list) and all(isinstance(entry, dict) for entry in value)


def _is_text(value: object) -> bool:
    """Returns whether a value is a text.

    Args:
        value: The value under one key of a reply.

    Returns:
        True for a text, and for an empty one.
    """
    return isinstance(value, str)


@dataclass(frozen=True)
class _ValueRule:
    """What the record accepts under one kind of key.

    Attributes:
        accepts: Returns whether a value meets the rule.
        description: What a value that meets the rule is, for the error.
    """

    accepts: Callable[[object], bool]
    description: str


# The rules that schema/run-record.schema.json states for the values that a
# node reports. The tests compare the two for every key that the host copies.
_COUNT: Final = _ValueRule(_is_count, "a whole number of 0 or more")
_LEVEL: Final = _ValueRule(_is_level, "a finite number")
_HISTOGRAM: Final = _ValueRule(_is_histogram, f"a list of {HISTOGRAM_BINS} counters")
_OBJECT_LIST: Final = _ValueRule(_is_object_list, "a list of objects")
_TEXT: Final = _ValueRule(_is_text, "a text")


def _require(
    source: str, holder: Mapping[str, Any], names: Sequence[str], rule: _ValueRule
) -> None:
    """Checks that a reply states every key of a list, with a value of one kind.

    The error does not quote the value. The record keeps the reason of a run
    that stopped, and a damaged line can hold any text.

    Args:
        source: The reply and the node that sent it.
        holder: The fields of the reply, or one object inside the reply.
        names: The keys that the holder states.
        rule: The rule that each value meets.

    Raises:
        BolisRunError: A key is absent, or its value does not meet the rule.
            The error names the reply, the node, and the key.
    """
    for name in names:
        if name not in holder:
            raise BolisRunError(f"{source} states no {name!r}.")
        if not rule.accepts(holder[name]):
            raise BolisRunError(
                f"{source} states {name!r} with a value that is not {rule.description}."
            )


def _check_cell_reply(reply: Mapping[str, Any]) -> None:
    """Checks the cell reply of the receiver before the pass starts.

    The record reads no value from the cell reply of the sender, so the host
    checks the reply of the receiver alone.

    Args:
        reply: The fields of the cell reply of the receiver.

    Raises:
        BolisRunError: The reply lacks a read-back value, or it states one that
            the record refuses.
    """
    _require("the cell reply of the receiver", reply, READ_BACK_KEYS, _COUNT)


def _check_go_reply(done: Mapping[str, Any]) -> None:
    """Checks the last go reply of a pass before the host reads the counters.

    Args:
        done: The fields of the go reply that stated done.

    Raises:
        BolisRunError: The reply lacks its frame count, or it states one that
            the record refuses.
    """
    _require("the last go reply of the sender", done, (FRAMES_SENT,), _COUNT)


def _check_sender_stats(stats: Mapping[str, Any]) -> None:
    """Checks the stats reply of a sender before its pass enters the record.

    Args:
        stats: The fields of the stats reply of the sender.

    Raises:
        BolisRunError: The reply lacks a counter, or it states one that the
            record refuses.
    """
    source = "the stats reply of the sender"
    _require(source, stats, SENDER_COUNTERS, _COUNT)
    _require(source, stats, (CALLBACK_HISTOGRAM,), _HISTOGRAM)
    _require(source, stats, (SEND_ERRORS,), _OBJECT_LIST)
    for entry in stats[SEND_ERRORS]:
        _require(source, entry, (SEND_ERROR_CODE,), _TEXT)
        _require(source, entry, (SEND_ERROR_COUNT,), _COUNT)


def _check_receiver_stats(stats: Mapping[str, Any]) -> None:
    """Checks the stats reply of a receiver before its pass enters the record.

    A receiver states its RSSI if it received a packet, and it states none if
    it received no packet (record
    docs/adr/2026-12-26-the-rssi-of-a-pass-without-packets.md).

    Args:
        stats: The fields of the stats reply of the receiver.

    Raises:
        BolisRunError: The reply lacks a counter, it states one that the record
            refuses, or it states an RSSI for a pass that received no packet.
    """
    source = "the stats reply of the receiver"
    _require(source, stats, RECEIVER_COUNTERS, _COUNT)
    _require(source, stats, (LOSS_RUN_HISTOGRAM,), _HISTOGRAM)
    if stats["packets_received"] > 0:
        _require(source, stats, RECEIVER_LEVELS, _LEVEL)
        return
    for name in RECEIVER_LEVELS:
        if name in stats:
            raise BolisRunError(
                f"{source} states {name!r} for a pass that received 0 packets."
            )


def _sender_section(
    stats: Mapping[str, Any], done: Mapping[str, Any]
) -> dict[str, Any]:
    """Labels the counters of a sender.

    The frame count comes from the go reply rather than the stats reply,
    because the sender states it when the pass ends.

    Args:
        stats: The fields of the stats reply of the sender, which
            `_check_sender_stats` accepted.
        done: The fields of the go reply that stated done, which
            `_check_go_reply` accepted.

    Returns:
        The sender section of a cell entry.
    """
    section: dict[str, Any] = {name: measured(stats[name]) for name in SENDER_COUNTERS}
    section[FRAMES_SENT] = measured(done[FRAMES_SENT])
    section[CALLBACK_HISTOGRAM] = measured_list(list(stats[CALLBACK_HISTOGRAM]))
    section[SEND_ERRORS] = [
        {
            SEND_ERROR_CODE: entry[SEND_ERROR_CODE],
            SEND_ERROR_COUNT: measured(entry[SEND_ERROR_COUNT]),
        }
        for entry in stats[SEND_ERRORS]
    ]
    return section


def _receiver_section(stats: Mapping[str, Any]) -> dict[str, Any]:
    """Labels the counters of a receiver.

    Args:
        stats: The fields of the stats reply of the receiver, which
            `_check_receiver_stats` accepted.

    Returns:
        The receiver section of a cell entry. It holds no RSSI for a pass that
        received no packet.
    """
    section: dict[str, Any] = {
        name: measured(stats[name]) for name in RECEIVER_COUNTERS
    }
    section.update(
        {name: measured(stats[name]) for name in RECEIVER_LEVELS if name in stats}
    )
    section[LOSS_RUN_HISTOGRAM] = measured_list(list(stats[LOSS_RUN_HISTOGRAM]))
    return section


def _loss_sections(
    name: str, sender: Mapping[str, Any], receiver: Mapping[str, Any]
) -> dict[str, Any] | None:
    """Computes the loss quantities of one pass.

    A quantity whose denominator is zero is absent, because no share exists.

    Args:
        name: The pass, broadcast or unicast.
        sender: The fields of the stats reply of the sender, which
            `_check_sender_stats` accepted.
        receiver: The fields of the stats reply of the receiver, which
            `_check_receiver_stats` accepted.

    Returns:
        The loss quantities of this pass, or None when the counters disagree.
    """
    packets_sent: int = sender["packets_sent"]
    packets_received: int = receiver["packets_received"]
    messages_sent: int = sender["messages_sent"]
    messages_complete: int = receiver["messages_complete"]

    if packets_received > packets_sent or messages_complete > messages_sent:
        return None

    sections: dict[str, Any] = {}
    if packets_sent > 0:
        if name == BROADCAST:
            sections["first_attempt_loss"] = loss_quantity(
                packets_sent - packets_received, packets_sent
            )
        else:
            sections["post_retry_loss"] = loss_quantity(
                sender["callback_failed"], packets_sent
            )
    if messages_sent > 0:
        sections["message_loss"] = loss_quantity(
            messages_sent - messages_complete, messages_sent
        )
    return sections


def build_setup(plan: CellPlan, bench: Bench, bluetooth: str) -> dict[str, Any]:
    """Builds the setup section of a run record.

    Args:
        plan: The plan that the run followed.
        bench: What the user declared and what Bolis set.
        bluetooth: The state of the Bluetooth controller that a node reported.

    Returns:
        The setup section.
    """
    return {
        "country_code": bench.country_code,
        "phy_rate_mbps": configured(1),
        "power_save": bench.power_save,
        "bluetooth_controller": bluetooth,
        "payload_list_bytes": configured_list(
            list(payload_bytes_for_limit(plan.payload_limit_bytes))
        ),
        "baseline_source": "fallback" if plan.is_fallback_baseline else "user",
        "baseline": {
            "channel": configured(plan.baseline.channel),
            "power_set_value": configured(plan.baseline.power_set_value),
            "payload_bytes": configured(plan.baseline.payload_bytes),
        },
    }


def build_declared(bench: Bench) -> dict[str, Any]:
    """Builds the declared section of a run record.

    Args:
        bench: What the user declared about the bench.

    Returns:
        The declared section, with the empty text for an entry that the user
        left out.
    """
    keys = ("distance", "orientation", "antenna", "enclosure", "surroundings")
    return {key: declared(bench.declared_text.get(key, "")) for key in keys}


def build_firmware(hello: Hello) -> dict[str, Any]:
    """Builds the firmware section of a run record.

    Args:
        hello: The condition that a node stated. Both nodes report the same
            firmware, which the host checks before the first cell.

    Returns:
        The firmware section.
    """
    return {
        "firmware_path": hello.firmware_path,
        "elf_sha256": hello.elf_sha256,
        "idf_version": hello.idf_version,
        "espnow_version": measured(hello.espnow_version),
        "payload_limit_bytes": measured(hello.payload_limit_bytes),
    }


def build_nodes(sender: Hello, receiver: Hello) -> list[dict[str, Any]]:
    """Builds the nodes section of a run record.

    The section states no MAC address (specification section 7).

    Args:
        sender: The condition that the sender stated.
        receiver: The condition that the receiver stated.

    Returns:
        One entry per node.
    """
    return [
        {
            "role": "sender",
            "chip": sender.chip,
            "chip_revision": measured(sender.chip_revision),
        },
        {
            "role": "receiver",
            "chip": receiver.chip,
            "chip_revision": measured(receiver.chip_revision),
        },
    ]


# The eight arguments are the eight values that the run section states. A
# type that bundled them would restate the section that this function builds.
def build_run(  # noqa: PLR0913
    run_id: int,
    *,
    started_at: str,
    ended_at: str,
    bolis_version: str,
    mode: str,
    plan_name: str,
    seed: int,
    stopped_reason: str | None = None,
    pair_run_id: int | None = None,
) -> dict[str, Any]:
    """Builds the run section of a run record.

    Args:
        run_id: The run ID of this run.
        started_at: The start, in RFC 3339 form with a Z suffix.
        ended_at: The end, in RFC 3339 form with a Z suffix.
        bolis_version: The version of the host package.
        mode: The run mode, broadcast or unicast.
        plan_name: The plan, default or grid.
        seed: The shuffle seed of this run.
        stopped_reason: Why the run stopped early, or None when it completed.
        pair_run_id: The run ID of the other run of the verification pair, or
            None when this run belongs to no pair. Both records of a pair
            carry the link (record
            docs/adr/2026-12-04-the-stated-run-id-and-the-pair-link.md).

    Returns:
        The run section.
    """
    section: dict[str, Any] = {
        "run_id": run_id,
        "started_at": started_at,
        "ended_at": ended_at,
        "bolis_version": bolis_version,
        "mode": mode,
        "plan": plan_name,
        "seed": configured(seed),
        "verification_pair_run_id": pair_run_id,
        "status": "complete" if stopped_reason is None else "stopped",
    }
    if stopped_reason is not None:
        section["stopped_reason"] = stopped_reason
    return section


def build_cells(entries: Sequence[Sequence[Mapping[str, Any]]]) -> list[Any]:
    """Flattens the entries of every cell into the cells section.

    Args:
        entries: One list of attempt entries per cell, in run order.

    Returns:
        Every entry, in the order that the attempts ran.
    """
    return [entry for cell in entries for entry in cell]
