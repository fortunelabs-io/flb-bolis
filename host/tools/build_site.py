"""Builds the site of the user pages for GitHub Pages.

The source is docs/user/. The script copies the pages into a work directory, adapts the
copy, and runs Zensical on it. It changes no page of the repository. The site also holds
the sample report and its run record, at the top of the site.

GitHub shows the same pages without the site, so the script adapts three things:

- A link to a file outside docs/user/ becomes a link to that file on GitHub.
- The line of links at the top of a page goes away, because the site has a sidebar.
- A GitHub alert becomes a note of the site.

A broken link between two pages stops the build. Install the version of Zensical that
docs/site/requirements.txt states into the environment that runs the script.

    python host/tools/build_site.py <output directory>
"""

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from posixpath import normpath

REPOSITORY = Path(__file__).resolve().parents[2]
PAGES = REPOSITORY / "docs" / "user"
SITE = REPOSITORY / "docs" / "site"
SAMPLE = REPOSITORY / "docs" / "sample-report"

MAIN_BRANCH = "https://github.com/fortunelabs-io/flb-bolis/blob/main"

# The files of the sample that the site serves. Each number of the report links to the
# run record beside it.
SAMPLE_FILES = ("bolis-3.html", "bolis-3.json")

_OUTSIDE_LINK = re.compile(r"\]\((\.\./[^)\s]+)\)")
_PAGE_LINKS = re.compile(r"\A\[Home\]\(\./README\.md\) \|[^\n]*\n+")
_ALERT = re.compile(
    r"^> \[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\n((?:>[^\n]*\n?)+)", re.MULTILINE
)
_ALERT_NAMES = {"IMPORTANT": "warning", "CAUTION": "danger"}


def _note(match: re.Match[str]) -> str:
    """Returns the note of the site for one GitHub alert."""
    kind = match[1]
    name = _ALERT_NAMES.get(kind, kind.lower())
    lines = [line[1:].removeprefix(" ") for line in match[2].splitlines()]
    body = "\n".join(f"    {line}".rstrip() for line in lines)
    return f'!!! {name} "{kind.capitalize()}"\n\n{body}\n'


def adapt(text: str) -> str:
    """Returns the text of a page of docs/user/ as the site needs it.

    Args:
        text: The Markdown text of the page.

    Returns:
        The Markdown text for Zensical.
    """
    text = _PAGE_LINKS.sub("", text)
    text = _ALERT.sub(_note, text)
    return _OUTSIDE_LINK.sub(
        lambda match: f"]({MAIN_BRANCH}/{normpath('docs/user/' + match[1])})", text
    )


def prepare(work: Path) -> None:
    """Writes the input of Zensical into a work directory.

    Args:
        work: An empty directory.
    """
    docs = work / "docs"
    shutil.copytree(PAGES, docs)
    for page in docs.glob("*.md"):
        page.write_text(adapt(page.read_text(encoding="utf-8")), encoding="utf-8")
    shutil.copy(SITE / "site.css", docs)
    shutil.copy(SITE / "mkdocs.yml", work)


def main() -> int:
    """Builds the site into the directory that the argument names.

    Returns:
        The exit status, which is 0 if the build has no warning.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("output", type=Path, help="a directory that does not exist yet")
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"{args.output} exists. Name another directory.")

    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        prepare(work)
        # Zensical has no public Python interface, so the script runs its command.
        result = subprocess.run(
            [sys.executable, "-m", "zensical", "build", "--strict"],
            cwd=work,
            check=False,
        )
        if result.returncode != 0:
            return result.returncode
        shutil.copytree(work / "site", args.output)
    for file in SAMPLE_FILES:
        shutil.copy(SAMPLE / file, args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
