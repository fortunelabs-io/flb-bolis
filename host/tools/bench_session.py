"""Drives one bench spike session over the control line and records its numbers.

The `bolis` command line offers `flash` and `run`, and a bench spike needs one
command at a time with its own frame budget, so this script drives the control
line with the transport and the codec of the host package. It follows
`docs/bench-spike.md` section 3 and answers no question of its own.

The script writes one JSON file of observations. The operator reads that file
and writes the evidence file of the session, which `evidence/README.md`
describes. The script writes no evidence file, because a number carries
`[measured]` only when a person has stated its provenance.

No output of this script holds a MAC address. The role reply of a receiver
carries one, and the script passes it to the sender without printing or storing
it (specification section 7).

The script is a developer tool. It sits outside `src`, so no wheel carries it.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bolis import protocol
from bolis.transport import BolisPassSilentError, Transport, open_serial_port

# The keys that every reply carries. The observations hold the counters alone.
ENVELOPE_KEYS = frozenset({"proto", "reply", "seq", "ok", "err", "cell_id", "pass"})

# The transmit power ladder of thinkbook section 4, in units of 0.25 dBm.
POWER_SET_VALUES = (8, 20, 28, 34, 44, 52, 56, 60, 66, 72, 80)

# The ends and the middle of the swept payload list, in bytes.
FACT4_PAYLOADS = (14, 128, 1470)

# The four facts of docs/bench-spike.md section 3, by the number that file gives
# each one.
FACT_RATE_CONFIG = 1
FACT_LONG_RUN = 2
FACT_POWER_LADDER = 3
FACT_UNICAST_HISTOGRAM = 4
ALL_FACTS = (FACT_RATE_CONFIG, FACT_LONG_RUN, FACT_POWER_LADDER, FACT_UNICAST_HISTOGRAM)


@dataclass(frozen=True)
class Plan:
    """The configuration of one bench session.

    Attributes:
        sender_port: The serial port of the sender node.
        receiver_port: The serial port of the receiver node.
        run_id: The run ID that the role command carries, 0 to 4294967295.
        channel: The channel of every cell.
        power_set_value: The transmit power, in units of 0.25 dBm.
        payload_bytes: The payload of every cell outside fact 4, in bytes.
        frames: The frame budget of a pass, in frames.
        long_frames: The frame budget of the pass of fact 2, in frames.
        settle_s: The wait after a port opens, in seconds, which covers the
            reset that opening a port causes on a board with a bridge chip.
        facts: The facts to run, from 1 to 4.
    """

    sender_port: str
    receiver_port: str
    run_id: int
    channel: int
    power_set_value: int
    payload_bytes: int
    frames: int
    long_frames: int
    settle_s: float
    facts: tuple[int, ...]


class Session:
    """Holds the transport of each node and the timing of every command."""

    def __init__(self, plan: Plan) -> None:
        """Opens both ports and waits for each node to finish booting.

        Args:
            plan: The configuration of this session.
        """
        self._plan = plan
        self._sender_port = open_serial_port(plan.sender_port)
        self._receiver_port = open_serial_port(plan.receiver_port)
        time.sleep(plan.settle_s)
        self.sender = Transport(self._sender_port)
        self.receiver = Transport(self._receiver_port)
        self.command_times_ms: list[dict[str, Any]] = []
        self._next_cell_id = 0

    def next_cell_id(self) -> int:
        """Returns the cell ID of the next pass, counting from 1."""
        self._next_cell_id += 1
        return self._next_cell_id

    def link(self, node: str) -> Transport:
        """Returns the transport of one node.

        Args:
            node: Either sender or receiver.

        Returns:
            The transport that holds the port of that node.
        """
        return self.sender if node == "sender" else self.receiver

    def command(
        self, node: str, name: str, fields: dict[str, Any] | None = None
    ) -> protocol.Reply:
        """Sends one command, records the time its reply took, and returns it.

        Args:
            node: Either sender or receiver.
            name: The command name, which is any command other than go.
            fields: The arguments of the command, or None.

        Returns:
            The reply of the node.
        """
        started = time.monotonic()
        reply = self.link(node).command(name, fields)
        self.command_times_ms.append(
            {
                "node": node,
                "command": name,
                "ms": round((time.monotonic() - started) * 1000.0, 2),
            }
        )
        return reply

    def hello(self, node: str) -> protocol.Hello:
        """Sends one hello command and returns its decoded reply.

        Args:
            node: Either sender or receiver.

        Returns:
            The test condition that the node stated.
        """
        started = time.monotonic()
        line = self.link(node).hello_line()
        self.command_times_ms.append(
            {
                "node": node,
                "command": "hello",
                "ms": round((time.monotonic() - started) * 1000.0, 2),
            }
        )
        return protocol.parse_hello(protocol.decode_reply(line))

    def counters(self, reply: protocol.Reply) -> dict[str, Any]:
        """Returns the counters of a stats reply, without the envelope keys.

        Args:
            reply: The reply of a stats command.

        Returns:
            Every key that the envelope does not own.
        """
        return {k: v for k, v in reply.fields.items() if k not in ENVELOPE_KEYS}

    def close(self) -> None:
        """Releases the port of each node."""
        self._sender_port.close()
        self._receiver_port.close()


def arm_and_run(
    session: Session, plan: Plan, payload_bytes: int, pass_name: str, frames: int
) -> dict[str, Any]:
    """Arms both nodes, runs one pass, and reads the counters of both nodes.

    The host sends the cell command to the receiver first, so the receiver
    listens before the first frame leaves the sender.

    Args:
        session: The open session.
        plan: The configuration of this session.
        payload_bytes: The payload of this cell, in bytes.
        pass_name: Either broadcast or unicast.
        frames: The frame budget of this pass, in frames.

    Returns:
        The observations of that pass, with the time of each progress reply.
    """
    cell_id = session.next_cell_id()
    fields: dict[str, Any] = {
        "cell_id": cell_id,
        "channel": plan.channel,
        "power_set_value": plan.power_set_value,
        "payload_bytes": payload_bytes,
        "pass": pass_name,
        "frames": frames,
    }
    receiver_cell = session.command("receiver", "cell", fields)
    sender_cell = session.command("sender", "cell", fields)

    progress: list[dict[str, Any]] = []
    started = time.monotonic()

    def note(reply: protocol.Reply) -> None:
        progress.append(
            {
                "at_s": round(time.monotonic() - started, 3),
                "frames_sent": reply.fields.get("frames_sent"),
            }
        )

    result: dict[str, Any] = {
        "cell_id": cell_id,
        "channel": plan.channel,
        "power_set_value": plan.power_set_value,
        "payload_bytes": payload_bytes,
        "pass": pass_name,
        "frames_budget": frames,
        "power_read_back_sender": sender_cell.fields.get("power_set_value_read_back"),
        "power_read_back_receiver": receiver_cell.fields.get(
            "power_set_value_read_back"
        ),
    }

    go_fields: dict[str, Any] = {
        "cell_id": cell_id,
        "pass": pass_name,
        "frames": frames,
    }
    try:
        done = session.sender.run_pass(go_fields, note)
        result["pass_completed"] = True
        result["frames_sent"] = done.fields.get("frames_sent")
    except BolisPassSilentError as error:
        # A sender that stops writing is the failure that fact 2 tests, so a
        # timeout here is an observation rather than an accident.
        result["pass_completed"] = False
        result["pass_silent_error"] = str(error)
        result["frames_sent"] = getattr(error, "frames_sent", None)

    result["pass_wall_s"] = round(time.monotonic() - started, 3)
    result["progress_replies"] = progress
    stats_fields: dict[str, Any] = {"cell_id": cell_id, "pass": pass_name}
    result["sender_counters"] = session.counters(
        session.command("sender", "stats", stats_fields)
    )
    result["receiver_counters"] = session.counters(
        session.command("receiver", "stats", stats_fields)
    )
    return result


def read_power_ladder(session: Session, plan: Plan) -> list[dict[str, Any]]:
    """Sends one cell command per power set value and reads each value back.

    Args:
        session: The open session.
        plan: The configuration of this session.

    Returns:
        One row per set value, with the value that the radio reported.
    """
    ladder: list[dict[str, Any]] = []
    for power_set_value in POWER_SET_VALUES:
        fields: dict[str, Any] = {
            "cell_id": session.next_cell_id(),
            "channel": plan.channel,
            "power_set_value": power_set_value,
            "payload_bytes": plan.payload_bytes,
            "pass": "broadcast",
            "frames": plan.frames,
        }
        session.command("receiver", "cell", fields)
        reply = session.command("sender", "cell", fields)
        read_back = reply.fields.get("power_set_value_read_back")
        ladder.append({"requested": power_set_value, "read_back": read_back})
        print(f"  requested {power_set_value}, read back {read_back}")
    return ladder


def run_session(plan: Plan) -> dict[str, Any]:
    """Runs the facts that the plan selects and returns every observation.

    Args:
        plan: The configuration of this session.

    Returns:
        The observations of the session, by fact.
    """
    session = Session(plan)
    observations: dict[str, Any] = {"run_id": plan.run_id, "facts": list(plan.facts)}
    try:
        hellos: dict[str, Any] = {}
        for node in ("sender", "receiver"):
            hello = session.hello(node)
            hellos[node] = dataclasses.asdict(hello)
            print(
                f"hello {node}: {hello.chip} rev {hello.chip_revision}, "
                f"country {hello.country_code}"
            )
        observations["hello"] = hellos

        # The receiver takes its role first, because its address reaches the
        # sender as peer_mac. The address stays out of every observation.
        receiver_role = session.command(
            "receiver", "role", {"role": "receiver", "run_id": plan.run_id}
        )
        session.command(
            "sender",
            "role",
            {
                "role": "sender",
                "run_id": plan.run_id,
                "peer_mac": receiver_role.fields["mac"],
            },
        )
        print("role: the receiver answered and the sender accepted its address")

        if FACT_RATE_CONFIG in plan.facts:
            print(f"fact 1: one broadcast pass of {plan.frames} frames")
            observations["fact1"] = arm_and_run(
                session, plan, plan.payload_bytes, "broadcast", plan.frames
            )
        if FACT_LONG_RUN in plan.facts:
            print(f"fact 2: one broadcast pass of {plan.long_frames} frames")
            observations["fact2"] = arm_and_run(
                session, plan, plan.payload_bytes, "broadcast", plan.long_frames
            )
        if FACT_POWER_LADDER in plan.facts:
            print("fact 3: one cell command per transmit power set value")
            observations["fact3"] = read_power_ladder(session, plan)
        if FACT_UNICAST_HISTOGRAM in plan.facts:
            print("fact 4: a broadcast pass and a unicast pass per payload size")
            cells: list[dict[str, Any]] = []
            for payload_bytes in FACT4_PAYLOADS:
                for pass_name in ("broadcast", "unicast"):
                    cell = arm_and_run(
                        session, plan, payload_bytes, pass_name, plan.frames
                    )
                    cells.append(cell)
                    histogram = cell["sender_counters"].get(
                        "send_to_callback_us_histogram"
                    )
                    print(f"  payload {payload_bytes} {pass_name}: {histogram}")
            observations["fact4"] = cells

        observations["command_times_ms"] = session.command_times_ms
    finally:
        session.close()
    return observations


def summarize(observations: dict[str, Any]) -> None:
    """Prints the values that the five absorbed figures rest on.

    Args:
        observations: The observations that run_session returned.
    """
    cells: list[dict[str, Any]] = []
    for key in ("fact1", "fact2"):
        if key in observations:
            cells.append(observations[key])
    cells.extend(observations.get("fact4", []))
    if not cells:
        return

    print("the values that the passes bound")
    dropped = [c["receiver_counters"].get("dropped_packets", 0) for c in cells]
    print(f"  highest dropped_packets of any pass: {max(dropped)}")
    # The key names the pass of a cell, which the control protocol calls pass.
    # The rule reads that name as a password field, which it is not.
    unicast = [c for c in cells if c["pass"] == "unicast"]  # noqa: S105
    duplicates = [c["receiver_counters"].get("duplicates") for c in unicast]
    print(f"  duplicates on each unicast pass: {duplicates}")

    gaps: list[float] = []
    for cell in cells:
        replies = cell["progress_replies"]
        gaps.extend(
            round(replies[i + 1]["at_s"] - replies[i]["at_s"], 3)
            for i in range(len(replies) - 1)
        )
    if gaps:
        print(
            f"  progress interval over {len(gaps)} gaps: "
            f"min {min(gaps)} s, max {max(gaps)} s, "
            f"mean {round(sum(gaps) / len(gaps), 3)} s"
        )
        print(f"  three times the widest gap: {round(3 * max(gaps), 3)} s")

    times = [t["ms"] for t in observations.get("command_times_ms", [])]
    if times:
        print(
            f"  command to reply over {len(times)} commands: "
            f"min {min(times)} ms, max {max(times)} ms, "
            f"mean {round(sum(times) / len(times), 2)} ms"
        )


def parse_facts(text: str) -> tuple[int, ...]:
    """Reads the fact list of the command line.

    Args:
        text: A comma-separated list of fact numbers, or the word all.

    Returns:
        The facts to run, in order.

    Raises:
        argparse.ArgumentTypeError: The text names a fact outside 1 to 4.
    """
    if text == "all":
        return ALL_FACTS
    facts: list[int] = []
    for part in text.split(","):
        value = part.strip()
        if not value.isdigit() or int(value) not in ALL_FACTS:
            raise argparse.ArgumentTypeError(f"{value!r} is not a fact from 1 to 4.")
        facts.append(int(value))
    return tuple(facts)


def build_parser() -> argparse.ArgumentParser:
    """Builds the argument parser of the script.

    Returns:
        A parser that reads the ports, the condition, and the output path.
    """
    parser = argparse.ArgumentParser(
        description="Drive one bench spike session and write its observations."
    )
    parser.add_argument("sender_port", help="The serial port of the sender node.")
    parser.add_argument("receiver_port", help="The serial port of the receiver node.")
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="The JSON file that receives the observations.",
    )
    parser.add_argument(
        "--run-id",
        type=int,
        required=True,
        help="The run ID that the role command carries.",
    )
    parser.add_argument(
        "--channel", type=int, default=1, help="The channel of every cell."
    )
    parser.add_argument(
        "--power",
        type=int,
        default=44,
        help="The transmit power, in units of 0.25 dBm.",
    )
    parser.add_argument(
        "--payload", type=int, default=128, help="The payload outside fact 4, in bytes."
    )
    parser.add_argument(
        "--frames", type=int, default=2000, help="The frames of a pass."
    )
    parser.add_argument(
        "--long-frames",
        type=int,
        default=80000,
        help="The frames of the pass of fact 2, which crosses the reported count.",
    )
    parser.add_argument(
        "--settle",
        type=float,
        default=2.5,
        help="The wait after a port opens, in seconds.",
    )
    parser.add_argument(
        "--facts",
        type=parse_facts,
        default="all",
        help="The facts to run, such as 1,3 or all.",
    )
    return parser


def main() -> int:
    """Runs one session and writes its observations.

    Returns:
        0 when the session finished and the file is written.
    """
    args = build_parser().parse_args()
    facts = args.facts if isinstance(args.facts, tuple) else parse_facts(args.facts)
    plan = Plan(
        sender_port=args.sender_port,
        receiver_port=args.receiver_port,
        run_id=args.run_id,
        channel=args.channel,
        power_set_value=args.power,
        payload_bytes=args.payload,
        frames=args.frames,
        long_frames=args.long_frames,
        settle_s=args.settle,
        facts=facts,
    )
    observations = run_session(plan)
    summarize(observations)
    out_path: Path = args.out
    out_path.write_text(json.dumps(observations, indent=2), encoding="utf-8")
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
