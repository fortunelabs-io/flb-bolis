"""Tests for the orchestrator of one run.

Every case runs with no serial port and with no node. The orchestrator drives
two transports, so a case scripts the replies of each one and checks the
order of the commands and the record that the run produces.
"""

import math
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import jsonschema
import pytest
from examples import EXPECTED_BINS, RSSI_KEYS, assert_equals_reference

from bolis import BolisError
from bolis.orchestrator import (
    BROADCAST,
    CELL_ATTEMPTS,
    STATE_LOST_CODE,
    UNICAST,
    Bench,
    BolisCellStoppedError,
    BolisRunError,
    Orchestrator,
    build_cells,
    build_declared,
    build_firmware,
    build_nodes,
    build_run,
    build_setup,
)
from bolis.protocol import BolisNodeError, Hello
from bolis.record import BolisRecordError, load_schema, validate_record
from bolis.sweep import PAYLOAD_LIMIT_BYTES_V2, CellPlan, build_plan
from bolis.transport import BolisPassSilentError, BolisTimeoutError

# Six hexadecimal pairs joined by colons. A role reply carries a MAC address,
# and no record may state one.
MAC_PATTERN = re.compile(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}")

RECEIVER_MAC = "aa:bb:cc:dd:ee:ff"

# The run ID that these cases send in the role command.
RUN_ID = 7

# The condition of the one cell that these cases run.
CONDITION = {
    "channel": 1,
    "power_set_value": 44,
    "payload_bytes": 128,
    "frames": 2000,
}

PACKETS_SENT = 2000
PACKETS_RECEIVED = 1987
MESSAGES_SENT = 2000
MESSAGES_COMPLETE = 1987
CALLBACK_FAILED = 3

# The frame count of the one progress reply of a scripted pass.
HALF_PASS = 1000


class FakeReply:
    """One decoded reply, with the fields that a node stated."""

    def __init__(self, fields: dict[str, Any]) -> None:
        """Holds the fields of one reply.

        Args:
            fields: Every key that the envelope does not own.
        """
        self.fields = fields


class FakeTransport:
    """A transport that answers from a script and records what it was sent."""

    def __init__(self, replies: dict[str, Any] | None = None) -> None:
        """Scripts the reply of each command name.

        Args:
            replies: One entry per command name. A value that is an exception
                is raised instead of returned.
        """
        self.replies = replies or {}
        self.sent: list[tuple[str, dict[str, Any]]] = []

    def command(self, name: str, fields: dict[str, Any] | None = None) -> FakeReply:
        """Records one command and returns its scripted reply."""
        self.sent.append((name, dict(fields or {})))
        answer = self.replies.get(name, {})
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, list):
            answer = answer.pop(0)
            if isinstance(answer, Exception):
                raise answer
        return FakeReply(dict(answer))

    def run_pass(
        self,
        fields: dict[str, Any],
        on_progress: Callable[[FakeReply], None] | None = None,
    ) -> FakeReply:
        """Records one go command, reports half of it, and returns its reply."""
        self.sent.append(("go", dict(fields)))
        if on_progress is not None:
            on_progress(FakeReply({"done": False, "frames_sent": HALF_PASS}))
        answer = self.replies.get("go", {})
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, list):
            answer = answer.pop(0)
            if isinstance(answer, Exception):
                raise answer
        return FakeReply(dict(answer))


def refusal(command: str) -> BolisNodeError:
    """Builds the refusal of a node that does not hold the state it needs."""
    return BolisNodeError(command, 3, STATE_LOST_CODE)


def silence() -> BolisPassSilentError:
    """Builds the error of a pass that stops reporting."""
    return BolisPassSilentError(3, 3.0, 700)


class NodeModel(FakeTransport):
    """A node that keeps its role and its cell as `bol_node.c` does.

    A reset clears both. The node then refuses `cell` until it holds a role,
    and `go` and `stats` until it holds the cell and the pass that they name.
    """

    def __init__(self, replies: dict[str, Any]) -> None:
        """Holds the replies of a node that has the state it needs.

        Args:
            replies: One entry per command name.
        """
        super().__init__(replies)
        self.has_role = False
        self.armed: tuple[int, str] | None = None
        # What happens during each go command of a sender, in order. A go
        # command past the end of the list runs to its end.
        self.events: list[Callable[[], None]] = []

    def reset(self) -> None:
        """Starts the node again, which clears the state that the host sent."""
        self.has_role = False
        self.armed = None

    def command(self, name: str, fields: dict[str, Any] | None = None) -> FakeReply:
        """Answers one command, or refuses it when its state is missing."""
        given = dict(fields or {})
        state = (given.get("cell_id"), given.get("pass"))
        if (name == "cell" and not self.has_role) or (
            name == "stats" and self.armed != state
        ):
            self.sent.append((name, given))
            raise refusal(name)
        reply = super().command(name, fields)
        if name == "role":
            self.has_role = True
            self.armed = None
        if name == "cell":
            self.armed = (given["cell_id"], given["pass"])
        return reply

    def run_pass(
        self,
        fields: dict[str, Any],
        on_progress: Callable[[FakeReply], None] | None = None,
    ) -> FakeReply:
        """Runs one pass, and falls silent when the sender resets during it."""
        if self.armed != (fields["cell_id"], fields["pass"]):
            self.sent.append(("go", dict(fields)))
            raise refusal("go")
        reply = super().run_pass(fields, on_progress)
        if self.events:
            self.events.pop(0)()
        if self.armed is None:
            raise silence()
        return reply


def sender_stats(**overrides: object) -> dict[str, Any]:
    """Builds the fields of a sender stats reply."""
    fields: dict[str, Any] = {
        "messages_sent": MESSAGES_SENT,
        "packets_sent": PACKETS_SENT,
        "callback_ok": PACKETS_SENT - CALLBACK_FAILED,
        "callback_failed": CALLBACK_FAILED,
        "no_mem_events": 0,
        "rejected_lines": 0,
        "send_to_callback_us_histogram": [0] * EXPECTED_BINS,
        "send_errors": [{"err": "ESP_ERR_ESPNOW_NO_MEM", "count": 3}],
    }
    fields.update(overrides)
    return fields


def receiver_stats(**overrides: object) -> dict[str, Any]:
    """Builds the fields of a receiver stats reply."""
    fields: dict[str, Any] = {
        "packets_received": PACKETS_RECEIVED,
        "duplicates": 0,
        "foreign_packets": 0,
        "messages_complete": MESSAGES_COMPLETE,
        "messages_incomplete": 13,
        "corrupt_packets": 0,
        "dropped_packets": 0,
        "rejected_lines": 0,
        "loss_run_length_histogram": [0] * EXPECTED_BINS,
        "rssi_min_dbm": -71.0,
        "rssi_mean_dbm": -63.5,
        "rssi_max_dbm": -58.0,
    }
    fields.update(overrides)
    return fields


def receiver_stats_without_packets(**overrides: object) -> dict[str, Any]:
    """Builds the stats reply of a receiver that received no packet."""
    fields = receiver_stats(packets_received=0, messages_complete=0)
    for key in RSSI_KEYS:
        del fields[key]
    fields.update(overrides)
    return fields


def without(fields: dict[str, Any], key: str) -> dict[str, Any]:
    """Drops one key from the fields of a reply."""
    return {name: value for name, value in fields.items() if name != key}


def read_back() -> dict[str, Any]:
    """Builds the fields of a cell reply."""
    return {
        "cell_id": 0,
        "channel": 1,
        "payload_bytes": 128,
        "power_set_value_read_back": 44,
    }


# A power set value that differs from the one that the host asks for, so a case
# can separate what a node reported from what the host asked for.
REPORTED_POWER = 40


def reported_read_back() -> dict[str, Any]:
    """Builds the fields of a cell reply whose power is not the requested one."""
    return {**read_back(), "power_set_value_read_back": REPORTED_POWER}


# The read-back section of an attempt whose receiver gave that reply.
REPORTED_SECTION = {
    "channel": {"value": 1, "label": "measured"},
    "payload_bytes": {"value": 128, "label": "measured"},
    "power_set_value_read_back": {"value": REPORTED_POWER, "label": "measured"},
}


def pair(
    sender_extra: dict[str, Any] | None = None,
    receiver_extra: dict[str, Any] | None = None,
) -> tuple[FakeTransport, FakeTransport]:
    """Builds one pair of transports that answer a whole pass.

    Args:
        sender_extra: Replies to add or replace on the sender.
        receiver_extra: Replies to add or replace on the receiver.

    Returns:
        The sender and the receiver, in that order.
    """
    sender = FakeTransport(
        {
            "role": {"role": "sender", "mac": "11:22:33:44:55:66"},
            "cell": read_back(),
            "go": {"cell_id": 0, "done": True, "frames_sent": PACKETS_SENT},
            "stats": sender_stats(),
        }
    )
    receiver = FakeTransport(
        {
            "role": {"role": "receiver", "mac": RECEIVER_MAC},
            "cell": read_back(),
            "stats": receiver_stats(),
        }
    )
    sender.replies.update(sender_extra or {})
    receiver.replies.update(receiver_extra or {})
    return sender, receiver


def orchestrator(sender: FakeTransport, receiver: FakeTransport) -> Orchestrator:
    """Builds an orchestrator that waits for nothing."""
    return Orchestrator(sender, receiver, sleep=lambda _seconds: None)


def hello(role_chip: str = "esp32") -> Hello:
    """Builds the condition that a node states."""
    return Hello(
        chip=role_chip,
        chip_revision=301,
        idf_version="v5.5.4",
        espnow_version=2,
        payload_limit_bytes=1470,
        bolis_version="0.1.0",
        firmware_path="prebuilt",
        elf_sha256="ab" * 32,
        bluetooth_controller="disabled",
        country_code="01",
    )


def test_the_receiver_takes_its_role_before_the_sender() -> None:
    """The MAC address of the receiver reaches the sender as peer_mac."""
    sender, receiver = pair()

    orchestrator(sender, receiver).assign_roles(RUN_ID)

    assert receiver.sent[0][0] == "role"
    assert receiver.sent[0][1] == {"role": "receiver", "run_id": RUN_ID}
    assert sender.sent[0][1]["peer_mac"] == RECEIVER_MAC
    assert sender.sent[0][1]["run_id"] == RUN_ID


def test_a_receiver_that_states_no_address_stops_the_run() -> None:
    """The sender cannot address a unicast pass without the peer address."""
    sender, receiver = pair(receiver_extra={"role": {"role": "receiver"}})

    with pytest.raises(BolisRunError, match="MAC address"):
        orchestrator(sender, receiver).assign_roles(RUN_ID)


def test_the_receiver_takes_the_cell_before_the_sender() -> None:
    """The receiver listens on the new channel before the first frame."""
    sender, receiver = pair()

    orchestrator(sender, receiver).run_cell(0, CONDITION, BROADCAST)

    assert [name for name, _ in receiver.sent] == ["cell", "stats"]
    assert [name for name, _ in sender.sent] == ["cell", "go", "stats"]


def test_the_cell_command_carries_the_pass_and_the_frame_budget() -> None:
    """A receiver arms from the cell command, so that command states both."""
    sender, receiver = pair()

    orchestrator(sender, receiver).run_cell(0, CONDITION, BROADCAST)

    cell_name, cell_fields = receiver.sent[0]
    assert cell_name == "cell"
    assert cell_fields["pass"] == BROADCAST
    assert cell_fields["frames"] == CONDITION["frames"]
    # Both nodes take one mapping, so the sender reads the same condition.
    assert sender.sent[0] == ("cell", cell_fields)


def test_the_cell_and_the_go_of_one_pass_state_one_frame_budget() -> None:
    """A budget that differs arms a receiver for frames that never arrive."""
    sender, receiver = pair()

    orchestrator(sender, receiver).run_cell(0, CONDITION, UNICAST)

    budgets = [
        fields["frames"] for name, fields in sender.sent if name in {"cell", "go"}
    ]
    assert budgets == [CONDITION["frames"]] * 4


def test_each_pass_of_a_unicast_run_arms_the_receiver_for_that_pass() -> None:
    """A unicast run applies the cell once per pass, naming each one."""
    sender, receiver = pair()

    orchestrator(sender, receiver).run_cell(0, CONDITION, UNICAST)

    passes = [fields["pass"] for name, fields in receiver.sent if name == "cell"]
    assert passes == [BROADCAST, UNICAST]


def test_the_host_waits_before_it_reads_the_counters() -> None:
    """A settle time catches late frames before the receiver reports."""
    sender, receiver = pair()
    waits: list[float] = []
    runner = Orchestrator(sender, receiver, sleep=waits.append, settle_s=0.25)

    runner.run_cell(0, CONDITION, BROADCAST)

    assert waits == [0.25]


def test_a_broadcast_run_sends_one_pass() -> None:
    """Every run carries a broadcast pass."""
    sender, receiver = pair()

    entries = orchestrator(sender, receiver).run_cell(0, CONDITION, BROADCAST)

    assert [entry["pass"] for entry in entries] == [BROADCAST]


def test_a_unicast_run_sends_the_broadcast_pass_first() -> None:
    """A unicast pass follows the broadcast pass of the same cell."""
    sender, receiver = pair()

    entries = orchestrator(sender, receiver).run_cell(0, CONDITION, UNICAST)

    assert [entry["pass"] for entry in entries] == [BROADCAST, UNICAST]


def test_a_broadcast_pass_states_its_first_attempt_loss() -> None:
    """The share divides the packets that the receiver missed."""
    sender, receiver = pair()

    entry = orchestrator(sender, receiver).run_cell(0, CONDITION, BROADCAST)[0]

    expected = (PACKETS_SENT - PACKETS_RECEIVED) / PACKETS_SENT
    assert entry["first_attempt_loss"]["ratio"]["value"] == expected
    assert "post_retry_loss" not in entry


def test_a_unicast_pass_states_its_post_retry_loss() -> None:
    """The share divides the send callbacks that failed."""
    sender, receiver = pair()

    entries = orchestrator(sender, receiver).run_cell(0, CONDITION, UNICAST)
    unicast = entries[1]

    assert (
        unicast["post_retry_loss"]["ratio"]["value"] == CALLBACK_FAILED / PACKETS_SENT
    )
    assert "first_attempt_loss" not in unicast


def test_every_pass_states_its_message_loss() -> None:
    """A message that produced no fragment counts as lost."""
    sender, receiver = pair()

    entry = orchestrator(sender, receiver).run_cell(0, CONDITION, BROADCAST)[0]

    expected = (MESSAGES_SENT - MESSAGES_COMPLETE) / MESSAGES_SENT
    assert entry["message_loss"]["ratio"]["value"] == expected


def test_each_loss_quantity_equals_the_reference() -> None:
    """Each quantity takes its own counters, and its values equal the reference.

    The counters state three different losses over two totals, so a quantity
    that reads the counters of another one fails.
    """
    sender, receiver = pair(
        sender_extra={
            "stats": sender_stats(
                packets_sent=1998,
                messages_sent=666,
                callback_ok=1995,
                callback_failed=3,
            )
        },
        receiver_extra={
            "stats": receiver_stats(
                packets_received=1985, messages_complete=655, messages_incomplete=11
            )
        },
    )

    broadcast, unicast = orchestrator(sender, receiver).run_cell(0, CONDITION, UNICAST)

    assert_equals_reference(broadcast["first_attempt_loss"], 13, 1998)
    assert_equals_reference(broadcast["message_loss"], 11, 666)
    assert_equals_reference(unicast["post_retry_loss"], 3, 1998)
    assert_equals_reference(unicast["message_loss"], 11, 666)


def test_a_cell_that_lost_no_message_states_no_message_loss() -> None:
    """A pass whose every message completed reads a message loss of 0."""
    sender, receiver = pair(
        receiver_extra={
            "stats": receiver_stats(
                packets_received=PACKETS_SENT,
                messages_complete=MESSAGES_SENT,
                messages_incomplete=0,
            )
        }
    )

    entry = orchestrator(sender, receiver).run_cell(0, CONDITION, BROADCAST)[0]

    assert entry["message_loss"]["ratio"]["value"] == 0
    assert entry["message_loss"]["ratio"]["label"] == "derived"


def test_the_frame_count_comes_from_the_reply_that_ended_the_pass() -> None:
    """The sender states the frames it sent when the pass ends."""
    sender, receiver = pair(
        sender_extra={"go": {"cell_id": 0, "done": True, "frames_sent": 1999}}
    )

    entry = orchestrator(sender, receiver).run_cell(0, CONDITION, BROADCAST)[0]

    assert entry["sender"]["frames_sent"] == {"value": 1999, "label": "measured"}


# What the transport raises in the two failures that invalidate an attempt, and
# the text that the record states for each one.
FAILED_ATTEMPTS = (
    pytest.param(refusal("go"), "the sender started again", id="reset"),
    pytest.param(silence(), str(silence()), id="silence"),
)


def one_failed_go(error: BolisError) -> list[Any]:
    """Scripts a pass that fails once and then runs to its end."""
    return [error, {"cell_id": 0, "done": True, "frames_sent": PACKETS_SENT}]


def model_pair() -> tuple[NodeModel, NodeModel]:
    """Builds one pair of node models that answer a whole pass."""
    sender, receiver = pair()
    return NodeModel(sender.replies), NodeModel(receiver.replies)


def model_run(
    sender: NodeModel, receiver: NodeModel, mode: str = BROADCAST
) -> list[dict[str, Any]]:
    """Assigns the roles and runs one cell over a pair of node models."""
    runner = orchestrator(sender, receiver)
    runner.assign_roles(RUN_ID)
    return runner.run_cell(0, CONDITION, mode)


def names_of(node: FakeTransport) -> list[str]:
    """Returns the name of each command that a node took, in order."""
    return [name for name, _ in node.sent]


def test_a_reset_of_the_sender_costs_one_rerun() -> None:
    """The pass falls silent, and the refusal of stats names the reset."""
    sender, receiver = model_pair()
    sender.events = [sender.reset]

    failed, rerun = model_run(sender, receiver)

    assert "the sender started again" in failed["invalid_reason"]
    assert "'stats'" in failed["invalid_reason"]
    assert rerun["valid"] is True
    attempt = ["role", "cell", "go", "stats"]
    assert names_of(sender) == attempt * CELL_ATTEMPTS
    assert names_of(receiver) == ["role", "cell"] * CELL_ATTEMPTS + ["stats"]


def test_a_reset_of_the_receiver_costs_one_rerun() -> None:
    """The pass runs to its end, and the receiver then refuses stats."""
    sender, receiver = model_pair()
    sender.events = [receiver.reset]

    failed, rerun = model_run(sender, receiver)

    assert "the receiver started again" in failed["invalid_reason"]
    assert "receiver" not in failed
    assert rerun["valid"] is True
    assert names_of(receiver) == ["role", "cell", "stats"] * CELL_ATTEMPTS


def test_a_reset_of_both_nodes_in_one_pass_costs_one_rerun() -> None:
    """Both nodes take their roles again, so the second reset costs nothing."""
    sender, receiver = model_pair()

    def reset_both() -> None:
        sender.reset()
        receiver.reset()

    sender.events = [reset_both]

    entries = model_run(sender, receiver)

    assert [entry["valid"] for entry in entries] == [False, True]


@pytest.mark.parametrize("node", ["sender", "receiver"])
def test_a_second_reset_leaves_the_pass_invalid_and_the_run_goes_on(node: str) -> None:
    """The next pass takes its roles first, so the node accepts its cell."""
    sender, receiver = model_pair()
    reset = {"sender": sender, "receiver": receiver}[node].reset
    sender.events = [reset, reset]

    entries = model_run(sender, receiver, UNICAST)

    assert [(entry["pass"], entry["valid"]) for entry in entries] == [
        (BROADCAST, False),
        (BROADCAST, False),
        (UNICAST, True),
    ]
    assert names_of(receiver).count("role") == CELL_ATTEMPTS + 1


def test_the_next_cell_takes_the_roles_after_a_second_reset() -> None:
    """The host remembers the failed attempt past the end of its cell."""
    sender, receiver = model_pair()
    sender.events = [sender.reset, sender.reset]
    runner = orchestrator(sender, receiver)
    runner.assign_roles(RUN_ID)
    runner.run_cell(0, CONDITION, BROADCAST)
    sender.sent.clear()

    entries = runner.run_cell(1, CONDITION, BROADCAST)
    runner.run_cell(2, CONDITION, BROADCAST)

    assert [entry["valid"] for entry in entries] == [True]
    attempt = ["cell", "go", "stats"]
    assert names_of(sender) == ["role", *attempt, *attempt]


@pytest.mark.parametrize("node", ["sender", "receiver"])
def test_a_reset_between_two_passes_costs_the_first_attempt(node: str) -> None:
    """The node refuses the next cell, and that refusal names the reset."""
    sender, receiver = model_pair()
    runner = orchestrator(sender, receiver)
    runner.assign_roles(RUN_ID)
    {"sender": sender, "receiver": receiver}[node].reset()

    failed, rerun = runner.run_cell(0, CONDITION, BROADCAST)

    assert f"the {node} started again" in failed["invalid_reason"]
    assert "'cell'" in failed["invalid_reason"]
    assert rerun["valid"] is True


def stall() -> None:
    """Stops the replies of a pass, and leaves the state of the node."""
    raise silence()


# What a sender that did not reset can answer to the stats command after a
# silent pass. The second one lacks every counter, and the host checks none.
@pytest.mark.parametrize(
    "answer",
    [
        sender_stats(),
        {},
        BolisNodeError("stats", 4, "ESP_ERR_INVALID_SIZE"),
    ],
    ids=["counters", "faulty reply", "another error"],
)
def test_a_sender_that_stalls_costs_one_rerun(answer: object) -> None:
    """Any reply other than the refusal of a reset states silence."""
    sender, receiver = model_pair()
    sender.events = [stall]
    sender.replies["stats"] = [answer, sender_stats()]

    failed, rerun = model_run(sender, receiver)

    assert failed["invalid_reason"] == str(silence())
    assert rerun["valid"] is True


def test_a_sender_that_stalls_twice_stops_the_run() -> None:
    """A second silence ends the run, and the record holds both attempts."""
    sender, receiver = model_pair()
    sender.events = [stall, stall]

    with pytest.raises(BolisCellStoppedError, match="700 frames") as caught:
        model_run(sender, receiver)

    reasons = [entry["invalid_reason"] for entry in caught.value.entries]
    assert reasons == [str(silence())] * CELL_ATTEMPTS


def test_a_silent_rerun_that_ends_in_a_reset_does_not_stop_the_run() -> None:
    """A reset in the rerun leaves the pass invalid after a first silence."""
    sender, receiver = model_pair()
    sender.events = [stall, sender.reset]

    entries = model_run(sender, receiver)

    assert [entry["valid"] for entry in entries] == [False, False]
    assert entries[0]["invalid_reason"] == str(silence())
    assert "the sender started again" in entries[1]["invalid_reason"]


def test_a_sender_that_answers_nothing_after_a_silent_pass_stops_the_run() -> None:
    """The attempt ended in silence, and the record keeps it."""
    sender, receiver = model_pair()
    sender.events = [stall]
    sender.replies["stats"] = BolisTimeoutError("stats", 5, 2.0, 2)

    with pytest.raises(BolisCellStoppedError, match="answered no 'stats'") as caught:
        model_run(sender, receiver)

    (entry,) = caught.value.entries
    assert entry["valid"] is False
    assert entry["invalid_reason"] == str(silence())
    assert names_of(receiver) == ["role", "cell"]


@pytest.mark.parametrize("command", ["cell", "go", "stats"])
def test_a_refusal_with_another_code_stops_the_run(command: str) -> None:
    """Only one code names a reset, so every other one is an error."""
    error = BolisNodeError(command, 3, "ESP_ERR_ESPNOW_CHAN")
    sender, receiver = pair(sender_extra={command: error})
    runner = orchestrator(sender, receiver)
    runner.assign_roles(RUN_ID)

    with pytest.raises(BolisCellStoppedError, match="ESP_ERR_ESPNOW_CHAN") as caught:
        runner.run_cell(0, CONDITION, BROADCAST)

    assert caught.value.entries == []


def test_a_role_that_is_refused_names_no_reset() -> None:
    """The role command needs no state, so its refusal is an error."""
    sender, receiver = pair(receiver_extra={"role": refusal("role")})

    with pytest.raises(BolisNodeError, match="'role'"):
        orchestrator(sender, receiver).assign_roles(RUN_ID)


def test_the_roles_after_a_reset_carry_the_run_id_of_the_run() -> None:
    """A sender with another run ID would send frames that count as foreign."""
    sender, receiver = model_pair()
    sender.events = [sender.reset]

    entries = model_run(sender, receiver)

    roles = [fields for name, fields in sender.sent if name == "role"]
    assert (
        roles
        == [{"role": "sender", "run_id": RUN_ID, "peer_mac": RECEIVER_MAC}]
        * CELL_ATTEMPTS
    )
    assert MAC_PATTERN.search(repr(entries)) is None


@pytest.mark.parametrize(("error", "reason"), FAILED_ATTEMPTS)
def test_a_failed_attempt_stays_beside_the_one_that_replaced_it(
    error: BolisError, reason: str
) -> None:
    """Each attempt is one entry of the record, so a reader can audit it."""
    sender, receiver = pair(sender_extra={"go": one_failed_go(error)})
    runner = orchestrator(sender, receiver)
    runner.assign_roles(RUN_ID)

    entries = runner.run_cell(0, CONDITION, BROADCAST)

    assert [entry["valid"] for entry in entries] == [False, True]
    assert reason in entries[0]["invalid_reason"]
    assert [(entry["cell_id"], entry["pass"]) for entry in entries] == [
        (0, BROADCAST)
    ] * CELL_ATTEMPTS


@pytest.mark.parametrize(
    ("command", "error"),
    [("cell", refusal("cell")), ("go", refusal("go")), ("go", silence())],
    ids=["reset at cell", "reset at go", "silence"],
)
def test_a_failed_attempt_states_what_the_receiver_reported(
    command: str, error: BolisError
) -> None:
    """The reply of the receiver stands when the sender fails after it."""
    scripts = {
        "cell": [error, read_back()],
        "go": one_failed_go(error),
    }
    sender, receiver = pair(
        sender_extra={command: scripts[command]},
        receiver_extra={"cell": reported_read_back()},
    )
    runner = orchestrator(sender, receiver)
    runner.assign_roles(RUN_ID)

    entries = runner.run_cell(0, CONDITION, BROADCAST)

    assert [entry["valid"] for entry in entries] == [False, True]
    assert [entry["read_back"] for entry in entries] == [REPORTED_SECTION] * 2


def test_an_attempt_without_a_cell_reply_states_no_read_back() -> None:
    """No node reported a value, so the entry holds none."""
    sender, receiver = pair(
        receiver_extra={"cell": [refusal("cell"), reported_read_back()]}
    )
    runner = orchestrator(sender, receiver)
    runner.assign_roles(RUN_ID)

    failed, rerun = runner.run_cell(0, CONDITION, BROADCAST)

    assert failed["valid"] is False
    assert "read_back" not in failed
    assert rerun["read_back"] == REPORTED_SECTION


def test_a_rerun_takes_no_read_back_from_the_attempt_before_it() -> None:
    """The reply of one attempt says nothing about the next one."""
    sender, receiver = pair(
        sender_extra={"go": refusal("go")},
        receiver_extra={"cell": [reported_read_back(), refusal("cell")]},
    )
    runner = orchestrator(sender, receiver)
    runner.assign_roles(RUN_ID)

    first, rerun = runner.run_cell(0, CONDITION, BROADCAST)

    assert first["read_back"] == REPORTED_SECTION
    assert rerun["valid"] is False
    assert "read_back" not in rerun


def test_a_cell_that_stops_the_run_carries_both_silent_attempts() -> None:
    """One rerun is the budget, and each entry names what invalidated it."""
    sender, receiver = pair(sender_extra={"go": BolisPassSilentError(3, 3.0, 700)})
    runner = orchestrator(sender, receiver)
    runner.assign_roles(RUN_ID)

    with pytest.raises(BolisCellStoppedError, match="700 frames") as caught:
        runner.run_cell(0, CONDITION, UNICAST)

    entries = caught.value.entries
    assert [(entry["pass"], entry["valid"]) for entry in entries] == [
        (BROADCAST, False)
    ] * CELL_ATTEMPTS
    for entry in entries:
        assert "700 frames" in entry["invalid_reason"]
        assert "first_attempt_loss" not in entry
        assert "sender" not in entry


def test_a_cell_that_stops_the_run_keeps_the_pass_that_ended() -> None:
    """A command timeout in the unicast pass costs no broadcast entry."""
    silent = BolisTimeoutError("cell", 5, 2.0, 2)
    sender, receiver = pair(receiver_extra={"cell": [read_back(), silent]})

    with pytest.raises(BolisCellStoppedError, match="answered no 'cell'") as caught:
        orchestrator(sender, receiver).run_cell(0, CONDITION, UNICAST)

    entries = caught.value.entries
    assert [(entry["pass"], entry["valid"]) for entry in entries] == [(BROADCAST, True)]


def test_a_rerun_needs_the_role_that_the_run_assigned() -> None:
    """A cell before the roles has no run ID to send again."""
    sender, receiver = pair(sender_extra={"go": one_failed_go(refusal("go"))})

    with pytest.raises(BolisRunError, match="assigned no role"):
        orchestrator(sender, receiver).run_cell(0, CONDITION, BROADCAST)


def test_counters_that_disagree_invalidate_the_attempt() -> None:
    """A receiver cannot count more packets than the sender sent."""
    sender, receiver = pair(
        receiver_extra={
            "cell": reported_read_back(),
            "stats": receiver_stats(packets_received=PACKETS_SENT + 1),
        }
    )

    entry = orchestrator(sender, receiver).run_cell(0, CONDITION, BROADCAST)[0]

    assert entry["valid"] is False
    assert "more packets" in entry["invalid_reason"]
    assert entry["read_back"] == REPORTED_SECTION


def test_a_pass_that_sent_nothing_states_no_loss() -> None:
    """A share needs a denominator."""
    sender, receiver = pair(
        sender_extra={
            "stats": sender_stats(packets_sent=0, messages_sent=0, callback_failed=0),
            "go": {"cell_id": 0, "done": True, "frames_sent": 0},
        },
        receiver_extra={"stats": receiver_stats_without_packets()},
    )

    entry = orchestrator(sender, receiver).run_cell(0, CONDITION, BROADCAST)[0]

    assert entry["valid"] is True
    assert "first_attempt_loss" not in entry
    assert "message_loss" not in entry


def test_a_broadcast_pass_that_received_no_packet_states_the_whole_loss() -> None:
    """The pass stays valid, and its section holds no value that nobody read."""
    sender, receiver = pair(receiver_extra={"stats": receiver_stats_without_packets()})

    (entry,) = orchestrator(sender, receiver).run_cell(0, CONDITION, BROADCAST)

    assert entry["valid"] is True
    assert entry["receiver"]["packets_received"] == {"value": 0, "label": "measured"}
    assert not set(RSSI_KEYS) & set(entry["receiver"])
    assert entry["first_attempt_loss"]["ratio"] == {"value": 1.0, "label": "derived"}
    assert entry["message_loss"]["ratio"] == {"value": 1.0, "label": "derived"}


def test_a_unicast_pass_that_received_no_packet_reads_the_send_callback() -> None:
    """The post-retry loss of the pass comes from the sender alone."""
    sender, receiver = pair(
        sender_extra={
            "stats": sender_stats(callback_ok=0, callback_failed=PACKETS_SENT)
        },
        receiver_extra={"stats": [receiver_stats(), receiver_stats_without_packets()]},
    )

    entries = orchestrator(sender, receiver).run_cell(0, CONDITION, UNICAST)

    assert [(entry["pass"], entry["valid"]) for entry in entries] == [
        (BROADCAST, True),
        (UNICAST, True),
    ]
    assert set(RSSI_KEYS) <= set(entries[0]["receiver"])
    assert not set(RSSI_KEYS) & set(entries[1]["receiver"])
    assert "first_attempt_loss" not in entries[1]
    assert entries[1]["post_retry_loss"]["ratio"]["value"] == 1.0
    assert entries[1]["message_loss"]["ratio"]["value"] == 1.0


# Every key that a healthy stats reply of each node states, so a counter that a
# later change adds to a reply enters these cases as well.
FAULTY_REPLIES = [
    *(
        pytest.param("receiver", without(receiver_stats(), key), key, id=f"no {key}")
        for key in receiver_stats()
    ),
    *(
        pytest.param(
            "receiver",
            receiver_stats_without_packets(**{key: -60.0}),
            key,
            id=f"0 packets and {key}",
        )
        for key in RSSI_KEYS
    ),
    *(
        pytest.param("sender", without(sender_stats(), key), key, id=f"no {key}")
        for key in sender_stats()
    ),
    pytest.param(
        "sender",
        sender_stats(send_errors=[{"err": "ESP_ERR_ESPNOW_NO_MEM"}]),
        "count",
        id="a send error without count",
    ),
    pytest.param(
        "sender",
        sender_stats(send_errors=[{"count": 3}]),
        "err",
        id="a send error without err",
    ),
]


@pytest.mark.parametrize(("node", "stats", "key"), FAULTY_REPLIES)
def test_a_faulty_stats_reply_stops_the_run_without_a_rerun(
    node: str, stats: dict[str, Any], key: str
) -> None:
    """The error names the node and the key, and the pass enters no record."""
    sender, receiver = pair(**{f"{node}_extra": {"stats": stats}})
    runner = orchestrator(sender, receiver)
    runner.assign_roles(RUN_ID)

    with pytest.raises(BolisCellStoppedError) as caught:
        runner.run_cell(0, CONDITION, BROADCAST)

    assert f"the stats reply of the {node} states " in str(caught.value)
    assert f"'{key}'" in str(caught.value)
    assert caught.value.entries == []
    # One role, one cell, and one go: nothing ran again.
    assert [name for name, _ in receiver.sent] == ["role", "cell", "stats"]
    assert [name for name, _ in sender.sent][:3] == ["role", "cell", "go"]
    assert [name for name, _ in sender.sent].count("go") == 1


def test_a_faulty_stats_reply_keeps_the_pass_before_it() -> None:
    """The broadcast pass of the cell ended, so its entry stays."""
    sender, receiver = pair(
        receiver_extra={
            "stats": [receiver_stats(), without(receiver_stats(), "rssi_mean_dbm")]
        }
    )

    with pytest.raises(BolisCellStoppedError) as caught:
        orchestrator(sender, receiver).run_cell(0, CONDITION, UNICAST)

    entries = caught.value.entries
    assert [(entry["pass"], entry["valid"]) for entry in entries] == [(BROADCAST, True)]


# The keys that the record copies from the cell reply of the receiver. The
# reply also states cell_id, which the record takes from the plan.
READ_BACK_KEYS = ("channel", "payload_bytes", "power_set_value_read_back")

# Every value that the record copies from a reply: the node, the command, and
# the key. A counter that a later change adds to a stats reply enters these
# cases as well. The keys err and count sit inside an entry of send_errors.
COPIED_VALUES = [
    *(("receiver", "cell", key) for key in READ_BACK_KEYS),
    ("sender", "go", "frames_sent"),
    *(("sender", "stats", key) for key in (*sender_stats(), "err", "count")),
    *(("receiver", "stats", key) for key in receiver_stats()),
]

# One value of each kind that a damaged line can put under a key.
WRONG_VALUES = {
    "a text": "damaged",
    "a null": None,
    "a boolean": True,
    "a negative number": -1,
    "a fraction": 1.5,
    "a list": [1],
    "an object": {"value": 1},
}

# The kinds that are no fault under a key. An RSSI is negative and can hold a
# fraction, and an error code is a text.
PERMITTED_KINDS = {
    **dict.fromkeys(RSSI_KEYS, ("a negative number", "a fraction")),
    "err": ("a text",),
}

# A histogram whose list is wrong in its length or in one bin.
WRONG_HISTOGRAMS = {
    "15 bins": [0] * (EXPECTED_BINS - 1),
    "a text in one bin": [0] * (EXPECTED_BINS - 1) + ["damaged"],
}


def _permits(key: str, kind: str) -> bool:
    """Returns whether a kind of value is no fault under a key."""
    return kind in PERMITTED_KINDS.get(key, ())


FAULTY_VALUES = [
    pytest.param(node, command, key, value, id=f"{node} {command} {key} {kind}")
    for node, command, key in COPIED_VALUES
    for kind, value in {
        **WRONG_VALUES,
        **(WRONG_HISTOGRAMS if key.endswith("_histogram") else {}),
    }.items()
    if not _permits(key, kind)
]

PERMITTED_VALUES = [
    pytest.param(node, command, key, value, id=f"{node} {command} {key} {kind}")
    for node, command, key in COPIED_VALUES
    for kind, value in WRONG_VALUES.items()
    if _permits(key, kind)
]

# The two places at which the host is stricter than the schema. JSON holds no
# NaN and no infinite number, and a node writes no decimal point in a counter.
STRICTER_VALUES = [
    *(
        pytest.param("receiver", "stats", key, value, id=f"{key} {value}")
        for key in RSSI_KEYS
        for value in (math.nan, math.inf, -math.inf)
    ),
    pytest.param("receiver", "cell", "channel", 1.0, id="channel 1.0"),
    pytest.param("sender", "go", "frames_sent", 2000.0, id="frames_sent 2000.0"),
    pytest.param("sender", "stats", "packets_sent", 2000.0, id="packets_sent 2000.0"),
]

# How an error names each reply.
REPLY_NAMES = {
    ("receiver", "cell"): "the cell reply of the receiver",
    ("sender", "go"): "the last go reply of the sender",
    ("sender", "stats"): "the stats reply of the sender",
    ("receiver", "stats"): "the stats reply of the receiver",
}

# The commands that each node took when the run stops at a reply. The first
# list holds the sender, and the second list holds the receiver.
COMMANDS_BEFORE_THE_STOP = {
    ("receiver", "cell"): (["role"], ["role", "cell"]),
    ("sender", "go"): (["role", "cell", "go"], ["role", "cell"]),
    ("receiver", "stats"): (["role", "cell", "go"], ["role", "cell", "stats"]),
    ("sender", "stats"): (
        ["role", "cell", "go", "stats"],
        ["role", "cell", "stats"],
    ),
}


def healthy_reply(node: str, command: str) -> dict[str, Any]:
    """Builds the fields of a reply that the host accepts."""
    if command == "cell":
        return read_back()
    if command == "go":
        return {"cell_id": 0, "done": True, "frames_sent": PACKETS_SENT}
    return sender_stats() if node == "sender" else receiver_stats()


def reply_with(node: str, command: str, key: str, value: object) -> dict[str, Any]:
    """Builds the fields of a reply that states one value of a case."""
    fields = healthy_reply(node, command)
    if key in {"err", "count"}:
        (entry,) = fields["send_errors"]
        entry[key] = value
    else:
        fields[key] = value
    return fields


def entry_with(node: str, command: str, key: str, value: object) -> dict[str, Any]:
    """Builds the entry that a host without a check makes of such a reply."""
    sender, receiver = pair()
    (entry,) = orchestrator(sender, receiver).run_cell(0, CONDITION, BROADCAST)
    if key == "send_errors":
        entry["sender"][key] = value
    elif key == "err":
        entry["sender"]["send_errors"][0][key] = value
    elif key == "count":
        entry["sender"]["send_errors"][0][key]["value"] = value
    else:
        section = "read_back" if command == "cell" else node
        entry[section][key]["value"] = value
    return entry


def stop_at(
    node: str, command: str, fields: dict[str, Any]
) -> tuple[BolisCellStoppedError, tuple[list[str], list[str]]]:
    """Runs one broadcast cell that stops at a faulty reply.

    Args:
        node: The node that sends the reply, sender or receiver.
        command: The command that the reply answers.
        fields: The fields of the reply.

    Returns:
        The error of the cell, and the commands that the sender and the
        receiver took.
    """
    sender, receiver = pair(**{f"{node}_extra": {command: fields}})
    runner = orchestrator(sender, receiver)
    runner.assign_roles(RUN_ID)
    with pytest.raises(BolisCellStoppedError) as caught:
        runner.run_cell(0, CONDITION, BROADCAST)
    return caught.value, (
        [name for name, _ in sender.sent],
        [name for name, _ in receiver.sent],
    )


@pytest.mark.parametrize(
    ("node", "command", "key"),
    [case for case in COPIED_VALUES if case[1] != "stats"],
)
def test_a_cell_or_go_reply_without_a_key_stops_the_run(
    node: str, command: str, key: str
) -> None:
    """A faulty cell reply stops the run before the sender takes a command."""
    fields = without(healthy_reply(node, command), key)

    error, commands = stop_at(node, command, fields)

    assert str(error) == f"{REPLY_NAMES[node, command]} states no {key!r}."
    assert error.entries == []
    assert commands == COMMANDS_BEFORE_THE_STOP[node, command]


@pytest.mark.parametrize(("node", "command", "key", "value"), FAULTY_VALUES)
def test_a_reply_with_a_wrong_value_stops_the_run(
    node: str, command: str, key: str, value: object
) -> None:
    """The error names the reply, the node, and the key, and not the value."""
    error, commands = stop_at(node, command, reply_with(node, command, key, value))

    reason = f"{REPLY_NAMES[node, command]} states {key!r} with a value that is not "
    assert str(error).startswith(reason)
    assert "damaged" not in str(error)
    assert error.entries == []
    # The list holds each command once, so nothing ran again.
    assert commands == COMMANDS_BEFORE_THE_STOP[node, command]


@pytest.mark.parametrize(("node", "command", "key", "value"), FAULTY_VALUES)
def test_the_schema_refuses_each_wrong_value(
    node: str, command: str, key: str, value: object
) -> None:
    """The check and the schema state one rule."""
    document = record_of([entry_with(node, command, key, value)])

    with pytest.raises(BolisRecordError):
        validate_record(document)
    # The writer states the first error alone, and a wrong packets_received
    # also breaks the rule for the RSSI. One of the errors names the key.
    schema = load_schema()
    errors = jsonschema.validators.validator_for(schema)(schema).iter_errors(document)
    assert any(key in error.absolute_path for error in errors)


@pytest.mark.parametrize(("node", "command", "key", "value"), PERMITTED_VALUES)
def test_the_check_accepts_what_the_schema_accepts(
    node: str, command: str, key: str, value: object
) -> None:
    """A negative RSSI and an unknown error code are no faults."""
    fields = reply_with(node, command, key, value)
    sender, receiver = pair(**{f"{node}_extra": {command: fields}})

    entries = orchestrator(sender, receiver).run_cell(0, CONDITION, BROADCAST)

    assert entries == [entry_with(node, command, key, value)]
    validate_record(record_of(entries))


@pytest.mark.parametrize(("node", "command", "key", "value"), STRICTER_VALUES)
def test_the_check_refuses_two_kinds_that_the_schema_accepts(
    node: str, command: str, key: str, value: float
) -> None:
    """The schema alone does not keep such a value out of a record."""
    validate_record(record_of([entry_with(node, command, key, value)]))

    error, commands = stop_at(node, command, reply_with(node, command, key, value))

    assert f"states {key!r} with a value that is not " in str(error)
    assert commands == COMMANDS_BEFORE_THE_STOP[node, command]


def test_a_text_in_place_of_a_count_states_no_false_reason() -> None:
    """A conversion of the text would give 12 packets sent and 1987 received."""
    fields = sender_stats(packets_sent="12")

    error, _commands = stop_at("sender", "stats", fields)

    assert "'packets_sent'" in str(error)
    assert "more packets" not in str(error)
    assert error.entries == []


@pytest.mark.parametrize(
    "faulty",
    [without(read_back(), "channel"), {**read_back(), "channel": "damaged"}],
    ids=["no key", "a wrong value"],
)
@pytest.mark.parametrize(("error", "reason"), FAILED_ATTEMPTS)
def test_a_faulty_cell_reply_of_a_rerun_keeps_the_first_attempt(
    error: BolisError, reason: str, faulty: dict[str, Any]
) -> None:
    """The first attempt ended, so its entry stays with its own values."""
    sender, receiver = pair(
        sender_extra={"go": one_failed_go(error)},
        receiver_extra={"cell": [reported_read_back(), faulty]},
    )
    runner = orchestrator(sender, receiver)
    runner.assign_roles(RUN_ID)

    with pytest.raises(BolisCellStoppedError, match="the cell reply") as caught:
        runner.run_cell(0, CONDITION, BROADCAST)

    (entry,) = caught.value.entries
    assert entry["valid"] is False
    assert reason in entry["invalid_reason"]
    assert entry["read_back"] == REPORTED_SECTION
    assert [name for name, _ in sender.sent].count("go") == 1
    validate_record(record_of([entry]))


def record_of(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Builds the record of a run that holds the entries of one cell."""
    bench = Bench(
        country_code="01",
        power_save="none",
        declared_text={"distance": "2 m", "antenna": "on board"},
    )
    return {
        "record_version": 1,
        "run": build_run(
            2749382104,
            started_at="2026-11-13T09:00:00Z",
            ended_at="2026-11-13T09:04:00Z",
            bolis_version="0.1.0",
            mode=BROADCAST,
            seed=2196111516,
        ),
        "firmware": build_firmware(hello()),
        "nodes": build_nodes(hello(), hello()),
        "setup": build_setup(_plan(), bench, "disabled"),
        "declared": build_declared(bench),
        "cells": build_cells([entries]),
    }


@pytest.mark.parametrize(
    "cell_replies",
    [
        read_back(),
        [refusal("cell"), read_back()],
    ],
    ids=["every attempt is valid", "one attempt drew no cell reply"],
)
def test_a_run_builds_a_record_that_meets_the_schema(cell_replies: object) -> None:
    """The document of one run passes the check that the writer runs."""
    sender, receiver = pair(receiver_extra={"cell": cell_replies})
    runner = orchestrator(sender, receiver)
    runner.assign_roles(2749382104)

    validate_record(record_of(runner.run_cell(0, CONDITION, BROADCAST)))


def test_a_record_of_a_run_states_no_mac_address() -> None:
    """The address of the receiver reaches the sender and no record."""
    sender, receiver = pair()
    runner = orchestrator(sender, receiver)
    runner.assign_roles(RUN_ID)
    entries = runner.run_cell(0, CONDITION, BROADCAST)

    assert MAC_PATTERN.search(repr(entries)) is None


def test_a_stopped_run_states_why() -> None:
    """A run that stopped early names the reason in its run section."""
    section = build_run(
        7,
        started_at="2026-11-13T09:00:00Z",
        ended_at="2026-11-13T09:01:00Z",
        bolis_version="0.1.0",
        mode=BROADCAST,
        seed=1,
        stopped_reason="the sender answered no stats command.",
    )

    assert section["status"] == "stopped"
    assert "stopped_reason" in section


def test_a_declared_entry_that_the_user_left_out_is_empty() -> None:
    """Bolis checks none of the declared section, and states what it holds."""
    bench = Bench(country_code="01", power_save="none", declared_text={})

    section = build_declared(bench)

    assert section["distance"] == {"value": "", "label": "declared"}


def _plan() -> CellPlan:
    """Builds one default plan for the setup section."""
    return build_plan(None, PAYLOAD_LIMIT_BYTES_V2, seed=2196111516)


class RecordingObserver:
    """An observer that keeps every event, and that fails on request."""

    def __init__(self, fail_on: str = "") -> None:
        """Names the event that raises, or none."""
        self.fail_on = fail_on
        self.events: list[tuple[Any, ...]] = []

    def _take(self, name: str, *details: object) -> None:
        self.events.append((name, *details))
        if name == self.fail_on:
            raise ValueError(name)

    def cell_started(self, cell_id: int) -> None:
        """Keeps the start of a cell."""
        self._take("started", cell_id)

    def pass_progress(self, cell_id: int, name: str, frames_sent: int | None) -> None:
        """Keeps one reply of a pass."""
        self._take("progress", cell_id, name, frames_sent)

    def pass_retried(self, cell_id: int, name: str, error: BolisError) -> None:
        """Keeps one retry."""
        self._take("retried", cell_id, name, type(error))

    def cell_finished(self, cell_id: int, entries: Sequence[Mapping[str, Any]]) -> None:
        """Keeps the end of a cell."""
        self._take("finished", cell_id, [entry["valid"] for entry in entries])

    def turn_off(self, error: Exception) -> None:
        """Keeps the failure that ended the observation."""
        self.events.append(("off", str(error)))


def test_the_observer_sees_each_event_of_a_cell() -> None:
    """A cell states its start, each reply of each pass, and its end."""
    sender, receiver = pair()
    observer = RecordingObserver()

    Orchestrator(sender, receiver, sleep=lambda _s: None, observer=observer).run_cell(
        5, CONDITION, UNICAST
    )

    assert observer.events == [
        ("started", 5),
        ("progress", 5, BROADCAST, HALF_PASS),
        ("progress", 5, BROADCAST, PACKETS_SENT),
        ("progress", 5, UNICAST, HALF_PASS),
        ("progress", 5, UNICAST, PACKETS_SENT),
        ("finished", 5, [True, True]),
    ]


@pytest.mark.parametrize("stops", [False, True])
def test_the_observer_sees_one_retry_and_the_end_of_a_cell(stops: bool) -> None:
    """A cell in which the run stops states no end, because the run does."""
    silent = BolisPassSilentError(3, 3.0, 700)
    sender, receiver = pair(
        sender_extra={"go": silent if stops else one_failed_go(silent)}
    )
    observer = RecordingObserver()
    runner = Orchestrator(sender, receiver, sleep=lambda _s: None, observer=observer)
    runner.assign_roles(RUN_ID)

    if stops:
        with pytest.raises(BolisCellStoppedError):
            runner.run_cell(0, CONDITION, BROADCAST)
    else:
        runner.run_cell(0, CONDITION, BROADCAST)

    kinds = [event for event in observer.events if event[0] != "progress"]
    seen = [("started", 0), ("retried", 0, BROADCAST, BolisPassSilentError)]
    assert kinds == (seen if stops else [*seen, ("finished", 0, [False, True])])


@pytest.mark.parametrize("event", ["started", "progress", "retried", "finished"])
def test_an_observer_that_fails_does_not_stop_the_run(event: str) -> None:
    """The failure turns the observer off, and the cell keeps its entry."""
    observer = RecordingObserver(fail_on=event)
    watched = pair(sender_extra={"go": one_failed_go(refusal("go"))})
    alone = pair(sender_extra={"go": one_failed_go(refusal("go"))})
    runner = Orchestrator(*watched, sleep=lambda _s: None, observer=observer)
    unwatched = Orchestrator(*alone, sleep=lambda _s: None)
    runner.assign_roles(RUN_ID)
    unwatched.assign_roles(RUN_ID)

    entries = runner.run_cell(0, CONDITION, BROADCAST)
    expected = unwatched.run_cell(0, CONDITION, BROADCAST)

    assert entries == expected
    assert [line.sent for line in watched] == [line.sent for line in alone]
    assert observer.events[-2:] == [observer.events[-2], ("off", event)]
    assert observer.events[-2][0] == event
