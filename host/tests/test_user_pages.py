"""Tests for the user pages in docs/user.

A page that differs from the program sends its reader to a wrong step. These cases
hold the pages to the parser and to the messages of the package:

- The CLI reference names each option of the parser and no other option.
- Each message on a page is a message that the package prints.
- Each page keeps the rules that every user page follows.
"""

import argparse
import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

import bolis
from bolis.cli import build_parser
from bolis.sweep import POWER_DBM

PAGES = Path(__file__).resolve().parents[2] / "docs" / "user"
HOME = PAGES / "README.md"
CLI_REFERENCE = PAGES / "cli-reference.md"
READ_THE_REPORT = PAGES / "read-the-report.md"
TROUBLESHOOTING = PAGES / "troubleshooting.md"
PAGE_NAMES = (
    "README.md",
    "quickstart.md",
    "hardware.md",
    "cli-reference.md",
    "read-the-report.md",
    "troubleshooting.md",
)

# A code line of a page stays below this length.
LINE_LENGTH_LIMIT = 80

# The options that left the first release
# (docs/adr/2026-12-28-the-options-that-leave-the-run-command.md).
REMOVED_OPTIONS = re.compile(r"--(?:limit|plan)\b")

OPTION = re.compile(r"(?<![\w-])--?[a-z][a-z-]*")
VERSION = re.compile(r"\b\d+\.\d+\.\d+\b")

# A heading has at most this number of words, and it starts with no question word.
HEADING_WORDS_MAX = 6
QUESTION_WORD = re.compile(r"(?:What|Which|Who|Why|When|Where|How)\b")

# The lines on the pages that no single template of the package holds: the text of the
# shell and of Python, and the two lines of the progress display.
FOREIGN_LINES = {
    "bash: bolis: command not found",
    "KeyError: 'rssi'",
    "Sweeping  cell 42/108  39%  baseline  5:15 elapsed, about 8 min left",
    "[###########-------------------]",
}

# The mark that stands in a template in place of each value.
FIELD = "\0"

# A template with fewer letters than this matches too many lines to test one. A
# template that starts with a value needs more letters.
TEMPLATE_LETTERS_MIN = 4
VALUE_FIRST_LETTERS_MIN = 9

# A template of one word and one value, such as "Result: " and the result.
WORD_AND_VALUE = re.compile(rf"\w+: {FIELD}")

LABEL = re.compile(r"\[(?:measured|configured|derived|declared)\]")
# A paragraph and a list item of the report each stand on a line of their own.
HTML_BLOCK_TAG = re.compile(r"</?(?:p|ul|li|h\d)>")
HTML_TAG = re.compile(r"<[^>]+>")

# The parts of a terminal line that hold no text of their own: a port of the list, and
# a loss with its label.
PORT_LINE = re.compile(r"  /dev/ttyUSB\d   USB Serial")
RESULT_ROW = re.compile(r"  (\S.*?)  +[\d.]+%(?: to [\d.]+%)? \[derived\]")

# The words in front of a message that the package adds to every message of one kind.
MESSAGE_PREFIX = re.compile(
    r"(?:bolis(?: run| flash| pair)?: |\[[12]/2\] \w+ on \S+: "
    r"|Failed: the run stopped in cell \d+, because )"
)


def blocks(page: Path, language: str) -> list[str]:
    """Returns the code blocks of one language, without their indentation."""
    text = page.read_text(encoding="utf-8")
    found = re.findall(rf"^( *)```{language}\n(.*?)^ *```$", text, re.M | re.S)
    return [
        "\n".join(line.removeprefix(indent) for line in body.splitlines())
        for indent, body in found
    ]


def options_of(parser: argparse.ArgumentParser) -> set[str]:
    """Returns every option string that one parser accepts."""
    return {name for action in parser._actions for name in action.option_strings}


def arguments_of(parser: argparse.ArgumentParser) -> set[str]:
    """Returns the name of each argument that has no option string."""
    return {
        action.dest
        for action in parser._actions
        if not action.option_strings
        and not isinstance(action, argparse._SubParsersAction)
    }


def commands() -> dict[str, argparse.ArgumentParser]:
    """Returns the parser of each command, and the parser of `bolis` itself."""
    parser = build_parser()
    (group,) = [
        action
        for action in parser._actions
        if isinstance(action, argparse._SubParsersAction)
    ]
    return {
        "bolis": parser,
        **{f"bolis {name}": command for name, command in group.choices.items()},
    }


def reference_sections(text: str) -> dict[str, str]:
    """Returns the part of the CLI reference that describes each command."""
    parts = re.split(r"^## `(bolis[^`]*)`$", text, flags=re.M)
    return {
        name: re.split(r"^## ", body, maxsplit=1, flags=re.M)[0]
        for name, body in zip(parts[1::2], parts[2::2], strict=True)
    }


def reference_faults(text: str) -> list[str]:
    """Compares the CLI reference with the parser, in both directions.

    An option counts as described when it opens a row of a table. An option in any
    other place counts as named, and the parser has to accept it.

    Args:
        text: The text of the CLI reference.

    Returns:
        One line for each difference.
    """
    sections = reference_sections(text)
    parsers = commands()
    faults = [f"{name}: no section" for name in parsers.keys() - sections.keys()]
    faults += [f"{name}: no such command" for name in sections.keys() - parsers.keys()]
    for name in parsers.keys() & sections.keys():
        section = sections[name]
        cells = re.findall(r"^\| ([^|]*) \|", section, re.M)
        described = {option for cell in cells for option in OPTION.findall(cell)}
        spans = re.findall(r"`([^`\n]+)`", section)
        fences = re.findall(r"^```bash\n(.*?)^```$", section, re.M | re.S)
        named = {word for code in [*spans, *fences] for word in OPTION.findall(code)}
        accepted = options_of(parsers[name])
        faults += [f"{name}: {option} is absent" for option in accepted - described]
        faults += [f"{name}: {option} is unknown" for option in named - accepted]
        faults += [
            f"{name}: {argument} is absent"
            for argument in arguments_of(parsers[name])
            if f"| `{argument}` |" not in section
        ]
    return sorted(faults)


def template_text(node: ast.JoinedStr | ast.Constant) -> str:
    """Returns the text of one string, with a mark in place of each value."""
    if isinstance(node, ast.Constant):
        return str(node.value)
    parts = []
    for part in node.values:
        if isinstance(part, ast.Constant):
            parts.append(str(part.value))
        elif isinstance(part, ast.FormattedValue):
            fixed = part.value
            is_text = isinstance(fixed, ast.Constant) and isinstance(fixed.value, str)
            parts.append(f"{ast.literal_eval(fixed)}{FIELD}" if is_text else FIELD)
    return "".join(parts)


def package_strings() -> Iterator[str]:
    """Yields every string of the package, with a mark in place of each value."""
    for module in sorted(Path(bolis.__file__).parent.glob("*.py")):
        tree = ast.parse(module.read_text(encoding="utf-8"))
        # The parts of a longer string are not strings of their own.
        inside = {
            id(part)
            for node in ast.walk(tree)
            if isinstance(node, ast.JoinedStr)
            for part in ast.walk(node)
            if part is not node
        }
        for node in ast.walk(tree):
            if id(node) in inside:
                continue
            if isinstance(node, ast.JoinedStr) or (
                isinstance(node, ast.Constant) and isinstance(node.value, str)
            ):
                yield template_text(node)


def is_specific(template: str) -> bool:
    """Returns whether a template holds enough text to test a line with it."""
    letters = len(re.findall(r"[a-z]", LABEL.sub("", template), re.IGNORECASE))
    starts_with_value = template.lstrip().startswith(FIELD)
    least = VALUE_FIRST_LETTERS_MIN if starts_with_value else TEMPLATE_LETTERS_MIN
    return letters >= least and not WORD_AND_VALUE.fullmatch(template)


def templates() -> list[re.Pattern[str]]:
    """Returns one pattern for each line that the package can print."""
    lines = {
        HTML_TAG.sub("", line)
        for text in package_strings()
        for line in HTML_BLOCK_TAG.sub("\n", text).split("\n")
    }
    return [
        re.compile(".*".join(re.escape(part) for part in line.split(FIELD)))
        for line in sorted(lines)
        if is_specific(line)
    ]


def is_printed(line: str, patterns: list[re.Pattern[str]]) -> bool:
    """Returns whether the package can print one line.

    Args:
        line: The line, as a page shows it.
        patterns: The patterns of `templates`.
    """
    if not line.strip() or line in FOREIGN_LINES or PORT_LINE.fullmatch(line):
        return True
    row = RESULT_ROW.fullmatch(line)
    text = row[1] if row else MESSAGE_PREFIX.sub("", line, count=1)
    # The package holds some results with the word in front of them, and some without.
    texts = {text, text.removeprefix("Result: ")}
    return any(pattern.fullmatch(text) for pattern in patterns for text in texts)


def troubleshooting_entries() -> list[tuple[str, str]]:
    """Returns the heading and the text of each entry of Troubleshooting."""
    text = TROUBLESHOOTING.read_text(encoding="utf-8")
    parts = re.split(r"^### (.+)$", text, flags=re.M)
    return list(zip(parts[1::2], parts[2::2], strict=True))


def test_the_cli_reference_and_the_parser_name_the_same_options() -> None:
    """The reference omits no option, and it names no option that is absent."""
    assert reference_faults(CLI_REFERENCE.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    ("before", "after", "faults"),
    [
        ("| `--channel` |", "| Channel |", ["bolis run: --channel is absent"]),
        ("`--quiet` |", "`--silent` |", ["--quiet is absent", "--silent is unknown"]),
        ("--power 60", "--strength 60", ["bolis run: --strength is unknown"]),
        ("| `other_record` |", "| Other |", ["bolis pair: other_record is absent"]),
        ("## `bolis pair`", "## Pair", ["bolis pair: no section"]),
    ],
)
def test_a_wrong_cli_reference_is_a_fault(
    before: str, after: str, faults: list[str]
) -> None:
    """An option that the page omits, renames, or invents draws one line."""
    text = CLI_REFERENCE.read_text(encoding="utf-8")
    assert before in text
    present = reference_faults(text)
    changed = reference_faults(text.replace(before, after, 1))
    found = [line for line in changed if line not in present]
    assert len(found) == len(faults)
    assert all(line.endswith(end) for line, end in zip(found, faults, strict=True))


def test_the_power_table_states_each_power_of_the_radio() -> None:
    """The table of the power set values equals the table of the package."""
    rows = re.findall(
        r"^\| (\d+) \| (\d+) dBm \|$", CLI_REFERENCE.read_text(encoding="utf-8"), re.M
    )
    assert {int(value): int(dbm) for value, dbm in rows} == dict(POWER_DBM)


@pytest.mark.parametrize("name", PAGE_NAMES)
def test_every_message_on_a_page_is_a_message_of_the_package(name: str) -> None:
    """Each line of a terminal example matches a text that the package prints."""
    patterns = templates()
    lines = [
        line for block in blocks(PAGES / name, "text") for line in block.split("\n")
    ]
    assert [line for line in lines if not is_printed(line, patterns)] == []


@pytest.mark.parametrize(
    "line",
    [
        "Success: the sweep ended in 13 min 23 s. 108 of 108 cells are valid.",
        "bolis: the host did not open port /dev/ttyUSB9.",
        "  Drift width             0.6% [derived]",
        "[1/2] sender on /dev/ttyUSB0: reading the chip.",
        "! Cell 42: the receiver got 0 of 2000 frames. Bolis keeps the cell.",
        "Result: no variable changed loss.",
    ],
)
def test_a_message_that_the_package_does_not_print_is_a_fault(line: str) -> None:
    """A line with one changed word matches no text of the package."""
    assert not is_printed(line, templates())


def test_the_quoted_parts_of_a_report_are_texts_of_the_report() -> None:
    """Each sentence that the page quotes matches a text of the report builder."""
    patterns = templates()
    text = READ_THE_REPORT.read_text(encoding="utf-8")
    quoted = [
        LABEL.sub("", line.removeprefix("> ").replace("`", ""))
        for line in text.splitlines()
        if line.startswith("> ") and not line.startswith("> - ")
    ]
    assert quoted
    assert [line for line in quoted if not is_printed(line, patterns)] == []


def heading_faults(text: str) -> list[str]:
    """Returns the headings of one page that are too long or that are a question."""
    prose = re.sub(r"^( *)```.*?^ *```$", "", text, flags=re.M | re.S)
    headings = re.findall(r"^#+ (.+)$", prose, re.M)
    return [
        heading
        for heading in headings
        if len(heading.split()) > HEADING_WORDS_MAX or QUESTION_WORD.match(heading)
    ]


@pytest.mark.parametrize("name", PAGE_NAMES)
def test_every_heading_is_a_short_name(name: str) -> None:
    """A heading names its content, and it does not ask a question."""
    text = (PAGES / name).read_text(encoding="utf-8")
    assert re.search(r"^## ", text, re.M)
    assert heading_faults(text) == []


@pytest.mark.parametrize(
    "heading",
    ["What the LED shows", "How to place the boards", "The LED blinks fast in a run"],
)
def test_a_question_or_a_long_heading_is_a_fault(heading: str) -> None:
    """A question word and a seventh word each draw one line."""
    assert heading_faults(f"# Page\n\n## {heading}\n") == [heading]


@pytest.mark.parametrize(("heading", "entry"), troubleshooting_entries())
def test_an_entry_of_troubleshooting_shows_its_message(
    heading: str, entry: str
) -> None:
    """A reader finds an entry by its message, or by the state of the LED."""
    assert "```text\n" in entry or "LED" in heading


@pytest.mark.parametrize(("heading", "entry"), troubleshooting_entries())
def test_an_entry_of_troubleshooting_has_its_three_parts(
    heading: str, entry: str
) -> None:
    """An entry states the meaning, the action, and the sign of the recovery."""
    parts = ["**Meaning.**", "**Action.**", "**Expected result.**"]
    positions = [entry.find(part) for part in parts]
    assert -1 not in positions, heading
    assert positions == sorted(positions), heading


def test_the_directory_holds_the_six_pages() -> None:
    """A new page needs a question of a reader, and an entry in this list."""
    assert {page.name for page in PAGES.glob("*.md")} == set(PAGE_NAMES)


@pytest.mark.parametrize("name", PAGE_NAMES)
def test_every_page_starts_with_the_links_to_all_pages(name: str) -> None:
    """The first line links to the six pages, and it is the same on each page."""
    first = (PAGES / name).read_text(encoding="utf-8").splitlines()[0]
    assert re.findall(r"\(\./([^)]+)\)", first) == list(PAGE_NAMES)
    assert first == HOME.read_text(encoding="utf-8").splitlines()[0]


@pytest.mark.parametrize("name", PAGE_NAMES)
def test_every_page_ends_with_one_next_step(name: str) -> None:
    """The last line of a page names the next step."""
    text = (PAGES / name).read_text(encoding="utf-8")
    assert text.count("Next step: ") == 1
    assert text.rstrip().splitlines()[-1].startswith("Next step: ")


def test_home_alone_states_the_version() -> None:
    """Home states the version of the package, and no other page states one."""
    assert bolis.__version__ in VERSION.findall(HOME.read_text(encoding="utf-8"))
    for name in set(PAGE_NAMES) - {HOME.name}:
        assert not VERSION.findall((PAGES / name).read_text(encoding="utf-8")), name


@pytest.mark.parametrize("name", PAGE_NAMES)
def test_every_command_on_a_page_is_ready_to_copy(name: str) -> None:
    """A command has no prompt, fits the line, and names no removed option."""
    text = (PAGES / name).read_text(encoding="utf-8")
    lines = [
        line for block in blocks(PAGES / name, "bash") for line in block.split("\n")
    ]
    assert [line for line in lines if line.startswith("$ ")] == []
    assert [line for line in lines if len(line) >= LINE_LENGTH_LIMIT] == []
    assert not REMOVED_OPTIONS.search(text)


@pytest.mark.parametrize("name", PAGE_NAMES)
def test_every_command_on_a_page_parses(name: str) -> None:
    """The parser accepts each `bolis` command that has its arguments."""
    parser = build_parser()
    for block in blocks(PAGES / name, "bash"):
        for line in block.split("\n"):
            words = re.findall(r'"[^"]*"|\S+', line)
            # A command without its ports lists them and stops before the parser.
            if words[:1] == ["bolis"] and len(words) > 2:  # noqa: PLR2004
                parser.parse_args([word.strip('"') for word in words[1:]])
