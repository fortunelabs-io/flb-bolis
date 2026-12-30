"""Draws the figures of the user pages as SVG files.

GitHub loads no font for an SVG file inside a page, so the script writes each
text as outlines. Nobody can edit an outline as text. To change a figure, change
this script and run it again.

The colors, the sizes, and the line patterns come from the FortuneLabs design
system of 2026-12-30. A color states a rank there: the primary color marks what a
figure exists to show. Every other part is white with an outline, and a part that
the reader does not use is gray. The lines of the LED figure are the one
exception: each has the color that the LED of the board shows, so a reader can
match the two at a glance.

The script is a developer tool. It sits outside `src`, so no wheel carries it.
The host package does not depend on fontTools. Install fontTools in an
environment of its own, and run the script there with a variable font file of
Inter 4.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

# The environment of the host package holds no fontTools, so mypy finds none.
from fontTools.pens.svgPathPen import SVGPathPen  # type: ignore[import-not-found]
from fontTools.pens.transformPen import (  # type: ignore[import-not-found]
    TransformPen,
)
from fontTools.ttLib import TTFont  # type: ignore[import-not-found]

DEFAULT_OUT = Path(__file__).parents[2] / "docs" / "user" / "figures"

PRIMARY = "#0b3d91"
INK = "#131a2a"
MUTED = "#5a6273"
RULE = "#ccd7ea"
PAD = "#e7eaf0"
BACKGROUND = "#fafbfd"
WHITE = "#ffffff"

STROKE = 1.0
STRONG = 1.5
SIGNAL = 2.5
RADIUS = 2.5
ARROW_HEAD = 7.0
DASH_GUIDE = "2 3"

CONTAINER_PAD = 24.0
LANE_HEIGHT = 52.5

# The width of both figures. A phone shows a page about 360 pixels wide, so a
# wider figure makes its text too small to read there.
WIDTH = 540.0
MARGIN = 24.0

# The share of the size of a text that places its middle on a given height.
MIDDLE = 0.36


@dataclass(frozen=True)
class Style:
    """The size, the weight, and the color of one kind of text.

    Attributes:
        size: The size of the text, in pixels.
        weight: The weight of the font, 100 to 900.
        color: The color of the text.
    """

    size: float
    weight: int
    color: str


NODE = Style(size=19.5, weight=600, color=INK)
NAME = Style(size=18.0, weight=400, color=INK)
LABEL = Style(size=18.0, weight=400, color=MUTED)
INDEX = Style(size=16.5, weight=400, color=MUTED)
MARK = Style(size=16.5, weight=600, color=INK)


@dataclass(frozen=True)
class Look:
    """The fill and the outline of one kind of rectangle.

    Attributes:
        fill: The color of the area.
        stroke: The color of the outline.
        width: The width of the outline, in pixels.
        radius: The radius of the corners, in pixels.
    """

    fill: str = WHITE
    stroke: str = INK
    width: float = STROKE
    radius: float = 0.0


BOARD = Look(width=STRONG)
MODULE = Look(stroke=MUTED)
PIN = Look(stroke=MUTED, radius=RADIUS)
USED = Look(width=STRONG, radius=RADIUS)
UNUSED = Look(fill=PAD, stroke=RULE, radius=RADIUS)

# The outline of a board, in pixels. The parts stand where Espressif shows them
# in the user guide of ESP32-S3-DevKitC-1 v1.1, seen from the front: the antenna
# is at the top, the UART connector at the bottom left, and the USB connector at
# the bottom right. The board is a little shorter than the real one.
BOARD_WIDTH = 132.0
BOARD_HEIGHT = 290.0
MODULE_WIDTH = 92.0
MODULE_HEIGHT = 96.0
ANTENNA_HEIGHT = 30.0
PINS_PER_SIDE = 22
PIN_SIZE = 6.0
CONNECTOR_WIDTH = 40.0
CONNECTOR_HEIGHT = 32.0
CONNECTOR_OFFSET = 27.0
CONNECTOR_OVERHANG = 7.0


@dataclass(frozen=True)
class Pattern:
    """The blink pattern of one state of a node.

    Attributes:
        state: The name of the state.
        color: The color that an addressable LED shows.
        stroke: The color of the line in the figure.
        steps_ms: The length of each step, in milliseconds. The LED is on in the
            first step and changes at each step.
    """

    state: str
    color: str
    stroke: str
    steps_ms: tuple[int, ...]


# docs/design.md section 5.6 states these times, and bol_ledstate.c holds them. Each
# line has a contrast of 3 to 1 or more with the background, so the yellow is darker
# than the LED. The shape of the line and the word state the same without color.
PATTERNS = (
    Pattern("Ready", "green", "#2e9e5b", (100, 1900)),
    Pattern("Sender in a pass", "blue", "#1d4ed8", (600, 600)),
    Pattern("Receiver in a pass", "yellow", "#b98500", (600, 200, 100, 600)),
    Pattern("Error", "red", "#c5221f", (100, 100)),
)

# The end of the time axis. The slowest pattern repeats after 2000 ms.
AXIS_END_MS = 3000
AXIS_STEP_MS = 500


@dataclass
class Figure:
    """One figure, as a list of SVG elements.

    Attributes:
        font: The variable font that gives the outlines.
        height: The height of the figure, in pixels.
        title: The name of the figure, for a screen reader.
        description: What the figure shows, for a screen reader.
        elements: The elements, in the order in which they are drawn.
    """

    font: TTFont
    height: float
    title: str
    description: str
    elements: list[str] = field(default_factory=list)

    def rect(self, x: float, y: float, width: float, height: float, look: Look) -> None:
        """Draws a rectangle with an outline."""
        self.elements.append(
            f'<rect x="{x:g}" y="{y:g}" width="{width:g}" height="{height:g}" '
            f'rx="{look.radius:g}" fill="{look.fill}" stroke="{look.stroke}" '
            f'stroke-width="{look.width:g}"/>'
        )

    def line(
        self,
        points: list[tuple[float, float]],
        *,
        color: str = INK,
        width: float = STROKE,
        dash: str = "",
    ) -> None:
        """Draws a line through two or more points."""
        path = " ".join(f"{x:g},{y:g}" for x, y in points)
        pattern = f' stroke-dasharray="{dash}"' if dash else ""
        self.elements.append(
            f'<polyline points="{path}" fill="none" stroke="{color}" '
            f'stroke-width="{width:g}"{pattern}/>'
        )

    def arrow(self, start: float, end: float, y: float) -> None:
        """Draws the main flow, from left to right, in the primary color."""
        self.line([(start, y), (end - ARROW_HEAD, y)], color=PRIMARY, width=STRONG)
        half = ARROW_HEAD / 2
        self.elements.append(
            f'<path d="M{end - ARROW_HEAD:g},{y - half:g} L{end:g},{y:g} '
            f'L{end - ARROW_HEAD:g},{y + half:g} z" fill="{PRIMARY}"/>'
        )

    def glyph_names(self, text: str) -> list[str]:
        """Finds the glyph of each character of a text.

        Some copies of Inter give a character its tabular glyph, whose name ends
        in `.tf`. That glyph leaves a wide space around a hyphen, so this method
        takes the proportional glyph of the same character.
        """
        names = self.font.getBestCmap()
        return [names[ord(character)].removesuffix(".tf") for character in text]

    def measure(self, text: str, style: Style) -> float:
        """Computes the width of a text, in pixels."""
        glyphs = self.font.getGlyphSet(location={"wght": style.weight})
        units = sum(glyphs[name].width for name in self.glyph_names(text))
        return float(units * style.size / self.font["head"].unitsPerEm)

    def text(
        self,
        x: float,
        y: float,
        text: str,
        style: Style,
        *,
        anchor: float = 0.0,
    ) -> None:
        """Draws a text as outlines.

        Args:
            x: The horizontal position of the anchor, in pixels.
            y: The height of the baseline, in pixels.
            text: The text. The font holds each of its characters.
            style: The size, the weight, and the color.
            anchor: The share of the width that lies left of `x`, 0 to 1.
        """
        glyphs = self.font.getGlyphSet(location={"wght": style.weight})
        scale = style.size / self.font["head"].unitsPerEm
        position = x - anchor * self.measure(text, style)
        pen = SVGPathPen(
            glyphs, ntos=lambda value: f"{value:.2f}".rstrip("0").rstrip(".")
        )
        for name in self.glyph_names(text):
            glyph = glyphs[name]
            glyph.draw(TransformPen(pen, (scale, 0, 0, -scale, position, y)))
            position += glyph.width * scale
        self.elements.append(f'<path d="{pen.getCommands()}" fill="{style.color}"/>')

    def render(self) -> str:
        """Builds the SVG document."""
        body = "\n".join(self.elements)
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH:g}" '
            f'height="{self.height:g}" viewBox="0 0 {WIDTH:g} {self.height:g}" '
            f'role="img" aria-labelledby="title description">\n'
            f'<title id="title">{escape(self.title)}</title>\n'
            f'<desc id="description">{escape(self.description)}</desc>\n'
            f'<rect width="{WIDTH:g}" height="{self.height:g}" fill="{BACKGROUND}"/>\n'
            f"{body}\n</svg>\n"
        )


def draw_board(figure: Figure, center: float, top: float, role: str) -> None:
    """Draws the outline of one board.

    Args:
        figure: The figure that takes the board.
        center: The horizontal middle of the board, in pixels.
        top: The height of the upper edge of the antenna, in pixels.
        role: The role of the node, which stands in the middle of the board.
    """
    left = center - BOARD_WIDTH / 2
    module_left = center - MODULE_WIDTH / 2
    board_top = top + ANTENNA_HEIGHT
    bottom = board_top + BOARD_HEIGHT
    figure.rect(left, board_top, BOARD_WIDTH, BOARD_HEIGHT, BOARD)

    figure.rect(module_left, top, MODULE_WIDTH, ANTENNA_HEIGHT, MODULE)
    high, low = top + 8.0, top + ANTENNA_HEIGHT - 8.0
    turns = [module_left + 10.0 + 12.0 * turn for turn in range(7)]
    antenna: list[tuple[float, float]] = [(turns[0], top + ANTENNA_HEIGHT)]
    for turn, x in enumerate(turns):
        levels = (low, high) if turn % 2 else (high, low)
        antenna += [(x, level) for level in reversed(levels)]
    figure.line(antenna[:-1], color=MUTED)
    figure.rect(module_left, board_top, MODULE_WIDTH, MODULE_HEIGHT, MODULE)
    module_y = board_top + MODULE_HEIGHT / 2 + INDEX.size * MIDDLE
    figure.text(center, module_y, "ESP32-S3", INDEX, anchor=0.5)

    pitch = BOARD_HEIGHT / (PINS_PER_SIDE + 1)
    for pin in range(1, PINS_PER_SIDE + 1):
        y = board_top + pin * pitch - PIN_SIZE / 2
        for x in (left + 5.0, left + BOARD_WIDTH - 5.0 - PIN_SIZE):
            figure.rect(x, y, PIN_SIZE, PIN_SIZE, PIN)

    connector_y = bottom + CONNECTOR_OVERHANG - CONNECTOR_HEIGHT
    for side, name, look in ((-1, "UART", USED), (1, "USB", UNUSED)):
        middle = center + side * CONNECTOR_OFFSET
        figure.rect(
            middle - CONNECTOR_WIDTH / 2,
            connector_y,
            CONNECTOR_WIDTH,
            CONNECTOR_HEIGHT,
            look,
        )
        style = MARK if look is USED else INDEX
        figure.text(middle, connector_y - 9.0, name, style, anchor=0.5)

    role_y = (board_top + MODULE_HEIGHT + connector_y - 9.0 - INDEX.size) / 2
    figure.text(center, role_y + NODE.size * MIDDLE, role, NODE, anchor=0.5)


def draw_bench(font: TTFont) -> Figure:
    """Draws the two boards, the link between them, and the host."""
    figure = Figure(
        font=font,
        height=0.0,
        title="The bench",
        description=(
            "Two ESP32-S3 boards: the sender on the left and the receiver on the "
            "right. An arrow from the antenna of the sender to the antenna of the "
            "receiver shows the ESP-NOW link that Bolis measures. Each board has two "
            "connectors at its lower edge, UART on the left and USB on the right. "
            "One USB cable goes from the UART connector of each board to the host "
            "computer. The USB connector of each board has no cable. The layout is "
            "that of the ESP32-S3-DevKitC-1."
        ),
    )
    centers = (MARGIN + BOARD_WIDTH / 2, WIDTH - MARGIN - BOARD_WIDTH / 2)
    for center, role in zip(centers, ("Sender", "Receiver"), strict=True):
        draw_board(figure, center, MARGIN, role)

    link_y = MARGIN + ANTENNA_HEIGHT / 2
    half = MODULE_WIDTH / 2
    figure.arrow(centers[0] + half, centers[1] - half, link_y)
    figure.text(WIDTH / 2, link_y + 28.0, "ESP-NOW", LABEL, anchor=0.5)

    # The laptop stands in the middle between the two cables.
    cables = [center - CONNECTOR_OFFSET for center in centers]
    cable_top = MARGIN + ANTENNA_HEIGHT + BOARD_HEIGHT + CONNECTOR_OVERHANG
    middle = sum(cables) / 2
    screen_width, screen_height = 176.0, 80.0
    base_width, base_height = 212.0, 14.0
    screen_y = cable_top + 42.0
    base_y = screen_y + screen_height
    for cable, side in zip(cables, (-1, 1), strict=True):
        cable_y = base_y + base_height / 2
        edge = middle + side * base_width / 2
        figure.line(
            [(cable, cable_top), (cable, cable_y), (edge, cable_y)],
            width=STRONG,
        )
    label_y = cable_top + 26.0
    figure.text(cables[0] + 10.0, label_y, "USB cable", LABEL)
    figure.text(cables[1] - 10.0, label_y, "USB cable", LABEL, anchor=1.0)
    figure.rect(middle - screen_width / 2, screen_y, screen_width, screen_height, USED)
    figure.rect(middle - base_width / 2, base_y, base_width, base_height, USED)
    host_y = screen_y + screen_height / 2 + NODE.size * MIDDLE
    figure.text(middle, host_y, "Host computer", NODE, anchor=0.5)

    notes = (
        "Use the UART connector, not the USB connector.",
        "The layout is that of the ESP32-S3-DevKitC-1.",
    )
    for row, note in enumerate(notes):
        y = base_y + base_height + 40.0 + row * LABEL.size * 1.45
        figure.text(MARGIN, y, note, LABEL)
        figure.height = y + MARGIN
    return figure


def trace(pattern: Pattern) -> list[tuple[int, bool]]:
    """Builds the changes of one pattern up to the end of the axis.

    Args:
        pattern: The pattern. Its steps have a length of 1 ms or more.

    Returns:
        The time of each change in milliseconds, with the output after it.
    """
    changes: list[tuple[int, bool]] = []
    now_ms, step = 0, 0
    while now_ms < AXIS_END_MS:
        changes.append((now_ms, step % 2 == 0))
        now_ms += pattern.steps_ms[step % len(pattern.steps_ms)]
        step += 1
    return changes


def draw_led(font: TTFont) -> Figure:
    """Draws the blink pattern of each state on one time axis."""
    parts = [
        f"{pattern.state}, {pattern.color}: "
        + ", ".join(
            f"{length} ms {'off' if step % 2 else 'on'}"
            for step, length in enumerate(pattern.steps_ms)
        )
        for pattern in PATTERNS
    ]
    figure = Figure(
        font=font,
        height=0.0,
        title="The LED of a board",
        description=(
            "The blink pattern of each state of a board, on one time axis from 0 to "
            f"{AXIS_END_MS // 1000} seconds. {'. '.join(parts)}. The times are "
            "design values and not measurements."
        ),
    )
    label_width = max(figure.measure(pattern.state, NAME) for pattern in PATTERNS)
    left = MARGIN + label_width + CONTAINER_PAD
    # Half of the last number of the axis stands right of the axis.
    right = WIDTH - MARGIN - figure.measure("3", INDEX) / 2
    scale = (right - left) / AXIS_END_MS
    pitch = LANE_HEIGHT + 12.5
    axis_y = MARGIN + pitch * len(PATTERNS)

    for second_ms in range(1000, AXIS_END_MS + 1, 1000):
        x = left + second_ms * scale
        figure.line([(x, MARGIN), (x, axis_y)], color=RULE, dash=DASH_GUIDE)

    for lane, pattern in enumerate(PATTERNS):
        top = MARGIN + lane * pitch
        figure.text(MARGIN, top + 20.0, pattern.state, NAME)
        figure.text(MARGIN, top + 43.0, pattern.color, LABEL)
        on_y, off_y = top + 10.0, top + 42.5
        # The low start gives the first pulse a left edge, like every other pulse.
        points: list[tuple[float, float]] = [(left, off_y)]
        for time_ms, is_on in trace(pattern):
            x = left + time_ms * scale
            level = on_y if is_on else off_y
            points.append((x, points[-1][1]))
            points.append((x, level))
        points.append((right, points[-1][1]))
        figure.line(points, color=pattern.stroke, width=SIGNAL)

    figure.line([(left, axis_y), (right, axis_y)], color=MUTED)
    for tick_ms in range(0, AXIS_END_MS + 1, AXIS_STEP_MS):
        x = left + tick_ms * scale
        figure.line([(x, axis_y), (x, axis_y + 5.0)], color=MUTED)
        if tick_ms % 1000 == 0:
            number = str(tick_ms // 1000)
            figure.text(x, axis_y + 24.0, number, INDEX, anchor=0.5)
    figure.text((left + right) / 2, axis_y + 46.0, "seconds", LABEL, anchor=0.5)

    notes = (
        "High line: the LED is on. Low line: the LED is off.",
        "The color appears only on an addressable LED.",
        "The times are design values, not measurements.",
    )
    for row, note in enumerate(notes):
        y = axis_y + 46.0 + 36.0 + row * LABEL.size * 1.45
        figure.text(MARGIN, y, note, LABEL)
        figure.height = y + MARGIN
    return figure


def main() -> int:
    """Writes both figures.

    Returns:
        The exit status, 0.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("font", type=Path, help="The variable font file of Inter 4.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    font = TTFont(args.font)
    args.out.mkdir(parents=True, exist_ok=True)
    figures = {"bench.svg": draw_bench(font), "led.svg": draw_led(font)}
    for name, figure in figures.items():
        (args.out / name).write_text(figure.render(), encoding="utf-8")
        print(f"{args.out / name}: {WIDTH:g} by {figure.height:g} pixels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
