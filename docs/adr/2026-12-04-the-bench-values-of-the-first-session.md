# The bench values of the first session

Date: 2026-12-04
Status: Proposed

## Context

Three accepted records bound the first bench run to replace eight values that carried `[proposal]`. [`2026-11-13-the-sending-loop-of-a-pass.md`](./2026-11-13-the-sending-loop-of-a-pass.md) bound the send-to-callback histogram scale, the wait after `ESP_ERR_ESPNOW_NO_MEM`, and the attempt budget after it. [`2026-11-13-the-receiving-loop-of-a-pass.md`](./2026-11-13-the-receiving-loop-of-a-pass.md) bound the receiver queue depth and the duplicate window. [`2026-11-12-serial-transport-reply-timeouts.md`](./2026-11-12-serial-transport-reply-timeouts.md) bound the progress reply interval, the short reply timeout, and the `go` liveness timeout.

The first bench session ran on 2026-12-04 and recorded its observations in [`evidence/2026-12-04-the-first-bench-session.md`](../../evidence/2026-12-04-the-first-bench-session.md). It measured five of the eight values and exercised neither of the two values that follow `ESP_ERR_ESPNOW_NO_MEM`, because no pass raised that error. It produced no duplicate, so it did not exercise the duplicate window either.

The session measured the five values as follows. The highest `dropped_packets` of any pass was 0, across eight broadcast passes and three unicast passes, including one pass of 80000 frames and two passes at 1470 bytes. The 154 progress replies of the long pass held gaps of 0.999 s, 1.006 s, and 1.001 s as the minimum, the maximum, and the mean. The 58 commands of the session answered in 22.33 ms, 43.82 ms, and 31.31 ms as the minimum, the maximum, and the mean. The send-to-callback mass fell in bin 4 at 14 bytes, bin 5 at 128 bytes, and bin 8 at 1470 bytes, which are the bins that the 1 Mbps airtime of each payload predicts, and no histogram of the session held an entry in bin 0 or in bin 15.

The three records above state the replacement as a duty of the first bench run, and they state no form for it. A reader of `docs/design.md` could not tell a figure that a run has measured from a figure that no run has touched, because both carried one label.

If nothing is decided, the design carries `[proposal]` on five values that the session measured, and the three values that the session did not exercise look the same as the five that it did.

## Alternatives considered

Replace each value in a record of its own, which spends eight records and eight reviews on one reading of one session.

Leave every value at `[proposal]` until a second session confirms it, which holds the label on values that 154 progress replies and 58 commands already measured, and which the reproducibility record asks for a result of a report rather than for a figure of this kind.

Give the three values that the session did not exercise the measurement of the values beside them, which states a number that no observation supports.

State each measured value with its measurement, and state plainly which values the session did not exercise.

## Decision

The receiver queue depth stays at 32 entries, and it loses `[proposal]`. No pass of the session dropped a packet.

The progress reply interval stays at 1000 milliseconds, and it loses `[proposal]`. The sender held the interval at 1.001 s on the mean over 154 replies.

The short reply timeout stays at 2 s, and it loses `[proposal]`. The widest command-to-reply time of the session was 43.82 ms, which leaves a factor of about 45.

The `go` liveness timeout stays at 3 s, and it loses `[proposal]`. At the widest measured interval the timeout absorbs one lost progress line, which costs 2.012 s, and it does not absorb two, which cost 3.018 s. That is the margin the serial transport record asked for.

The send-to-callback histogram scale stays as the sending loop record fixed it, and it loses `[proposal]`. The measured distribution fell in the predicted bin at each of the three payloads, and it truncated at neither end of the scale.

The duplicate window stays at 64 positions and keeps `[proposal]`. The session produced no duplicate, so no observation bounds the window.

The wait after `ESP_ERR_ESPNOW_NO_MEM` stays at 10 milliseconds and keeps `[proposal]`. The attempt budget after it stays at 10 attempts and keeps `[proposal]`. No pass of the session raised that error.

Every value that loses `[proposal]` here holds for the ESP32-S3 and for the USB-UART transport at 115200 baud, as [`2026-12-04-the-chip-of-the-first-bench-run.md`](./2026-12-04-the-chip-of-the-first-bench-run.md) requires.

`docs/design.md` drops `[proposal]` from the five values that this record settles and keeps it on the three that it does not.

## Consequences

Five figures of the design rest on a measurement, and a reader of `docs/design.md` can tell them from the three that do not.

The three values that keep `[proposal]` name the observation they wait for. The duplicate window waits for a pass that produces a duplicate, which needs a link that loses frames or a unicast pass that retries. The wait and the attempt budget wait for a pass that raises `ESP_ERR_ESPNOW_NO_MEM`.

The five settled values bind the ESP32-S3 alone. The ESP32, the ESP32-S3 variants, the ESP32-C3, and the ESP32-C6 carry them unconfirmed, and a run on one of those chips either states the value or replaces it through a record of its own.

The short reply timeout keeps a factor of about 45 over the widest measured reply. That margin rules out a timeout that fires on a slow reply, and it also means the timeout detects a lost line slowly. Watch whether a run that loses a line spends 2 s per retry.

The histogram scale stays fixed, so every record that a corpus stores compares on one bin scale. A later session that measures a distribution outside bins 4 to 8 reopens the scale through a new record.

The queue depth rests on a session where no pass dropped a packet at 1470 bytes. A faster sender, a shorter frame, or a busier receive task can still fill the queue. Watch `dropped_packets` on every run, which the receiving loop record already requires the report to read.

This record settles no value that the session did not measure, so it adds no figure that a later reader would have to unwind.
