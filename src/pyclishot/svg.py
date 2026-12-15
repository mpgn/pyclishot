"""Draw the terminal window as an SVG document."""

import math
from collections.abc import Sequence
from html import escape

from .glyphs import columns, pieces, shortened
from .theme import ADVANCE, BAR, CHAR_WIDTH, CYAN, DARK, FG, FONT_FAMILY, FONT_SIZE, LINE_HEIGHT, MIN_COLS, MUTED, OUTER, PAD, TITLE_SIZE, TITLE_X, Style, Theme

# Text, color (one of the theme or "#rrggbb", None: default foreground), bold. The color of a text that has a background of its
# own says both: a theme tells what each is drawn with.
Segment = tuple[str, str | None, bool]
Line = list[Segment]  # an empty list is a blank line
BOLD = ' font-weight="bold"'
RADIUS = 12  # of the corners of the window
GLOW_BLUR, GLOW_DROP, GLOW_OPACITY = 14, 10, 0.28  # the glow is a blurred copy of the window, a little lower
HANDLE_GAP = 3  # columns left empty between the title and the handle at the right end of the title bar
NO_MARGIN = 0.5  # around a window drawn without its background: the outer half of its border, and nothing empty around it
BUTTON_GAP = 16  # left empty between the buttons at the right end of a title bar and what is written before them
UNDER = 16  # left empty in a window under its last line
RISE = 16  # of a row over the line on which its text is written: a row is LINE_HEIGHT high, and what hangs under that line has the rest
# Between two windows of one picture. It is more than the glow of a window reaches above it: the window over it stays as it is drawn alone.
WINDOW_GAP = 32
# The sign between the two names of the prompt of Kali. The font of pyclishot lacks it: each system would draw it with a font
# of its own, or as an empty box. It is drawn as a shape instead, the same one everywhere.
KALI_SIGN = "㉿"

# Code points that cannot be drawn. XML 1.0 forbids the control characters, the halves of a pair and the last two
# of the plane: one of them makes the whole document unreadable. After a next line (0x85) or a paragraph separator
# (0x2029), the renderer drops the rest of the line.
UNDRAWABLE = dict.fromkeys([*range(0x09), 0x0B, 0x0C, *range(0x0E, 0x20), *range(0x7F, 0xA0), 0x2028, 0x2029, *range(0xD800, 0xE000), 0xFFFE, 0xFFFF])


def placed(line: Line, x: float, advance: float, theme: Theme, always: bool = False) -> str | None:
    """The <tspan> elements of a line that has a character to draw apart, each with its place; None for a plain line.

    Where the font lacks a character, the renderer takes it from a font of the system, and may then draw all the
    text around it with that font. So such a character is drawn alone, and the text after it starts on its column.
    With `always`, a plain line is placed too: each of its texts starts on its column, whatever the font that draws it.
    """
    parts = [(pieces(text, bold), color, bold) for text, color, bold in line]
    if not always and all(plain for cut, _, _ in parts for _, _, plain in cut):
        return None
    out, column = [], 0
    for cut, color, bold in parts:
        for piece, size, _ in cut:
            out.append(f'<tspan x="{round(x + column * advance, 2)}" fill="{theme.shade(color)}"{BOLD if bold else ""}>{escape(piece)}</tspan>')
            column += size
    return "".join(out)


def without_signs(line: Line) -> tuple[Line, list[tuple[int, str | None, bool]]]:
    """The line with two blanks where it has the sign of Kali, and where each sign was: its column, its color, whether it is bold."""
    signs: list[tuple[int, str | None, bool]] = []
    if not any(KALI_SIGN in text for text, _, _ in line):
        return line, signs
    kept: Line = []
    column = 0
    for text, color, bold in line:
        *before, last = text.split(KALI_SIGN)
        for chunk in before:
            column += columns(chunk)
            signs.append((column, color, bold))
            column += 2  # it is a wide character
        column += columns(last)
        kept.append((text.replace(KALI_SIGN, "  "), color, bold))
    return kept, signs


def grounds(line: Line, x: float, y: float, theme: Theme) -> list[str]:
    """The rectangles behind the texts of a line that have a background of their own: the line starts at `x` and is written on `y`.

    A rectangle is as high as a row, so that the backgrounds of two lines touch, and texts of one background that follow each
    other share one. Its edges are drawn on whole pixels: a renderer else blends each edge with what is under it, and the window
    shows between two rectangles that touch. Each rectangle is a path that names its two edges: a `<rect>` gives its width, and a
    renderer that adds it to the left edge may find another number than the one where the next rectangle starts, one pixel apart.
    """
    spans: list[tuple[int, int, str]] = []  # the first column, the column after the last one, the color
    column = 0
    for text, color, _ in line:
        size = columns(text)
        if ground := theme.ground(color):
            if spans and spans[-1][1:] == (column, ground):
                spans[-1] = (spans[-1][0], column + size, ground)
            else:
                spans.append((column, column + size, ground))
        column += size
    edges = [(round(x + first * CHAR_WIDTH, 2), round(x + after * CHAR_WIDTH, 2), ground) for first, after, ground in spans]
    return [
        f'<path d="M{left},{y - RISE}H{right}V{y - RISE + LINE_HEIGHT}H{left}z" fill="{ground}" shape-rendering="crispEdges"/>'
        for left, right, ground in edges
        if right > left  # a character that is not drawn takes no column
    ]


def kali_sign(x: float, y: float, color: str, bold: bool) -> str:
    """The sign of Kali, a K in a circle, in the two columns that start at `x` of a line whose text is written on `y`."""
    middle = round(x + CHAR_WIDTH, 2)
    return (
        f'<circle cx="{middle}" cy="{y - 5}" r="6.1" fill="none" stroke="{color}" stroke-width="{1.5 if bold else 1.1}"/>'
        f'<text x="{middle}" y="{y - 2}" font-size="8.5" font-weight="bold" text-anchor="middle" fill="{color}">K</text>'
    )


def window_buttons(theme: Theme, right: float, middle: float) -> list[str]:
    """Minimize, maximize and close at the right end of a title bar, which is at `right` and whose height has its middle at `middle`.

    They are thin shapes of the color of the title, or round buttons with their sign.
    """
    in_circles = theme.style.buttons == "round"
    gap = theme.style.spacing
    half = 3 if in_circles else 5  # of the size of a sign
    x = right - (22 if in_circles else PAD - half)  # the middle of close: a thin cross ends where the lines of the window may end
    white = ' stroke="#ffffff"' if in_circles else ""  # the cross, on the color of its round button
    signs = [
        f'<path d="M{x - 2 * gap - half},{middle + half if in_circles else middle}h{2 * half}"/>',
        f'<rect x="{x - gap - half}" y="{middle - half}" width="{2 * half}" height="{2 * half}"/>',
        f'<path d="M{x - half},{middle - half}l{2 * half},{2 * half}M{x + half},{middle - half}l{-2 * half},{2 * half}"{white}/>',
    ]
    if not in_circles:
        return [f'<g fill="none" stroke="{theme.shade(MUTED)}" stroke-width="1.1" stroke-linecap="round">', *signs, "</g>"]
    circles = [f'<circle cx="{x - (2 - i) * gap}" cy="{middle}" r="9" fill="{color}"/>' for i, color in enumerate(theme.buttons)]
    return [*circles, f'<g fill="none" stroke="{theme.shade(FG)}" stroke-width="1.3" stroke-linecap="round">', *signs, "</g>"]


def glow(x: int, y: int, width: int, height: int, color: str) -> list[str]:
    """The glow of that color around the window whose corner and size are given: one outline for each of its shades.

    A blur filter draws the same glow, and takes three quarters of the time that a long picture needs.
    """
    rings = [f'<g fill="none" stroke="{color}" stroke-width="2">']
    # from the edge of the copy outwards: what is further in is under the window
    for distance in range(1 - GLOW_DROP, round(2.6 * GLOW_BLUR), 2):
        opacity = GLOW_OPACITY / 2 * math.erfc(distance / (GLOW_BLUR * math.sqrt(2)))
        box = f'x="{x - distance}" y="{y + GLOW_DROP - distance}" width="{width + 2 * distance}" height="{height + 2 * distance}" rx="{RADIUS + distance}"'
        rings.append(f'<rect {box} stroke-opacity="{opacity:.3f}"/>')
    return [*rings, "</g>"]


def over_the_lines(title_bar: bool) -> int:
    """What a window has over its first line: the title bar and some room, or with no bar a little more room than under the last line."""
    return BAR + 24 if title_bar else 20


def bar_ends(style: Style) -> tuple[float, float]:
    """What the two ends of the title bar keep, where nothing is written: the dots at the left one, or the buttons at the right one."""
    return (TITLE_X, PAD) if style.buttons == "dots" else (PAD, PAD + 2 * style.spacing + BUTTON_GAP)


def build_svg(
    lines: list[Line],
    title: str,
    fit: bool = False,
    theme: Theme = DARK,
    background: bool = True,
    social: str = "",
    title_bar: bool = True,
    below: Sequence[tuple[list[Line], str]] = (),
) -> tuple[str, int, int]:
    """Draw a terminal window titled `title` and showing `lines`, with the colors of `theme`: return the SVG, its width and its height.

    The title bar is the one of the terminal that `theme` looks like: three dots at its left end and the title after them,
    or minimize, maximize and close at its right end, with the title at the left end or in the middle.

    The part of the title after " - " is drawn in cyan, and a long title widens the window. `fit` is for a title that
    nobody wrote, as a command is: it has one color, and it is cut to the width that the lines give to the window.
    Without `background`, the window is drawn alone: no canvas and no glow around it, in a picture that is only as
    large as the window, and transparent around its round corners. `social` is a handle that is written at the right
    end of the title bar: it is kept whole, and the window widens when the title leaves it no room. Without
    `title_bar`, the window starts with its lines: it has no bar, no dots, and neither the title nor the handle.

    `below` makes a picture of several windows: it gives the lines and the title of each window that is drawn under the
    first one, in that order. The windows are on one canvas, WINDOW_GAP apart, and all as wide as the widest of them.
    The handle is written on the first one only. Without `background`, the picture is transparent between two windows.
    """
    outer = OUTER if background else NO_MARGIN
    windows = [
        # the title and the handle are written on the bar
        ([[(text.translate(UNDRAWABLE), color, bold) for text, color, bold in line] for line in shown], name.translate(UNDRAWABLE) if title_bar else "")
        for shown, name in ((lines, title), *below)
    ]
    handles = [social.translate(UNDRAWABLE).strip() if title_bar else "", *[""] * len(below)]
    style = theme.style
    left, right = bar_ends(style)
    cols = max((sum(columns(text) for text, _, _ in line) for shown, _ in windows for line in shown), default=0)
    win_w = by_lines = round(max(cols, MIN_COLS) * CHAR_WIDTH + 2 * PAD)
    titles = []
    for (_, name), handle in zip(windows, handles, strict=True):
        aside = columns(handle) + HANDLE_GAP if handle else 0  # columns of the title bar that are not for the title
        before, after = left, right  # what the title leaves free at its left and at its right
        if style.centered:  # it stays in the middle of the bar: as much is free at its left as at its right, where the handle is
            before = after = max(left, right) + aside * TITLE_SIZE * ADVANCE
            aside = 0
        if fit:
            name = shortened(name, int((by_lines - before - after) / (TITLE_SIZE * ADVANCE)) - aside)
        win_w = max(win_w, round(before + (columns(name) + aside) * TITLE_SIZE * ADVANCE + after))  # a long title widens the window
        titles.append(name)
    heights = [over_the_lines(title_bar) + len(shown) * LINE_HEIGHT + UNDER for shown, _ in windows]
    width, height = round(win_w + 2 * outer), round(sum(heights) + WINDOW_GAP * (len(windows) - 1) + 2 * outer)

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="\'{FONT_FAMILY}\',monospace">'
    ]
    if background:
        svg += [
            "<defs>",
            f'<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{theme.canvas[0]}"/><stop offset="1" stop-color="{theme.canvas[1]}"/></linearGradient>',
            "</defs>",
            f'<rect width="{width}" height="{height}" fill="url(#bg)"/>',
        ]
    top = outer
    for (shown, _), name, handle, win_h in zip(windows, titles, handles, heights, strict=True):
        if background:
            svg += glow(outer, top, win_w, win_h, theme.shadow)
        svg += framed(shown, name if title_bar else None, handle, fit, theme, outer, top, win_w, win_h)
        top += win_h + WINDOW_GAP
    svg.append("</svg>")
    return "\n".join(svg), width, height


def framed(lines: list[Line], title: str | None, social: str, plain: bool, theme: Theme, x: float, y: float, win_w: int, win_h: int) -> list[str]:
    """The elements of a window of that size whose corner is at (x, y): its frame, its title bar unless `title` is None, then its lines.

    A `plain` title is written in one color. The handle `social` is written at the right end of the bar.
    """
    style = theme.style
    left, right = bar_ends(style)
    svg = [f'<rect x="{x}" y="{y}" width="{win_w}" height="{win_h}" rx="{RADIUS}" fill="{theme.window}"/>']
    if title is not None:  # it has the round corners of the window at the top
        bar = f"M{x},{y + BAR}v{RADIUS - BAR}a{RADIUS},{RADIUS} 0 0 1 {RADIUS},{-RADIUS}h{win_w - 2 * RADIUS}a{RADIUS},{RADIUS} 0 0 1 {RADIUS},{RADIUS}v{BAR - RADIUS}z"
        svg += [
            f'<path d="{bar}" fill="{theme.title_bar}"/>',
            f'<line x1="{x}" y1="{y + BAR}" x2="{x + win_w}" y2="{y + BAR}" stroke="{theme.separator}"/>',
        ]
    svg.append(f'<rect x="{x}" y="{y}" width="{win_w}" height="{win_h}" rx="{RADIUS}" fill="none" stroke="{theme.border}" stroke-width="1"/>')
    if title is not None:
        cy = y + BAR / 2
        if style.buttons == "dots":
            for i, color in enumerate(theme.buttons):
                svg.append(f'<circle cx="{x + 22 + i * style.spacing}" cy="{cy}" r="6" fill="{color}"/>')
        else:
            svg += window_buttons(theme, x + win_w, cy)

        head, dash, subject = (title, "", "") if plain else title.partition(" - ")  # a command has dashes of its own
        at = round(x + (win_w - columns(title) * TITLE_SIZE * ADVANCE) / 2, 2) if style.centered else x + left
        weight = BOLD if style.bold_title else ""
        label = placed([(head + dash, MUTED, style.bold_title), (subject, CYAN, style.bold_title)], at, TITLE_SIZE * ADVANCE, theme)
        label = label or escape(head + dash) + (f'<tspan fill="{theme.shade(CYAN)}">{escape(subject)}</tspan>' if subject else "")
        svg.append(f'<text x="{at}" y="{cy + 4.5}" font-size="{TITLE_SIZE}" fill="{theme.shade(MUTED)}"{weight}>{label}</text>')

        if social:  # its last character ends where the lines of the window may end, or before the buttons
            at = round(x + win_w - right - columns(social) * TITLE_SIZE * ADVANCE, 2)
            label = placed([(social, MUTED, False)], at, TITLE_SIZE * ADVANCE, theme) or escape(social)
            svg.append(f'<text x="{at}" y="{cy + 4.5}" font-size="{TITLE_SIZE}" fill="{theme.shade(MUTED)}" xml:space="preserve">{label}</text>')

    x0 = x + PAD
    row = y + over_the_lines(title is not None) + 14  # where the first line is written
    for line in lines:
        if line:
            line, signs = without_signs(line)
            behind = grounds(line, x0, row, theme)
            svg += behind
            # On a background, each text starts on its column: the SVG may be drawn with another font, whose letters have another
            # width, and a text that follows the one before it would then leave its background.
            spans = placed(line, x0, CHAR_WIDTH, theme, always=bool(behind))
            spans = spans or "".join(f'<tspan fill="{theme.shade(color)}"{BOLD if bold else ""}>{escape(text)}</tspan>' for text, color, bold in line)
            svg.append(f'<text x="{x0}" y="{row}" font-size="{FONT_SIZE}" xml:space="preserve">{spans}</text>')
            svg += [kali_sign(x0 + column * CHAR_WIDTH, row, theme.shade(color), bold) for column, color, bold in signs]
        row += LINE_HEIGHT
    return svg
