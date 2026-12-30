"""Checks the links between the files of the repository.

The script reads every Markdown file of the repository and reports each link that
names an absent file or an absent heading. It checks a relative link, a link to a
heading, and a link to a file of the main branch on GitHub. It opens no network
connection, so it does not check a link to another site.

A renamed file of any type can break a link, so the Checks workflow runs this script
on every pull request. The script needs the standard library alone.

    python host/tools/check_links.py
"""

import re
import sys
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import unquote

REPOSITORY = Path(__file__).resolve().parents[2]

# The directories that hold tracked files. The top directory also holds the files that
# a build or a local tool wrote, and those are not part of the repository.
SOURCE_DIRECTORIES = (
    ".github",
    "components",
    "docs",
    "evidence",
    "host",
    "schema",
    "tools",
)

# The directories below them that no commit holds.
UNTRACKED_DIRECTORIES = {
    ".pytest_cache",
    ".venv",
    "build",
    "dist",
    "managed_components",
}

# A link to a file of the main branch, which a page outside GitHub uses.
MAIN_BRANCH = re.compile(
    r"https://github\.com/fortunelabs-io/flb-bolis/(?:blob|tree|raw)/main/"
)
OTHER_SITE = re.compile(r"[a-z][a-z0-9+.-]*:", re.IGNORECASE)

FENCE = re.compile(r"^\s*(```|~~~)")
CODE_SPAN = re.compile(r"(`+)(?!`).*?(?<!`)\1(?!`)")
INLINE_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
REFERENCE_LINK = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*<?([^\s>]+)>?")
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*$")
HTML_ANCHOR = re.compile(r"<a\s[^>]*(?:id|name)=\"([^\"]+)\"")
LINK_TEXT = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")


def text_lines(page: Path) -> Iterator[tuple[int, str]]:
    """Yields the lines of a page that stand outside its code blocks.

    Args:
        page: The Markdown file.

    Yields:
        The number of the line, counting from 1, and its text.
    """
    fence = ""
    for number, line in enumerate(page.read_text(encoding="utf-8").splitlines(), 1):
        match = FENCE.match(line)
        if match and fence in ("", match[1]):
            fence = "" if fence else match[1]
        elif not fence:
            yield number, line


def anchors(page: Path) -> set[str]:
    """Returns the anchors that GitHub gives to the headings of a page.

    GitHub writes a heading in lowercase, removes the punctuation, and puts a
    hyphen in place of each space. A heading that repeats gets a number.

    Args:
        page: The Markdown file.

    Returns:
        The anchors, without the number sign.
    """
    found: set[str] = set()
    counts: dict[str, int] = {}
    for _number, line in text_lines(page):
        found.update(HTML_ANCHOR.findall(line))
        heading = HEADING.match(line)
        if heading is None:
            continue
        text = LINK_TEXT.sub(r"\1", heading[1]).lower()
        anchor = re.sub(r"[^\w\- ]", "", text).replace(" ", "-")
        count = counts.get(anchor, 0)
        counts[anchor] = count + 1
        found.add(f"{anchor}-{count}" if count else anchor)
    return found


def fault(page: Path, target: str, root: Path) -> str | None:
    """States what is wrong with one link.

    Args:
        page: The Markdown file that holds the link.
        target: The link, as the page states it.
        root: The top directory of the repository.

    Returns:
        The fault, or None for a link that works and for a link to another site.
    """
    main_branch = MAIN_BRANCH.match(target)
    if main_branch:
        base, target = root, target[main_branch.end() :]
    elif OTHER_SITE.match(target) or target.startswith("//"):
        return None
    else:
        base = page.parent
    name, _, anchor = target.partition("#")
    path = (base / unquote(name)).resolve() if name else page
    if not path.is_relative_to(root):
        return "the target is outside the repository"
    if not path.exists():
        return "the target does not exist"
    if anchor and path.suffix == ".md" and unquote(anchor) not in anchors(path):
        return "the target has no such heading"
    return None


def pages(root: Path) -> list[Path]:
    """Returns every Markdown file of the repository, in one fixed order."""
    found = list(root.glob("*.md"))
    for directory in SOURCE_DIRECTORIES:
        found += (root / directory).rglob("*.md")
    return sorted(
        page
        for page in found
        if not UNTRACKED_DIRECTORIES.intersection(page.relative_to(root).parts)
    )


def broken_links(root: Path) -> list[str]:
    """Checks every link between the files of the repository.

    Args:
        root: The top directory of the repository.

    Returns:
        One line for each broken link, with its file and its line.
    """
    # A path can have two names, for example through a link of the file system, and a
    # target is compared under its real name.
    root = root.resolve()
    faults = []
    for page in pages(root):
        for number, line in text_lines(page):
            text = CODE_SPAN.sub("", line)
            for target in INLINE_LINK.findall(text) + REFERENCE_LINK.findall(text):
                reason = fault(page, target, root)
                if reason:
                    place = f"{page.relative_to(root).as_posix()}:{number}"
                    faults.append(f"{place}: {target}: {reason}.")
    return faults


def main() -> int:
    """Prints each broken link.

    Returns:
        The exit status: 0 without a broken link, and 1 otherwise.
    """
    faults = broken_links(REPOSITORY)
    for line in faults:
        print(line)
    print(f"{len(pages(REPOSITORY))} pages checked, {len(faults)} broken links.")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
