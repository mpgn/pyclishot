"""Draw the terminal window as an SVG document."""

import math
from html import escape

from .glyphs import columns, pieces, shortened
from .theme import ADVANCE, BAR, BUTTONS, CHAR_WIDTH, CYAN, DARK, FONT_FAMILY, FONT_SIZE, LINE_HEIGHT, MIN_COLS, MUTED, OUTER, PAD, TITLE_SIZE, TITLE_X, Theme

Segment = tuple[str, str | None, bool]  # text, color (one of the theme or "#rrggbb", None: default foreground), bold
Line = list[Segment]  # an empty list is a blank line
BOLD = ' font-weight="bold"'
RADIUS = 12  # of the corners of the window
GLOW_BLUR, GLOW_DROP, GLOW_OPACITY = 14, 10, 0.28  # the glow is a blurred copy of the window, a little lower
HANDLE_GAP = 3  # columns left empty between the title and the handle at the right end of the title bar
NO_MARGIN = 0.5  # around a window drawn without its background: the outer half of its border, and nothing empty around it

# Code points that cannot be drawn. XML 1.0 forbids the control characters, the halves of a pair and the last two
# of the plane: one of them makes the whole document unreadable. After a next line (0x85) or a paragraph separator
# (0x2029), the renderer drops the rest of the line.
UNDRAWABLE = dict.fromkeys([*range(0x09), 0x0B, 0x0C, *range(0x0E, 0x20), *range(0x7F, 0xA0), 0x2028, 0x2029, *range(0xD800, 0xE000), 0xFFFE, 0xFFFF])


def placed(line: Line, x: float, advance: float, theme: Theme) -> str | None:
    """The <tspan> elements of a line that has a character to draw apart, each with its place; None for a plain line.

    Where the font lacks a character, the renderer takes it from a font of the system, and may then draw all the
    text around it with that font. So such a character is drawn alone, and the text after it starts on its column.
    """
    parts = [(pieces(text, bold), color, bold) for text, color, bold in line]
    if all(plain for cut, _, _ in parts for _, _, plain in cut):
        return None
    out, column = [], 0
    for cut, color, bold in parts:
        for piece, size, _ in cut:
            out.append(f'<tspan x="{round(x + column * advance, 2)}" fill="{theme.shade(color)}"{BOLD if bold else ""}>{escape(piece)}</tspan>')
            column += size
    return "".join(out)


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


def build_svg(
    lines: list[Line], title: str, fit: bool = False, theme: Theme = DARK, background: bool = True, social: str = "", title_bar: bool = True
) -> tuple[str, int, int]:
    """Draw a terminal window titled `title` and showing `lines`, with the colors of `theme`: return the SVG, its width and its height.

    The part of the title after " - " is drawn in cyan, and a long title widens the window. `fit` is for a title that
    nobody wrote, as a command is: it has one color, and it is cut to the width that the lines give to the window.
    Without `background`, the window is drawn alone: no canvas and no glow around it, in a picture that is only as
    large as the window, and transparent around its round corners. `social` is a handle that is written at the right
    end of the title bar: it is kept whole, and the window widens when the title leaves it no room. Without
    `title_bar`, the window starts with its lines: it has no bar, no dots, and neither the title nor the handle.
    """
    outer = OUTER if background else NO_MARGIN
    bar_height = BAR if title_bar else 0
    above = 24 if title_bar else 20  # over the first line: with no bar, as much room as under the last line
    lines = [[(text.translate(UNDRAWABLE), color, bold) for text, color, bold in line] for line in lines]
    title, social = (title.translate(UNDRAWABLE), social.translate(UNDRAWABLE).strip()) if title_bar else ("", "")  # they are written on the bar
    aside = columns(social) + HANDLE_GAP if social else 0  # columns of the title bar that are not for the title
    cols = max((sum(columns(text) for text, _, _ in line) for line in lines), default=0)
    win_w = round(max(cols, MIN_COLS) * CHAR_WIDTH + 2 * PAD)
    if fit:
        title = shortened(title, int((win_w - TITLE_X - PAD) / (TITLE_SIZE * ADVANCE)) - aside)
    win_w = max(win_w, round(TITLE_X + (columns(title) + aside) * TITLE_SIZE * ADVANCE + PAD))  # a long title widens the window
    win_h = bar_height + above + len(lines) * LINE_HEIGHT + 16
    width, height = round(win_w + 2 * outer), round(win_h + 2 * outer)
    x0 = outer + PAD

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="\'{FONT_FAMILY}\',monospace">'
    ]
    if background:
        svg += [
            "<defs>",
            f'<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{theme.canvas[0]}"/><stop offset="1" stop-color="{theme.canvas[1]}"/></linearGradient>',
            "</defs>",
            f'<rect width="{width}" height="{height}" fill="url(#bg)"/>',
            *glow(outer, outer, win_w, win_h, theme.shadow),
        ]
    svg.append(f'<rect x="{outer}" y="{outer}" width="{win_w}" height="{win_h}" rx="{RADIUS}" fill="{theme.window}"/>')
    if title_bar:  # it has the round corners of the window at the top
        bar = f"M{outer},{outer + BAR}v{RADIUS - BAR}a{RADIUS},{RADIUS} 0 0 1 {RADIUS},{-RADIUS}h{win_w - 2 * RADIUS}a{RADIUS},{RADIUS} 0 0 1 {RADIUS},{RADIUS}v{BAR - RADIUS}z"
        svg += [
            f'<path d="{bar}" fill="{theme.title_bar}"/>',
            f'<line x1="{outer}" y1="{outer + BAR}" x2="{outer + win_w}" y2="{outer + BAR}" stroke="{theme.separator}"/>',
        ]
    svg.append(f'<rect x="{outer}" y="{outer}" width="{win_w}" height="{win_h}" rx="{RADIUS}" fill="none" stroke="{theme.border}" stroke-width="1"/>')
    if title_bar:
        cy = outer + BAR / 2
        for i, color in enumerate(BUTTONS):
            svg.append(f'<circle cx="{outer + 22 + i * 20}" cy="{cy}" r="6" fill="{color}"/>')

        head, dash, subject = (title, "", "") if fit else title.partition(" - ")  # a command has dashes of its own
        label = placed([(head + dash, MUTED, False), (subject, CYAN, False)], outer + TITLE_X, TITLE_SIZE * ADVANCE, theme)
        label = label or escape(head + dash) + (f'<tspan fill="{theme.shade(CYAN)}">{escape(subject)}</tspan>' if subject else "")
        svg.append(f'<text x="{outer + TITLE_X}" y="{cy + 4.5}" font-size="{TITLE_SIZE}" fill="{theme.shade(MUTED)}">{label}</text>')

        if social:  # its last character ends where the lines of the window may end
            x = round(outer + win_w - PAD - columns(social) * TITLE_SIZE * ADVANCE, 2)
            label = placed([(social, MUTED, False)], x, TITLE_SIZE * ADVANCE, theme) or escape(social)
            svg.append(f'<text x="{x}" y="{cy + 4.5}" font-size="{TITLE_SIZE}" fill="{theme.shade(MUTED)}" xml:space="preserve">{label}</text>')

    y = outer + bar_height + above + 14
    for line in lines:
        if line:
            spans = placed(line, x0, CHAR_WIDTH, theme)
            spans = spans or "".join(f'<tspan fill="{theme.shade(color)}"{BOLD if bold else ""}>{escape(text)}</tspan>' for text, color, bold in line)
            svg.append(f'<text x="{x0}" y="{y}" font-size="{FONT_SIZE}" xml:space="preserve">{spans}</text>')
        y += LINE_HEIGHT
    svg.append("</svg>")
    return "\n".join(svg), width, height
