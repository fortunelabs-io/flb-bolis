"""Tests for the text changes that the site of the user pages needs.

The Checks workflow builds the whole site. These cases need no Zensical, and they show
what the script changes in a page.
"""

import importlib.util
import re
from pathlib import Path
from types import ModuleType

import pytest

REPOSITORY = Path(__file__).resolve().parents[2]
SCRIPT = REPOSITORY / "host" / "tools" / "build_site.py"

MAIN_BRANCH = "https://github.com/fortunelabs-io/flb-bolis/blob/main"


@pytest.fixture
def build_site() -> ModuleType:
    """Returns the script, which sits outside the package, as a module."""
    spec = importlib.util.spec_from_file_location("build_site", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_link_outside_the_pages_goes_to_github(build_site: ModuleType) -> None:
    """The site holds no other file of the repository, so the link names GitHub."""
    text = "[a](../../host/README.md) [b](../adr/x.md#part)"
    assert build_site.adapt(text) == (
        f"[a]({MAIN_BRANCH}/host/README.md) [b]({MAIN_BRANCH}/docs/adr/x.md#part)"
    )


def test_a_link_between_two_pages_does_not_change(build_site: ModuleType) -> None:
    """Zensical resolves and checks these links itself."""
    text = "[a](./quickstart.md#1-install-bolis) ![b](./figures/led.svg)"
    assert build_site.adapt(text) == text


def test_the_line_of_page_links_goes_away(build_site: ModuleType) -> None:
    """The sidebar of the site holds the same links."""
    text = "[Home](./README.md) | [Quickstart](./quickstart.md)\n\n# Title\n"
    assert build_site.adapt(text) == "# Title\n"


def test_an_alert_becomes_a_note(build_site: ModuleType) -> None:
    """Zensical prints the marker of a GitHub alert as text."""
    text = "> [!IMPORTANT]\n> First line.\n> Second line.\n\nText.\n"
    assert build_site.adapt(text) == (
        '!!! warning "Important"\n\n    First line.\n    Second line.\n\nText.\n'
    )


def test_every_page_loses_its_github_forms(
    build_site: ModuleType, tmp_path: Path
) -> None:
    """The real pages hold no form that the script does not know."""
    build_site.prepare(tmp_path)
    pages = sorted((tmp_path / "docs").glob("*.md"))
    assert len(pages) == len(list((REPOSITORY / "docs" / "user").glob("*.md")))
    for page in pages:
        text = page.read_text(encoding="utf-8")
        assert text.startswith("# "), page.name
        assert "](../" not in text, page.name
        assert "> [!" not in text, page.name


def test_the_sidebar_names_every_page(build_site: ModuleType) -> None:
    """A page without an entry is on the site, but no reader finds it."""
    config = (REPOSITORY / "docs" / "site" / "mkdocs.yml").read_text(encoding="utf-8")
    named = set(re.findall(r"^  - [^:]+: (\S+\.md)$", config, re.MULTILINE))
    assert named == {page.name for page in build_site.PAGES.glob("*.md")}
