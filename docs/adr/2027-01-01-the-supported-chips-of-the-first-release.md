# The supported chips of the first release

Date: 2027-01-01
Status: Proposed

## Context

[`2026-10-01-radio-ownership-and-prebuilt-firmware.md`](./2026-10-01-radio-ownership-and-prebuilt-firmware.md) gave each supported chip its own prebuilt image and put the ESP32 first. Specification section 4 and [`docs/design.md` section 11](../design.md#11-distribution-and-release) repeated that order, and the design let the ESP32-S3, the ESP32-C3, and the ESP32-C6 follow as hardware allows.

The bench followed another order. No ESP32 board was available, so the first bench run used two ESP32-S3 boards ([`2026-12-04-the-chip-of-the-first-bench-run.md`](./2026-12-04-the-chip-of-the-first-bench-run.md)). Every later bench run used the ESP32-S3 as well, and no evidence file states a run on another chip. The values that these sessions settled bind the ESP32-S3 alone ([`2026-12-04-the-bench-values-of-the-first-session.md`](./2026-12-04-the-bench-values-of-the-first-session.md)). CI built the bench example for the ESP32 alone, so no check covered the chip that every result came from.

The user pages already named the ESP32-S3 as the only chip of the first release. If nothing was decided, the accepted record, the specification, and the design would promise an ESP32 image that no node had ever run, and the user pages would contradict them.

## Alternatives considered

- The ESP32 first, as the earlier record states, which holds the release until two ESP32 boards and their evidence exist.
- The ESP32-S3 and the ESP32 together, with no run on an ESP32, which ships constants that only an ESP32-S3 measured.
- An image for each of the four chips, with a text that marks three of them as untested, which gives a user a result that no evidence supports.
- The ESP32-S3 alone, with each other chip after its own bench test.

## Decision

**The first release.** The first release supports the ESP32-S3, and it carries the image of that chip.

**The condition for a chip.** A chip is supported when two boards of that chip pass one bench test with the files of a release candidate:

- `bolis flash` writes the image to both boards, and both nodes confirm the ELF SHA-256 of the manifest.
- `bolis run` completes the default plan with exit status 0, and every cell is valid.

An evidence file states the test. A manifest of a release names only the chips that passed.

**The ESP32.** The ESP32 joins the first release if it passes before the bench test of that release ends. The release does not wait for it.

**The ESP32-C3 and the ESP32-C6.** Both chips wait for a later release.

**CI.** CI builds the bench example for each supported chip on every pull request that changes the firmware.

This record amends [`2026-10-01-radio-ownership-and-prebuilt-firmware.md`](./2026-10-01-radio-ownership-and-prebuilt-firmware.md) in the statement that the ESP32 comes first. That record keeps `Status: Accepted`.

## Consequences

- A user of the default path needs two ESP32-S3 boards.
- `bolis flash` stops before it writes to a board with another chip, and it names the chips that the manifest carries.
- A source build for another chip stays possible, and no evidence covers its results.
- The first candidate carries no ESP32 image. A test of the ESP32 needs a new candidate with both images, and the bench test runs again on both chips.
- A later chip needs two boards, one bench test, and one image. It needs no new record.
- The LED rule does not change. The image of a chip configures an LED only after the trial and the comparison of [`2026-12-26-the-state-of-a-node-on-its-led.md`](./2026-12-26-the-state-of-a-node-on-its-led.md).
- The CI build for the ESP32 stays, because it protects the source build of that chip. It does not make the ESP32 a supported chip.
- Specification section 4 and section 11 of [`docs/design.md`](../design.md) change after this record reaches `Accepted`.
- Thinkbook section 11 changes in its next version.
