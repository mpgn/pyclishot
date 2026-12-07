"""Drawing of the window."""

import colorsys
import re
from xml.dom import minidom

import pytest

from pyclishot.svg import build_svg
from pyclishot.terminal import palette_color
from pyclishot.theme import ANSI, BUTTONS, CYAN, DARK, FG, GREEN, LIGHT, MUTED, RED, WHITE, luminance

CYAN_SHADE, GREEN_SHADE, MUTED_SHADE, RED_SHADE, WHITE_SHADE = (DARK.shade(color) for color in (CYAN, GREEN, MUTED, RED, WHITE))


def texts(svg):
    return [
        "".join(node.data for span in text.childNodes for node in ([span] if span.nodeType == span.TEXT_NODE else span.childNodes))
        for text in minidom.parseString(svg).getElementsByTagName("text")
    ]


def test_window_is_at_least_60_columns_wide():
    svg, width, height = build_svg([[("short", None, False)]], "title")
    assert (width, height) == (654, 184)  # 60 columns of 8.428 + 2 x 30 padding + 2 x 44 margin; 34 bar + 24 + 1 line of 22 + 16 + 2 x 44 margin
    assert svg.startswith(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}"')


def test_the_glow_around_the_window_is_drawn_without_a_filter():
    svg, _, _ = build_svg([[("short", None, False)]], "title")
    assert "<filter" not in svg and "clip-path" not in svg  # a filter on the whole window made a long picture four times as slow to render
    shades = [
        float(node.getAttribute("stroke-opacity")) for node in minidom.parseString(svg).getElementsByTagName("rect") if node.hasAttribute("stroke-opacity")
    ]
    # from the window outwards it fades to nothing: no edge shows where it stops, under a window of one line either
    assert len(shades) > 20 and shades == sorted(shades, reverse=True) and shades[-1] < 0.005


def test_without_background_the_window_is_drawn_alone():
    lines = [[("short", None, False)]]
    with_it, width, height = build_svg(lines, "git - log")
    svg, alone_width, alone_height = build_svg(lines, "git - log", background=False)
    # the border is 1 wide, half of it outside the window: a margin of 0.5 holds it, and the picture ends where the border does
    assert (alone_width, alone_height) == (width - 2 * 44 + 1, height - 2 * 44 + 1) == (567, 97)
    assert "url(#bg)" not in svg and "<linearGradient" not in svg and "stroke-opacity" not in svg  # no canvas, no glow
    assert '<rect x="0.5" y="0.5" width="566" height="96" rx="12" fill="#' in svg
    assert texts(svg) == texts(with_it)

    # the same window, moved to the corner of the picture
    def placeless(window):
        return re.sub(r'\b(x|y|x1|y1|x2|y2|cx|cy)="[\d.]+"|d="M[\d.]+,[\d.]+', "", window)  # not the radius of the corners, rx

    assert placeless(with_it[with_it.index('<rect x="44"') :]) == placeless(svg[svg.index('<rect x="0.5"') :])


def test_without_title_bar_the_window_starts_with_its_lines():
    lines = [[("short", None, False)]]
    with_it, width, height = build_svg(lines, "git - log")
    svg, same_width, lower = build_svg(lines, "git - log", title_bar=False)
    # no bar of 34, and 20 above the first line in place of 24: its capitals are as far from the top of the window as its foot is from the bottom
    assert (same_width, lower) == (width, height - 34 - 4) == (654, 146)
    assert f'<rect x="44" y="44" width="566" height="58" rx="12" fill="{DARK.window}"/>' in svg
    assert "<circle" not in svg and "<path" not in svg and "<line " not in svg  # no dots, no bar, no line under it
    assert texts(svg) == ["short"]  # no title
    line = '<text x="74" y="{}" font-size="14" xml:space="preserve">'
    assert line.format(78) in svg and line.format(116) in with_it  # the line, 38 higher
    # what the bar would hold is not drawn, and widens nothing: a long title, a handle
    assert build_svg(lines, "t" * 200, social="h" * 200, title_bar=False) == (svg, same_width, lower)
    assert build_svg(lines, "c" * 200, fit=True, title_bar=False) == (svg, same_width, lower)
    light, _, _ = build_svg(lines, "git - log", theme=LIGHT, title_bar=False)
    assert f'<rect x="44" y="44" width="566" height="58" rx="12" fill="{LIGHT.window}"/>' in light and LIGHT.title_bar not in light
    assert re.sub(r"#[0-9a-f]{6}", "", light) == re.sub(r"#[0-9a-f]{6}", "", svg)  # only the colors differ
    alone, alone_width, alone_height = build_svg(lines, "git - log", background=False, title_bar=False)
    assert (alone_width, alone_height) == (567, 59) and '<rect x="0.5" y="0.5" width="566" height="58" rx="12"' in alone
    assert '<text x="30.5" y="34.5" font-size="14"' in alone and texts(alone) == ["short"]


HANDLE = "@mpgn_x64"


def test_the_handle_is_written_at_the_right_end_of_the_title_bar():
    lines = [[("short", None, False)]]
    plain, width, height = build_svg(lines, "git - log")
    svg, same_width, same_height = build_svg(lines, "git - log", social=HANDLE)
    assert (same_width, same_height) == (width, height) == (654, 184)
    # it ends 30 before the right edge of the window, as the longest line may: 44 + 566 - 30 - 9 characters of 7.525
    handle = f'<text x="512.27" y="65.5" font-size="12.5" fill="{MUTED_SHADE}" xml:space="preserve">@mpgn_x64</text>\n'
    assert handle in svg and svg.replace(handle, "") == plain  # nothing else changes
    assert texts(svg) == ["git - log", HANDLE, "short"]
    light, _, _ = build_svg(lines, "git - log", social=HANDLE, theme=LIGHT)
    assert f'<text x="512.27" y="65.5" font-size="12.5" fill="{LIGHT.shade(MUTED)}" xml:space="preserve">@mpgn_x64</text>' in light
    alone, _, _ = build_svg(lines, "git - log", social=HANDLE, background=False)
    assert f'<text x="468.77" y="22.0" font-size="12.5" fill="{MUTED_SHADE}" xml:space="preserve">@mpgn_x64</text>' in alone  # moved with the window
    assert build_svg(lines, "git - log", social=" \x00 ") == (plain, width, height)  # a handle with nothing to draw


def test_the_handle_is_kept_whole():
    lines = [[("short", None, False)]]
    # so is a title that somebody wrote: the window widens for the title, 3 empty columns and the handle
    svg, width, _ = build_svg(lines, "t" * 80, social=HANDLE)
    assert width == 900  # 90 before the title + 92 characters of 7.525 + 30 padding + 2 x 44 margin
    assert texts(svg)[:2] == ["t" * 80, HANDLE] and '<text x="758.27" y="65.5"' in svg
    # a command is cut shorter: this title bar has 59 columns, less 12 for the handle and the space before it
    svg, width, _ = build_svg(lines, "c" * 100, fit=True, social=HANDLE)
    assert width == 654 and texts(svg)[:2] == ["c" * 46 + "…", HANDLE]
    # and a handle that leaves the command no room widens the window
    svg, width, _ = build_svg(lines, "c" * 100, fit=True, social="h" * 80)
    assert width == 840 and texts(svg)[:2] == ["…", "h" * 80]  # 90 + 84 characters of 7.525 + 30 + 2 x 44


def test_window_grows_with_the_text():
    lines = [[("x" * 100, None, False)], [], [("a", RED, True), ("b" * 119, None, False)]]
    _, width, height = build_svg(lines, "title")
    assert (width, height) == (round(120 * 14 * 0.602 + 60) + 88, 34 + 24 + 3 * 22 + 16 + 88)


def test_window_grows_with_a_long_title():
    _, width, _ = build_svg([[("short", None, False)]], "t" * 80)
    assert width == 810  # 90 before the title + 80 characters of 7.525 + 30 padding + 2 x 44 margin


def test_title_subject_is_cyan():
    svg, _, _ = build_svg([], "git - log - 8")
    assert f'fill="{MUTED_SHADE}">git - <tspan fill="{CYAN_SHADE}">log - 8</tspan></text>' in svg
    svg, _, _ = build_svg([], "just a title, well-named")
    assert f'fill="{MUTED_SHADE}">just a title, well-named</text>' in svg  # a dash inside a word is not one
    svg, _, _ = build_svg([], "tar czf - src", fit=True)  # a command, where a dash is an argument
    assert f'fill="{MUTED_SHADE}">tar czf - src</text>' in svg


def test_segments_become_colored_spans():
    svg, _, _ = build_svg([[("❯ ", GREEN, True), ("ls", WHITE, True)], [], [("plain ", None, False), ("red", RED, False)]], "t")
    assert f'<tspan fill="{GREEN_SHADE}" font-weight="bold">❯ </tspan><tspan fill="{WHITE_SHADE}" font-weight="bold">ls</tspan>' in svg
    assert f'<tspan fill="#c9d1d9">plain </tspan><tspan fill="{RED_SHADE}">red</tspan>' in svg
    assert svg.count('xml:space="preserve"') == 2  # the blank line draws nothing


def parts(color):
    """The red, green and blue of a color, from 0 to 1."""
    return [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]


def contrast(color, other):
    """How well a color is told from another one: 1 for the same color, 21 for black and white."""
    dark, bright = sorted(luminance(*parts(c)) for c in (color, other))
    return (bright + 0.05) / (dark + 0.05)


def test_the_light_theme_draws_dark_text_on_a_white_window():
    lines = [[("❯ ", GREEN, True), ("ls", WHITE, True)], [("plain ", None, False), ("red", RED, False)]]
    svg, width, height = build_svg(lines, "git - log", theme=LIGHT)
    assert (width, height) == build_svg(lines, "git - log")[1:]
    assert 'rx="12" fill="#ffffff"/>' in svg
    assert 'fill="#57606a">git - <tspan fill="#1b7c83">log</tspan></text>' in svg
    assert '<tspan fill="#1a7f37" font-weight="bold">❯ </tspan><tspan fill="#0d1117" font-weight="bold">ls</tspan>' in svg
    assert '<tspan fill="#24292f">plain </tspan><tspan fill="#cf222e">red</tspan>' in svg
    # no text has the shade that it has in the dark theme, and only the dots of the title bar are of the same color
    dark = {*DARK.shades.values(), *DARK.canvas, DARK.border, DARK.title_bar, DARK.separator} - set(BUTTONS)
    assert not any(color in svg for color in dark) and all(svg.count(color) == 1 for color in BUTTONS)


@pytest.mark.parametrize("theme", [DARK, LIGHT])
def test_each_color_of_a_theme_can_be_read_on_its_window(theme):
    assert set(theme.shades) == {FG, MUTED, *ANSI}  # a shade for each color that a text can have
    assert min(contrast(shade, theme.window) for shade in theme.shades.values()) > 4
    assert contrast(theme.shades[MUTED], theme.title_bar) > 4 and contrast(theme.shades[CYAN], theme.title_bar) > 4


def test_in_the_light_theme_a_color_too_pale_to_be_read_on_white_is_darkened():
    lines = [[("pale", "#d7afff", False), ("white", "#ffffff", False), ("navy", "#00005f", False), ("red", "#d70000", False)]]
    dark, _, _ = build_svg(lines, "t")
    assert '<tspan fill="#d7afff">pale</tspan><tspan fill="#ffffff">white</tspan><tspan fill="#00005f">navy</tspan><tspan fill="#d70000">red</tspan>' in dark
    light, _, _ = build_svg(lines, "t", theme=LIGHT)
    assert '<tspan fill="#9f40ff">pale</tspan><tspan fill="#777777">white</tspan><tspan fill="#00005f">navy</tspan><tspan fill="#d70000">red</tspan>' in light


def test_each_of_the_256_colors_can_be_read_in_the_light_theme_and_keeps_its_hue():
    for n in range(16, 256):
        color = palette_color("5", [str(n)])
        assert DARK.shade(color) == color  # programs choose their colors for a dark screen
        shade = LIGHT.shade(color)
        assert contrast(shade, LIGHT.window) > 4.4, (n, color, shade)
        if contrast(color, LIGHT.window) >= 4.5:
            assert shade == color
        else:
            assert luminance(*parts(shade)) < luminance(*parts(color))
            (hue, _, saturation), (new_hue, _, _) = (colorsys.rgb_to_hls(*parts(c)) for c in (color, shade))
            turn = abs(hue - new_hue)
            assert not saturation or min(turn, 1 - turn) < 0.01, (n, color, shade)  # a gray has no hue to keep


def test_text_cannot_break_the_document():
    # the last two make the renderer drop the rest of the line
    hostile = "<b> & \"quotes\" 'single' ]]> \x00\x07\x1b[31m " + chr(0xD800) + chr(0xFFFE) + chr(0x85) + chr(0x2029)
    svg, _, _ = build_svg([[(hostile, None, False)]], hostile + " - " + hostile)
    shown = "<b> & \"quotes\" 'single' ]]> [31m "
    assert texts(svg) == [f"{shown} - {shown}", shown]
    svg.encode("utf-8")


FACE, ZHONG, DOTS = "\N{GRINNING FACE}", "\N{CJK UNIFIED IDEOGRAPH-4E2D}", "\N{BRAILLE PATTERN DOTS-124}"


def test_a_character_that_the_font_lacks_is_drawn_apart_and_the_text_after_it_keeps_its_column():
    # another font draws it, at a width of its own: left in the text, it would move what follows, or change its font
    svg, _, _ = build_svg([[("ab", RED, True), (f"{FACE}cd{DOTS}e", None, False)]], "t")
    spans = [
        f'<tspan x="74.0" fill="{RED_SHADE}" font-weight="bold">ab</tspan>',  # 44 margin + 30 padding
        f'<tspan x="90.86" fill="#c9d1d9">{FACE}</tspan>',  # 2 columns of 8.428 further
        '<tspan x="107.71" fill="#c9d1d9">cd</tspan>',  # the face takes two columns
        f'<tspan x="124.57" fill="#c9d1d9">{DOTS}</tspan>',
        '<tspan x="133.0" fill="#c9d1d9">e</tspan>',
    ]
    assert "".join(spans) in svg
    assert texts(svg)[1] == f"ab{FACE}cd{DOTS}e"


def test_a_handle_cannot_break_the_document_and_may_have_a_character_that_the_font_lacks():
    svg, _, _ = build_svg([], "t", social="  <b> & \x00 ")
    assert texts(svg) == ["t", "<b> &"]
    svg, _, _ = build_svg([], "t", social=f"{FACE} @me")
    assert f'<tspan x="534.85" fill="{MUTED_SHADE}">{FACE}</tspan><tspan x="549.9" fill="{MUTED_SHADE}"> @me</tspan></text>' in svg


def test_text_that_the_font_draws_is_not_placed():
    svg, _, _ = build_svg([[("caf\N{LATIN SMALL LETTER E WITH ACUTE} \N{BOX DRAWINGS HEAVY HORIZONTAL}", None, False)], [(FACE, None, False)]], "t")
    assert svg.count("<tspan x=") == 1


def test_wide_characters_count_for_two_columns_in_the_width_of_the_window():
    assert build_svg([[(ZHONG * 50, None, False)]], "t")[1] == build_svg([[("x" * 100, None, False)]], "t")[1]
    assert build_svg([], ZHONG * 40)[1] == build_svg([], "t" * 80)[1]


def test_title_with_a_character_that_the_font_lacks():
    svg, _, _ = build_svg([], f"{FACE} deploy - prod")
    assert (
        f'<tspan x="134.0" fill="{MUTED_SHADE}">{FACE}</tspan><tspan x="149.05" fill="{MUTED_SHADE}"> deploy - </tspan><tspan x="224.3" fill="{CYAN_SHADE}">prod</tspan>'
        in svg
    )
