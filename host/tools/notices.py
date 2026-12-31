"""Writes the notices of the software that a firmware image holds.

An image holds compiled code of ESP-IDF, of the parts that ESP-IDF adopted, and of the C
library of the compiler. Most of their licenses ask a binary copy to carry the copyright
notice and the license text. The script reads the link maps of the application and of
the bootloader, finds the source file of each linked object, and takes the notice from
the header of that file. A binary library has no source file, so a table below names
its license.

The script writes no license text of its own. Each text comes from the ESP-IDF and the
compiler that built the image. If an object has no known license, the script fails, so
a new part cannot enter an image without a notice.

The list covers the linked objects. It does not cover a macro or an inline function of
a header file, and it is not a legal review
(docs/adr/2027-01-01-the-notices-of-third-party-parts.md).

The script needs the standard library alone, because it runs in the container of
ESP-IDF, where the host package is not installed:

    python host/tools/notices.py <build directory> <output file> --image <file name>
"""

import argparse
import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

# The maps and the compile commands of the two programs in an image, below the build
# directory.
PROGRAMS: Final = (
    ("bolis_bench.map", "compile_commands.json"),
    ("bootloader/bootloader.map", "bootloader/compile_commands.json"),
)
ELF_NAME: Final = "bolis_bench.elf"

# The line that ties a text to one image. candidate.py compares it with the image.
ELF_LINE: Final = "ELF SHA-256 of the image: "
RULE_LENGTH: Final = 80

# A section that reaches the flash or the memory of a chip lies above this address. A
# debug section starts at address 0 and stays far below it.
LOWEST_ADDRESS: Final = 0x3C000000
MAP_START: Final = "Linker script and memory map"
LINKED: Final = re.compile(
    r"^(?: \S+)?[ \t]+0x([0-9a-f]+)[ \t]+0x([0-9a-f]+)[ \t]+(\S.*?)$", re.MULTILINE
)
MEMBER: Final = re.compile(r"(.+\.a)\(([^()]+)\)")

COMMENT: Final = re.compile(r"\s*(/\*.*?\*/|//[^\n]*(?:\n[ \t]*//[^\n]*)*)", re.DOTALL)
COMMENT_MARK: Final = re.compile(
    r"^[ \t]*(?:/\*+|\*+/|\*|//+)?[ \t]?|[ \t]*\*+/[ \t]*$"
)
OWNER: Final = re.compile(r"copyright|\(c\) \d{4}", re.IGNORECASE)
LICENSE_ID: Final = re.compile(r"SPDX-License-Identifier:\s*(.+)")
OWNER_ID: Final = re.compile(r"SPDX-FileCopyrightText:\s*(.+)")
APACHE_HEADER: Final = "Licensed under the Apache License, Version 2.0"
README_HEADER: Final = re.compile(
    r"under the terms of (?:the )?BSD\s+license\.\s+See README ", re.IGNORECASE
)
README_LICENSE: Final = "components/wpa_supplicant/README"
LAST_LICENSE_LINE: Final = re.compile(r"OF\s+SUCH\s+DAMAGE\.?|IN\s+THE\s+SOFTWARE\.")

APACHE: Final = "Apache-2.0"

# The page of ESP-IDF that states its owners, and two lines of that page.
COPYRIGHT_PAGE: Final = "docs/en/COPYRIGHT.rst"
ESPRESSIF_LINE: Final = "All original source code in this repository is Copyright"
NET80211_LINE: Final = "* `FreeBSD net80211`_"

# The file of ESP-IDF that holds the text of each license, and the line where the text
# starts. The lines above it name an owner of another part.
LICENSE_TEXTS: Final[Mapping[str, tuple[str, str]]] = {
    APACHE: ("LICENSE", "Apache License"),
    "BSD-3-Clause": ("components/openthread/openthread/LICENSE", "Redistribution"),
    "MIT": ("components/freertos/FreeRTOS-Kernel/LICENSE.md", "Permission"),
}

# A choice between two licenses, and the one that Bolis takes.
CHOSEN_LICENSES: Final[Mapping[str, str]] = {"Apache-2.0 OR GPL-2.0-or-later": APACHE}

# The source files of Espressif that state no owner. The copyright page of ESP-IDF
# covers them.
WITHOUT_HEADER: Final = frozenset(
    {
        "components/esp_system/port/arch/xtensa/panic_handler_asm.S",
        "components/nvs_flash/src/nvs_partition_lookup.cpp",
    }
)


class NoticeError(Exception):
    """Raised when a part of the image has no known license."""


@dataclass(frozen=True)
class Notice:
    """The notice of one linked object.

    Attributes:
        part: The name of the part that the object belongs to.
        owners: The lines that name the owners, as the source states them.
        title: The name of the license.
        text: The license text.
    """

    part: str
    owners: tuple[str, ...]
    title: str
    text: str


@dataclass(frozen=True)
class Tree:
    """The files that built the image.

    Attributes:
        idf: The directory of ESP-IDF.
        project: The directory of the repository.
        compiler: The directory of the compiler.
    """

    idf: Path
    project: Path
    compiler: Path

    def read(self, name: str, start: str = "", end: str = "") -> str:
        """Reads a text of ESP-IDF, from one line up to another one.

        Args:
            name: The file, relative to the directory of ESP-IDF.
            start: The start of the first line to return, or the empty text.
            end: The start of the first line to leave out, or the empty text.

        Returns:
            The text, without empty lines around it.

        Raises:
            NoticeError: The file is absent, or it holds no such line.
        """
        path = self.idf / name
        if not path.is_file():
            raise NoticeError(f"{path} is absent.")
        return cut(path.read_text(encoding="utf-8"), start, end, str(path))


def cut(text: str, start: str, end: str, name: str) -> str:
    """Returns the lines of a text from one line up to another one.

    Args:
        text: The text.
        start: The start of the first line to return, or the empty text.
        end: The start of the first line to leave out, or the empty text.
        name: The name of the text, for the message.

    Returns:
        The lines, without empty lines around them.

    Raises:
        NoticeError: The text holds no such line.
    """
    lines = text.splitlines()
    first = next((i for i, x in enumerate(lines) if x.strip().startswith(start)), None)
    if first is None:
        raise NoticeError(f"{name} holds no line that starts with {start!r}.")
    last = len(lines)
    if end:
        found = [i for i in range(first, last) if lines[i].strip().startswith(end)]
        if not found:
            raise NoticeError(f"{name} holds no line that starts with {end!r}.")
        last = found[0]
    return "\n".join(line.rstrip() for line in lines[first:last]).strip("\n")


def linked_objects(text: str) -> set[tuple[str, str]]:
    """Reads the objects of a link map that place bytes in the image.

    Args:
        text: The link map of the GNU linker.

    Returns:
        The library and the object of each member.

    Raises:
        NoticeError: The map names no object, or it names a file outside a library.
    """
    _, _, body = text.partition(MAP_START)
    objects = set()
    for match in LINKED.finditer(body):
        if int(match[1], 16) < LOWEST_ADDRESS or int(match[2], 16) == 0:
            continue
        member = MEMBER.fullmatch(match[3])
        if member is None:
            raise NoticeError(f"The link map names {match[3]!r} outside a library.")
        objects.add((member[1], member[2]))
    if not objects:
        raise NoticeError("The link map names no linked object.")
    return objects


def object_sources(commands: Path) -> dict[str, Path]:
    """Reads the source file of each compiled object.

    Args:
        commands: The compile_commands.json of the build.

    Returns:
        The source files, by the path of the object below the build directory.
    """
    sources = {}
    for entry in json.loads(commands.read_text(encoding="utf-8")):
        output = re.search(r" -o (\S+)", entry["command"])
        if output is not None:
            sources[output[1]] = Path(entry["file"])
    return sources


def header_text(source: str) -> str:
    """Returns the part of a file header that names the owners and the license.

    Args:
        source: The text of the source file.

    Returns:
        The lines without their comment marks, from the first line that names an owner.
        The empty text if the header names none.
    """
    kept: list[str] = []
    position = 0
    while match := COMMENT.match(source, position):
        position = match.end()
        lines = [COMMENT_MARK.sub("", line).rstrip() for line in match[1].splitlines()]
        named = [index for index, line in enumerate(lines) if OWNER.search(line)]
        if named:
            # The lines above the first owner describe the file. A second comment
            # belongs to the license as a whole.
            first = 0 if kept else named[0]
            kept.append("\n".join(lines[first:]).strip("\n"))
    return "\n\n".join(kept)


def source_notice(part: str, header: str, tree: Tree) -> Notice:
    """Turns the header of a source file into a notice.

    Args:
        part: The name of the part.
        header: The header, as header_text returns it.
        tree: The files that built the image.

    Returns:
        The notice.

    Raises:
        NoticeError: The header states no license whose text is known.
    """
    lines = header.splitlines()
    # The first lines name the owners. The disclaimer of a license names them again.
    first = next((i for i, line in enumerate(lines) if not OWNER.search(line)), 0)
    stated = [match.strip() for match in OWNER_ID.findall(header)]
    owners = tuple(stated or [line.strip() for line in lines[:first]])

    identifier = LICENSE_ID.search(header)
    if identifier is not None:
        name = identifier[1].strip()
        name = CHOSEN_LICENSES.get(name, name)
        if name == "CC0-1.0":
            # ESP-IDF holds no text of this license. The source states its terms in the
            # comment after the identifier.
            text = header[identifier.end() :].strip("\n")
            if not text:
                raise NoticeError(f"A file of {part} states no terms of {name}.")
            return Notice(part, owners, name, text)
        return Notice(part, owners, name, license_text(name, tree))
    if APACHE_HEADER in header:
        return Notice(part, owners, APACHE, license_text(APACHE, tree))
    if README_HEADER.search(header):
        text = tree.read(README_LICENSE)
        return Notice(part, owners, f"License of {part}", text)
    text = "\n".join(lines[first:])
    end = LAST_LICENSE_LINE.search(text)
    if end is None:
        raise NoticeError(f"A file of {part} states no known license: {header!r}")
    return Notice(part, owners, f"License of {part}", text[: end.end()].strip("\n"))


def license_text(name: str, tree: Tree) -> str:
    """Reads the text of a license from ESP-IDF.

    Args:
        name: The SPDX identifier of the license.
        tree: The files that built the image.

    Returns:
        The text.

    Raises:
        NoticeError: The table names no file for this license.
    """
    if name not in LICENSE_TEXTS:
        raise NoticeError(f"No file of ESP-IDF is known for the license {name}.")
    return tree.read(*LICENSE_TEXTS[name])


def espressif_owner(tree: Tree) -> str:
    """Returns the owner that ESP-IDF states for its own code.

    Args:
        tree: The files that built the image.

    Returns:
        The copyright line of Espressif.

    Raises:
        NoticeError: The copyright page holds no such line.
    """
    line = tree.read(COPYRIGHT_PAGE, ESPRESSIF_LINE).splitlines()[0]
    return line[line.index("Copyright") :].partition(". ")[0]


def library_notices(library: Path, tree: Tree) -> Iterable[Notice]:
    """Yields the notices of a library that arrives without its source.

    Args:
        library: The library.
        tree: The files that built the image.

    Yields:
        The notices.

    Raises:
        NoticeError: No rule names the license of this library.
    """
    licenses = tree.compiler / "share" / "licenses"
    is_compiler = library.is_relative_to(tree.compiler)
    if is_compiler and library.name in {"libc.a", "libm.a"}:
        text = (licenses / "newlib" / "COPYING.NEWLIB").read_text(encoding="utf-8")
        yield Notice("Newlib", (), "License of Newlib", text.strip("\n"))
        return
    if is_compiler and library.name in {"libgcc.a", "libstdc++.a"}:
        text = (licenses / "gcc" / "COPYING.RUNTIME").read_text(encoding="utf-8")
        name = "GPL-3.0-or-later WITH GCC-exception-3.1"
        yield Notice(f"GCC runtime ({library.name})", (), name, text.strip("\n"))
        return
    if not library.is_relative_to(tree.idf):
        raise NoticeError(f"No rule names the license of {library}.")

    component = library.relative_to(tree.idf).parts[1]
    part = f"{component} ({library.name})"
    if component in {"esp_coex", "esp_phy", "esp_wifi"}:
        text = tree.read(f"components/{component}/lib/LICENSE", "Apache License")
        yield Notice(part, (espressif_owner(tree),), APACHE, text)
        if library.name == "libnet80211.a":
            line = tree.read(COPYRIGHT_PAGE, NET80211_LINE).splitlines()[0]
            owner = re.sub(r"[*`_]", "", line).strip()
            title = "BSD license of FreeBSD net80211"
            yield Notice(
                part, (owner,), title, "ESP-IDF holds no text of this license."
            )
    elif library.name == "libxt_hal.a":
        title = "Xtensa libhal MIT License"
        section = tree.read(COPYRIGHT_PAGE, title, "TinyBasic Plus MIT License")
        owner = cut(section, "Copyright", "", COPYRIGHT_PAGE).splitlines()[0]
        text = cut(section, "Permission", "", COPYRIGHT_PAGE)
        yield Notice(part, (owner,), title, text)
    else:
        raise NoticeError(f"No rule names the license of {library}.")


def object_notices(
    library: str, member: str, sources: Mapping[str, Path], tree: Tree
) -> Iterable[Notice]:
    """Yields the notices of one linked object.

    Args:
        library: The library, as the link map names it.
        member: The object inside the library.
        sources: The source files of the build, as object_sources returns them.
        tree: The files that built the image.

    Yields:
        One notice for each source file that can have given this object. Two files of
        one library can share a name, and the link map does not separate them.

    Raises:
        NoticeError: The object has no known license.
    """
    directory = Path(library).parent.as_posix()
    files = {
        source
        for output, source in sources.items()
        if output.startswith(f"{directory}/") and output.endswith(f"/{member}")
    }
    if not files:
        yield from library_notices(Path(os.path.normpath(library)), tree)
    for file in sorted(files):
        header = header_text(file.read_text(encoding="utf-8", errors="replace"))
        if file.is_relative_to(tree.idf):
            name = file.relative_to(tree.idf).as_posix()
            part = name.split("/")[1]
            if any((tree.idf / "components" / part).glob("NOTICE*")):
                raise NoticeError(f"The component {part} holds a NOTICE file.")
            if not header and name in WITHOUT_HEADER:
                owners = (espressif_owner(tree),)
                yield Notice(part, owners, APACHE, license_text(APACHE, tree))
                continue
        elif file.is_relative_to(tree.project):
            part = "Bolis"
        else:
            raise NoticeError(f"{file} belongs to no known part.")
        if not header:
            raise NoticeError(f"{file} states no owner and no license.")
        yield source_notice(part, header, tree)


def image_notices(build: Path, idf: Path, project: Path) -> set[Notice]:
    """Collects the notices of every object in an image.

    Args:
        build: The build directory of the bench example.
        idf: The directory of ESP-IDF.
        project: The directory of the repository.

    Returns:
        The notices.

    Raises:
        NoticeError: An object has no known license.
    """
    notices: set[Notice] = set()
    faults: set[str] = set()
    for map_name, commands_name in PROGRAMS:
        commands = build / commands_name
        compiler = re.search(
            r"(\S+)/bin/\S+-gcc\b", commands.read_text(encoding="utf-8")
        )
        if compiler is None:
            raise NoticeError(f"{commands} names no compiler.")
        tree = Tree(idf=idf, project=project, compiler=Path(compiler[1].strip('"')))
        sources = object_sources(commands)
        linked = linked_objects((build / map_name).read_text("utf-8", errors="replace"))
        for library, member in sorted(linked):
            try:
                notices.update(object_notices(library, member, sources, tree))
            except NoticeError as error:
                faults.add(str(error))
    if faults:
        raise NoticeError("\n".join(sorted(faults)))
    return notices


def page(notices: Iterable[Notice], image: str, elf_sha256: str) -> str:
    """Writes the notices as one text.

    Args:
        notices: The notices of the image.
        image: The name of the image file.
        elf_sha256: The ELF SHA-256 of the image, as 64 hexadecimal characters.

    Returns:
        The text. It states each license once, below the parts that carry it.
    """
    sections: dict[tuple[str, str], dict[str, set[str]]] = defaultdict(
        lambda: defaultdict(set)
    )
    for notice in notices:
        sections[notice.title, notice.text][notice.part].update(notice.owners)

    lines = [
        f"The software in {image}",
        "=" * RULE_LENGTH,
        "",
        "The image holds compiled code of the parts below. Each license stands after",
        "the parts that carry it. The list comes from the link maps of the build, and",
        "the texts come from the source files, from ESP-IDF, and from the compiler.",
        "If a part offers a choice of licenses, it stands under the one that Bolis",
        "takes. The list is not a legal review.",
        "",
        f"{ELF_LINE}{elf_sha256}",
        "",
    ]
    for title in sorted({title for title, _ in sections}):
        named = {
            part for key, parts in sections.items() if key[0] == title for part in parts
        }
        lines.append(f"{title}: {', '.join(sorted(named, key=str.lower))}")
    lines.append("")
    for (title, text), parts in sorted(sections.items()):
        lines += ["", "=" * RULE_LENGTH, title, "=" * RULE_LENGTH, ""]
        for part, owners in sorted(parts.items(), key=lambda item: item[0].lower()):
            lines += [part, *(f"    {owner}" for owner in sorted(owners))]
        lines += ["", "-" * RULE_LENGTH, "", text, ""]
    return "\n".join(lines)


def main(arguments: Sequence[str] | None = None) -> int:
    """Writes the notices of one image.

    Args:
        arguments: The command line without the name of the script, or None for the
            command line of the process.

    Returns:
        0 when every part of the image has a notice, and 1 otherwise.
    """
    parser = argparse.ArgumentParser(description="Writes the notices of an image.")
    parser.add_argument("build", type=Path, help="the build directory of the image")
    parser.add_argument("output", type=Path, help="the file to write")
    parser.add_argument("--image", required=True, help="the name of the image file")
    options = parser.parse_args(arguments)
    try:
        notices = image_notices(
            options.build,
            Path(os.environ["IDF_PATH"]).resolve(),
            Path(__file__).resolve().parents[2],
        )
    except NoticeError as error:
        print(f"notices: {error}", file=sys.stderr)
        return 1
    elf_sha256 = hashlib.sha256((options.build / ELF_NAME).read_bytes()).hexdigest()
    options.output.write_text(
        page(notices, options.image, elf_sha256), encoding="utf-8", newline="\n"
    )
    print(f"{options.output} holds the notices of {len(notices)} files or libraries.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
