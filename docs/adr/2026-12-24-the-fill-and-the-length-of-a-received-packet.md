# The fill and the length of a received packet

Date: 2026-12-24
Status: Proposed

## Context

Three accepted records stated what `corrupt_packets` counts. [`2026-11-12-frame-header-encoding.md`](./2026-11-12-frame-header-encoding.md) named a frame that fails the fill check and a frame that is shorter than its header implies. [`2026-12-04-the-fragment-index-of-a-received-packet.md`](./2026-12-04-the-fragment-index-of-a-received-packet.md) added a header field that the armed geometry contradicts, and it left the fill and the length to a later change.

**The fill and the length reached no check.** The receive task called `bol_frame_fill_is_intact` with the 14 header bytes of the queue entry, so the check read no fill byte and returned true for every packet. The queue entry carried the length, and nothing read it. The two images that produced the evidence of the bench sessions therefore counted neither cause. The image of 2026-12-04 counted no cause at all, and the image of the verification pair counted a fragment that did not fit.

**An accepted record rested on a premise that did not hold.** [`2026-11-13-the-receiving-loop-of-a-pass.md`](./2026-11-13-the-receiving-loop-of-a-pass.md) kept the payload out of the queue "because the task checks the fill from the header rather than from a copy of the bytes". The header states what each fill byte holds. It does not state what arrived. Only the receive callback sees the bytes that arrived, and their buffer belongs to the driver.

**The callback runs in the WiFi task.** The ESP-NOW guide of ESP-IDF v5.5.4 states that the receive callback must not do lengthy operations, and that it posts the necessary data to a queue for a task of lower priority. Thinkbook section 7 gave the fill check to that task for this reason.

**The cost of the check was estimated and not measured.** The compiled check of the bench build held 22 instructions per fill byte, counted in its disassembly. The build used the debug optimization level and a clock of 160 MHz. At one instruction per cycle, the 1456 fill bytes of a 1470-byte frame take 200 microseconds, which is a lower bound. The airtime of that frame is 12.58 ms (thinkbook section 3.8). Both the check and the airtime grow with the frame. A frame of 14 bytes holds no fill, and its airtime is 648 microseconds from the model of thinkbook section 3.3.

**The fill does not cover the whole message ID.** The seed of the fill is the message ID plus the fragment index, modulo 256. A change to the upper three bytes of the message ID leaves every fill byte at its expected value. Such a packet passes the fill, the length, and the fragment check. It can state a message that the pass never sends, and the assembly then closes every message between. That is the failure that the fragment index record set out to stop.

**A packet shorter than a header reached no counter.** The comment of the receive callback stated that such a packet counts as a foreign packet. The callback returned without a count.

If nothing was decided, `corrupt_packets` would read 0 in every record for causes that no code checks, and the change that added the check would fix by accident which task runs it.

## Alternatives considered

- Check the fill in the receive callback and hand the task one result, which costs time in the WiFi task and no copy of a payload.
- Copy each packet into a byte buffer of variable-length entries that the task drains, which follows the ESP-IDF guide and leaves the check in the task. It needs a buffer of several kilobytes, one more buffer of the largest frame on each side, and a buffer size that no run has measured.
- Hold a whole payload in each of the 32 queue entries, which takes 47040 bytes of static memory for the payloads alone.
- Check the length alone and remove the fill from the meaning of the counter, which costs nothing at run time and leaves a changed byte in `packets_received`.
- Leave the message ID to the fill, which detects a change to its lowest byte only.
- Count a packet with a wrong length in a counter of its own, which separates truncation from damage and changes the control line contract and the run record format for a cause that no run has shown.
- Inject a damaged frame from the sender in a bench pass, which exercises the check on a node and puts a path that damages frames into the firmware.

## Decision

**Where the fill check runs.** The receive callback checks the fill against the header of the same packet and places the result in the queue entry, beside the header, the length, and the RSSI. The check stops at the first byte that does not match. It reads the bytes of its own packet and no state of the pass, so it needs no lock. The queue entry still holds no payload, and the queue keeps its 32 entries.

**The order of the checks.** The receive task counts each packet of an armed pass by the first check that it fails:

| Check | Counter of a packet that fails |
|---|---|
| The packet holds a whole header, with the magic, the run, the cell, and the pass of the armed pass | `foreign_packets` |
| The fragment count and the fragment index fit the armed geometry | `corrupt_packets` |
| The message ID is below the messages of the pass | `corrupt_packets` |
| The length equals the frame size of that fragment | `corrupt_packets` |
| The fill is intact | `corrupt_packets` |

**The length.** The expected length is the frame size that [`2026-11-16-the-mapping-of-a-message-to-its-frames.md`](./2026-11-16-the-mapping-of-a-message-to-its-frames.md) gives for the payload size of the `cell` command and the fragment index of the header. A packet that is longer fails as a packet that is shorter does.

**The message ID.** The messages of the pass are the whole messages that fit the frame budget of the `cell` command. The sender numbers them from 0, so the message ID of an intact packet is below that count.

**A packet shorter than a header.** The callback places its length in the queue, and the task counts it in `foreign_packets`, because it does not state a run, a cell, and a pass in full.

**What `corrupt_packets` means.** The counter states the packets that matched the run, the cell, and the pass, and whose fill, length, or header contradicts the frame that the sender builds from the same `cell` command. It does not state where the damage happened. It does not count a frame that never reached the callback, which the pass counts as lost. A packet that it counts reaches no position, no histogram bin, no message, and no RSSI value.

**The versions.** The stated causes of `corrupt_packets` stay the three that the accepted records name, and the message ID is one of the header fields that the armed geometry bounds. No key is added, so `record_version` and `proto` do not rise.

**The bench.** No bench pass injects a damaged frame. The checks move to a module that touches no radio, and host cases cover each row of the table. Before the next verification pair, one ordinary bench session on the new image runs passes at 14, 1470, and 1471 bytes. It shows whether the checks reject an intact packet, and it measures the time of the fill check on a 1470-byte frame. The code that measures that time does not merge.

This record amends [`2026-11-13-the-receiving-loop-of-a-pass.md`](./2026-11-13-the-receiving-loop-of-a-pass.md) in the contents of a queue entry and in the reason that keeps the payload out of it. It amends the counting of [`2026-12-04-the-fragment-index-of-a-received-packet.md`](./2026-12-04-the-fragment-index-of-a-received-packet.md) with the bound on the message ID. Both records keep `Status: Accepted`.

## Consequences

- The WiFi task spends time on every fill byte, which departs from the ESP-IDF guide by a bounded amount.
- If the measured time of the check exceeds 648 microseconds `[proposal]`, the airtime of the smallest frame, the byte buffer is the next option, and it needs a new record.
- A callback that runs too long can lose a packet inside the driver, and that packet reads as a loss of the link and not as `dropped_packets`.
- `corrupt_packets` states a sum of causes, so a count above zero does not name the check that failed.
- A `corrupt_packets` of 0 in a record of an earlier image does not state an intact fill or an intact length. The ELF SHA-256 of the record separates the images.
- A damaged message ID that keeps its lowest byte and stays below the messages of the pass still passes every check. In a cell of 14 bytes there is no fill, so any damaged message ID below that count passes. A checksum in the header would detect both, and the header holds no spare byte.
- In a cell of 14 bytes, a truncated packet holds no whole header, so it counts in `foreign_packets`.
- A damaged magic, run ID, cell, or pass still counts in `foreign_packets`, because the receiver cannot tell that packet from the packet of another run.
- No node confirms that the check rejects a damaged packet. The host cases alone show it.
- The firmware image changes, so both runs of the next verification pair use an image that holds this change.
- The host copies `corrupt_packets` into the record and reads it nowhere else. This record does not decide how a report flags such a cell.
- `docs/design.md` sections 5.3 and 5.5 change in the change that implements the checks. Thinkbook section 7 follows in its next version.
- The change to the firmware does not merge while this record carries `Proposed`.
- Watch `packets_received` at 1470 bytes in the bench session. A fall against an earlier image at the same condition can come from the callback.
