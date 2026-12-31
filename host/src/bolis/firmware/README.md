# Firmware images

CI places one prebuilt image per supported chip in this directory when it builds a release candidate, beside one `manifest.json` that names the file, the image hash, the ELF hash, and the Bolis version of each entry (`docs/adr/2026-11-10-firmware-image-carriage.md`). Beside each image stands `bolis-<chip>-notices.txt`, which lists the software in the image and the licenses of that software (`docs/adr/2027-01-01-the-notices-of-third-party-parts.md`). Git tracks none of these files (`.gitignore`).

A checkout therefore carries no image, and `bolis flash` reports that the package holds none. An installed release carries all of them. A source build follows the example project in `components/bolis/examples/bench/`.
