"""The control line transport of the host.

Owns the serial port of one node, writes a command line, and reads the reply
lines of that command. The codec in `bolis.protocol` holds text only and reads
no clock, so this module holds the port, the clock, and the reply timeout
(record 2026-11-12-serial-transport-reply-timeouts.md).

A node writes its application log to the same serial line as the control
plane, so the reader discards every line that the control prefix does not
start (thinkbook section 7).

Two timeouts apply. Every command other than `go` carries the short timeout,
and the host retries such a command once, with the next sequence number. `go`
carries a liveness timeout that restarts on every reply of its pass, so it
measures silence rather than the duration of a pass. The host never retries
`go`, because a retry sends the frames of a pass into a cell whose counters
already moved.
"""

import contextlib
import errno
import re
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any, Final, Protocol

import serial  # type: ignore[import-untyped]
from serial.tools import list_ports  # type: ignore[import-untyped]

from bolis import BolisError
from bolis.protocol import (
    BolisProtocolError,
    Reply,
    decode_reply,
    encode_command,
    is_control_line,
    raise_for_reply,
)

# The rate of the ESP-IDF console, in bits per second. The bench example does
# not override the default, so a node and the host agree on this value.
BAUD: Final = 115200

# The reply timeout of every command other than go, in seconds.
SHORT_TIMEOUT_S: Final = 2.0

# The liveness timeout of a go command, in seconds. It restarts on every reply
# of the pass, so it measures silence and not the length of a pass.
GO_LIVENESS_TIMEOUT_S: Final = 3.0

# One first attempt and one retry. The host cannot separate a lost line from a
# line that a node rejected, and an identical retry reproduces a rejection.
ATTEMPTS: Final = 2

# The command that reports its progress while it runs.
GO_COMMAND: Final = "go"

# The key of a go reply that states whether the pass ended.
_DONE_KEY: Final = "done"

# The reply that a node writes when it starts, without a command.
_BANNER_REPLY: Final = "hello"

_LINE_ENDING: Final = "\n"
_LINE_ENDING_BYTES: Final = b"\n"

# A reader of a monotonic clock, in seconds. The transport takes one so a test
# case drives every timeout with no wall clock.
Clock = Callable[[], float]

# A handler that one progress reply of a pass reaches.
ProgressHandler = Callable[[Reply], None]


class BolisTimeoutError(BolisError):
    """Raised when a command draws no reply inside its retry budget.

    The run stops and the host keeps the partial record (thinkbook section
    11).

    Attributes:
        command: The command name that drew no reply.
        seq: The sequence number of the last attempt.
        timeout_s: The reply timeout of one attempt, in seconds.
        attempts: The number of attempts that drew no reply.
    """

    def __init__(self, command: str, seq: int, timeout_s: float, attempts: int) -> None:
        """Builds the error from the command that drew no reply.

        Args:
            command: The command name that drew no reply.
            seq: The sequence number of the last attempt.
            timeout_s: The reply timeout of one attempt, in seconds.
            attempts: The number of attempts that drew no reply.
        """
        super().__init__(
            f"the node answered no {command!r} in {attempts} attempts, "
            f"each of {timeout_s} s."
        )
        self.command = command
        self.seq = seq
        self.timeout_s = timeout_s
        self.attempts = attempts


class BolisNodeResetError(BolisError):
    """Raised when a node states that it started while a command is outstanding.

    The cell is invalid, and the host runs it again once (thinkbook section
    11). A node that reset holds no role and no cell, so the host applies both
    again before that rerun.

    Attributes:
        seq: The sequence number of the outstanding command.
    """

    def __init__(self, seq: int) -> None:
        """Builds the error from the command that the reset interrupted.

        Args:
            seq: The sequence number of the outstanding command.
        """
        super().__init__(
            f"the node started again while the command with sequence number "
            f"{seq} was outstanding."
        )
        self.seq = seq


class BolisPassSilentError(BolisError):
    """Raised when a pass stops reporting before it states that it is done.

    The cell is invalid, and the host runs it again once. The host does not
    retry the `go` command, because a retry sends the frames of the pass into
    a cell whose counters already moved.

    Attributes:
        seq: The sequence number of the go command.
        timeout_s: The liveness timeout, in seconds.
        frames_sent: The frames that the last progress reply stated, or None
            when no progress reply arrived.
    """

    def __init__(self, seq: int, timeout_s: float, frames_sent: int | None) -> None:
        """Builds the error from the pass that fell silent.

        Args:
            seq: The sequence number of the go command.
            timeout_s: The liveness timeout, in seconds.
            frames_sent: The frames that the last progress reply stated, or
                None when no progress reply arrived.
        """
        if frames_sent is None:
            reached = "no progress reply"
        else:
            reached = f"{frames_sent} frames"
        super().__init__(
            f"the pass with sequence number {seq} wrote nothing for "
            f"{timeout_s} s, after {reached}."
        )
        self.seq = seq
        self.timeout_s = timeout_s
        self.frames_sent = frames_sent


class BolisPortError(BolisError):
    """Raised when the host cannot open the serial port of a node.

    Attributes:
        port: The serial port that did not open.
    """

    def __init__(self, port: str, reason: str, *, is_denied: bool = False) -> None:
        """Builds the error from the port that did not open.

        Args:
            port: The serial port that did not open.
            reason: The reason that the serial library reported.
            is_denied: Whether the system refuses the port to this user.
        """
        super().__init__(
            f"the host did not open the port {port}.",
            action=(
                "Add your user to the group that owns the port, which is often "
                "dialout, and log in again."
                if is_denied
                else "Check the name of the port and the USB cable of the board. "
                "Close every other program that uses the port."
            ),
            detail=f"The system reported: {reason}",
        )
        self.port = port


class BolisPortLostError(BolisError):
    """Raised when an open serial port stops working.

    A board that loses its USB cable raises it. The message names no port,
    because a run record can hold the message, and the name of a native USB
    port can hold a MAC address on some systems.

    Attributes:
        port: The serial port that stopped working.
    """

    def __init__(self, port: str, reason: str) -> None:
        """Builds the message from the port and the reason.

        Args:
            port: The serial port that stopped working.
            reason: The reason that the serial library reported.
        """
        super().__init__(
            "the host lost the serial port of a board.",
            action=(
                f"Check the USB cable of the board on {port}, and run the command "
                "again."
            ),
            detail=f"The system reported: {reason}",
        )
        self.port = port


@dataclass(frozen=True)
class UsbPort:
    """One USB serial port of this machine.

    The type holds no serial number, because the serial number of a native USB
    port can hold a MAC address (specification section 7).

    Attributes:
        device: The name that opens the port, such as /dev/ttyUSB0.
        description: What the device calls itself.
    """

    device: str
    description: str


def list_usb_ports() -> list[UsbPort]:
    """Finds the USB serial ports of this machine, and opens none of them.

    A port without a USB identity is no board that a cable connects, such as
    the fixed serial ports of a PC, so the list leaves it out.

    Returns:
        The ports, in the natural order of their names.
    """
    ports = [
        UsbPort(device=str(port.device), description=str(port.description))
        for port in list_ports.comports()
        if port.vid is not None
    ]
    return sorted(
        ports,
        # A number inside a name sorts by its value, so ttyUSB2 comes before
        # ttyUSB10.
        key=lambda port: [
            (int(part), "") if part.isdecimal() else (-1, part)
            for part in re.split(r"(\d+)", port.device)
        ],
    )


class Port(Protocol):
    """The line reader and writer that the transport drives.

    The transport states this interface so a test case drives it with no
    serial port and with no node.
    """

    def read_line(self, timeout_s: float) -> str:
        """Returns one line, or the empty text when the timeout passes."""
        ...

    def write(self, text: str) -> None:
        """Writes one encoded line, which already carries its line ending."""
        ...

    def close(self) -> None:
        """Releases the port."""
        ...


class RawSerial(Protocol):
    """The pyserial entry points that `SerialPort` calls.

    `SerialPort` states this interface so a test case exercises the line
    buffering with no serial port.
    """

    timeout: float | None

    def read_until(self, expected: bytes) -> bytes:
        """Reads until the expected bytes arrive or the timeout passes."""
        ...

    def write(self, data: bytes) -> int:
        """Writes the bytes and returns the count that it wrote."""
        ...

    def flush(self) -> None:
        """Waits until every written byte leaves the buffer."""
        ...

    def close(self) -> None:
        """Releases the port."""
        ...


class SerialPort:
    """Reads and writes whole lines on one serial port.

    A read returns one line at a time. The reader holds the bytes that follow
    a line ending, so a chunk that carries part of the next line stays for the
    next read rather than reaching a caller in pieces.
    """

    def __init__(
        self, raw: RawSerial, clock: Clock = time.monotonic, *, name: str = "this port"
    ) -> None:
        """Wraps one open serial port.

        Args:
            raw: The open port.
            clock: A reader of a monotonic clock, in seconds.
            name: The name of the port, for an error.
        """
        self._raw = raw
        self._name = name
        self._clock = clock
        self._buffer = ""

    def read_line(self, timeout_s: float) -> str:
        """Returns one line, with its line ending.

        Args:
            timeout_s: The time to wait for a complete line, in seconds.

        Returns:
            One line with its line ending, or the empty text when the timeout
            passes before a line ending arrives.

        Raises:
            BolisPortLostError: The port stopped working.
        """
        deadline = self._clock() + timeout_s
        while True:
            line = self._take_line()
            if line:
                return line
            remaining = deadline - self._clock()
            if remaining <= 0.0:
                return ""
            self._raw.timeout = remaining
            with self._lost_port():
                chunk = self._raw.read_until(_LINE_ENDING_BYTES)
            if chunk:
                self._buffer += chunk.decode("ascii", errors="replace")

    def write(self, text: str) -> None:
        """Writes one encoded line.

        `encode_command` returns a line that carries its line ending, so this
        method writes the text as it stands.

        Args:
            text: The line to write.

        Raises:
            BolisPortLostError: The port stopped working.
        """
        with self._lost_port():
            self._raw.write(text.encode("ascii"))
            self._raw.flush()

    def close(self) -> None:
        """Releases the port."""
        self._raw.close()

    @contextlib.contextmanager
    def _lost_port(self) -> Iterator[None]:
        """Raises a failure of the port as an error that a run can stop on."""
        try:
            yield
        except OSError as error:
            # The errors of pyserial derive from OSError.
            raise BolisPortLostError(self._name, str(error)) from error

    def _take_line(self) -> str:
        """Removes the first complete line from the buffer and returns it.

        Returns:
            One line with its line ending, or the empty text when the buffer
            holds no line ending.
        """
        index = self._buffer.find(_LINE_ENDING)
        if index < 0:
            return ""
        line = self._buffer[: index + 1]
        self._buffer = self._buffer[index + 1 :]
        return line


def open_serial_port(port: str, baud: int = BAUD) -> SerialPort:
    """Opens one local serial port at the console rate.

    The port carries eight data bits, no parity, one stop bit, and no flow
    control.

    Args:
        port: The serial port of the node, such as /dev/ttyUSB0.
        baud: The rate, in bits per second.

    Returns:
        The open port.

    Raises:
        BolisError: The port names a network address rather than a local
            device.
        BolisPortError: The port did not open.
    """
    # bolis.flasher imports esptool, which costs more to import than the rest
    # of the package. The check loads here, so a caller that holds a port
    # already pays nothing for it.
    from bolis.flasher import validate_local_port  # noqa: PLC0415

    validate_local_port(port)
    try:
        raw = serial.Serial(
            port=port,
            baudrate=baud,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            xonxoff=False,
            rtscts=False,
            dsrdtr=False,
            timeout=0.0,
        )
    except serial.SerialException as error:
        raise BolisPortError(
            port, str(error), is_denied=error.errno == errno.EACCES
        ) from error
    return SerialPort(raw, name=port)


class Transport:
    """Sends one command to a node and reads the replies of that command.

    One transport owns one port, so a pair of nodes takes two of them. The
    transport raises its sequence number for each command, and it discards
    every reply whose sequence number does not match the outstanding command,
    so a late reply to an earlier attempt changes no state.
    """

    def __init__(
        self,
        port: Port,
        clock: Clock = time.monotonic,
        short_timeout_s: float = SHORT_TIMEOUT_S,
        liveness_timeout_s: float = GO_LIVENESS_TIMEOUT_S,
    ) -> None:
        """Binds the transport to one open port.

        Args:
            port: The line reader and writer of one node.
            clock: A reader of a monotonic clock, in seconds.
            short_timeout_s: The reply timeout of every command other than go,
                in seconds.
            liveness_timeout_s: The timeout between two replies of a pass, in
                seconds.
        """
        self._port = port
        self._clock = clock
        self._short_timeout_s = short_timeout_s
        self._liveness_timeout_s = liveness_timeout_s
        self._next_seq_value = 0
        self._highest_seq = -1
        self._is_pass_open = False

    def command(self, name: str, fields: Mapping[str, Any] | None = None) -> Reply:
        """Sends one command and returns the reply that the node wrote.

        The host retries the command once when the first attempt draws no
        reply. The retry carries the next sequence number, so a late reply to
        the first attempt stays separable from the reply to the retry.

        Args:
            name: The command name, which is any command other than go.
            fields: The arguments of the command, by key, or None for a
                command that takes none.

        Returns:
            The reply of the node.

        Raises:
            ValueError: The name is the pass command, which `run_pass` sends.
            BolisTimeoutError: Neither attempt drew a reply.
            BolisNodeResetError: The node started again while the command was
                outstanding.
            BolisNodeError: The node answered with ok set to false.
            BolisProtocolError: A line did not meet the wire contract.
        """
        if name == GO_COMMAND:
            raise ValueError(f"{name!r} reports its progress, so run_pass sends it.")
        reply, _line = self._command_with_line(name, fields)
        return reply

    def hello_line(self) -> str:
        """Sends one hello command and returns the line that the node wrote.

        The flasher reads the line rather than the decoded reply, because it
        proves what runs on a node by the `elf_sha256` that the line states.

        Returns:
            The reply line, with its prefix and its line ending.

        Raises:
            BolisTimeoutError: Neither attempt drew a reply.
            BolisNodeResetError: The node started again while the command was
                outstanding.
            BolisNodeError: The node answered with ok set to false.
            BolisProtocolError: A line did not meet the wire contract.
        """
        _reply, line = self._command_with_line(_BANNER_REPLY, None)
        return line

    def _command_with_line(
        self, name: str, fields: Mapping[str, Any] | None
    ) -> tuple[Reply, str]:
        """Sends one command and returns its reply beside the line that carried it.

        Args:
            name: The command name.
            fields: The arguments of the command, by key, or None.

        Returns:
            The reply of the node and the line that the node wrote.

        Raises:
            BolisTimeoutError: Neither attempt drew a reply.
        """
        seq = 0
        for _attempt in range(ATTEMPTS):
            seq = self._send(name, fields)
            found = self._read_reply(seq, self._short_timeout_s)
            if found is not None:
                reply, line = found
                return raise_for_reply(reply), line
        raise BolisTimeoutError(name, seq, self._short_timeout_s, ATTEMPTS)

    def run_pass(
        self,
        fields: Mapping[str, Any],
        on_progress: ProgressHandler | None = None,
    ) -> Reply:
        """Sends one go command and reads the replies until the pass ends.

        A sender writes a reply during the pass, carrying `done` set to false,
        and one reply at the end, carrying `done` set to true. The liveness
        timeout restarts on every reply of the pass.

        Args:
            fields: The arguments of the go command, by key.
            on_progress: A handler that each progress reply reaches, or None.

        Returns:
            The reply that carries `done` set to true.

        Raises:
            BolisPassSilentError: The pass wrote nothing for the liveness
                timeout, before it stated that it was done.
            BolisNodeResetError: The node started again during the pass.
            BolisNodeError: The node answered with ok set to false.
            BolisProtocolError: A line did not meet the wire contract, or a
                reply stated a `done` value that is not a boolean.
        """
        # An interruption can leave this method at any line, so the flag rises
        # before the command leaves the host.
        self._is_pass_open = True
        seq = self._send(GO_COMMAND, fields)
        try:
            reply = self._follow_pass(seq, on_progress)
        except BolisError:
            self._is_pass_open = False
            raise
        self._is_pass_open = False
        return reply

    def _follow_pass(self, seq: int, on_progress: ProgressHandler | None) -> Reply:
        """Reads the replies of one pass until the reply that ends it.

        Args:
            seq: The sequence number of the go command.
            on_progress: A handler that each progress reply reaches, or None.

        Returns:
            The reply that carries `done` set to true.
        """
        frames_sent: int | None = None

        while True:
            found = self._read_reply(seq, self._liveness_timeout_s)
            if found is None:
                raise BolisPassSilentError(seq, self._liveness_timeout_s, frames_sent)
            reply, _line = found
            raise_for_reply(reply)
            if _pass_is_done(reply):
                return reply
            frames_sent = read_frames_sent(reply)
            if on_progress is not None:
                on_progress(reply)

    @property
    def is_pass_open(self) -> bool:
        """Returns whether an interruption left a pass that the node still runs."""
        return self._is_pass_open

    def wait_for_pass_end(self) -> None:
        """Waits until the node ends a pass that the host stopped following.

        A sender answers no other command during a pass, so a run that starts
        earlier finds a node that does not reply. A pass that falls silent, a
        node that started again, and a line that does not meet the contract
        each end the wait as well, because no result depends on this pass.
        """
        if not self._is_pass_open:
            return
        # The go command is the last one that this transport sent.
        with contextlib.suppress(BolisError):
            self._follow_pass(self._highest_seq, None)
        self._is_pass_open = False

    def close(self) -> None:
        """Releases the port of this transport."""
        self._port.close()

    def _send(self, name: str, fields: Mapping[str, Any] | None) -> int:
        """Writes one command and returns the sequence number it carried.

        Args:
            name: The command name.
            fields: The arguments of the command, by key, or None.

        Returns:
            The sequence number of the command.
        """
        seq = self._next_seq()
        self._port.write(encode_command(name, seq, fields))
        return seq

    def _next_seq(self) -> int:
        """Returns the next sequence number and records that the host sent it.

        Returns:
            The sequence number, which rises by one for each command.
        """
        seq = self._next_seq_value
        self._next_seq_value += 1
        self._highest_seq = seq
        return seq

    def _read_reply(self, seq: int, timeout_s: float) -> tuple[Reply, str] | None:
        """Reads until the reply of one command arrives or the timeout passes.

        The reader discards a line that carries no control prefix, because the
        application log shares the serial line. It discards a reply whose
        sequence number does not match the outstanding command, because such a
        reply answers an earlier attempt.

        Args:
            seq: The sequence number of the outstanding command.
            timeout_s: The time to wait, in seconds.

        Returns:
            The reply of the command beside the line that carried it, or None
            when the timeout passes. The flasher reads the line, so the reader
            returns it rather than building it again.

        Raises:
            BolisNodeResetError: A node wrote a hello reply that the host did
                not ask for.
            BolisProtocolError: A control line did not meet the wire contract.
        """
        deadline = self._clock() + timeout_s
        while True:
            remaining = deadline - self._clock()
            if remaining <= 0.0:
                return None
            line = self._port.read_line(remaining)
            if not line:
                return None
            if not is_control_line(line):
                continue
            reply = decode_reply(line)
            if reply.reply == _BANNER_REPLY and reply.seq > self._highest_seq:
                raise BolisNodeResetError(seq)
            if reply.seq == seq:
                return reply, line


def read_hello_line(port_name: str) -> str:
    """Opens one port, sends one hello command, and returns the reply line.

    The flasher takes a reader of this shape, so it holds no port of its own.
    The port closes before this function returns, whether the node answered or
    not, so a later command opens a port that no caller still holds.

    Args:
        port_name: The serial port of the node, such as /dev/ttyUSB0.

    Returns:
        The reply line, with its prefix and its line ending.

    Raises:
        BolisTimeoutError: The node answered neither attempt.
        BolisError: The port names a network address rather than a local
            device.
    """
    port = open_serial_port(port_name)
    try:
        return Transport(port).hello_line()
    finally:
        port.close()


def _pass_is_done(reply: Reply) -> bool:
    """Reports whether a go reply states that the pass ended.

    Args:
        reply: One reply of a go command.

    Returns:
        The value of the done key.

    Raises:
        BolisProtocolError: The reply states no done key, or states one that
            is not a boolean.
    """
    value = reply.fields.get(_DONE_KEY)
    if not isinstance(value, bool):
        raise BolisProtocolError(
            f"the go reply states {_DONE_KEY}={value!r}, which is not a boolean."
        )
    return value


def read_frames_sent(reply: Reply) -> int | None:
    """Returns the frame count that a go reply states.

    The count reaches the error of a silent pass, so a run record names how
    far the pass reached. A reply that states no count returns None rather
    than stopping the pass, because the count carries no decision.

    Args:
        reply: One reply of a go command.

    Returns:
        The frames whose send callback returned, or None when the reply states
        no count.
    """
    value = reply.fields.get("frames_sent")
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value
