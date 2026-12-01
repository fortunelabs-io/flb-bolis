# The long-run guard of a pass

Date: 2026-12-01
Status: Accepted

## Context

A public issue reports that ESP-NOW stops sending after about 78,000 broadcast frames on one ESP-IDF v5.x build, with `ESP_ERR_ESPNOW_NO_MEM` ([S14] `[borrowed]`, [thinkbook section 8](../fortunelabs_bolis_thinkbook.md#8-sweep-design)). [`2026-10-01-loss-metric-and-send-mode.md`](./2026-10-01-loss-metric-and-send-mode.md) made the guard against that failure required, because a broadcast run sends about 72,000 frames and a unicast run about 144,000.

Thinkbook section 8 and [`docs/design.md` section 5.4](../design.md#54-the-sender) stated the guard in one sentence: the firmware re-initializes ESP-NOW between passes, adds the peers again with the 1 Mbps rate, and counts `ESP_ERR_ESPNOW_NO_MEM`. The firmware counted the error in `no_mem_events` and re-initialized nothing. `esp_now_init` ran once, at the start of the radio.

That sentence fixed no role, no point in the command sequence, and no order against the arm and the finish of a receiver pass. Three modules hold state that a re-initialization drops. The console registers the send callback. The receiver registers the receive callback. The radio holds the peer list, and the `cell` command sets it with the channel of its cell.

If nothing was decided, the first change that implemented the guard would fix the role, the point, and the order by accident. A receiver that re-initialized between its arm and its finish would report the counters of a pass whose frames it stopped receiving, and the run record would carry that pass as a loss of the link.

## Alternatives considered

Re-initialize on both nodes at the `cell` command, which runs after the receiver arms and drops the receive callback inside the pass that the arm prepared.

Re-initialize on both nodes after the `stats` reply, which places the call outside every pass and separates it from the point where the channel of the cell is known.

Re-initialize on the sender at the start of each pass, inside the `go` command, where the role, the channel, and the pass are all known.

Leave the guard unimplemented until the bench spike states whether the failure occurs, which leaves a consequence of an accepted record unimplemented and risks a run that stops near 78,000 frames.

## Decision

The sender re-initializes ESP-NOW at the start of each pass, inside the `go` command, before the first frame of that pass.

The sender calls `esp_now_deinit` and then `esp_now_init`, registers the send callback again, and adds the peers again with the 1 Mbps rate at the channel of the cell that the `cell` command set.

The receiver does not re-initialize. The reported failure is a failure to send, and a re-initialization on the receiver drops the receive callback inside the pass that its arm prepared.

A failed call of the guard fails the `go` command with the code of the failing call, and the pass does not run.

The node counts `ESP_ERR_ESPNOW_NO_MEM` in `no_mem_events`, which [`2026-11-13-the-sending-loop-of-a-pass.md`](./2026-11-13-the-sending-loop-of-a-pass.md) already fixed.

## Consequences

Every pass starts with a fresh ESP-NOW session on the sender, so the frame budget of one pass bounds the frames that one session carries. At $N = 2000$ frames per cell and pass `[configured]`, one session stays below the reported 78,000 frames `[borrowed]`.

The guard rules out a measurement of the failure through the default plan, because no pass of that plan reaches the reported count. The bench spike therefore answers that fact with one pass whose budget crosses the count, and that pass measures one session ([specification section 13](../fortunelabs_bolis_spec.md#13-open-items)).

The receiver keeps one ESP-NOW session for a whole run, so a failure that accumulates on the receiving side stays unguarded and unmeasured. Watch `dropped_packets` and `packets_received` across a long run.

A re-initialization between the arm and the finish of a receiver pass stays forbidden, which keeps [`2026-11-16-the-arm-and-finish-of-a-receiver-pass.md`](./2026-11-16-the-arm-and-finish-of-a-receiver-pass.md) intact.

The guard adds two ESP-NOW calls and one peer addition to each pass. Those calls sit before the first frame, so they stay outside the window that `send_to_callback_us_histogram` measures.

A `go` command can now fail for a reason that no earlier command reported, so the host states the code of the failing call and stops the run at that cell.

If fact 2 states that the failure does not occur on a native ESP-IDF build, the guard stays in place until a new record removes it.
