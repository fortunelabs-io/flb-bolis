"""Tests for the check of the links between the files of the repository.

The Checks workflow runs tools/check_links.py on every pull request. These cases run
the same check, and they show that it finds each kind of broken link.
"""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "check_links.py"

MAIN_BRANCH = "https://github.com/fortunelabs-io/flb-bolis/blob/main"

TARGET_PAGE = """# The page

## A heading, with `code`

## A repeated heading

## A repeated heading
"""


def load_script() -> ModuleType:
    """Loads the script, which sits outside the package."""
    spec = importlib.util.spec_from_file_location("check_links", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def check_links() -> ModuleType:
    """Returns the script as a module."""
    return load_script()


def write_pages(root: Path, text: str) -> None:
    """Writes one page that links, and one page that it can link to."""
    (root / "docs").mkdir()
    (root / "docs" / "target.md").write_text(TARGET_PAGE, encoding="utf-8")
    (root / "docs" / "page.md").write_text(text, encoding="utf-8")


def test_every_link_of_the_repository_works(check_links: ModuleType) -> None:
    """No page of the repository names an absent file or an absent heading."""
    assert check_links.broken_links(check_links.REPOSITORY) == []


@pytest.mark.parametrize(
    "link",
    [
        "[a](./target.md)",
        "[a](target.md#a-heading-with-code)",
        "[a](target.md#a-repeated-heading-1)",
        "[`a`](./target.md)",
        "![a](./target.md)",
        "[a]: ./target.md",
        "[a](#here)\n\n# Here",
        f"[a]({MAIN_BRANCH}/docs/target.md#the-page)",
        "[a](https://example.com/absent)",
        "`[a](./absent.md)`",
        "```text\n[a](./absent.md)\n```",
    ],
)
def test_a_link_that_works_is_no_fault(
    link: str, tmp_path: Path, check_links: ModuleType
) -> None:
    """A link to a file, to a heading, or to another site draws no line."""
    write_pages(tmp_path, link)
    assert check_links.broken_links(tmp_path) == []


@pytest.mark.parametrize(
    ("link", "reason"),
    [
        ("[a](./absent.md)", "the target does not exist"),
        ("![a](./absent.svg)", "the target does not exist"),
        ("[a]: ./absent.md", "the target does not exist"),
        ("[a](./target.md#absent)", "the target has no such heading"),
        ("[a](./target.md#a-repeated-heading-2)", "the target has no such heading"),
        ("[a](#absent)", "the target has no such heading"),
        (f"[a]({MAIN_BRANCH}/docs/absent.md)", "the target does not exist"),
        ("[a](../../outside.md)", "the target is outside the repository"),
    ],
)
def test_a_broken_link_is_a_fault(
    link: str, reason: str, tmp_path: Path, check_links: ModuleType
) -> None:
    """Each kind of broken link draws one line, with its file and its line."""
    write_pages(tmp_path, f"# Page\n\n{link}\n")
    (line,) = check_links.broken_links(tmp_path)
    assert line.startswith("docs/page.md:3: ")
    assert line.endswith(f": {reason}.")
