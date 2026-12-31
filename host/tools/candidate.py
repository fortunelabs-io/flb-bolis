"""Builds the files of a release candidate from its images and its wheel.

docs/adr/2027-01-01-the-candidate-of-a-release.md states what a candidate holds, and
section 11 of docs/design.md states each step. The candidate workflow calls this script
three times, in this order:

    python host/tools/candidate.py versions --tag v1.0.0-rc.1
    python host/tools/candidate.py manifest <directory of the images>
    python host/tools/candidate.py collect <wheel> <new directory> --commit <commit>

The script needs the installed host package, because the reader of that package decides
whether a manifest is valid. It opens no network connection.
"""

import argparse
import hashlib
import json
import re
import shutil
import struct
import sys
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from esptool.targets import CHIP_DEFS  # type: ignore[import-untyped]

from bolis import BolisError
from bolis.flasher import (
    MANIFEST_NAME,
    MANIFEST_VERSION,
    image_sha256,
    read_manifest,
    verify_image,
)

REPOSITORY: Final = Path(__file__).resolve().parents[2]
CHIPS_FILE: Final = REPOSITORY / ".github" / "supported-chips.json"
HOST_FILE: Final = REPOSITORY / "host" / "pyproject.toml"
COMPONENT_FILE: Final = REPOSITORY / "components" / "bolis" / "idf_component.yml"
FIRMWARE: Final = REPOSITORY / "host" / "src" / "bolis" / "firmware"

# The name follows the usual form of such a list, and `sha256sum --check` reads it.
HASHES_NAME: Final = "SHA256SUMS"

# The line of a notices file that names its image, as notices.py writes it.
ELF_LINE: Final = "ELF SHA-256 of the image: "

VERSION: Final = r"\d+\.\d+\.\d+"
CANDIDATE_TAG: Final = re.compile(rf"v({VERSION})-rc\.[1-9]\d*")
HOST_VERSION: Final = re.compile(rf'^version = "({VERSION})"$', re.MULTILINE)
COMPONENT_VERSION: Final = re.compile(rf'^version: "({VERSION})"$', re.MULTILINE)

# The layout of a merged image. ESP-IDF states each structure: the partition table in
# gen_esp32part.py, the application header in esp_app_format.h, and the application
# description in esp_app_desc.h. The default configuration places the table at 0x8000.
PARTITION_TABLE_ADDRESS: Final = 0x8000
PARTITION: Final = struct.Struct("<2sBBII16sI")
PARTITION_MAGIC: Final = b"\xaa\x50"
PARTITION_TYPE_APPLICATION: Final = 0
APPLICATION_MAGIC: Final = 0xE9
CHIP_ID_OFFSET: Final = 12
DESCRIPTION_OFFSET: Final = 32
DESCRIPTION: Final = struct.Struct("<I12x32s32s16s16s32s32s")
DESCRIPTION_MAGIC: Final = 0xABCD5432


class CandidateError(BolisError):
    """Raised when a file does not belong into a candidate."""


@dataclass(frozen=True)
class ImageFacts:
    """What an image states about itself.

    Attributes:
        chip_id: The number of the chip that the image runs on.
        idf_version: The ESP-IDF version that built the image.
        elf_sha256: The ELF SHA-256 that a node reports in its hello reply, as 64
            lowercase hexadecimal characters.
    """

    chip_id: int
    idf_version: str
    elf_sha256: str


def supported_chips(path: Path = CHIPS_FILE) -> tuple[str, ...]:
    """Reads the chips that a candidate carries an image for.

    Args:
        path: The JSON file that lists the chips.

    Returns:
        The chips, in the form that the manifest uses.

    Raises:
        CandidateError: The file holds no list of known chips, or it names a chip twice.
    """
    chips: Any = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(chips, list) or not chips:
        raise CandidateError(f"{path} holds no list of chips.")
    for chip in chips:
        if chip not in CHIP_DEFS:
            raise CandidateError(f"{path} names {chip!r}, which esptool does not know.")
    if len(set(chips)) != len(chips):
        raise CandidateError(f"{path} names a chip twice.")
    return tuple(chips)


def notices_name(chip: str) -> str:
    """Returns the name of the file that holds the notices of an image.

    Args:
        chip: The chip of the image, in the form that the manifest uses.

    Returns:
        The file name.
    """
    return f"bolis-{chip}-notices.txt"


def stated_version(path: Path, pattern: re.Pattern[str]) -> str:
    """Reads the version that a package file states.

    Args:
        path: The package file.
        pattern: The line that states the version, with the version as its group.

    Returns:
        The version, such as 1.0.0.

    Raises:
        CandidateError: The file does not state one version in that form.
    """
    versions = pattern.findall(path.read_text(encoding="utf-8"))
    if len(versions) != 1:
        raise CandidateError(f"{path} does not state one version as X.Y.Z.")
    return str(versions[0])


def common_version(
    tag: str | None = None,
    host_file: Path = HOST_FILE,
    component_file: Path = COMPONENT_FILE,
) -> str:
    """Returns the version that the package files and the tag share.

    Args:
        tag: The tag of the candidate, or None for a build without a tag.
        host_file: The package file of the host package.
        component_file: The manifest of the firmware component.

    Returns:
        The version, without the suffix of the candidate.

    Raises:
        CandidateError: Two versions differ, or the tag names no candidate.
    """
    host = stated_version(host_file, HOST_VERSION)
    component = stated_version(component_file, COMPONENT_VERSION)
    if host != component:
        raise CandidateError(
            f"The host package states {host}, and the component states {component}."
        )
    if tag is not None:
        match = CANDIDATE_TAG.fullmatch(tag)
        if match is None:
            raise CandidateError(f"The tag {tag!r} does not have the form vX.Y.Z-rc.N.")
        if match[1] != host:
            raise CandidateError(
                f"The tag {tag} names {match[1]}, and the package files state {host}."
            )
    return host


def application_address(image: bytes) -> int:
    """Finds the application of a merged image in its partition table.

    Args:
        image: The bytes of the merged image, which starts at flash address 0.

    Returns:
        The address of the first application.

    Raises:
        CandidateError: The image holds no partition table with an application.
    """
    address = PARTITION_TABLE_ADDRESS
    while address + PARTITION.size <= len(image):
        magic, kind, _, offset, *_ = PARTITION.unpack_from(image, address)
        if magic != PARTITION_MAGIC:
            break
        if kind == PARTITION_TYPE_APPLICATION:
            return int(offset)
        address += PARTITION.size
    raise CandidateError("The image holds no partition table with an application.")


def image_facts(image: bytes) -> ImageFacts:
    """Reads what a merged image states about itself.

    Args:
        image: The bytes of the merged image, which starts at flash address 0.

    Returns:
        The chip, the ESP-IDF version, and the ELF SHA-256.

    Raises:
        CandidateError: The image holds no application with a description.
    """
    address = application_address(image)
    start = address + DESCRIPTION_OFFSET
    if start + DESCRIPTION.size > len(image) or image[address] != APPLICATION_MAGIC:
        raise CandidateError(f"The image holds no application at {address:#x}.")
    magic, _, _, _, _, idf_version, elf_sha256 = DESCRIPTION.unpack_from(image, start)
    if magic != DESCRIPTION_MAGIC:
        raise CandidateError("The application of the image holds no description.")
    (chip_id,) = struct.unpack_from("<H", image, address + CHIP_ID_OFFSET)
    return ImageFacts(
        chip_id=chip_id,
        idf_version=idf_version.rstrip(b"\0").decode("ascii"),
        elf_sha256=elf_sha256.hex(),
    )


def write_manifest(
    images: Path, firmware: Path, chips: Sequence[str], version: str
) -> None:
    """Copies the images and their notices, and writes the manifest.

    Args:
        images: The directory that holds one image and one notices file for each chip,
            as bolis-<chip>.bin and bolis-<chip>-notices.txt.
        firmware: The firmware directory of the host package.
        chips: The supported chips.
        version: The Bolis version that built the images.

    Raises:
        CandidateError: The images are not those of the supported chips, or an image
            has no notices of its own.
        BolisFlashError: The reader of the host package refuses the result.
    """
    expected = {f"bolis-{chip}.bin": chip for chip in chips}
    found = sorted(path.name for path in images.glob("*.bin"))
    if found != sorted(expected):
        raise CandidateError(
            f"{images} holds {found}, and the supported chips need {sorted(expected)}."
        )
    # An image of an earlier build would enter the wheel without a manifest entry.
    for stale in (*firmware.glob("*.bin"), *firmware.glob("*-notices.txt")):
        stale.unlink()

    entries = []
    for name, chip in expected.items():
        image = (images / name).read_bytes()
        facts = image_facts(image)
        if facts.chip_id != CHIP_DEFS[chip].IMAGE_CHIP_ID:
            raise CandidateError(f"{name} holds an image for another chip.")
        notices = images / notices_name(chip)
        if not notices.is_file():
            raise CandidateError(f"{name} has no file {notices.name}.")
        lines = notices.read_text(encoding="utf-8").splitlines()
        if f"{ELF_LINE}{facts.elf_sha256}" not in lines:
            raise CandidateError(f"{notices.name} belongs to another image.")
        shutil.copyfile(notices, firmware / notices.name)
        (firmware / name).write_bytes(image)
        entries.append(
            {
                "chip": chip,
                "file": name,
                "sha256": hashlib.sha256(image).hexdigest(),
                "elf_sha256": facts.elf_sha256,
                "bolis_version": version,
            }
        )
    manifest = {"manifest_version": MANIFEST_VERSION, "images": entries}
    (firmware / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )

    read = read_manifest(firmware)
    if sorted(read) != sorted(chips):
        raise CandidateError("The reader of the host package found other chips.")
    for entry in read.values():
        verify_image(firmware / entry.file, entry)


def collect(
    wheel: Path, firmware: Path, target: Path, version: str, commit: str
) -> None:
    """Puts the files of a candidate into one directory and lists their hashes.

    Args:
        wheel: The wheel, built after the manifest.
        firmware: The firmware directory of the host package.
        target: The directory of the candidate, which this function creates.
        version: The Bolis version of the candidate.
        commit: The commit that the candidate was built from.

    Raises:
        CandidateError: The name of the wheel states another version, or the wheel does
            not carry the images, the notices, and the manifest of the firmware
            directory.
    """
    if wheel.name != f"bolis-{version}-py3-none-any.whl":
        raise CandidateError(f"{wheel.name} is not the wheel of version {version}.")
    entries = read_manifest(firmware)
    names = [MANIFEST_NAME]
    for entry in entries.values():
        names += [entry.file, notices_name(entry.chip)]
    names.sort()
    prefix = "bolis/firmware/"
    with zipfile.ZipFile(wheel) as archive:
        carried = sorted(
            name.removeprefix(prefix)
            for name in archive.namelist()
            if name.startswith(prefix)
        )
        if carried != names:
            raise CandidateError(f"{wheel.name} carries {carried}, and not {names}.")
        for name in names:
            if archive.read(prefix + name) != (firmware / name).read_bytes():
                raise CandidateError(f"{name} in {wheel.name} is another file.")

    target.mkdir(parents=True)
    for source in (wheel, *(firmware / name for name in names)):
        shutil.copyfile(source, target / source.name)
    lines = [f"# Bolis {version}, built from commit {commit}."]
    for entry in entries.values():
        facts = image_facts((target / entry.file).read_bytes())
        lines.append(
            f"# ELF SHA-256 of {entry.file}, built on ESP-IDF {facts.idf_version}: "
            f"{entry.elf_sha256}"
        )
    lines += [
        f"{image_sha256(target / name)}  {name}"
        for name in sorted([wheel.name, *names])
    ]
    (target / HASHES_NAME).write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )


def main(arguments: Sequence[str] | None = None) -> int:
    """Runs one step of the candidate workflow.

    Args:
        arguments: The command line without the name of the script, or None for the
            command line of the process.

    Returns:
        0 when the step passed, and 1 when it refused a file or a version.
    """
    parser = argparse.ArgumentParser(description="Builds the files of a candidate.")
    steps = parser.add_subparsers(dest="step", required=True)
    versions = steps.add_parser("versions", help="compare the versions and the tag")
    versions.add_argument("--tag", help="the tag of the candidate")
    manifest = steps.add_parser("manifest", help="write the manifest of the images")
    manifest.add_argument("images", type=Path, help="the directory of the images")
    files = steps.add_parser("collect", help="collect the files and their hashes")
    files.add_argument("wheel", type=Path, help="the wheel of the candidate")
    files.add_argument("target", type=Path, help="the directory to create")
    files.add_argument("--commit", required=True, help="the commit of the build")
    options = parser.parse_args(arguments)

    try:
        if options.step == "versions":
            print(f"Every file states {common_version(options.tag)}.")
        elif options.step == "manifest":
            chips = supported_chips()
            write_manifest(options.images, FIRMWARE, chips, common_version())
            print((FIRMWARE / MANIFEST_NAME).read_text(encoding="utf-8"), end="")
        else:
            collect(
                options.wheel,
                FIRMWARE,
                options.target,
                common_version(),
                options.commit,
            )
            print((options.target / HASHES_NAME).read_text(encoding="utf-8"), end="")
    except BolisError as error:
        print(f"candidate: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
