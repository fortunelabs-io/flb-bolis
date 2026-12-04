# The fragment index of a received packet

Date: 2026-12-04
Status: Accepted

## Context

[`2026-11-13-the-receiving-loop-of-a-pass.md`](./2026-11-13-the-receiving-loop-of-a-pass.md) fixed the three rules that count a message. The receiver assembles one message at a time, a message counts in `messages_complete` when every fragment of it arrives, and it counts in `messages_incomplete` when a fragment of a later message arrives first or when the pass ends with a fragment missing. WP-0010 implemented those three rules.

The implementation reads the message of a packet from its position, which [`2026-11-13-the-receiving-loop-of-a-pass.md`](./2026-11-13-the-receiving-loop-of-a-pass.md) derives from the message ID and the fragment index of the header, with the packets of one message that the receiver armed at `cell`. The record stated no bound on the fragment index.

The frame header carries a fragment index and a fragment count in one byte each ([`2026-11-12-frame-header-encoding.md`](./2026-11-12-frame-header-encoding.md)). `bol_frame_decode` reads both bytes and checks neither against the other. A packet that states a fragment index at or above the packets of one message therefore maps to a position inside a later message.

Before the assembly, such a packet moved the loss histogram of one cell. With the assembly, it closes the message that the assembly holds, counts every message between that one and the message it names in `messages_incomplete`, and opens a message that the sender never sent. One packet can therefore take the message counters of the rest of a pass.

The fill check does not catch that packet. The fill byte of an offset follows the message ID and the fragment index ([`2026-11-12-frame-header-encoding.md`](./2026-11-12-frame-header-encoding.md)), so a damaged fragment index changes every fill byte of the frame. The receive path calls `bol_frame_fill_is_intact` with the queue entry and the header length, and the queue entry holds no payload, so that call inspects no fill byte and returns true for every packet. `corrupt_packets` therefore rises for no packet today, and the length that the queue entry carries reaches no check. That gap is the subject of its own package.

A packet that reaches this point already matched the run ID, the cell, and the pass that the receiver armed. The sender of that pass took its geometry from the same `cell` command as the receiver, so its fragment index is below the packets of one message. A packet that states a higher one reached the node with a damaged header.

If nothing is decided, the first change that bounds the fragment index fixes by accident which counter holds such a packet, and that counter is a field of every run record that a corpus stores.

## Alternatives considered

Leave the index unbounded, which lets one damaged header take the message counters of the rest of a pass.

Count a packet whose fragment index does not fit the armed geometry in `foreign_packets`, which states that the frame belongs to another sender or another run after its run ID, its cell, and its pass already matched.

Count that packet in `corrupt_packets`, which states that the frame reached the node with a damaged field.

Clamp the index to the last fragment of the message, which credits a fragment that no frame carried.

Count the packet in `packets_received` and hand it to no message, which hides a damaged frame inside the count of the frames that arrived.

## Decision

The receive task checks that the fragment index of a packet is below the packets of one message that the receiver armed at `cell`. A packet that fails that check counts in `corrupt_packets` and reaches no position, no histogram bin, and no message.

The task checks that the fragment count of the header equals the packets of one message that the receiver armed. A packet that fails that check counts in `corrupt_packets` as well, by the same reasoning.

`corrupt_packets` therefore counts a packet that failed the fill, the length, or a header field that the armed geometry contradicts. This extends the counter that [`2026-11-11-control-line-command-fields.md`](./2026-11-11-control-line-command-fields.md) states and that [`2026-11-13-the-receiving-loop-of-a-pass.md`](./2026-11-13-the-receiving-loop-of-a-pass.md) amended, and both keep `Status: Accepted`.

The check runs in the receive task, after the run ID, the cell, and the pass matched and before the position of the packet is computed.

## Consequences

One damaged fragment index costs one packet of one cell rather than the message counters of the rest of its pass.

`corrupt_packets` gains a second cause, so a cell whose count rises states a damaged frame without stating which field the damage hit.

The report reads `corrupt_packets` as damage on the link. A sender and a receiver that armed different geometries would raise the same counter, and no counter separates that case. Both nodes take the geometry from one `cell` command of one host, so that case states a fault of the host rather than of the link.

The counter set of the stats reply and of the run record format is unchanged, so no version of `proto` and no version of `record_version` rises.

The check reads two header fields that the decoder already holds, so it adds no pass over the frame and no memory.

A packet that the check rejects reaches no histogram bin, so its position stays absent from the loss runs of the pass and the pass counts it as a lost packet of the link. Watch `corrupt_packets` beside `loss_run_length_histogram` on a cell where both rise.
