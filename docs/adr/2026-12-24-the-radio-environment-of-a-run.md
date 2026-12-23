# The radio environment of a run

Date: 2026-12-24
Status: Proposed

## Context

The verification pair of 2026-12-21 and 2026-12-22 did not pass. Both nodes were placed again at the declared geometry, both runs used one firmware image, and run 2 lost 829 packets where run 1 lost 67. [`2026-10-01-reproducibility-verification.md`](./2026-10-01-reproducibility-verification.md) and section 9 of [`docs/design.md`](../design.md) stated that a pass shows that the declared geometry is enough to rebuild the result on the same bench. No field of a run stated the radio environment, so a pair could not show whether the environment of its two runs was the same.

The two run records are in [`host/tests/data/`](../../host/tests/data/README.md), and every figure below comes from them. A loss and a wait share are `[derived]`, and an RSSI is `[measured]`, except that the RSSI of channel 1 is the `[derived]` mean over its 8 baseline cells. The wait share is defined in the decision. Each row holds the baseline power set value of 44 and the baseline payload of 128 bytes.

| Channel | Mean RSSI, run 1 and run 2 | First-attempt loss, run 1 and run 2 | Wait share, run 1 and run 2 |
|---|---|---|---|
| 1, over 8 cells | -36.9 and -35.9 dBm | 0 to 0.0005, and 0.0005 to 0.0325 | 0.059 to 0.196, and 0.106 to 0.169 |
| 2 | -36.8 and -35.7 dBm | 0 and 0.0080 | 0.302 and 0.117 |
| 3 | -36.7 and -35.0 dBm | 0 and 0.0015 | 0.093 and 0.069 |
| 4 | -37.3 and -36.3 dBm | 0.0085 and 0.0005 | 0.098 and 0.094 |
| 5 | -37.2 and -37.4 dBm | 0.0025 and 0 | 0.136 and 0.088 |
| 6 | -37.5 and -42.2 dBm | 0 and 0 | 0.110 and 0.096 |
| 7 | -36.4 and -44.1 dBm | 0 and 0 | 0.012 and 0.022 |
| 8 | -37.7 and -47.1 dBm | 0 and 0 | 0.013 and 0.028 |
| 9 | -37.6 and -46.8 dBm | 0 and 0 | 0.003 and 0.083 |
| 10 | -36.7 and -46.5 dBm | 0 and 0 | 0.049 and 0.045 |
| 11 | -35.5 and -47.1 dBm | 0 and 0 | 0.117 and 0.100 |

**Loss did not follow RSSI.** In run 2, channels 1 to 4 lost packets at -35 to -36 dBm, and channels 6 to 11 lost none at -42 to -47 dBm. Section 7.4 of the evidence document FLB-BOL-2026-01-EVD states the same across the pair. Power set value 28 on channel 1 read -45.6 dBm and lost 0.0290 in cell 6 of run 2. Channel 10 read -46.5 dBm and lost none in cell 21 of that run. The repository does not hold that document, and its cell tables equal the two run records.

**The loss had a place in time.** Cells 4 to 11 of run 2 held 620 of the 829 lost packets. A text that is typed once per run cannot state a change inside the run.

**The cause stayed open.** The RSSI of channels 6 to 11 fell by 4.7 to 11.6 dB between the two runs ([`2026-12-24-the-correction-of-the-second-run.md`](../../evidence/2026-12-24-the-correction-of-the-second-run.md)). The placement, the environment, or both can therefore have changed. The two records do not separate them.

**What the firmware can measure.** Four sources exist on the ESP32 and the ESP32-S3. The public headers and the WiFi guide of ESP-IDF v5.5.4 state the last three:

- The time from `esp_now_send` to the send callback. A WiFi sender waits while it senses a busy channel, so this time grows with the use of the channel. The sender already bins it in `send_to_callback_us_histogram`. ESP-IDF does not state what level of energy makes an ESP-NOW sender wait.
- The length, the rate, and the RSSI of each WiFi frame that sniffer mode decodes, which give a decoded airtime.
- A noise floor in the metadata of each received frame. The header does not state how the radio measures it or over what time.
- The access points that a scan finds, which state the networks that are present and not the traffic that they send.

**What the firmware cannot measure:**

- The total time that a channel is busy. The public headers state no function that returns it.
- The energy of a source that is not WiFi, such as Bluetooth or a microwave oven, as a quantity of its own.
- The airtime of a WiFi frame that the chip does not decode. This covers a frame that is too weak, a frame that collided, and an 802.11ax frame, because neither chip supports that format.
- Other traffic at the receiver at the moment of a lost packet, because a lost packet gives no reading.

**What the wait share showed.** The wait share changed with the channel. In run 1 it read 0.003 on channel 9 and 0.302 on channel 2. It did not separate the cells that lost packets. On channel 1 at 128 bytes, its mean was 0.119 over the 4 cells of run 2 inside cells 4 to 11, and 0.121 over the 14 cells outside them. Cell 26 of run 2 read 0.169 and lost 0.0005, and cell 11 read 0.135 and lost 0.0325. Channel 2 read its higher share in the run where it lost nothing.

If nothing was decided, section 9 would claim more than a pair can show, and a later pair could fail with no statement of the channel that each run met.

## Alternatives considered

- Add a sixth declared field for the environment, which costs no measurement. A person cannot see the use of a channel, one text cannot follow a change inside a run, and `surroundings` already takes a source that a person knows.
- Decode the airtime on the receiver with sniffer mode before each pass. It states the traffic at the receiver. It misses the pass itself, needs a new command and new firmware, and adds 108 s to a broadcast run at a window of 1 s per cell. At 20 cm both nodes are likely to hear the same traffic, so it is likely to repeat the wait share.
- Decode the airtime during the pass, which sees the right moment. The WiFi guide states that sniffer mode has a great impact on throughput, so the measurement can change the loss that it explains.
- Record the noise floor of each received packet, which costs one key. ESP-IDF does not state what the value covers, so a report cannot state its meaning.
- Count the access points with a scan, which names networks and does not state their traffic.
- State the wait share from the histogram that each run already records.
- Change the claim of section 9 alone, which removes the false statement and leaves the measurement that the run already holds unread.

## Decision

**The occupancy.** A run states the occupancy of its channel as the wait share of each broadcast pass. No declared field is added.

**The wait share.** Let $T$ be the airtime of the largest frame of the pass at 1 Mbps, from the airtime model of thinkbook section 3. The wait share is the count of `send_to_callback_us_histogram` in every bin above the bin that holds $T$, divided by the count of all bins. The payload size comes from the value that the receiver read back. The wait share is `[derived]`. A pass with an empty histogram has no wait share.

**The scope.** The wait share covers the broadcast pass alone, because the time of a unicast pass also holds the acknowledgment and each retry. Two wait shares compare only at one payload size, because the distance from $T$ to the upper edge of its bin changes with the payload. At 128 bytes, $T$ is 1560 microseconds and the edge is 2048 microseconds, so a frame that waited less than 488 microseconds does not count. Thinkbook section 2 states a backoff in slots of about 481 microseconds `[borrowed]`, so a wait of one slot does not count, and the wait share is a lower bound.

**The limits.** The report states that the wait share is what the sender sensed during the pass. It states that the share does not measure the total use of the channel, does not name a source or state whether that source is WiFi, and does not state what reached the receiver.

**The report.** The report states the wait share of each broadcast pass in run order beside its loss. It names no cause.

**No effect on a verdict.** The wait share does not enter the rule for moved loss, the drift band, or the pass test of a pair.

**The claim of a pair.** A pass shows that the result held on one bench after both nodes were placed again at the declared geometry on a later day. It does not show that the declared geometry is enough to rebuild the result, because the radio environment is not controlled and the wait share states only part of it. A pair that does not pass does not show whether the placement, the environment, or both changed.

This record amends [`2026-10-01-reproducibility-verification.md`](./2026-10-01-reproducibility-verification.md) in the claim of a pass. The pass test does not change. That record keeps `Status: Accepted`.

## Consequences

- The firmware, the control line contract, and the run record format do not change.
- A run takes no more time, and the new verification pair does not wait for new firmware.
- The records of run 1 and run 2 already hold the wait share, so a report built again from either one can state it.
- The report builder needs a change that reads the histogram of a broadcast pass.
- `docs/design.md` sections 8 and 9 change after this record reaches `Accepted`. Thinkbook section 10 follows in its next version.
- The change to the report builder does not merge while this record carries `Proposed`.
- The wait share does not explain the loss of run 2, so a later pair can fail with equal wait shares.
- A source that the sender does not sense, and that reaches the receiver, stays invisible.
- A distance larger than 20 cm can let the two nodes hear different traffic, and the wait share then states the side of the sender alone.
- The sender task also adds time before a callback, so a small wait share does not prove traffic. The lowest share of the pair is 0.003.
- This record does not decide how a run states its placement more precisely.
- Watch the new pair for lossy cells at an ordinary wait share. If they appear again, the sniffer on the receiver is the next option, and it needs a new record.
