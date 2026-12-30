"""Copies one chart of a report into an SVG file that stands alone.

The user page about the report shows a chart as the report draws it
(docs/user/read-the-report.md). This script renders the report of one run record,
copies one chart of it, and adds the style of the report, because an image on a
page cannot read that style. It changes nothing else in the chart.

The record of the chart in docs/user/figures/channel-chart.svg is not in the
repository. Its run ID is 4119056689, and
evidence/2026-12-28-the-run-options-and-a-lost-cable.md states its SHA-256.

    python tools/extract_chart.py RECORD broadcast channel OUTPUT
"""

import argparse
import json
import re
import sys
from pathlib import Path

from bolis.report import VARIABLE_TITLES, VARIABLES, render

PASS_NAMES = ("broadcast", "unicast")

# The report takes its two colors from the theme of the browser. An image has one
# background, so the file states black on white.
IMAGE_STYLE = "svg { color: #000; font-family: system-ui, sans-serif; }"
BACKGROUND = '<rect width="100%" height="100%" fill="#fff"></rect>'

# The rules of the parts that a chart holds. The rule of the chart itself sets its
# width to that of the page, and an image states its own size instead.
CHART_RULE = re.compile(r"\.(?:axis|tick|iv|pt|band|msg)\b[^{}]*\{[^{}]*\}")


def extract_chart(page: str, pass_name: str, variable: str) -> str:
    """Returns one chart of a report as an SVG document.

    Args:
        page: The report, as `render` returns it.
        pass_name: The pass, broadcast or unicast.
        variable: The swept variable, one of VARIABLES.

    Returns:
        The chart, with the style of the report and a white background.

    Raises:
        ValueError: The report holds no such chart.
    """
    section = f"<h2>Loss by variable in {pass_name} pass</h2>"
    heading = f"<h3>{VARIABLE_TITLES[variable]}</h3>"
    style = re.search(r"<style>(.*?)</style>", page, re.DOTALL)
    chart = re.search(
        rf"{re.escape(section)}.*?{re.escape(heading)}.*?"
        r'<svg ([^>]*viewBox="0 0 (\d+) (\d+)"[^>]*)>(.*?)</svg>',
        page,
        re.DOTALL,
    )
    if style is None or chart is None:
        raise ValueError(f"the report holds no chart of {variable} on this pass.")
    attributes, width, height, content = chart.groups()
    rules = "\n".join(CHART_RULE.findall(style[1]))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f"{attributes}>\n"
        f"<style>\n{IMAGE_STYLE}\n{rules}\n</style>\n"
        f"{BACKGROUND}\n{content}\n</svg>\n"
    )


def main() -> int:
    """Writes the chart that the arguments name.

    Returns:
        The exit status, which is 0.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("record", type=Path)
    parser.add_argument("pass_name", choices=PASS_NAMES)
    parser.add_argument("variable", choices=VARIABLES)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    document = json.loads(args.record.read_text(encoding="utf-8"))
    page = render(document, args.record.name)
    args.output.write_text(
        extract_chart(page, args.pass_name, args.variable), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
