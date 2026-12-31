# The notices of third-party parts

Date: 2027-01-01
Status: Proposed

## Context

A firmware image holds compiled code that other owners wrote. The link map of an ESP32-S3 build on ESP-IDF v5.5.4 names lwIP, wpa_supplicant, Mbed TLS, FreeRTOS, Newlib, the GCC runtime, and the binary libraries of Espressif. The BSD licenses of lwIP and wpa_supplicant ask a binary copy to reproduce the copyright notice and the license text. No file of Bolis carried such a notice. [`2027-01-01-the-candidate-of-a-release.md`](./2027-01-01-the-candidate-of-a-release.md) lists the files of a candidate, and the list names no notices. If nothing was decided, the wheel and the release would publish the code of these owners without their notices.

## Alternatives considered

For the source of the notices:

- A text that a person writes and git tracks. It goes out of date without a sign when ESP-IDF or the configuration changes.
- The copyright page of ESP-IDF. It names every part that ESP-IDF can hold, and it holds few license texts.
- A software bill of materials. It names each license, and it holds no copyright notice and no license text.
- A text that the build of the image writes from its link maps, the headers of the linked source files, and the license files of the same ESP-IDF.

For the place of the notices:

- The wheel alone. A person who takes an image from the release page then receives no notice.
- One file for all images. Two chips can link different parts.
- One file for each image, in the wheel and in the candidate.

## Decision

The build of an image writes the notices of that image into `bolis-<chip>-notices.txt`. The text names each linked part, its owners, and its license, and it states the ELF SHA-256 of the image. Each license text comes from the ESP-IDF or the compiler that built the image. If a linked object has no known license, the build fails.

The wheel carries the file beside the image. The candidate carries it as a file of its own, and the list of hashes names it. If a notices file states another ELF SHA-256 than its image, the workflow stops and stores no file.

This record amends [`2027-01-01-the-candidate-of-a-release.md`](./2027-01-01-the-candidate-of-a-release.md), which keeps `Status: Accepted`, in the files of a candidate.

## Consequences

- A person who holds an image from the wheel or from the release page finds its notices beside it.
- A change of ESP-IDF or of the configuration changes the notices with no manual step.
- A new part without a known license stops the build until a rule names its license.
- The manifest keeps its format, and `bolis flash` does not read the notices.
- The list covers the linked objects. It does not cover a macro or an inline function of a header file.
- ESP-IDF states that the WiFi library holds FreeBSD net80211 code under a BSD license, and it holds no text of that license. The notices state the owner and this gap.
- The notices are not a legal review. A review can add a rule or a text without a change of this record.
- The license field of the host package states the license of Bolis alone.
