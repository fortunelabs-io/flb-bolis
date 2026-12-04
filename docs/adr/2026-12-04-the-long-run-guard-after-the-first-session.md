# The long-run guard after the first session

Date: 2026-12-04
Status: Accepted

## Context

A public issue reported that ESP-NOW stops sending after about 78,000 broadcast frames on one ESP-IDF v5.x build, with `ESP_ERR_ESPNOW_NO_MEM` ([S14] `[borrowed]`). [`2026-10-01-loss-metric-and-send-mode.md`](./2026-10-01-loss-metric-and-send-mode.md) made a guard against that failure required, because a broadcast run of the default plan sends about 72,000 frames and a unicast run about 144,000.

[`2026-12-01-the-long-run-guard-of-a-pass.md`](./2026-12-01-the-long-run-guard-of-a-pass.md) fixed the guard. The sender re-initializes ESP-NOW inside the `go` command, before the first frame of each pass, so every pass starts on a session that carries the frames of that pass alone.

[`docs/bench-spike.md`](../bench-spike.md) section 3.2 stated the test and its consequence. A pass that reaches its budget with `no_mem_events` at zero states that the failure does not occur on the build under test, which puts the need for the guard in question, and the guard is a consequence of an accepted record, so dropping it needs a new record.

The first bench session ran that test on 2026-12-04 and recorded it in [`evidence/2026-12-04-the-first-bench-session.md`](../../evidence/2026-12-04-the-first-bench-session.md). One broadcast pass carried 80000 frames inside one ESP-NOW session, because the guard re-initializes at the start of a pass and not inside one. The pass reached its budget in 154.153 s with `callback_ok` at 80000, `callback_failed` at 0, `no_mem_events` at 0, and an empty `send_errors`. The session did not reproduce the failure.

That observation covers one chip at one revision, one build, one pass, and one payload size. It also covers 80000 frames, while a guardless unicast run of the default plan would accumulate about 144,000 frames in one session, which is close to twice the count that the session tested.

If nothing is decided, section 3.2 keeps a question that the session answered, and the guard rests on a borrowed report that one session did not reproduce, with no record stating whether the guard stays.

## Alternatives considered

Drop the guard, because the session did not reproduce the failure, which rests a removal on one pass, one chip, and one build, and which leaves a guardless unicast run exposed at about 144,000 frames while the session tested 80000.

Keep the guard and write no record, which leaves the question of section 3.2 open in the file that states the procedure, and which leaves the next reader to run the test again.

Put the guard behind a Kconfig option, which puts a run-time difference into the image, splits a corpus on a setting that no run compares, and needs a key in the `hello` reply so a record states which image produced it.

Keep the guard, and state what the session measured and what the measurement does not cover.

## Decision

The guard stays, exactly as [`2026-12-01-the-long-run-guard-of-a-pass.md`](./2026-12-01-the-long-run-guard-of-a-pass.md) fixed it. No behavior of the firmware changes.

The first session did not reproduce the reported failure. One ESP-NOW session carried 80000 frames with `no_mem_events` at 0 and an empty `send_errors`.

That result holds for the ESP32-S3 at revision v0.2, on ESP-IDF v5.5.4, for one broadcast pass of 80000 frames at a payload of 128 bytes, on one bench. It states nothing about another chip, another build, or a count above 80000.

The borrowed report keeps its `[borrowed]` label and its source key. This session neither confirms it nor refutes it for a build other than the one it ran.

A later record may drop the guard. Such a record needs a pass that crosses the reported count on each chip that a release supports, and a count that covers the frames a guardless unicast run accumulates.

## Consequences

The guard stays in place, so the frame budget of one pass bounds the frames that one ESP-NOW session carries, and the requirement of the loss metric record stands.

The question of `docs/bench-spike.md` section 3.2 is answered for the configuration that the session ran, and it stays open for every other chip and build.

The guard keeps the default plan from reproducing the failure, because no pass of that plan reaches the reported count in one session. A session that tests the failure sets a budget above the count, as this session did.

A broadcast run of the default plan holds about 36 passes and a unicast run about 72, so the guard runs that many times per run. Each run of the guard costs one `esp_now_deinit`, one `esp_now_init`, one callback registration, and two peer additions, and those calls sit before the first frame of a pass, outside the window that `send_to_callback_us_histogram` measures.

The 80000-frame pass completed with the guard in effect, so the guard does not prevent a pass of that length.

Watch a run on the ESP32, the ESP32-C3, and the ESP32-C6. The failure may appear on one of those, and the guard would then be load-bearing rather than insurance.

Keeping the guard costs the calls above on every pass of every run, including runs on a build where the failure does not occur. That cost buys the same behavior on a build where it does.
