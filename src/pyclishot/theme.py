"""Colors and geometry of the rendered terminal window."""

import colorsys
from dataclasses import dataclass

# The colors that a text can have. A screen keeps their names, and each theme has its own shade of them.
FG, WHITE, MUTED, DIM = "fg", "white", "muted", "dim"  # WHITE is the strongest one: nearly black in the light theme
GREEN, BLUE, PURPLE, YELLOW, RED, CYAN = "green", "blue", "purple", "yellow", "red", "cyan"

# ANSI colors 0-15 -> theme colors (bright variants share the hue, bright white is WHITE)
ANSI = [DIM, RED, GREEN, YELLOW, BLUE, PURPLE, CYAN, FG, DIM, RED, GREEN, YELLOW, BLUE, PURPLE, CYAN, WHITE]

BUTTONS = ("#f85149", "#e3b341", "#56d364")  # the three dots of the title bar


def luminance(red: float, green: float, blue: float) -> float:
    """How bright the eye finds a color, from 0 for black to 1 for white."""
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (red, green, blue)]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def darkened(color: str, most: float) -> str:
    """The color "#rrggbb", made darker if it is brighter than `most`: it keeps its hue and gets that luminance."""
    hue, lightness, saturation = colorsys.rgb_to_hls(*(int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)))
    if luminance(*colorsys.hls_to_rgb(hue, lightness, saturation)) <= most:
        return color
    dark, bright = 0.0, lightness
    for _ in range(12):  # each step halves the range where the lightness that gives this luminance is
        lightness = (dark + bright) / 2
        if luminance(*colorsys.hls_to_rgb(hue, lightness, saturation)) > most:
            bright = lightness
        else:
            dark = lightness
    return "#{:02x}{:02x}{:02x}".format(*(round(255 * c) for c in colorsys.hls_to_rgb(hue, dark, saturation)))


@dataclass(frozen=True)
class Theme:
    """The colors of a window."""

    shades: dict[str, str]  # the shade of each color that a text can have
    canvas: tuple[str, str]  # diagonal gradient behind the window
    shadow: str  # the glow around the window
    window: str
    border: str
    title_bar: str
    separator: str  # the line under the title bar
    brightest: float = 1  # the most luminance of a color that a program chose: on a light window, a pale one cannot be read

    def shade(self, color: str | None) -> str:
        """What a text of that color is drawn with. None is the default foreground, and a color that a program chose is "#rrggbb"."""
        color = color or FG
        return self.shades[color] if color in self.shades else darkened(color, self.brightest)


DARK = Theme(
    shades={
        FG: "#c9d1d9", WHITE: "#e6edf3", MUTED: "#8b949e", DIM: "#6e7681",
        GREEN: "#56d364", BLUE: "#58a6ff", PURPLE: "#d2a8ff", YELLOW: "#e3b341", RED: "#f85149", CYAN: "#39c5cf",
    },
    canvas=("#05070b", "#120b24"),
    shadow="#8957e5",
    window="#0d1117",
    border="#30363d",
    title_bar="#161b22",
    separator="#21262d",
)  # fmt: skip
LIGHT = Theme(
    shades={
        FG: "#24292f", WHITE: "#0d1117", MUTED: "#57606a", DIM: "#6e7781",
        GREEN: "#1a7f37", BLUE: "#0969da", PURPLE: "#8250df", YELLOW: "#9a6700", RED: "#cf222e", CYAN: "#1b7c83",
    },
    canvas=("#f4f6fb", "#e7e0fb"),
    shadow="#8957e5",
    window="#ffffff",
    border="#d0d7de",
    title_bar="#f6f8fa",
    separator="#d8dee4",
    brightest=0.183,  # a contrast of 4.5 to 1 with the window, as its own shades have
)  # fmt: skip

FONT_FAMILY = "DejaVu Sans Mono"
ADVANCE = 0.602  # width of one DejaVu Sans Mono character, in em
FONT_SIZE, LINE_HEIGHT = 14, 22
CHAR_WIDTH = FONT_SIZE * ADVANCE
TITLE_SIZE, TITLE_X = 12.5, 90  # font size of the title, and where it starts from the left edge of the window
PAD, OUTER, BAR = 30, 44, 34  # padding inside the window, margin around it, title bar height
MIN_COLS = 60
