"""Tests for the script that writes the notices of a firmware image.

Each case uses a small tree with the files that the script reads from ESP-IDF and from
the compiler. The Checks workflow runs the script on a real build when a pull request
changes the release path.
"""

import importlib.util
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest

REPOSITORY = Path(__file__).resolve().parents[2]
SCRIPT = REPOSITORY / "host" / "tools" / "notices.py"

SPDX = "/*\n * SPDX-FileCopyrightText: {}\n *\n * SPDX-License-Identifier: {}\n */\n"
BSD_TEXT = """Redistribution and use in binary forms are permitted.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS "AS IS", EVEN IF ADVISED OF THE
POSSIBILITY OF SUCH DAMAGE."""
LWIP_HEADER = f"""/**
 * @file
 * Describes the file and names no owner.
 */

/*
 * Copyright (c) 2001-2004 Institute.
 * All rights reserved.
 *
 * {BSD_TEXT.replace(chr(10), chr(10) + " * ")}
 *
 * This file is part of the stack.
 */
#include "lwip.h"
"""
README_BSD = """/*
 * Common functions
 * Copyright (c) 2002-2019, Author
 *
 * This software may be distributed under the terms of the BSD license.
 * See README for more details.
 */
"""

IDF_FILES = {
    "LICENSE": "\n   Apache License\n   Text of Apache.\n",
    "docs/en/COPYRIGHT.rst": (
        "All original source code in this repository is Copyright (C) 2015 Espressif. "
        "This source code has a license.\n"
        "* `FreeBSD net80211`_, Copyright (C) 2004 Leffler and licensed under BSD.\n"
        "Xtensa libhal MIT License\n====\n\nCopyright (C) 2003 Tensilica Inc.\n\n"
        "Permission of libhal.\n\nTinyBasic Plus MIT License\n"
    ),
    "components/openthread/openthread/LICENSE": f"Copyright OpenThread\n\n{BSD_TEXT}\n",
    "components/freertos/FreeRTOS-Kernel/LICENSE.md": "MIT License\n\nPermission.\n",
    "components/wpa_supplicant/README": "Text of the README of wpa_supplicant.\n",
    "components/esp_wifi/lib/LICENSE": "\n   Apache License\n   Text of Apache.\n",
    "components/lwip/init.c": LWIP_HEADER,
    "components/heap/tlsf.c": SPDX.format("2006 Conte", "BSD-3-Clause"),
    "components/log/log.c": SPDX.format("2015 Espressif", "Apache-2.0"),
    "components/mbedtls/aes.c": SPDX.format("Mbed", "Apache-2.0 OR GPL-2.0-or-later"),
    "components/wpa_supplicant/common.c": README_BSD,
    "components/dedicated/fast.c": SPDX.format("2015 Author", "CC0-1.0")
    + "\n/*\n * Fast function\n *\n * The author dedicated all copyright.\n */\n",
    "components/terse/terse.c": SPDX.format("2015 Author", "CC0-1.0"),
    "components/odd/odd.c": SPDX.format("2020 Odd", "Odd-1.0"),
    "components/bare/bare.c": "#include <stdio.h>\n",
    "components/named/named.c": "/* Copyright 2020 Somebody\n * Ask first. */\n",
    "components/noted/noted.c": SPDX.format("2020 Noted", "Apache-2.0"),
    "components/noted/NOTICE": "A notice.\n",
}


@pytest.fixture
def notices() -> Iterator[ModuleType]:
    """Returns the script, which sits outside the package, as a module."""
    spec = importlib.util.spec_from_file_location("notices", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # A dataclass looks its module up in this table while the module loads.
    sys.modules["notices"] = module
    spec.loader.exec_module(module)
    yield module
    del sys.modules["notices"]


class Build:
    """A build directory whose link map names the parts that a case asks for."""

    def __init__(self, root: Path) -> None:
        """Writes the files of ESP-IDF, of the compiler, and of the project."""
        self.idf = root / "idf"
        self.project = root / "project"
        self.compiler = root / "compiler"
        self.build = self.project / "build"
        for name, text in IDF_FILES.items():
            write(self.idf / name, text)
        licenses = self.compiler / "share" / "licenses"
        write(licenses / "newlib" / "COPYING.NEWLIB", "Text of Newlib.\n")
        write(licenses / "gcc" / "COPYING.RUNTIME", "Text of the exception.\n")
        write(self.project / "main.c", SPDX.format("2026 Fortunelabs", "Apache-2.0"))

    def link(self, *parts: str, extra: str = "") -> None:
        """Links the named components, the project, and the named libraries.

        Args:
            parts: A component such as lwip, or the path of a library.
            extra: Lines to add to the link map.
        """
        commands = []
        lines = ["Linker script and memory map", ""]
        for part in ("main", *parts):
            if part.endswith(".a"):
                member = f"{part}(x.o)"
            else:
                directory = self.idf / "components" / part
                file = self.project / "main.c"
                if part != "main":
                    (file,) = directory.glob("*.c")
                output = f"esp-idf/{part}/CMakeFiles/{part}.dir/{file.name}.obj"
                compiler = f"{self.compiler.as_posix()}/bin/xtensa-esp32s3-elf-gcc"
                commands.append(
                    {
                        "command": f"{compiler} -o {output} -c {file.as_posix()}",
                        "file": file.as_posix(),
                    }
                )
                member = f"esp-idf/{part}/lib{part}.a({file.name}.obj)"
            lines.append(
                f" .text.{Path(part).name}\n      0x42000020     0x10 {member}"
            )
        text = "\n".join([*lines, extra, ""])
        for map_name, commands_name in (
            ("bolis_bench.map", "compile_commands.json"),
            ("bootloader/bootloader.map", "bootloader/compile_commands.json"),
        ):
            write(self.build / map_name, text)
            write(self.build / commands_name, json.dumps(commands))

    def library(self, name: str) -> str:
        """Returns the path of a library in ESP-IDF, as a link map names it."""
        return (self.idf / "components" / name).as_posix()


def write(path: Path, text: str) -> None:
    """Writes a file and its directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def build(tmp_path: Path) -> Build:
    """Returns the small tree."""
    return Build(tmp_path)


def collect(notices: ModuleType, build: Build) -> dict[str, tuple[str, ...]]:
    """Returns the owners and the title of each part, without the project."""
    found = notices.image_notices(build.build, build.idf, build.project)
    return {
        notice.part: (notice.title, notice.text, *notice.owners)
        for notice in found
        if notice.part != "Bolis"
    }


def test_the_header_of_a_source_file_gives_the_notice(
    notices: ModuleType, build: Build
) -> None:
    """The text starts at the owner and ends with the disclaimer."""
    build.link("lwip")
    title, text, *owners = collect(notices, build)["lwip"]
    assert title == "License of lwip"
    assert owners == ["Copyright (c) 2001-2004 Institute."]
    assert text == f"All rights reserved.\n\n{BSD_TEXT}"


def test_an_identifier_gives_the_text_of_esp_idf(
    notices: ModuleType, build: Build
) -> None:
    """The header names the license alone, and the owner of another part stays out."""
    build.link("heap", "log")
    found = collect(notices, build)
    assert found["heap"] == ("BSD-3-Clause", BSD_TEXT, "2006 Conte")
    assert found["log"][0] == "Apache-2.0"
    assert found["log"][1].endswith("Text of Apache.")


def test_a_choice_of_licenses_takes_apache(notices: ModuleType, build: Build) -> None:
    """Bolis carries Apache-2.0, so it takes the same license here."""
    build.link("mbedtls")
    assert collect(notices, build)["mbedtls"][0] == "Apache-2.0"


def test_a_header_that_names_the_readme_gives_its_text(
    notices: ModuleType, build: Build
) -> None:
    """The header of wpa_supplicant holds no license text."""
    build.link("wpa_supplicant")
    _, text, owner = collect(notices, build)["wpa_supplicant"]
    assert text == "Text of the README of wpa_supplicant."
    assert owner == "Copyright (c) 2002-2019, Author"


def test_a_dedication_states_its_terms_in_the_source(
    notices: ModuleType, build: Build
) -> None:
    """The image for the ESP32 holds such a file, and ESP-IDF holds no text for it."""
    build.link("dedicated")
    assert collect(notices, build)["dedicated"] == (
        "CC0-1.0",
        "Fast function\n\nThe author dedicated all copyright.",
        "2015 Author",
    )


def test_a_binary_library_has_a_rule(notices: ModuleType, build: Build) -> None:
    """These libraries arrive without a source file."""
    compiler = f"{build.compiler.as_posix()}/bin/../lib"
    build.link(
        build.library("esp_wifi/lib/esp32s3/libpp.a"),
        build.library("xtensa/esp32s3/libxt_hal.a"),
        f"{compiler}/libc.a",
        f"{compiler}/libstdc++.a",
    )
    found = collect(notices, build)
    assert found["esp_wifi (libpp.a)"][2] == "Copyright (C) 2015 Espressif"
    assert found["xtensa (libxt_hal.a)"][1:] == (
        "Permission of libhal.",
        "Copyright (C) 2003 Tensilica Inc.",
    )
    assert found["Newlib"][1] == "Text of Newlib."
    assert found["GCC runtime (libstdc++.a)"][1] == "Text of the exception."


def test_the_wifi_library_also_names_freebsd(notices: ModuleType, build: Build) -> None:
    """The copyright page of ESP-IDF names a second owner of this library."""
    build.link(build.library("esp_wifi/lib/esp32s3/libnet80211.a"))
    found = notices.image_notices(build.build, build.idf, build.project)
    owners = {
        notice.title: notice.owners
        for notice in found
        if notice.part == "esp_wifi (libnet80211.a)"
    }
    assert owners == {
        "Apache-2.0": ("Copyright (C) 2015 Espressif",),
        "BSD license of FreeBSD net80211": (
            "FreeBSD net80211, Copyright (C) 2004 Leffler and licensed under BSD.",
        ),
    }


@pytest.mark.parametrize(
    ("part", "message"),
    [
        ("odd", "Odd-1.0"),
        ("terse", "states no terms"),
        ("bare", "states no owner"),
        ("named", "no known license"),
        ("noted", "NOTICE"),
    ],
)
def test_a_part_without_a_known_license_is_refused(
    notices: ModuleType, build: Build, part: str, message: str
) -> None:
    """A new part must not enter an image without its notice."""
    build.link("log", part)
    with pytest.raises(notices.NoticeError, match=message):
        collect(notices, build)


def test_an_unknown_library_is_refused(notices: ModuleType, build: Build) -> None:
    """The message names every unknown library, and not the first one alone."""
    build.link(build.library("bt/lib/libbt.a"), "/opt/other/libother.a")
    with pytest.raises(notices.NoticeError) as caught:
        collect(notices, build)
    assert "libbt.a" in str(caught.value)
    assert "libother.a" in str(caught.value)


def test_an_object_outside_the_image_needs_no_notice(
    notices: ModuleType, build: Build
) -> None:
    """The map also lists the debug sections and the sections without a byte."""
    build.link(
        "log",
        extra=(
            " .debug_info  0x00000010  0x99 esp-idf/x/libx.a(debug.c.obj)\n"
            " .text.empty  0x42000090  0x0 esp-idf/x/libx.a(empty.c.obj)"
        ),
    )
    assert list(collect(notices, build)) == ["log"]


def test_an_empty_map_is_refused(notices: ModuleType, build: Build) -> None:
    """A change of the map format must not give a file without a notice."""
    build.link("log")
    write(build.build / "bolis_bench.map", "Linker script and memory map\n")
    with pytest.raises(notices.NoticeError, match="names no linked object"):
        collect(notices, build)


def test_the_text_states_each_license_once(notices: ModuleType, build: Build) -> None:
    """The first lines name the image, and every part stands above its license."""
    build.link("log", "mbedtls", "lwip")
    found = notices.image_notices(build.build, build.idf, build.project)
    text = notices.page(found, "bolis-esp32s3.bin", "ab" * 32)
    assert text.startswith("The software in bolis-esp32s3.bin\n")
    assert f"\nELF SHA-256 of the image: {'ab' * 32}\n" in text
    assert "\nApache-2.0: Bolis, log, mbedtls\n" in text
    assert text.count("Text of Apache.") == 1
    assert text.index("    2015 Espressif") < text.index("Text of Apache.")
    assert text.endswith("\n")


def test_a_failure_ends_with_status_1_and_writes_no_file(
    notices: ModuleType,
    build: Build,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A step of the workflow fails on the exit status."""
    build.link("odd")
    monkeypatch.setenv("IDF_PATH", str(build.idf))
    output = tmp_path / "notices.txt"
    assert notices.main([str(build.build), str(output), "--image", "x.bin"]) == 1
    assert "notices:" in capsys.readouterr().err
    assert not output.exists()
