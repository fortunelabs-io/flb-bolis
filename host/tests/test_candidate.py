"""Tests for the script that builds the files of a release candidate.

Each case uses a small image that holds the structures that the script reads. The Checks
workflow runs the script on an image of ESP-IDF when a pull request changes the release
path.
"""

import hashlib
import importlib.util
import json
import struct
import sys
import zipfile
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest

from bolis.flasher import read_manifest

REPOSITORY = Path(__file__).resolve().parents[2]
SCRIPT = REPOSITORY / "host" / "tools" / "candidate.py"

APPLICATION = 0x10000
ELF_SHA256 = bytes(range(32))
CHIP_ID = {"esp32": 0, "esp32s3": 9}


@pytest.fixture
def candidate() -> Iterator[ModuleType]:
    """Returns the script, which sits outside the package, as a module."""
    spec = importlib.util.spec_from_file_location("candidate", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # A dataclass looks its module up in this table while the module loads.
    sys.modules["candidate"] = module
    spec.loader.exec_module(module)
    yield module
    del sys.modules["candidate"]


def merged_image(chip: str = "esp32s3") -> bytes:
    """Returns an image with a data partition, an application, and its description."""
    image = bytearray(b"\xff" * (APPLICATION + 512))
    rows = ((1, 2, 0x9000, b"nvs"), (0, 0, APPLICATION, b"factory"))
    for index, (kind, subtype, offset, label) in enumerate(rows):
        row = struct.pack(
            "<2sBBII16sI", b"\xaa\x50", kind, subtype, offset, 1, label, 0
        )
        image[0x8000 + 32 * index : 0x8000 + 32 * (index + 1)] = row
    image[APPLICATION] = 0xE9
    struct.pack_into("<H", image, APPLICATION + 12, CHIP_ID[chip])
    description = struct.pack(
        "<I12x32s32s16s16s", 0xABCD5432, b"v1", b"bench", b"", b""
    )
    description += struct.pack("<32s32s", b"v5.5.7", ELF_SHA256)
    image[APPLICATION + 32 : APPLICATION + 32 + len(description)] = description
    return bytes(image)


def write_image(
    directory: Path, chip: str = "esp32s3", elf: bytes = ELF_SHA256
) -> None:
    """Writes the image of the ESP32-S3 job and its notices, as the job names them."""
    (directory / "bolis-esp32s3.bin").write_bytes(merged_image(chip))
    (directory / "bolis-esp32s3-notices.txt").write_text(
        f"The software\nELF SHA-256 of the image: {elf.hex()}\n", encoding="utf-8"
    )


@pytest.fixture
def package(tmp_path: Path, candidate: ModuleType) -> Path:
    """Returns a firmware directory with the manifest of one ESP32-S3 image."""
    images = tmp_path / "images"
    firmware = tmp_path / "firmware"
    images.mkdir()
    firmware.mkdir()
    write_image(images)
    candidate.write_manifest(images, firmware, ("esp32s3",), "1.0.0")
    return firmware


def write_wheel(path: Path, firmware: Path, without: str = "") -> Path:
    """Writes a wheel that carries the files of a firmware directory."""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("bolis/__init__.py", "")
        for file in firmware.iterdir():
            if file.name != without:
                archive.writestr(f"bolis/firmware/{file.name}", file.read_bytes())
    return path


def write_versions(directory: Path, host: str, component: str) -> dict[str, Path]:
    """Writes the two package files with the versions given."""
    host_file = directory / "pyproject.toml"
    component_file = directory / "idf_component.yml"
    host_file.write_text(f'[project]\nversion = "{host}"\n', encoding="utf-8")
    component_file.write_text(f'version: "{component}"\n', encoding="utf-8")
    return {"host_file": host_file, "component_file": component_file}


def test_the_package_files_of_the_repository_state_one_version(
    candidate: ModuleType,
) -> None:
    """A release needs one version, so a change to one file alone fails here."""
    assert candidate.common_version()


def test_the_list_of_supported_chips_is_valid(candidate: ModuleType) -> None:
    """Both workflows read this list, and the first release needs the ESP32-S3."""
    assert "esp32s3" in candidate.supported_chips()


@pytest.mark.parametrize("text", ["[]", '{"a": 1}', '["esp99"]', '["esp32", "esp32"]'])
def test_a_wrong_list_of_chips_is_refused(
    candidate: ModuleType, tmp_path: Path, text: str
) -> None:
    """An empty list would build a candidate without an image."""
    path = tmp_path / "chips.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(candidate.CandidateError):
        candidate.supported_chips(path)


def test_a_tag_of_the_same_version_passes(
    candidate: ModuleType, tmp_path: Path
) -> None:
    """The package files state the version without the suffix of the candidate."""
    files = write_versions(tmp_path, "1.0.0", "1.0.0")
    assert candidate.common_version("v1.0.0-rc.12", **files) == "1.0.0"


@pytest.mark.parametrize(
    "tag",
    ["v1.0.1-rc.1", "v1.0.0", "1.0.0-rc.1", "v1.0.0-rc.0", "v1.0.0-rc.1x", "v1.0-rc.1"],
)
def test_another_tag_is_refused(
    candidate: ModuleType, tmp_path: Path, tag: str
) -> None:
    """The filter of the workflow is wider than the form of a candidate tag."""
    files = write_versions(tmp_path, "1.0.0", "1.0.0")
    with pytest.raises(candidate.CandidateError):
        candidate.common_version(tag, **files)


def test_two_versions_are_refused(candidate: ModuleType, tmp_path: Path) -> None:
    """The hello reply and the host package would state different versions."""
    files = write_versions(tmp_path, "1.0.0", "0.1.0")
    with pytest.raises(candidate.CandidateError, match=r"1\.0\.0.*0\.1\.0"):
        candidate.common_version(**files)


def test_an_image_states_its_hash_and_its_toolchain(candidate: ModuleType) -> None:
    """The ELF SHA-256 comes from the place that the node reads it from."""
    facts = candidate.image_facts(merged_image())
    assert facts.elf_sha256 == ELF_SHA256.hex()
    assert facts.idf_version == "v5.5.7"
    assert facts.chip_id == CHIP_ID["esp32s3"]


@pytest.mark.parametrize("size", [0, 0x8000, APPLICATION, APPLICATION + 64])
def test_a_truncated_image_is_refused(candidate: ModuleType, size: int) -> None:
    """A cut image must not reach the manifest with a wrong hash."""
    with pytest.raises(candidate.CandidateError):
        candidate.image_facts(merged_image()[:size])


def test_the_reader_of_the_host_package_accepts_the_manifest(package: Path) -> None:
    """The command `bolis flash` reads the same entry that the script wrote."""
    entry = read_manifest(package)["esp32s3"]
    assert entry.file == "bolis-esp32s3.bin"
    assert entry.sha256 == hashlib.sha256(merged_image()).hexdigest()
    assert entry.elf_sha256 == ELF_SHA256.hex()
    assert entry.bolis_version == "1.0.0"


def test_an_image_of_an_earlier_build_goes_away(
    candidate: ModuleType, package: Path, tmp_path: Path
) -> None:
    """The wheel takes every image of the directory, so a stale one would ship."""
    (package / "bolis-esp32.bin").write_bytes(b"stale")
    (package / "bolis-esp32-notices.txt").write_bytes(b"stale")
    candidate.write_manifest(tmp_path / "images", package, ("esp32s3",), "1.0.0")
    assert sorted(path.name for path in package.iterdir()) == [
        "bolis-esp32s3-notices.txt",
        "bolis-esp32s3.bin",
        "manifest.json",
    ]


def test_a_missing_or_extra_image_is_refused(
    candidate: ModuleType, package: Path, tmp_path: Path
) -> None:
    """The images and the supported chips must match exactly."""
    for chips in (("esp32s3", "esp32"), ("esp32",)):
        with pytest.raises(candidate.CandidateError, match="supported chips"):
            candidate.write_manifest(tmp_path / "images", package, chips, "1.0.0")


def test_an_image_of_another_chip_is_refused(
    candidate: ModuleType, package: Path, tmp_path: Path
) -> None:
    """The name of the file does not decide which chip an image runs on."""
    write_image(tmp_path / "images", "esp32")
    with pytest.raises(candidate.CandidateError, match="another chip"):
        candidate.write_manifest(tmp_path / "images", package, ("esp32s3",), "1.0.0")


def test_an_image_without_its_notices_is_refused(
    candidate: ModuleType, package: Path, tmp_path: Path
) -> None:
    """The image holds the code of other owners, so it never ships alone."""
    images = tmp_path / "images"
    (images / "bolis-esp32s3-notices.txt").unlink()
    with pytest.raises(candidate.CandidateError, match="has no file"):
        candidate.write_manifest(images, package, ("esp32s3",), "1.0.0")

    write_image(images, elf=bytes(32))
    with pytest.raises(candidate.CandidateError, match="another image"):
        candidate.write_manifest(images, package, ("esp32s3",), "1.0.0")


def test_both_scripts_name_the_image_in_one_form(candidate: ModuleType) -> None:
    """One script writes the line, and the other one reads it in another job."""
    script = (SCRIPT.parent / "notices.py").read_text(encoding="utf-8")
    assert f'ELF_LINE: Final = "{candidate.ELF_LINE}"' in script


def test_a_candidate_holds_every_file_and_its_hash(
    candidate: ModuleType, package: Path, tmp_path: Path
) -> None:
    """The list names each file once, and each hash equals the file beside it."""
    wheel = write_wheel(tmp_path / "bolis-1.0.0-py3-none-any.whl", package)
    target = tmp_path / "candidate"
    candidate.collect(wheel, package, target, "1.0.0", "abc123")

    names = {
        "bolis-1.0.0-py3-none-any.whl",
        "bolis-esp32s3-notices.txt",
        "bolis-esp32s3.bin",
        "manifest.json",
    }
    assert {path.name for path in target.iterdir()} == {*names, "SHA256SUMS"}
    lines = (target / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    comments = [line for line in lines if line.startswith("#")]
    hashes = dict(line.split("  ")[::-1] for line in lines if line not in comments)
    assert hashes == {
        name: hashlib.sha256((target / name).read_bytes()).hexdigest() for name in names
    }
    assert "abc123" in comments[0]
    assert comments[1].endswith(
        f"bolis-esp32s3.bin, built on ESP-IDF v5.5.7: {ELF_SHA256.hex()}"
    )


@pytest.mark.parametrize(
    "without", ["manifest.json", "bolis-esp32s3.bin", "bolis-esp32s3-notices.txt"]
)
def test_a_wheel_without_a_firmware_file_is_refused(
    candidate: ModuleType, package: Path, tmp_path: Path, without: str
) -> None:
    """A wheel that was built before the manifest cannot flash a board."""
    wheel = write_wheel(tmp_path / "bolis-1.0.0-py3-none-any.whl", package, without)
    with pytest.raises(candidate.CandidateError, match="carries"):
        candidate.collect(wheel, package, tmp_path / "candidate", "1.0.0", "abc123")


def test_a_wheel_with_another_image_is_refused(
    candidate: ModuleType, package: Path, tmp_path: Path
) -> None:
    """The image in the wheel is the image that the bench tests."""
    wheel = write_wheel(tmp_path / "bolis-1.0.0-py3-none-any.whl", package)
    path = package / "bolis-esp32s3.bin"
    path.write_bytes(path.read_bytes() + b"\xff")
    with pytest.raises(candidate.CandidateError, match="another file"):
        candidate.collect(wheel, package, tmp_path / "candidate", "1.0.0", "abc123")


def test_a_wheel_of_another_version_is_refused(
    candidate: ModuleType, package: Path, tmp_path: Path
) -> None:
    """The file name on PyPI states the version."""
    wheel = write_wheel(tmp_path / "bolis-0.1.0-py3-none-any.whl", package)
    with pytest.raises(candidate.CandidateError, match=r"1\.0\.0"):
        candidate.collect(wheel, package, tmp_path / "candidate", "1.0.0", "abc123")


def test_a_refusal_ends_with_status_1(
    candidate: ModuleType, capsys: pytest.CaptureFixture[str]
) -> None:
    """A step of the workflow fails on the exit status."""
    assert candidate.main(["versions", "--tag", "v9.9.9"]) == 1
    assert "v9.9.9" in capsys.readouterr().err


def test_the_manifest_is_the_form_of_the_carriage_record(package: Path) -> None:
    """The carriage record fixes the keys, and a change to one needs a new record."""
    manifest = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    assert list(manifest) == ["manifest_version", "images"]
    assert list(manifest["images"][0]) == [
        "chip",
        "file",
        "sha256",
        "elf_sha256",
        "bolis_version",
    ]
