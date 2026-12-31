# The candidate of a release

Date: 2027-01-01
Status: Accepted

## Context

Two accepted records fix what a release carries. [`2026-10-01-radio-ownership-and-prebuilt-firmware.md`](./2026-10-01-radio-ownership-and-prebuilt-firmware.md) builds each image from the tagged source on ESP-IDF v5.5.x. [`2026-11-10-firmware-image-carriage.md`](./2026-11-10-firmware-image-carriage.md) puts the images and `manifest.json` into the host package. Neither record states which files the bench tests before a release, or how the same files reach a user. The repository had no tag and no release, and no workflow started from a tag.

**A second build.** ESP-IDF writes the build time into the application. Two builds of commit `469b6a6` for the ESP32-S3, on one machine with ESP-IDF v5.5.4, gave two different ELF SHA-256 values `[measured]`. A build for the final tag would therefore give an image that no bench test used. With `CONFIG_APP_REPRODUCIBLE_BUILD`, two builds in one directory gave the same ELF SHA-256 and the same image `[measured]`. No test covered another machine.

**The ESP-IDF release.** Every bench run used ESP-IDF v5.5.4. The CI container `espressif/idf:release-v5.5` follows a branch, so its content changes between two builds. Later releases of v5.5 hold four changes of the WiFi library that concern ESP-NOW or the transmit power as Bolis uses them:

| Change in ESP-IDF | Commit | First release |
|---|---|---|
| A stale rate control no longer overrides the ESP-NOW data rate | `1a23549f` | v5.5.6 |
| A malformed ESP-NOW packet no longer corrupts the heap | `7dee23a0` | v5.5.7 |
| Sending ESP-NOW data takes the global lock of the WiFi driver | `cab69d1e` | v5.5.7 |
| The transmit power changes when the channel changes | `1757d4a4` | v5.5.7 |

Espressif ships the WiFi library as a binary, so no source shows whether a defect reached Bolis. The three run records of the repository come from v5.5.4. None of their 359,990 send-to-callback times lies below the histogram bin that 1 Mbps predicts `[derived]`. At the baseline channel and payload, the mean RSSI rises with the power set value in each of the three records, except for one step in run 3 that falls by about 0.1 dB `[derived]`. It also rises at every step across the passes that directly follow a channel change `[derived]`. The records show no sign of the rate defect or of the power defect. They cannot rule out the heap defect, because it needs a malformed packet.

**The name.** The clearance of the name is not complete (specification section 2). GitHub shows a public pre-release to every reader, and it shows a draft release only to an account with push access.

If nothing was decided, the first release would publish files that no bench test used, from a toolchain that no file names.

## Alternatives considered

For the files of the release:

- A new build from the final tag, which publishes an image that no bench test used.
- A reproducible build from the final tag, checked against the tested hashes. It also needs a wheel that builds identically and a test on a second machine.
- The files of the tested candidate, published without a new build.

For the place of a candidate:

- A public pre-release, which publishes installable files before the clearance of the name is complete.
- The artifacts of the workflow alone, which expire.
- A draft release, which keeps the files and shows them to accounts with push access.

For the ESP-IDF release:

- v5.5.4, which every bench run used and which holds the heap defect.
- The container of the v5.5 branch, which gives two candidates two toolchains.
- v5.5.7, which holds the four changes and which no bench run has used.

For PyPI:

- The wheel and a source distribution. A source distribution holds no image, so an installation from it cannot flash a board.
- The wheel alone.

## Decision

**The candidate.** A candidate is the set of files that one tag `v<version>-rc.<n>` produces: the wheel, one image for each supported chip, `manifest.json`, and a list of hashes. The list states the SHA-256 of each file and the ELF SHA-256 of each image. The package files state the final version number without the suffix. A tag never moves, and each new candidate takes the next `n`.

**The build.** The tag of a candidate starts the release workflow, and nothing else starts it. The workflow stops and stores no file in each of these cases:

- The commit of the tag is not on `main`.
- The version of the host package, the version of the component, and the version in the tag are not equal.
- A job of the Checks workflow does not pass on that commit.
- The reader of the host package refuses the manifest.

**The toolchain.** The workflow builds every image on ESP-IDF v5.5.7, in the container `espressif/idf:v5.5.7`, which the workflow names by its digest. Checks keeps the container of the v5.5 branch, so a later change of ESP-IDF shows up there first.

**The draft.** The workflow stores the candidate in a draft release on GitHub. It publishes nothing.

**The release.** A candidate becomes the release after its bench test and the trial of its documentation pass. The final tag `v<version>` names the commit of that candidate, and it starts no build. PyPI and the GitHub release carry the files of the candidate byte for byte. PyPI receives the wheel alone.

**A change after a candidate.** A change to the firmware or to the host package needs a new candidate, and the bench test starts again.

This record amends two records, and each one keeps `Status: Accepted`:

- [`2026-10-01-radio-ownership-and-prebuilt-firmware.md`](./2026-10-01-radio-ownership-and-prebuilt-firmware.md), which leaves open which tag starts a build and which v5.5 release builds an image.
- [`2026-11-10-firmware-image-carriage.md`](./2026-11-10-firmware-image-carriage.md), in the time at which CI writes the images and the manifest. CI writes them for a candidate and not for the release.

## Consequences

- The files that a user installs are the files that the bench tested.
- The final tag and the tag of the candidate name one commit, so the source of a release stays traceable.
- Every candidate of one version carries a wheel with the same file name. Only the SHA-256 tells two of them apart.
- The bench test of the candidate is the first bench run on ESP-IDF v5.5.7. The values that the bench settled come from v5.5.4, so the evidence of that run states whether it shows a difference.
- A run record states its ESP-IDF version, so records of both versions stay separable.
- The minimum version of the component stays at v5.5. A source build on an earlier v5.5 release can still hold the heap defect.
- A later ESP-IDF release for the images needs a change of the pin and a bench test. It needs no new record while it stays on v5.5.
- A person without push access cannot open the draft, so a trial outside the project needs the files by another way.
- The jobs of the workflow exchange files as artifacts, and an artifact needs only read access to the repository. The draft therefore keeps the candidate off the release page, and it does not make the files secret.
- PyPI offers no source distribution. A user who wants the source uses the repository.
- A reproducible build stays possible later, because it changes no contract.
- Section 11 of [`docs/design.md`](../design.md) states each step from the tag to the release after this record reaches `Accepted`.
