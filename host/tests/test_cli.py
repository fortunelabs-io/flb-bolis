"""Tests for the bolis command line interface."""

import errno
import hashlib
import itertools
import json
import re
import signal
import sys
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest
import serial
from examples import EXPECTED_BINS, RSSI_KEYS
from test_console import BAR, COLOR, Terminal, colored_parts, screen_of

import bolis.cli
import bolis.console
import bolis.flasher
import bolis.orchestrator
import bolis.record
import bolis.report
import bolis.transport
from bolis import BolisError
from bolis.cli import (
    BolisValidationError,
    RunArgs,
    build_cell_plan,
    build_parser,
    format_plan,
    generate_seed,
    main,
    resolve_user_baseline,
    validate_channel,
    validate_distinct_ports,
    validate_payload_bytes,
    validate_power_set_value,
)
from bolis.console import Form
from bolis.protocol import PROTO_VERSION, decode_reply
from bolis.record import read_record
from bolis.sweep import Baseline
from bolis.transport import (
    BolisPassSilentError,
    BolisPortError,
    BolisPortLostError,
    BolisTimeoutError,
    UsbPort,
)

# The literal values below come from thinkbook section 8, decision
# 2026-10-01-local-one-variable-sweep.md, decision
# 2026-11-10-run-plan-resolution.md, and decision
# 2026-12-28-the-options-that-leave-the-run-command.md, not from bolis.cli's
# own constants, so a typo in the module cannot make its own test pass.
EXPECTED_CHANNEL_MIN = 1
EXPECTED_CHANNEL_MAX = 11
EXPECTED_POWER_SET_VALUES = (8, 20, 28, 34, 44, 52, 56, 60, 66, 72, 80)
EXPECTED_PAYLOAD_MIN_BYTES = 14
EXPECTED_FALLBACK_CHANNEL = 1
EXPECTED_FALLBACK_POWER_SET_VALUE = 44
EXPECTED_FALLBACK_PAYLOAD_BYTES = 128
EXPECTED_PAYLOAD_LIMIT_BYTES = 1470
EXPECTED_PAYLOAD_BYTES = (14, 250, 251, 1469, 1470, 1471, 2940, 2941)
EXPECTED_DEFAULT_PLAN_CELL_COUNT = 108
EXPECTED_FRAMES_PER_CELL = 2000
EXPECTED_SEED_BITS = 32

# The exit status that a shell states for a program that Ctrl-C ended.
INTERRUPTED = 130

# The ELF hash that the manifest names and that a node reports after a write.
NODE_ELF_SHA256 = "ab" * 32
OTHER_ELF_SHA256 = "cd" * 32


def hello_line(elf_sha256: str = NODE_ELF_SHA256, **overrides: object) -> str:
    """Builds the hello reply line that a node writes.

    Args:
        elf_sha256: The ELF hash that the node reports.
        overrides: Keys to add to the object, or to replace in it.

    Returns:
        The control line, with its prefix and its line ending.
    """
    fields: dict[str, object] = {
        "proto": PROTO_VERSION,
        "reply": "hello",
        "seq": 0,
        "ok": True,
        "chip": "esp32",
        "chip_revision": 301,
        "idf_version": "v5.5.4",
        "espnow_version": 2,
        "payload_limit_bytes": 1470,
        "bolis_version": "0.1.0",
        "firmware_path": "prebuilt",
        "elf_sha256": elf_sha256,
        "bluetooth_controller": "disabled",
        "country_code": "01",
    }
    fields.update(overrides)
    return "@bol " + json.dumps(fields, separators=(",", ":")) + "\n"


class FakeFlashBackend:
    """The esptool entry points, with no node and no serial port."""

    def __init__(self) -> None:
        """Records nothing written until a call arrives."""
        self.written: list[tuple[str, int]] = []
        self.reset_ports: list[str] = []

    def detect_chip(self, port: str, baud: int) -> str:
        """Returns the port as the loader, which names the node."""
        return port

    def attach_flash(self, esp: str) -> None:
        """Attaches the flash of the node."""

    def write_flash(self, esp: str, addr_data: list[tuple[int, bytes]]) -> None:
        """Records the address and the size of each written block."""
        self.written.extend((esp, len(data)) for _address, data in addr_data)

    def reset_chip(self, esp: str) -> None:
        """Records that the node restarted."""
        self.reset_ports.append(esp)

    def chip_name(self, esp: str) -> str:
        """Returns the chip name that the loader reports."""
        return "ESP32"


def write_firmware(directory: Path, elf_sha256: str = NODE_ELF_SHA256) -> None:
    """Writes one image and a manifest that names it.

    Args:
        directory: The firmware directory that the flasher reads.
        elf_sha256: The ELF hash that the manifest names.
    """
    image = directory / "bolis-esp32.bin"
    image.write_bytes(b"firmware")
    manifest = {
        "manifest_version": 1,
        "images": [
            {
                "chip": "esp32",
                "file": "bolis-esp32.bin",
                "sha256": hashlib.sha256(b"firmware").hexdigest(),
                "elf_sha256": elf_sha256,
                "bolis_version": "0.1.0",
            }
        ],
    }
    (directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


# One fixed seed, so a plan test reads the same cell order on every run.
FIXED_SEED = 12345

PORTS = ("/dev/ttyUSB0", "/dev/ttyUSB1")

# The status of argparse for arguments that it refuses.
ARGPARSE_USAGE_ERROR = 2

# The two run IDs of a verification pair. The two runs state crossed
# values, so both are chosen before the first run starts.
STATED_RUN_ID = 20261204
PAIR_RUN_ID = 20261205

# One above the range that a run ID holds.
RUN_ID_ABOVE_RANGE = 4294967296

# The five entries of the declared section of thinkbook section 9.
EXPECTED_DECLARED_KEYS = (
    "distance",
    "orientation",
    "antenna",
    "enclosure",
    "surroundings",
)

# Six hexadecimal pairs joined by colons. A role reply carries a MAC address,
# and no plan, log, run record, or report may state one.
MAC_PATTERN = re.compile(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}")

# The fallback value of each baseline option, as the text a user would type.
# A user who types exactly these three values configured a baseline, so the
# plan must not report the fallback baseline.
FALLBACK_TEXT = {
    "--channel": str(EXPECTED_FALLBACK_CHANNEL),
    "--power": str(EXPECTED_FALLBACK_POWER_SET_VALUE),
    "--payload": str(EXPECTED_FALLBACK_PAYLOAD_BYTES),
}
BASELINE_OPTIONS = ("--channel", "--power", "--payload")
OPTION_SUBSETS = [
    subset
    for size in range(len(BASELINE_OPTIONS) + 1)
    for subset in itertools.combinations(BASELINE_OPTIONS, size)
]


def run_args(user_baseline: Baseline | None = None) -> RunArgs:
    """Builds run arguments for a plan test, with the ports held constant.

    Args:
        user_baseline: The baseline the user configured, or None.

    Returns:
        The validated run arguments.
    """
    return RunArgs(
        sender_port=PORTS[0],
        receiver_port=PORTS[1],
        user_baseline=user_baseline,
        mode="broadcast",
        print_plan=True,
        out=Path(),
        declared_text=dict.fromkeys(EXPECTED_DECLARED_KEYS, ""),
        run_id=None,
        pair_run_id=None,
        plain=False,
        quiet=False,
    )


def payload_sizes_in(plan_text: str) -> set[int]:
    """Reads every payload size that the cell table of a plan states.

    Args:
        plan_text: The output of format_plan.

    Returns:
        The distinct payload sizes, in bytes.
    """
    sizes: set[int] = set()
    for line in plan_text.splitlines():
        parts = line.split()
        if len(parts) > 1 and parts[0].isdigit() and "payload" in parts:
            sizes.add(int(parts[parts.index("payload") + 1]))
    return sizes


def test_validate_channel_accepts_the_range_boundaries() -> None:
    """A channel at the minimum or the maximum passes unchanged."""
    assert validate_channel(EXPECTED_CHANNEL_MIN) == EXPECTED_CHANNEL_MIN
    assert validate_channel(EXPECTED_CHANNEL_MAX) == EXPECTED_CHANNEL_MAX


def test_validate_channel_rejects_a_channel_outside_the_range() -> None:
    """A channel outside the range raises, and the message names the value."""
    with pytest.raises(BolisValidationError, match="99"):
        validate_channel(99)


def test_validate_power_set_value_accepts_every_quantized_value() -> None:
    """Each of the eleven quantized power values passes unchanged."""
    for value in EXPECTED_POWER_SET_VALUES:
        assert validate_power_set_value(value) == value


def test_validate_power_set_value_rejects_a_value_outside_the_set() -> None:
    """A power value that the radio does not quantize to raises."""
    with pytest.raises(BolisValidationError, match="13"):
        validate_power_set_value(13)


def test_validate_payload_bytes_accepts_the_minimum() -> None:
    """A payload at the 14-byte header minimum passes unchanged."""
    assert validate_payload_bytes(EXPECTED_PAYLOAD_MIN_BYTES) == (
        EXPECTED_PAYLOAD_MIN_BYTES
    )


def test_validate_payload_bytes_rejects_a_payload_smaller_than_the_header() -> None:
    """A payload smaller than the header raises, and the message names the value."""
    with pytest.raises(BolisValidationError, match="13"):
        validate_payload_bytes(13)


def test_validate_distinct_ports_rejects_two_equal_ports() -> None:
    """Two equal ports raise, because Bolis needs one port per node."""
    with pytest.raises(BolisValidationError, match="ttyUSB0"):
        validate_distinct_ports("/dev/ttyUSB0", "/dev/ttyUSB0")


def test_resolve_user_baseline_returns_none_when_every_option_is_absent() -> None:
    """Three absent options mean the user configured no baseline."""
    assert resolve_user_baseline(None, None, None) is None


@pytest.mark.parametrize(
    ("channel", "power_set_value", "payload_bytes"),
    [
        (6, None, None),
        (None, 20, None),
        (None, None, 500),
        (6, 20, None),
        (6, None, 500),
        (None, 20, 500),
        (6, 20, 500),
    ],
)
def test_resolve_user_baseline_fills_each_absent_option_with_its_fallback(
    channel: int | None, power_set_value: int | None, payload_bytes: int | None
) -> None:
    """One typed option is a configuration, and the other two take the fallback."""
    baseline = resolve_user_baseline(channel, power_set_value, payload_bytes)
    assert baseline is not None
    assert baseline.channel == (
        EXPECTED_FALLBACK_CHANNEL if channel is None else channel
    )
    assert baseline.power_set_value == (
        EXPECTED_FALLBACK_POWER_SET_VALUE
        if power_set_value is None
        else power_set_value
    )
    assert baseline.payload_bytes == (
        EXPECTED_FALLBACK_PAYLOAD_BYTES if payload_bytes is None else payload_bytes
    )


def test_resolve_user_baseline_validates_only_a_typed_value() -> None:
    """A typed value outside its range raises, and the message names the value."""
    with pytest.raises(BolisValidationError, match="99"):
        resolve_user_baseline(99, None, None)


@pytest.mark.parametrize("given", OPTION_SUBSETS)
def test_the_plan_reports_the_fallback_baseline_only_when_all_three_are_absent(
    given: tuple[str, ...], capsys: pytest.CaptureFixture[str]
) -> None:
    """The fallback flag follows the options, not the values the user typed.

    Each option carries its own fallback value here, so a plan that compared
    values rather than presence would report the fallback baseline for every
    one of the eight combinations.
    """
    argv = ["run", *PORTS, "--print-plan"]
    for option in given:
        argv.extend([option, FALLBACK_TEXT[option]])

    assert main(argv) == 0
    out = capsys.readouterr().out
    expected = "fallback" if len(given) == 0 else "user"
    assert f"Baseline source: {expected}" in out


class _FakePort:
    """A port that opens and closes and carries no device."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.closed = False

    def close(self) -> None:
        self.closed = True


class _FakeReply:
    """One decoded reply, with the fields that a node stated."""

    def __init__(self, fields: dict[str, object]) -> None:
        self.fields = fields


def sender_counters() -> dict[str, object]:
    """Builds the counters that a sender states for one pass."""
    return {
        "messages_sent": 2000,
        "packets_sent": 2000,
        "callback_ok": 2000,
        "callback_failed": 0,
        "no_mem_events": 0,
        "rejected_lines": 0,
        "send_to_callback_us_histogram": [0] * EXPECTED_BINS,
        "send_errors": [],
    }


def receiver_counters() -> dict[str, object]:
    """Builds the counters that a receiver states for one pass."""
    return {
        "packets_received": 1990,
        "duplicates": 0,
        "foreign_packets": 0,
        "messages_complete": 1990,
        "messages_incomplete": 10,
        "corrupt_packets": 0,
        "dropped_packets": 0,
        "rejected_lines": 0,
        "loss_run_length_histogram": [0] * EXPECTED_BINS,
        "rssi_min_dbm": -71,
        "rssi_mean_dbm": -63.5,
        "rssi_max_dbm": -58,
    }


def receiver_counters_without_packets() -> dict[str, object]:
    """Builds the counters that a receiver states when no packet arrived."""
    counters = receiver_counters()
    counters.update(packets_received=0, messages_complete=0, messages_incomplete=0)
    for key in RSSI_KEYS:
        del counters[key]
    return counters


class _FakeLine:
    """A transport that answers every command of a run from a script."""

    def __init__(self, port: _FakePort, hello: str | None = None) -> None:
        self.role = "sender" if port.name == PORTS[0] else "receiver"
        self.hello = hello if hello is not None else hello_line()
        self.refuse_cell_from = -1
        self.cells_seen = 0
        self.silent_cell = -1
        self.interrupted_go = -1
        self.go_error: BaseException = KeyboardInterrupt()
        self.hello_error: BolisError | None = None
        self.goes_seen = 0
        self.is_pass_open = False
        self.on_wait: Callable[[], None] = lambda: None
        self.replies: Mapping[tuple[str, str, object], dict[str, object]] = {}
        self.sent: list[tuple[str, dict[str, object]]] = []

    def command(self, name: str, fields: dict[str, object] | None = None) -> object:
        """Answers one command the way a node of this role answers it."""
        given = fields or {}
        self.sent.append((name, dict(given)))
        if name == "hello":
            if self.hello_error is not None:
                raise self.hello_error
            return decode_reply(self.hello)
        if name == "role":
            return _FakeReply({"role": self.role, "mac": "aa:bb:cc:dd:ee:ff"})
        if name == "cell":
            self.cells_seen += 1
            if 0 <= self.refuse_cell_from < self.cells_seen:
                raise BolisError("the node refused the channel of that cell.")
            healthy = {
                "cell_id": given["cell_id"],
                "channel": given["channel"],
                "payload_bytes": given["payload_bytes"],
                "power_set_value_read_back": given["power_set_value"],
            }
            return self.scripted(name, given["cell_id"], healthy)
        if name == "stats":
            counters = (
                sender_counters() if self.role == "sender" else receiver_counters()
            )
            return self.scripted(name, given["cell_id"], counters)
        raise AssertionError(f"the run sent an unexpected command: {name}")

    def scripted(
        self, name: str, cell_id: object, healthy: dict[str, object]
    ) -> _FakeReply:
        """Returns the reply that a case scripts for a cell, or a healthy one."""
        return _FakeReply(self.replies.get((self.role, name, cell_id), healthy))

    def run_pass(self, fields: dict[str, object], on_progress: object = None) -> object:
        """Answers the go command with a finished pass."""
        self.sent.append(("go", dict(fields)))
        self.goes_seen += 1
        if self.goes_seen == self.interrupted_go:
            self.is_pass_open = True
            raise self.go_error
        if fields["cell_id"] == self.silent_cell:
            raise BolisPassSilentError(len(self.sent), 3.0, 700)
        healthy = {
            "cell_id": fields["cell_id"],
            "done": True,
            "frames_sent": fields["frames"],
        }
        return self.scripted("go", fields["cell_id"], healthy)

    def wait_for_pass_end(self) -> None:
        """Ends the pass that an interruption left, after the case looked."""
        self.on_wait()
        self.is_pass_open = False


# The helper carries one keyword per fault that a case scripts.
def attach_fake_nodes(  # noqa: PLR0913
    monkeypatch: pytest.MonkeyPatch,
    *,
    hellos: tuple[str, str] | None = None,
    refuse_cell_from: int = -1,
    silent_cell: int = -1,
    interrupted_go: int = -1,
    go_error: BaseException | None = None,
    receiver_error: BolisError | None = None,
    on_wait: Callable[[], None] = lambda: None,
    replies: Mapping[tuple[str, str, object], dict[str, object]] | None = None,
) -> dict[str, _FakeLine]:
    """Gives the run two nodes that answer from a script and hold no device.

    Args:
        monkeypatch: The patcher of this case.
        hellos: The hello line of the sender and of the receiver, or None for
            one matched pair.
        refuse_cell_from: The cell command, counting from 1, at which the
            sender refuses. A negative value refuses none.
        silent_cell: The cell, counting from 0, whose every pass falls silent.
            A negative value silences none.
        interrupted_go: The go command, counting from 1, during which the user
            presses Ctrl-C. A negative value interrupts none.
        go_error: What that go command raises in place of a Ctrl-C.
        receiver_error: What the hello command of the receiver raises.
        on_wait: What happens while the host waits for the end of a pass.
        replies: The reply to a cell, go, or stats command, by role, command,
            and cell. A cell counts from 0. Every other command draws a healthy
            reply.

    Returns:
        The two transports, by role.
    """
    lines: dict[str, _FakeLine] = {}
    sender_hello, receiver_hello = hellos or (hello_line(), hello_line())

    def open_port(port: str) -> _FakePort:
        return _FakePort(port)

    def build_line(port: _FakePort, *_args: object, **_kwargs: object) -> _FakeLine:
        hello = sender_hello if port.name == PORTS[0] else receiver_hello
        line = _FakeLine(port, hello)
        if line.role == "sender":
            line.refuse_cell_from = refuse_cell_from
            line.silent_cell = silent_cell
            line.interrupted_go = interrupted_go
            line.go_error = go_error or KeyboardInterrupt()
            line.on_wait = on_wait
        else:
            line.hello_error = receiver_error
        line.replies = replies or {}
        lines[line.role] = line
        return line

    monkeypatch.setattr(bolis.transport, "open_serial_port", open_port)
    monkeypatch.setattr(bolis.transport, "Transport", build_line)

    # The orchestrator waits the settle time after every pass. These cases hold
    # no radio to settle, so they keep its logic and drop the wait.
    orchestrator = bolis.orchestrator.Orchestrator

    def build_runner(
        sender: object, receiver: object, observer: object = None
    ) -> object:
        return orchestrator(
            sender, receiver, sleep=lambda _seconds: None, observer=observer
        )

    monkeypatch.setattr(bolis.orchestrator, "Orchestrator", build_runner)
    return lines


def test_print_plan_opens_no_port_and_returns_zero(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The plan needs no node, so --print-plan opens no port."""
    assert main(["run", *PORTS, "--print-plan"]) == 0
    assert "bolis run plan" in capsys.readouterr().out


def test_a_run_writes_one_record_and_returns_zero(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """A run that reaches the end of its plan writes one record of its cells."""
    attach_fake_nodes(monkeypatch)

    status = main(["run", *PORTS, "--out", str(tmp_path), "--distance", "2 m"])

    assert status == 0
    captured = capsys.readouterr()
    assert "108 of 108 cells are valid." in captured.out
    assert "Result: no variable changed the loss." in captured.out
    for suffix in ("html", "json"):
        path = next(iter(tmp_path.glob(f"*.{suffix}")))
        assert f"  {path}\n" in captured.out
    assert "Sender" not in captured.out
    assert "  Sender     /dev/ttyUSB0" in captured.err
    assert "geometry" not in captured.err

    records = sorted(tmp_path.glob("*.json"))
    assert len(records) == 1
    document = json.loads(records[0].read_text(encoding="utf-8"))
    assert document["run"]["status"] == "complete"
    assert document["setup"]["country_code"] == "01"
    assert document["declared"]["distance"]["value"] == "2 m"
    assert document["cells"]


@pytest.mark.parametrize("text", [None, "{not json"])
def test_a_run_without_the_schema_opens_no_port(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    text: str | None,
) -> None:
    """A host that cannot check a record stops before the sweep, not after it."""
    schema = tmp_path / "schema.json"
    if text is not None:
        schema.write_text(text, encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    lines = attach_fake_nodes(monkeypatch)
    monkeypatch.setattr(bolis.record, "_SCHEMA_PATH", schema)
    # An earlier case can leave the schema in the cache of the loader.
    bolis.record.load_schema.cache_clear()

    assert main(["run", *PORTS, "--out", str(out)]) == 1

    assert lines == {}
    assert list(out.iterdir()) == []
    printed = capsys.readouterr().err.splitlines()
    assert printed[0].startswith("bolis: the host cannot read the schema")
    assert printed[1] == "Bolis wrote no file."
    assert printed[2].startswith("Install Bolis again")


def test_a_run_states_the_country_code_that_the_node_reported(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The record takes the code from the node, not from a constant."""
    other = hello_line(country_code="JP")
    attach_fake_nodes(monkeypatch, hellos=(other, other))

    assert main(["run", *PORTS, "--out", str(tmp_path)]) == 0

    document = json.loads(
        next(iter(sorted(tmp_path.glob("*.json")))).read_text(encoding="utf-8")
    )
    assert document["setup"]["country_code"] == "JP"


def test_a_run_uses_the_run_id_that_the_user_stated(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A stated run ID reaches the record and the file name as one value."""
    attach_fake_nodes(monkeypatch)

    assert (
        main(["run", *PORTS, "--out", str(tmp_path), "--run-id", str(STATED_RUN_ID)])
        == 0
    )

    records = sorted(tmp_path.glob("*.json"))
    assert len(records) == 1
    assert str(STATED_RUN_ID) in records[0].name
    document = json.loads(records[0].read_text(encoding="utf-8"))
    assert document["run"]["run_id"] == STATED_RUN_ID


def test_a_run_writes_the_pair_link_into_its_record(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Each record of a pair carries the link to the other run."""
    attach_fake_nodes(monkeypatch)

    status = main(
        [
            "run",
            *PORTS,
            "--out",
            str(tmp_path),
            "--run-id",
            str(STATED_RUN_ID),
            "--pair",
            str(PAIR_RUN_ID),
        ]
    )

    assert status == 0
    document = json.loads(
        next(iter(sorted(tmp_path.glob("*.json")))).read_text(encoding="utf-8")
    )
    assert document["run"]["verification_pair_run_id"] == PAIR_RUN_ID


def test_a_run_without_the_pair_option_states_no_pair(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A run that belongs to no pair writes null."""
    attach_fake_nodes(monkeypatch)

    assert main(["run", *PORTS, "--out", str(tmp_path)]) == 0

    document = json.loads(
        next(iter(sorted(tmp_path.glob("*.json")))).read_text(encoding="utf-8")
    )
    assert document["run"]["verification_pair_run_id"] is None


def test_a_run_refuses_a_run_id_that_a_record_already_names(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Two records of one directory that share an ID overwrite each other."""
    attach_fake_nodes(monkeypatch)
    (tmp_path / f"bolis-{STATED_RUN_ID}.json").write_text("{}", encoding="utf-8")

    status = main(
        ["run", *PORTS, "--out", str(tmp_path), "--run-id", str(STATED_RUN_ID)]
    )

    assert status == 1
    assert "already names a record" in capsys.readouterr().err


def test_a_run_refuses_a_pair_that_names_the_run_itself(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """A run is not the other run of its own pair."""
    attach_fake_nodes(monkeypatch)

    status = main(
        [
            "run",
            *PORTS,
            "--out",
            str(tmp_path),
            "--run-id",
            str(STATED_RUN_ID),
            "--pair",
            str(STATED_RUN_ID),
        ]
    )

    assert status == ARGPARSE_USAGE_ERROR
    assert "the run ID of this run" in capsys.readouterr().err
    assert not sorted(tmp_path.glob("*.json"))


@pytest.mark.parametrize("option", ["--run-id", "--pair"])
def test_a_run_refuses_an_id_outside_the_range_of_a_run_id(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, option: str
) -> None:
    """Either option holds an unsigned integer of 32 bits."""
    status = main(
        ["run", *PORTS, "--out", str(tmp_path), option, str(RUN_ID_ABOVE_RANGE)]
    )

    assert status == ARGPARSE_USAGE_ERROR
    assert "A run ID holds 0 to 4294967295" in capsys.readouterr().err


def test_a_run_that_loses_a_node_keeps_the_cells_that_ran(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """A run that stops early still records what the bench measured."""
    attach_fake_nodes(monkeypatch, refuse_cell_from=2)

    status = main(["run", *PORTS, "--out", str(tmp_path)])

    assert status == 1
    captured = capsys.readouterr()
    assert (
        "Failed: the run stopped in cell 3, because the node refused the channel"
    ) in captured.err
    assert "2 of 108 cells are saved." in captured.out
    assert "This run is incomplete." in captured.out

    document = json.loads(
        next(iter(sorted(tmp_path.glob("*.json")))).read_text(encoding="utf-8")
    )
    assert document["run"]["status"] == "stopped"
    assert "stopped the run" in document["run"]["stopped_reason"]


def test_a_pass_that_falls_silent_twice_stops_the_run(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """The run stops at the rerun, and the record holds both of its attempts."""
    attach_fake_nodes(monkeypatch, silent_cell=2)

    status = main(["run", *PORTS, "--out", str(tmp_path)])

    assert status == 1
    captured = capsys.readouterr()
    assert "Failed: the run stopped in cell 3, because the pass" in captured.err
    assert "2 of 108 cells are saved." in captured.out
    document = json.loads(
        next(iter(sorted(tmp_path.glob("*.json")))).read_text(encoding="utf-8")
    )
    assert document["run"]["status"] == "stopped"
    assert "cell 3 stopped the run" in document["run"]["stopped_reason"]
    assert "700 frames" in document["run"]["stopped_reason"]
    assert [(entry["cell_id"], entry["valid"]) for entry in document["cells"]] == [
        (0, True),
        (1, True),
        (2, False),
        (2, False),
    ]


@pytest.mark.parametrize("mode", ["broadcast", "unicast"])
def test_a_cell_that_received_no_packet_does_not_stop_the_run(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    mode: str,
) -> None:
    """The sweep reaches the end of its plan, and the record holds the cell."""
    empty_cell = 4
    attach_fake_nodes(
        monkeypatch,
        replies={
            ("receiver", "stats", empty_cell): receiver_counters_without_packets()
        },
    )

    assert main(["run", *PORTS, "--out", str(tmp_path), "--mode", mode]) == 0

    captured = capsys.readouterr()
    assert "108 of 108 cells are valid." in captured.out
    assert "Cell 5: the receiver got 0 of 2000 packets." in captured.err

    # The read checks the record against the schema.
    document = read_only_record(tmp_path)
    assert document["run"]["status"] == "complete"
    assert {entry["cell_id"] for entry in document["cells"]} == set(
        range(EXPECTED_DEFAULT_PLAN_CELL_COUNT)
    )
    empty = [entry for entry in document["cells"] if entry["cell_id"] == empty_cell]
    assert [entry["pass"] for entry in empty] == (
        ["broadcast"] if mode == "broadcast" else ["broadcast", "unicast"]
    )
    for entry in empty:
        assert entry["valid"] is True
        assert entry["receiver"]["packets_received"]["value"] == 0
        assert not set(RSSI_KEYS) & set(entry["receiver"])
    assert empty[0]["first_attempt_loss"]["ratio"]["value"] == 1.0


def empty_replies(
    count: int = EXPECTED_DEFAULT_PLAN_CELL_COUNT, **counters: int
) -> dict[tuple[str, str, object], dict[str, object]]:
    """Scripts a receiver that receives no packet in the first cells of a run.

    Args:
        count: The cells without packets, counting from cell 0.
        counters: The counters of each such cell that differ from 0.
    """
    empty = {**receiver_counters_without_packets(), **counters}
    return {("receiver", "stats", cell_id): empty for cell_id in range(count)}


@pytest.mark.parametrize("quiet", [False, True])
@pytest.mark.parametrize("mode", ["broadcast", "unicast"])
def test_a_run_without_packets_states_a_failure(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    mode: str,
    *,
    quiet: bool,
) -> None:
    """The first line states Failed, and the terminal and the report agree."""
    attach_fake_nodes(monkeypatch, replies=empty_replies())
    options = ["--quiet"] if quiet else []

    status = main(["run", *PORTS, "--out", str(tmp_path), "--mode", mode, *options])

    # The sweep reached the end of its plan, so no error stopped it.
    assert status == 0
    printed = capsys.readouterr().out
    first, *_ = printed.splitlines()
    assert first.startswith("Failed: the sweep finished in ")
    assert first.endswith("108 of 108 cells are valid.")
    finding = "Result: none, because the receiver counted no packet as received."
    assert printed.count(finding) == (1 if mode == "broadcast" else 2)
    assert "changed the loss" not in printed
    assert "Success" not in printed
    assert "Next: check the antenna of each board and the distance" in printed
    assert "--pair" not in printed

    # The read checks the record against the schema.
    assert read_only_record(tmp_path)["run"]["status"] == "complete"
    (report,) = tmp_path.glob("*.html")
    page = report.read_text(encoding="utf-8")
    assert "The receiver counted no packet as received in this run" in page
    assert "No variable changed the loss" not in page


@pytest.mark.parametrize("mode", ["broadcast", "unicast"])
def test_one_cell_with_packets_keeps_the_present_rules(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    mode: str,
) -> None:
    """The finding needs a run in which every valid pass is empty."""
    empty = empty_replies(EXPECTED_DEFAULT_PLAN_CELL_COUNT - 1)
    attach_fake_nodes(monkeypatch, replies=empty)

    assert main(["run", *PORTS, "--out", str(tmp_path), "--mode", mode]) == 0

    printed = capsys.readouterr().out
    assert printed.startswith("Success: the sweep finished in ")
    assert "Result: no variable changed the loss." in printed
    assert "no packet as received" not in printed


def test_a_run_without_packets_states_the_packets_that_did_arrive(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """The terminal and the report state one sum for each counter above 0."""
    attach_fake_nodes(
        monkeypatch, replies=empty_replies(corrupt_packets=2, foreign_packets=1)
    )

    assert main(["run", *PORTS, "--out", str(tmp_path)]) == 0

    printed = capsys.readouterr().out
    (report,) = tmp_path.glob("*.html")
    page = re.sub(r"<[^>]+>", "", report.read_text(encoding="utf-8"))
    for title, count in (("Foreign", 108), ("Corrupt", 216)):
        assert f"  {title} packets  {count} [derived]\n" in printed
        assert f"{title} packets: {count}[derived]." in page
    assert "Dropped packets" not in printed
    assert "Dropped packets" not in page


def test_a_stopped_run_without_packets_states_it_in_the_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The report of a partial record states the finding of its valid passes."""
    attach_fake_nodes(monkeypatch, replies=empty_replies(), interrupted_go=41)

    assert main(["run", *PORTS, "--out", str(tmp_path)]) == INTERRUPTED

    (report,) = tmp_path.glob("*.html")
    page = report.read_text(encoding="utf-8")
    assert "This run stopped before the end of its plan." in page
    assert "The receiver counted no packet as received in this run" in page


def cell_reply() -> dict[str, object]:
    """Builds the read-back values that a receiver states for one cell."""
    return {"channel": 1, "payload_bytes": 128, "power_set_value_read_back": 44}


# One faulty reply per case: the node, the command, the fields of the reply, and
# the reason that the run states.
FAULTY_REPLIES = [
    (
        "receiver",
        "cell",
        {"channel": 1, "payload_bytes": 128},
        "the cell reply of the receiver states no 'power_set_value_read_back'.",
    ),
    (
        "receiver",
        "cell",
        {**cell_reply(), "channel": None},
        "the cell reply of the receiver states 'channel' with a value that is not a "
        "whole number of 0 or more.",
    ),
    (
        "sender",
        "go",
        {"done": True},
        "the last go reply of the sender states no 'frames_sent'.",
    ),
    (
        "sender",
        "go",
        {"done": True, "frames_sent": -1},
        "the last go reply of the sender states 'frames_sent' with a value that is "
        "not a whole number of 0 or more.",
    ),
    (
        "receiver",
        "stats",
        {**receiver_counters_without_packets(), "packets_received": 1990},
        "the stats reply of the receiver states no 'rssi_min_dbm'.",
    ),
    (
        "receiver",
        "stats",
        {**receiver_counters(), "packets_received": 0},
        "the stats reply of the receiver states 'rssi_min_dbm' for a pass that "
        "received 0 packets.",
    ),
    (
        "receiver",
        "stats",
        {"packets_received": 1990},
        "the stats reply of the receiver states no 'duplicates'.",
    ),
    (
        "receiver",
        "stats",
        {**receiver_counters(), "rssi_mean_dbm": "-63.5"},
        "the stats reply of the receiver states 'rssi_mean_dbm' with a value that is "
        "not a finite number.",
    ),
    (
        "sender",
        "stats",
        {"packets_sent": 2000},
        "the stats reply of the sender states no 'messages_sent'.",
    ),
    (
        "sender",
        "stats",
        {**sender_counters(), "packets_sent": "12"},
        "the stats reply of the sender states 'packets_sent' with a value that is "
        "not a whole number of 0 or more.",
    ),
]


@pytest.mark.parametrize("faulty", FAULTY_REPLIES, ids=lambda faulty: faulty[3])
def test_a_faulty_reply_keeps_the_finished_cells(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    faulty: tuple[str, str, dict[str, object], str],
) -> None:
    """The run stops in the cell of the reply, and the record holds the rest."""
    node, command, fields, reason = faulty
    lines = attach_fake_nodes(monkeypatch, replies={(node, command, 2): fields})

    assert main(["run", *PORTS, "--out", str(tmp_path), "--quiet"]) == 1

    # The read checks the record against the schema.
    document = read_only_record(tmp_path)
    assert document["run"]["status"] == "stopped"
    assert document["run"]["stopped_reason"] == f"cell 3 stopped the run: {reason}"
    assert [(entry["cell_id"], entry["valid"]) for entry in document["cells"]] == [
        (0, True),
        (1, True),
    ]
    # Each cell sent one go, so the host ran no pass again. A faulty cell reply
    # stops the run before the go of its cell.
    started = [
        fields["cell_id"] for name, fields in lines["sender"].sent if name == "go"
    ]
    assert started == ([0, 1] if command == "cell" else [0, 1, 2])

    captured = capsys.readouterr()
    assert captured.out.startswith("2 of 108 cells are saved.\n")
    assert f"Failed: the run stopped in cell 3, because {reason}" in captured.err


def test_a_run_notes_an_empty_declared_section(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """A verification pair needs the geometry, so the run says it is missing."""
    attach_fake_nodes(monkeypatch)

    assert main(["run", *PORTS, "--out", str(tmp_path)]) == 0
    captured = capsys.readouterr()
    assert "No geometry is declared" in captured.err
    assert captured.err.index("No geometry") < captured.err.index("cell 1/108")
    assert "geometry" not in captured.out


def test_a_run_into_a_pipe_writes_plain_lines(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Output to a pipe holds no escape character and no carriage return."""
    attach_fake_nodes(monkeypatch)

    assert main(["run", *PORTS, "--out", str(tmp_path)]) == 0

    captured = capsys.readouterr()
    for text in (captured.out, captured.err):
        assert "\x1b" not in text
        assert "\r" not in text
    assert captured.err.count(" done, valid, ") == EXPECTED_DEFAULT_PLAN_CELL_COUNT


def test_a_quiet_run_prints_the_result_alone(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """The quiet form keeps the result on stdout and leaves stderr empty."""
    attach_fake_nodes(monkeypatch)

    assert main(["run", *PORTS, "--out", str(tmp_path), "--quiet"]) == 0

    captured = capsys.readouterr()
    assert captured.err == ""
    assert "Result: no variable changed the loss." in captured.out


def test_a_quiet_run_still_prints_an_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """A run that stops early states that in the quiet form as well."""
    attach_fake_nodes(monkeypatch, refuse_cell_from=2)

    assert main(["run", *PORTS, "--out", str(tmp_path), "--quiet"]) == 1
    assert "the run stopped in cell 3" in capsys.readouterr().err


def read_only_record(directory: Path) -> dict[str, Any]:
    """Reads the one record of a directory, which checks it against the schema."""
    (path,) = directory.glob("*.json")
    return read_record(path)


@pytest.mark.parametrize("quiet", [False, True])
def test_ctrl_c_in_a_sweep_saves_every_finished_cell(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    quiet: bool,
) -> None:
    """The first Ctrl-C drops the cell that runs and keeps the ones before it."""
    seen_at_wait: list[int] = []
    attach_fake_nodes(
        monkeypatch,
        interrupted_go=41,
        on_wait=lambda: seen_at_wait.append(len(list(tmp_path.iterdir()))),
    )
    options = ["--quiet"] if quiet else []

    assert main(["run", *PORTS, "--out", str(tmp_path), *options]) == INTERRUPTED

    document = read_only_record(tmp_path)
    assert document["run"]["status"] == "stopped"
    assert document["run"]["stopped_reason"] == (
        "the user interrupted the run in cell 41."
    )
    assert [entry["cell_id"] for entry in document["cells"]] == list(range(40))
    # Both files stand before the host waits for the sender.
    assert seen_at_wait == [2]

    captured = capsys.readouterr()
    (report,) = tmp_path.glob("*.html")
    # The report and the terminal name the cell with one number.
    assert "interrupted the run in cell 41." in report.read_text(encoding="utf-8")
    assert captured.out == (
        "Stopped by the user in cell 41. 40 of 108 cells are saved.\n"
        f"Report  {report}\n"
        f"Record  {report.with_suffix('.json')}\n"
        "This run is incomplete. Use a complete run for a verification pair.\n"
    )
    if quiet:
        assert captured.err == ""
        return
    stopping = captured.err.index("Stopping. Bolis saves the finished cells.")
    waiting = captured.err.index("The sender ends cell 41 in about ")
    ready = captured.err.index("Both boards are ready for the next run.")
    assert stopping < waiting < ready


def test_the_live_lines_disappear_at_the_end_and_after_a_ctrl_c(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Neither the live line nor the bar stays on the terminal."""
    build = bolis.console.build_display
    monkeypatch.setattr(
        bolis.console,
        "build_display",
        lambda _form, *rest: build(Form.LIVE, *rest),
    )
    for interrupted_go, status in ((-1, 0), (41, INTERRUPTED)):
        out = tmp_path / str(status)
        out.mkdir()
        with monkeypatch.context() as patcher:
            attach_fake_nodes(patcher, interrupted_go=interrupted_go)
            assert main(["run", *PORTS, "--out", str(out)]) == status

        output = capsys.readouterr().err
        assert "Sweeping  cell " in output
        assert BAR.search(COLOR.sub("", output)) is not None
        screen = "\n".join(screen_of(output))
        assert "Do not move the boards during the sweep." in screen
        assert "Sweeping" not in screen
        assert BAR.search(screen) is None
        assert ("Stopping." in screen) == (status == INTERRUPTED)


@pytest.mark.parametrize(
    ("script", "stream", "color", "start"),
    [
        ({}, "stdout", "32", "Success: the sweep finished in "),
        ({"replies": empty_replies()}, "stdout", "31", "Failed: the sweep finished"),
        ({"refuse_cell_from": 2}, "stderr", "31", "Failed: the run stopped in cell 3"),
        ({"interrupted_go": 41}, "stdout", "33", "Stopped by the user in cell 41."),
        ({"interrupted_go": 1}, "stderr", "33", "Stopped by the user. No cell "),
    ],
)
@pytest.mark.parametrize("is_plain", [False, True])
def test_the_end_of_a_run_states_and_colors_its_outcome(  # noqa: PLR0913, PLR0917
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    script: dict[str, Any],
    stream: str,
    color: str,
    start: str,
    *,
    is_plain: bool,
) -> None:
    """The words state the outcome, and a terminal repeats it in a color."""
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.delenv("NO_COLOR", raising=False)
    terminals = {name: Terminal(is_terminal=True) for name in ("stdout", "stderr")}
    for name, terminal in terminals.items():
        monkeypatch.setattr(sys, name, terminal)
    attach_fake_nodes(monkeypatch, **script)
    options = ["--plain"] if is_plain else []

    main(["run", *PORTS, "--out", str(tmp_path), *options])

    output = terminals[stream].getvalue()
    assert start in output
    if is_plain:
        assert "\x1b" not in "".join(each.getvalue() for each in terminals.values())
        return
    (part,) = [text for code, text in colored_parts(output) if start in text]
    assert (color, part) in colored_parts(output)
    if stream == "stdout":
        # No other line of the result has a color.
        assert len(colored_parts(output)) == 1


def test_an_error_is_red_on_a_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    """The first line states what failed, and the lines below it have no color."""
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.delenv("NO_COLOR", raising=False)
    terminal = Terminal(is_terminal=True)
    monkeypatch.setattr(sys, "stderr", terminal)

    assert main(["run", PORTS[0], PORTS[0]]) != 0

    ((code, text),) = colored_parts(terminal.getvalue())
    assert code == "31"
    assert text.startswith("bolis: ")


def test_a_second_ctrl_c_ends_the_wait_and_keeps_the_files(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """The host saves the run first, so the second Ctrl-C loses nothing."""

    def press_again() -> None:
        raise KeyboardInterrupt

    attach_fake_nodes(monkeypatch, interrupted_go=3, on_wait=press_again)

    assert main(["run", *PORTS, "--out", str(tmp_path)]) == INTERRUPTED

    assert len(read_only_record(tmp_path)["cells"]) == 2  # noqa: PLR2004
    captured = capsys.readouterr()
    assert "2 of 108 cells are saved." in captured.out
    assert "ready" not in captured.err
    assert "no file" not in captured.err


def test_ctrl_c_before_a_cell_finished_writes_no_file(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """A run without a finished cell states that it saved nothing."""
    attach_fake_nodes(monkeypatch, interrupted_go=1)

    assert main(["run", *PORTS, "--out", str(tmp_path)]) == INTERRUPTED

    assert not list(tmp_path.iterdir())
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "No cell finished, so Bolis wrote no file." in captured.err
    assert "Both boards are ready for the next run." in captured.err


def test_a_second_ctrl_c_states_the_end_once(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """The first Ctrl-C already stated that no file exists."""

    def press_again() -> None:
        raise KeyboardInterrupt

    attach_fake_nodes(monkeypatch, interrupted_go=1, on_wait=press_again)

    assert main(["run", *PORTS, "--out", str(tmp_path)]) == INTERRUPTED

    assert capsys.readouterr().err.count("Stopped by the user.") == 1


def test_ctrl_c_before_the_sweep_writes_no_file(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """A user who reads the header and stops there gets no traceback."""

    def press(*_args: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(bolis.orchestrator.Orchestrator, "assign_roles", press)
    attach_fake_nodes(monkeypatch)

    assert main(["run", *PORTS, "--out", str(tmp_path)]) == INTERRUPTED

    assert not list(tmp_path.iterdir())
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.endswith("Stopped by the user. Bolis wrote no file.\n")


def test_ctrl_c_keeps_each_attempt_that_ended(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The record of a run drops no attempt, so the first pass of a cell stays."""
    attach_fake_nodes(monkeypatch, interrupted_go=4)

    options = ["--mode", "unicast", "--out", str(tmp_path)]
    assert main(["run", *PORTS, *options]) == INTERRUPTED

    cells = read_only_record(tmp_path)["cells"]
    assert [(entry["cell_id"], entry["pass"]) for entry in cells] == [
        (0, "broadcast"),
        (0, "unicast"),
        (1, "broadcast"),
    ]


@pytest.fixture
def ctrl_c_raises() -> Iterator[None]:
    """Gives a case the handler of a command in the foreground.

    A shell starts a command in the background with the signal ignored, and
    pytest inherits that.
    """
    previous = signal.signal(signal.SIGINT, signal.default_int_handler)
    yield
    signal.signal(signal.SIGINT, previous)


@pytest.mark.usefixtures("ctrl_c_raises")
@pytest.mark.parametrize("interrupted_go", [3, -1])
def test_a_ctrl_c_during_the_write_loses_no_file(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    interrupted_go: int,
) -> None:
    """The host holds the signal until both files stand, and then it exits."""
    attach_fake_nodes(monkeypatch, interrupted_go=interrupted_go)
    write = bolis.record.write_record

    def press_and_write(document: dict[str, Any], directory: Path) -> Path:
        signal.raise_signal(signal.SIGINT)
        return write(document, directory)

    monkeypatch.setattr(bolis.record, "write_record", press_and_write)

    assert main(["run", *PORTS, "--out", str(tmp_path)]) == INTERRUPTED

    assert {path.suffix for path in tmp_path.iterdir()} == {".json", ".html"}
    read_only_record(tmp_path)
    captured = capsys.readouterr()
    assert "Record  " in captured.out
    assert "no file" not in captured.err
    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler


def test_a_process_that_ignores_ctrl_c_keeps_that_choice(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A run in the background of a script does not take the signal over."""
    attach_fake_nodes(monkeypatch)
    previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        assert main(["run", *PORTS, "--out", str(tmp_path)]) == 0
        assert signal.getsignal(signal.SIGINT) is signal.SIG_IGN
    finally:
        signal.signal(signal.SIGINT, previous)


def test_ctrl_c_ends_every_command_without_a_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A command other than run states the interruption and its exit status."""

    def press(_parsed: object) -> int:
        raise KeyboardInterrupt

    monkeypatch.setattr(bolis.cli, "_run_flash", press)

    assert main(["flash", *PORTS]) == INTERRUPTED
    assert capsys.readouterr().err == "bolis: stopped by the user.\n"


def test_the_plain_and_quiet_options_exclude_each_other(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """One run has one form, so argparse refuses both options together."""
    with pytest.raises(SystemExit) as caught:
        main(["run", *PORTS, "--plain", "--quiet"])

    assert caught.value.code == ARGPARSE_USAGE_ERROR
    assert "not allowed with" in capsys.readouterr().err


def test_the_display_changes_no_command_to_a_node(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Both nodes get the same commands with the display on and off."""
    monkeypatch.setattr(bolis.cli, "generate_seed", lambda: 1)
    sent = {}
    build = bolis.console.build_display
    for form in Form:
        out = tmp_path / form.value
        out.mkdir()
        run_id = ["--run-id", str(STATED_RUN_ID)]
        with monkeypatch.context() as patcher:
            lines = attach_fake_nodes(patcher)
            patcher.setattr(
                bolis.console,
                "build_display",
                lambda _form, *rest, chosen=form: build(chosen, *rest),
            )
            assert main(["run", *PORTS, "--out", str(out), *run_id]) == 0
        sent[form] = {role: line.sent for role, line in lines.items()}

    assert sent[Form.LIVE] == sent[Form.PLAIN] == sent[Form.QUIET]
    goes = [name for name, _fields in sent[Form.LIVE]["sender"] if name == "go"]
    assert len(goes) == EXPECTED_DEFAULT_PLAN_CELL_COUNT


def test_main_run_opens_no_port_for_a_plan(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A user without a bench still reads the plan that a run would follow."""

    def refuse(_port: str) -> str:
        message = "the plan must not open a port"
        raise AssertionError(message)

    monkeypatch.setattr(bolis.transport, "read_hello_line", refuse)

    assert main(["run", *PORTS, "--print-plan"]) == 0
    assert "bolis run plan" in capsys.readouterr().out


def test_main_run_stops_when_the_two_nodes_differ_in_firmware(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """The host refuses a mismatched pair before the first cell."""
    attach_fake_nodes(
        monkeypatch,
        hellos=(hello_line(), hello_line(elf_sha256=OTHER_ELF_SHA256)),
    )

    status = main(["run", *PORTS, "--out", str(tmp_path)])

    assert status == 1
    assert "firmware" in capsys.readouterr().err
    assert not list(tmp_path.glob("*.json"))


def test_the_default_plan_carries_the_cell_count_of_its_record() -> None:
    """The default plan holds 90 swept cells and 18 baseline repeats."""
    plan = build_cell_plan(run_args(), seed=1)
    assert len(plan.cells) == EXPECTED_DEFAULT_PLAN_CELL_COUNT
    assert plan.frames_per_cell == EXPECTED_FRAMES_PER_CELL


def test_every_plan_follows_the_payload_limit_of_the_nodes() -> None:
    """The plan sweeps the v2.0 list and holds no other size than the baseline."""
    plan = build_cell_plan(run_args(), seed=1)
    assert plan.payload_limit_bytes == EXPECTED_PAYLOAD_LIMIT_BYTES
    text = format_plan(plan, "broadcast")
    assert payload_sizes_in(text) == {
        *EXPECTED_PAYLOAD_BYTES,
        EXPECTED_FALLBACK_PAYLOAD_BYTES,
    }


def test_the_plan_states_the_seed_that_shuffled_it() -> None:
    """The plan carries the seed, so a reader can rebuild the cell order."""
    plan = build_cell_plan(run_args(), seed=FIXED_SEED)
    assert plan.seed == FIXED_SEED
    assert f"Shuffle seed: {FIXED_SEED}" in format_plan(plan, "broadcast")


def test_generate_seed_stays_inside_its_width() -> None:
    """The generated seed fits the stated number of bits."""
    for _ in range(100):
        assert 0 <= generate_seed() < 2**EXPECTED_SEED_BITS


def test_the_run_command_accepts_no_seed_option() -> None:
    """The run command generates the seed, so it takes no seed from the user."""
    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["run", *PORTS, "--seed", "1"])


def test_every_number_that_the_plan_header_states_carries_a_label() -> None:
    """A reader of the plan can tell the origin of each number it states."""
    plan = build_cell_plan(run_args(user_baseline=Baseline(6, 20, 500)), seed=1)
    text = format_plan(plan, "broadcast")
    header, _, table = text.partition("Cells, in the order one pass visits them.")

    for line in header.splitlines():
        if any(character.isdigit() for character in line):
            assert "[configured]" in line, line

    # The cell table states its label once, for every number below it, rather
    # than three times on each of its 108 lines.
    assert "[configured]" in table.splitlines()[0]


def test_the_plan_states_no_mac_address() -> None:
    """The output names no MAC address, which follows specification section 7."""
    plan = build_cell_plan(run_args(), seed=1)
    text = format_plan(plan, "broadcast")
    assert MAC_PATTERN.search(text) is None


def test_main_reports_version(capsys: pytest.CaptureFixture[str]) -> None:
    """Bolis --version prints the version and exits with status 0."""
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])
    assert exc_info.value.code == 0
    assert "bolis" in capsys.readouterr().out


def test_main_lists_flash_and_run_in_help(capsys: pytest.CaptureFixture[str]) -> None:
    """Bolis --help lists both subcommands."""
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])
    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    assert "flash" in out
    assert "run" in out


def test_main_flash_reports_that_a_checkout_carries_no_image(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A checkout carries no manifest, so the command names that first.

    An empty directory stands for the checkout, because the case also runs against the
    wheel of a candidate, which carries an image.
    """
    monkeypatch.setattr(bolis.flasher, "FIRMWARE_DIRECTORY", tmp_path)
    status = main(["flash", *PORTS])
    assert status == 1
    err = capsys.readouterr().err
    assert "no prebuilt image" in err
    assert "a checkout does not" in err


def test_main_flash_writes_both_nodes_and_reports_what_runs_on_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command writes the image to both nodes and reads the hello of each."""
    write_firmware(tmp_path)
    backend = FakeFlashBackend()
    monkeypatch.setattr(bolis.flasher, "FIRMWARE_DIRECTORY", tmp_path)
    monkeypatch.setattr(bolis.flasher, "EsptoolBackend", lambda: backend)
    monkeypatch.setattr(bolis.transport, "read_hello_line", lambda _port: hello_line())

    status = main(["flash", *PORTS])

    assert status == 0
    assert backend.reset_ports == list(PORTS)
    out = capsys.readouterr().out
    assert "sender" in out
    assert "receiver" in out
    assert "[measured]" in out
    assert f"[1/2] sender on {PORTS[0]}: writing the esp32 image." in out
    assert f"[2/2] receiver on {PORTS[1]}: writing the esp32 image." in out


def test_main_flash_stops_when_a_node_reports_another_image(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A node whose ELF hash differs from the entry fails the check that proves it."""
    write_firmware(tmp_path)
    monkeypatch.setattr(bolis.flasher, "FIRMWARE_DIRECTORY", tmp_path)
    monkeypatch.setattr(bolis.flasher, "EsptoolBackend", FakeFlashBackend)
    monkeypatch.setattr(
        bolis.transport,
        "read_hello_line",
        lambda _port: hello_line(elf_sha256=OTHER_ELF_SHA256),
    )

    status = main(["flash", *PORTS])

    assert status == 1
    assert OTHER_ELF_SHA256 in capsys.readouterr().err


def test_main_flash_refuses_a_url_port(capsys: pytest.CaptureFixture[str]) -> None:
    """A port that pyserial would read as a URL never reaches esptool."""
    status = main(["flash", "rfc2217://10.0.0.5:4000", PORTS[1]])
    assert status == 1
    assert "URL" in capsys.readouterr().err


def test_main_run_uses_the_fallback_baseline_when_no_option_is_given(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Bolis run with no option names the fallback channel, power, and payload."""
    attach_fake_nodes(monkeypatch)
    status = main(["run", *PORTS, "--out", str(tmp_path)])
    assert status == 0
    assert (
        f"  Baseline   channel {EXPECTED_FALLBACK_CHANNEL}, 11 dBm (set "
        f"{EXPECTED_FALLBACK_POWER_SET_VALUE}), {EXPECTED_FALLBACK_PAYLOAD_BYTES} "
        "bytes\n"
    ) in capsys.readouterr().err
    document = json.loads(next(iter(tmp_path.glob("*.json"))).read_text("utf-8"))
    assert document["setup"]["baseline_source"] == "fallback"


def test_main_run_rejects_a_channel_outside_the_range(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Bolis run with an out-of-range channel exits non-zero and names the value."""
    status = main(["run", *PORTS, "--channel", "99"])
    assert status == ARGPARSE_USAGE_ERROR
    assert "99" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("option", "value"),
    [
        ("--limit", "250"),
        ("--limit", "1470"),
        ("--plan", "grid"),
        ("--plan", "default"),
    ],
)
def test_main_run_refuses_the_options_that_left_it(
    option: str, value: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Neither option selects a plan, whatever value it states."""
    with pytest.raises(SystemExit) as exc_info:
        main(["run", *PORTS, option, value, "--print-plan"])
    assert exc_info.value.code == ARGPARSE_USAGE_ERROR
    captured = capsys.readouterr()
    assert option in captured.err
    assert "bolis run plan" not in captured.out


def test_the_help_of_run_names_neither_option_that_left_it(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The help text offers the options that reach the nodes alone."""
    with pytest.raises(SystemExit) as exc_info:
        main(["run", "--help"])
    assert exc_info.value.code == 0
    words = capsys.readouterr().out.replace("]", " ").split()
    assert "--mode" in words
    assert "--limit" not in words
    assert "--plan" not in words
    assert "grid" not in words


def test_main_flash_rejects_two_equal_ports(capsys: pytest.CaptureFixture[str]) -> None:
    """Bolis flash with the same port twice exits non-zero and names the port."""
    status = main(["flash", "/dev/ttyUSB0", "/dev/ttyUSB0"])
    assert status == ARGPARSE_USAGE_ERROR
    assert "ttyUSB0" in capsys.readouterr().err


def list_two_boards(monkeypatch: pytest.MonkeyPatch) -> None:
    """Gives this machine two boards, whatever a cable connects to it."""
    ports = [UsbPort(port, "USB Serial") for port in PORTS]
    monkeypatch.setattr(bolis.transport, "list_usb_ports", lambda: ports)


def test_bolis_without_a_command_states_the_steps(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A user who types the name alone learns what to type next."""
    assert main([]) == 0

    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out.startswith("Bolis measures frame loss")
    for command in ("bolis flash /dev/", "bolis run /dev/"):
        assert command in captured.out


@pytest.mark.parametrize("command", ["run", "flash"])
@pytest.mark.parametrize("typed", [(), PORTS[1:]])
def test_a_command_without_its_ports_lists_them(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
    typed: tuple[str, ...],
) -> None:
    """The answer opens no port, and it ends with a command to copy."""
    list_two_boards(monkeypatch)
    monkeypatch.delattr(bolis.transport, "open_serial_port")

    assert main([command, *typed]) == ARGPARSE_USAGE_ERROR

    captured = capsys.readouterr()
    assert captured.out == ""
    first, second = PORTS[::-1] if typed else PORTS
    assert captured.err.startswith(f"bolis {command} needs two serial ports")
    assert captured.err.endswith(f"Try:  bolis {command} {first} {second}\n")


@pytest.mark.parametrize("command", ["run", "flash"])
def test_the_help_shows_both_ports_as_necessary(
    capsys: pytest.CaptureFixture[str], command: str
) -> None:
    """The usage text marks an optional argument with brackets."""
    with pytest.raises(SystemExit):
        main([command, "--help"])

    out = capsys.readouterr().out
    assert "sender_port receiver_port" in out
    assert "[sender_port]" not in out


@pytest.mark.parametrize(
    ("argv", "failed", "prog"),
    [
        (["rum"], "invalid choice: 'rum'", "bolis"),
        (["run", *PORTS, "--channel", "x"], "invalid int value: 'x'", "bolis run"),
        (["pair", "one.json"], "required: other_record", "bolis pair"),
    ],
)
def test_a_wrong_argument_draws_two_lines(
    capsys: pytest.CaptureFixture[str], argv: list[str], failed: str, prog: str
) -> None:
    """The error stands first, and no list of options pushes it away."""
    with pytest.raises(SystemExit) as caught:
        main(argv)

    assert caught.value.code == ARGPARSE_USAGE_ERROR
    first, second = capsys.readouterr().err.splitlines()
    assert first.startswith(f"{prog}: ")
    assert failed in first
    assert second == f'Run "{prog} --help" for every option.'


def test_a_wrong_value_names_the_help(capsys: pytest.CaptureFixture[str]) -> None:
    """A value outside its range draws the same second line."""
    assert main(["run", *PORTS, "--power", "45"]) == ARGPARSE_USAGE_ERROR

    first, second = capsys.readouterr().err.splitlines()
    assert "45" in first
    assert second == 'Run "bolis run --help" for every option.'


def test_a_port_that_does_not_open_lists_the_ports(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """The error names the port, the data, the check, the ports, and the system."""

    def refuse(port: str) -> None:
        raise BolisPortError(port, "[Errno 2] No such file")

    list_two_boards(monkeypatch)
    monkeypatch.setattr(bolis.transport, "open_serial_port", refuse)

    assert main(["run", "/dev/nope", PORTS[1], "--out", str(tmp_path)]) == 1

    lines = capsys.readouterr().err.splitlines()
    assert lines[0] == "bolis: the host did not open the port /dev/nope."
    assert lines[1] == "Bolis wrote no file."
    assert lines[2].startswith("Check the name of the port")
    assert f"  {PORTS[0]}   USB Serial" in lines
    assert lines[-1] == "The system reported: [Errno 2] No such file"


@pytest.mark.parametrize(
    ("number", "advice"),
    [
        (errno.EACCES, "Add your user to the group that owns the port"),
        (errno.ENOENT, "Check the name of the port and the USB cable"),
    ],
)
def test_both_commands_state_the_same_advice_for_a_port(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    number: int,
    advice: str,
) -> None:
    """One cause draws one advice, whichever library opened the port."""

    class RefusedSerial:
        """A serial port that the system does not open."""

        def __init__(self, port: str | None = None, **_options: object) -> None:
            """Opens the port at once when the caller names it, as pyserial does."""
            if port is not None:
                self.open()

        def open(self) -> None:
            """Raises what pyserial raises for a port that does not open."""
            raise serial.SerialException(number, "could not open port")

    write_firmware(tmp_path)
    list_two_boards(monkeypatch)
    monkeypatch.setattr(bolis.flasher, "FIRMWARE_DIRECTORY", tmp_path)
    monkeypatch.setattr(serial, "Serial", RefusedSerial)

    assert main(["flash", *PORTS]) == 1
    flash_lines = capsys.readouterr().err.splitlines()
    assert main(["run", *PORTS, "--out", str(tmp_path)]) == 1
    run_lines = capsys.readouterr().err.splitlines()

    start = flash_lines.index(
        f"bolis: Bolis did not detect the chip of the board on {PORTS[0]}."
    )
    assert flash_lines[start + 1] == f"Bolis wrote nothing to the board on {PORTS[0]}."
    assert flash_lines[start + 2].startswith(advice)
    assert run_lines[0] == f"bolis: the host did not open the port {PORTS[0]}."
    assert run_lines[2] == flash_lines[start + 2]


def test_a_board_that_does_not_answer_is_named(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """The error states which of the two boards is silent and what to type."""
    silent = BolisTimeoutError("hello", 0, 2.0, 2)
    attach_fake_nodes(monkeypatch, receiver_error=silent)

    assert main(["run", *PORTS, "--out", str(tmp_path)]) == 1

    lines = capsys.readouterr().err.splitlines()
    assert lines[0] == f"bolis: the receiver on {PORTS[1]} did not answer."
    assert lines[1] == "Bolis wrote no file."
    assert any(line.startswith("Otherwise, write the firmware") for line in lines)
    assert f"  bolis flash {PORTS[0]} {PORTS[1]}" in lines
    assert lines[-1] == f"The host reported: {silent}"


def test_a_board_of_another_version_draws_the_flash_command(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """A board that speaks another contract needs the firmware of this host."""
    old = BolisError("the node states proto 1.")
    attach_fake_nodes(monkeypatch, receiver_error=old)

    assert main(["run", *PORTS, "--out", str(tmp_path)]) == 1

    lines = capsys.readouterr().err.splitlines()
    assert lines[0] == f"bolis: this host cannot use the receiver on {PORTS[1]}."
    assert f"  bolis flash {PORTS[0]} {PORTS[1]}" in lines
    assert lines[-1] == "The host reported: the node states proto 1."


def test_a_lost_cable_keeps_the_finished_cells(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """A board that goes away stops the run, and the record holds the rest."""
    lost = BolisPortLostError(PORTS[0], "device disconnected")
    attach_fake_nodes(monkeypatch, interrupted_go=6, go_error=lost)

    assert main(["run", *PORTS, "--out", str(tmp_path), "--quiet"]) == 1

    document = read_only_record(tmp_path)
    assert document["run"]["status"] == "stopped"
    assert [entry["cell_id"] for entry in document["cells"]] == list(range(5))
    assert PORTS[0] not in json.dumps(document)

    captured = capsys.readouterr()
    assert captured.out.startswith("5 of 108 cells are saved.\n")
    assert captured.err.splitlines() == [
        "Failed: the run stopped in cell 6, because the host lost the serial port of "
        "a board.",
        f"Check the USB cable of the board on {PORTS[0]}, and run the command again.",
        "The system reported: device disconnected",
    ]


def test_an_error_that_bolis_does_not_expect_names_the_page_for_reports(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """The error states the data, where to report it, and its type."""
    attach_fake_nodes(monkeypatch, interrupted_go=2, go_error=KeyError("rssi"))

    assert main(["run", *PORTS, "--out", str(tmp_path), "--quiet"]) == 1

    lines = capsys.readouterr().err.splitlines()
    assert lines[0].startswith("bolis: an error that Bolis does not expect")
    assert lines[1] == "Bolis wrote no file."
    assert "/issues" in lines[2]
    assert lines[3] == "KeyError: 'rssi'"
    assert not list(tmp_path.iterdir())


def test_a_report_that_fails_states_that_the_record_is_saved(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """The record holds the run, so its path is what a user needs."""

    def refuse(_document: object, _directory: Path) -> Path:
        raise BolisError("the host did not write the report.")

    attach_fake_nodes(monkeypatch)
    monkeypatch.setattr(bolis.report, "write_report", refuse)

    assert main(["run", *PORTS, "--out", str(tmp_path), "--quiet"]) == 1

    (record,) = tmp_path.glob("*.json")
    lines = capsys.readouterr().err.splitlines()
    assert lines[1] == f"The run record is saved: {record}"
