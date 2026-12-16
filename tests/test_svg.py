"""Drawing of the window."""

import colorsys
import io
import re
from dataclasses import replace
from importlib.resources import files
from xml.dom import minidom

import pytest
import resvg_py
from PIL import Image, ImageChops

from pyclishot.glyphs import FONTS, ICON_FONT
from pyclishot.render import svg_to_png
from pyclishot.svg import build_svg
from pyclishot.terminal import palette_color
from pyclishot.theme import (
    ANSI,
    BASH,
    BLUE,
    BUTTONS,
    CYAN,
    DARK,
    DIM,
    DIMMED,
    FG,
    GREEN,
    KALI,
    KALI_LIGHT,
    LIGHT,
    MUTED,
    POWERSHELL,
    PURPLE,
    RED,
    THEMES,
    WHITE,
    YELLOW,
    luminance,
    on_ground,
    recolored,
)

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


def test_the_windows_of_a_picture_are_one_under_the_other_on_one_canvas_and_as_wide_as_the_widest():
    first, second = [[("short", None, False)]], [[("x" * 80, None, False)], [("more", None, False)]]
    svg, width, height = build_svg(first, "one", below=[(second, "two - of them")])
    # 80 columns give the width; the windows are 96 and 118 high, 32 apart, in a margin of 44
    assert (width, height) == (round(80 * 14 * 0.602 + 60) + 88, 44 + 96 + 32 + 118 + 44)
    assert texts(svg) == ["one", "short", "two - of them", "x" * 80, "more"]
    document = minidom.parseString(svg)
    rects = document.getElementsByTagName("rect")
    assert [rect.getAttribute("fill") for rect in rects].count("url(#bg)") == 1 and len(document.getElementsByTagName("linearGradient")) == 1
    frames = [[rect.getAttribute(name) for name in ("x", "y", "width", "height")] for rect in rects if rect.getAttribute("fill") == DARK.window]
    assert frames == [["44", "44", str(width - 88), "96"], ["44", "172", str(width - 88), "118"]]
    # each window has its glow, its three dots and its title, whose part after the dash is cyan; its lines start under its own bar
    assert svg.count(f'<g fill="none" stroke="{DARK.shadow}"') == 2 and len(document.getElementsByTagName("circle")) == 6
    assert f'<tspan fill="{CYAN_SHADE}">of them</tspan>' in svg
    assert '<text x="74" y="116" font-size="14"' in svg and '<text x="74" y="244" font-size="14"' in svg and '<text x="74" y="266" font-size="14"' in svg


def test_the_handle_is_written_on_the_first_window_of_a_picture_only():
    lines = [[("short", None, False)]]
    svg, _, _ = build_svg(lines, "one", social="@you", below=[(lines, "two"), (lines, "three")])
    assert texts(svg) == ["one", "@you", "short", "two", "short", "three", "short"]


def test_without_background_a_picture_of_two_windows_has_nothing_between_them():
    lines = [[("short", None, False)]]
    svg, width, height = build_svg(lines, "one", background=False, below=[(lines, "two")])
    assert (width, height) == (567, 96 + 32 + 96 + 1)
    assert "url(#bg)" not in svg and "<linearGradient" not in svg and "stroke-opacity" not in svg  # no canvas, no glow
    assert svg.count('<rect x="0.5" y="0.5" width="566" height="96" rx="12"') == 2 and svg.count('<rect x="0.5" y="128.5" width="566" height="96" rx="12"') == 2
    assert texts(svg) == ["one", "short", "two", "short"]


@pytest.mark.parametrize("theme", [LIGHT, KALI, KALI_LIGHT, BASH], ids=["mac-light", "kali", "kali-light", "bash"])
def test_each_window_of_a_picture_is_the_one_of_the_theme(theme):
    lines = [[("short", GREEN, False)]]
    svg, _, _ = build_svg(lines, "one", theme=theme, below=[(lines, "two")])
    assert svg.count(f'rx="12" fill="{theme.window}"/>') == 2 and svg.count(f'fill="{theme.title_bar}"/>') == 2
    assert svg.count(f'<tspan fill="{theme.shade(GREEN)}">short</tspan>') == 2
    assert svg.count("<circle") == (6 if theme.style.buttons != "flat" else 0)  # the dots or the round buttons of each bar
    # where the title of the theme is in the bar, it is in the bar of each window: at the same place from left to right
    places = re.findall(rf'<text x="([\d.]+)" y="[\d.]+" font-size="12.5" fill="{theme.shade(MUTED)}"', svg)
    assert len(places) == 2 and len(set(places)) == 1


def test_without_title_bar_each_window_of_a_picture_starts_with_its_lines():
    lines = [[("short", None, False)]]
    svg, _, height = build_svg(lines, "one", title_bar=False, below=[(lines, "two")])
    assert texts(svg) == ["short", "short"] and "<circle" not in svg
    assert height == 44 + 58 + 32 + 58 + 44  # 20 over the line, the line of 22, 16 under it


def test_titles_that_nobody_wrote_are_cut_to_the_width_that_the_lines_of_all_the_windows_give():
    narrow, wide = [[("short", None, False)]], [[("x" * 100, None, False)]]
    svg, width, _ = build_svg(narrow, "t" * 200, fit=True, below=[(wide, "u" * 200)])
    assert width == round(100 * 14 * 0.602 + 60) + 88  # no title widened the windows
    one, _, two, _ = texts(svg)
    assert one == "t" * 103 + "…" and two == "u" * 103 + "…"  # the 903 of the window, less 90 and 30 at its ends, hold 104 characters of 7.525
    alone = texts(build_svg(narrow, "t" * 200, fit=True)[0])[0]
    assert alone == "t" * 58 + "…"  # in a window that is alone, the title has the room that its 60 columns give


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


def rectangles(svg):
    """The backgrounds of the texts of a picture: for each, its left edge, its top, its width, its height and its color."""
    found = re.findall(r'<path d="M([\d.]+),([\d.]+)H([\d.]+)V([\d.]+)H([\d.]+)z" fill="(#[0-9a-f]{6})" shape-rendering="crispEdges"/>', svg)
    assert all(left == back for left, _, _, _, back, _ in found)  # a rectangle: its last side comes back under its first corner
    return [(float(left), float(top), round(float(right) - float(left), 2), float(bottom) - float(top), color) for left, top, right, bottom, _, color in found]


def test_a_background_is_a_rectangle_as_high_as_a_row_behind_its_text():
    lines = [[("plain ", None, False), (" ok ", on_ground("0", "2"), False), ("!", None, False)], [("no background", RED, False)]]
    svg, width, height = build_svg(lines, "t")
    # it starts at the seventh column, 44 + 30 + 6 x 8.428, is four columns wide, and goes from 16 over the line of the text to 6 under it
    assert rectangles(svg) == [(124.57, 100.0, 33.71, 22.0, GREEN_SHADE)]
    row = '<text x="74" y="116" font-size="14" xml:space="preserve">'
    # the text is black there, and each text of that line starts on its column: with another font, none leaves its background
    assert (
        row + '<tspan x="74.0" fill="#c9d1d9">plain </tspan><tspan x="124.57" fill="#000000"> ok </tspan><tspan x="158.28" fill="#c9d1d9">!</tspan></text>'
        in svg
    )
    assert svg.index('<path d="M124.57,100H158.28V122H124.57z"') < svg.index(row)  # behind the text: drawn before it
    # a line that has no background is drawn as it was before, and the picture has the size that it had
    assert f'<text x="74" y="138" font-size="14" xml:space="preserve"><tspan fill="{RED_SHADE}">no background</tspan></text>' in svg
    assert (width, height) == build_svg([[("plain  ok !", None, False)], [("no background", RED, False)]], "t")[1:]
    assert not rectangles(build_svg([[("plain  ok !", None, False)]], "t")[0])


def test_backgrounds_that_touch_leave_nothing_between_them():
    green, red = on_ground("0", "2"), on_ground(None, "1")
    lines = [[("a", green, False), ("b", on_ground("15", "2"), True), ("cd", red, False)], [("ef", red, False), (" ", None, False), ("g", red, False)]]
    svg = build_svg(lines, "t")[0]
    first, second, under, apart = rectangles(svg)
    # two texts on one background share a rectangle, and the next one starts where it ends: the edge is written once for each, as one number
    assert (first[0], first[2], first[4]) == (74.0, 16.86, GREEN_SHADE) and second[0] == 90.86
    assert f'<path d="M74.0,100H90.86V122H74.0z" fill="{GREEN_SHADE}"' in svg and f'<path d="M90.86,100H107.71V122H90.86z" fill="{RED_SHADE}"' in svg
    # the row under it starts where this one ends, with no line of the window between them
    assert under[1] == first[1] + first[3] == 122.0 and (under[0], under[2]) == (74.0, 16.86)
    assert apart[0] == 99.28 and len({first[3], second[3], under[3], apart[3]}) == 1  # a blank with no background parts two of them


@pytest.mark.parametrize("scale", [1, 1.5, 2, 3])
def test_the_edges_of_the_backgrounds_are_on_whole_pixels(scale):
    line = [(" " * 3, on_ground(None, str(ground)), False) for ground in (1, 2, 3, 4, 5, 6, 1, 2, 3, 4, 5, 6)]
    svg, _, _ = build_svg([line, line, line], "t", background=False)
    with Image.open(io.BytesIO(svg_to_png(svg, scale))) as png:
        rgb = png.convert("RGB")
    colors = {tuple(int(DARK.sixteen[ground][i : i + 2], 16) for i in (1, 3, 5)) for ground in range(1, 7)}
    left, right = round((0.5 + 30) * scale) + 1, round((0.5 + 30 + 36 * 8.428) * scale) - 1
    top, bottom = round((0.5 + 58 + 14 - 16) * scale) + 1, round((0.5 + 58 + 14 - 16 + 3 * 22) * scale) - 1
    inside = {rgb.getpixel((x, y)) for x in range(left, right) for y in range(top, bottom)}
    assert inside == colors  # no pixel between two rectangles, or between two rows, shows the window or a blend of two colors


# The scale, the canvas, the columns of the window, then the columns where a red background starts and where a green one follows it: with
# these, the right edge that a renderer computes for the red one, from its left edge and its width, is not the left edge of the green one
EDGES = [(5, True, 120, 1, 32), (2.5, False, 120, 1, 32), (1.5, True, 170, 2, 145), (1.25, False, 108, 2, 77)]


@pytest.mark.parametrize(("scale", "canvas", "cols", "first", "edge"), EDGES)
def test_two_backgrounds_that_touch_show_no_pixel_of_the_window_between_them(scale, canvas, cols, first, edge):
    line = [(" " * first, None, False), (" " * (edge - first), on_ground(None, "1"), False), (" " * (cols - edge), on_ground(None, "2"), False)]
    svg, _, _ = build_svg([line], "t", background=canvas)
    with Image.open(io.BytesIO(svg_to_png(svg, scale))) as png:
        rgb = png.convert("RGB")
    red, green = (tuple(int(DARK.sixteen[ground][i : i + 2], 16) for i in (1, 3, 5)) for ground in (1, 2))
    top = (44 if canvas else 0.5) + 58 + 14 - 16  # of the row: the canvas, the title bar and the space under it
    row = [rgb.getpixel((x, round((top + 11) * scale))) for x in range(rgb.width)]
    assert red in row and green in row
    assert set(row[row.index(red) : len(row) - row[::-1].index(green)]) == {red, green}


def test_reverse_video_swaps_the_text_and_its_background():
    lines = [
        [
            (" top ", on_ground(None, None, reverse=True), False),
            (" FAIL ", on_ground("1", None, reverse=True), True),
            ("x", on_ground("0", "2", reverse=True), False),
        ]
    ]
    dark, _, _ = build_svg(lines, "t")
    # the text has the color of the window on the color that it had, and a text on a background takes the place of that background
    assert [color for *_, color in rectangles(dark)] == ["#c9d1d9", RED_SHADE, "#000000"]
    assert (
        f'fill="#0d1117"> top </tspan><tspan x="116.14" fill="#0d1117" font-weight="bold"> FAIL </tspan><tspan x="166.71" fill="{GREEN_SHADE}">x</tspan>'
        in dark
    )
    light, _, _ = build_svg(lines, "t", theme=LIGHT)
    assert [color for *_, color in rectangles(light)] == ["#24292f", "#cf222e", "#000000"]
    assert 'fill="#ffffff"> top </tspan><tspan x="116.14" fill="#ffffff" font-weight="bold"> FAIL </tspan><tspan x="166.71" fill="#1a7f37">x</tspan>' in light
    assert re.sub(r"#[0-9a-f]{6}", "", light) == re.sub(r"#[0-9a-f]{6}", "", dark)  # the same shapes at the same places


def test_a_wide_character_and_one_that_the_font_lacks_keep_their_background():
    svg, _, _ = build_svg([[("日本", on_ground(None, "1"), False), ("a✨b", on_ground("0", "2"), False)]], "t")
    assert [(x, width) for x, _, width, _, _ in rectangles(svg)] == [(74.0, 33.71), (107.71, 33.71)]  # four columns each
    assert '<tspan x="107.71" fill="#000000">a</tspan><tspan x="116.14" fill="#000000">✨</tspan><tspan x="133.0" fill="#000000">b</tspan>' in svg
    # a character that is never drawn takes no column: it has no background either
    assert not rectangles(build_svg([[("a", None, False), ("\u2028", on_ground(None, "1"), False)]], "t")[0])


ALL_WINDOWS = [theme for pair in THEMES.values() for theme in pair]
WINDOW_NAMES = [f"{name}{light}" for name in THEMES for light in ("", "-light")]
SIXTEEN = [str(number) for number in range(16)]


@pytest.mark.parametrize("theme", ALL_WINDOWS, ids=WINDOW_NAMES)
def test_a_background_has_the_colors_of_a_terminal_where_black_is_black(theme):
    six = [theme.shades[color] for color in (RED, GREEN, YELLOW, BLUE, PURPLE, CYAN)]
    # the six colors keep the shade of the theme, bright or not; black, white and the two grays are the same in every theme
    assert theme.sixteen == ("#000000", *six, "#c0c0c0", "#808080", *six, "#ffffff")
    assert set(theme.shades) == {FG, MUTED, *ANSI}  # they are not shades: a shade is what a text has on the window
    assert [theme.ground(on_ground(None, ground)) for ground in SIXTEEN] == list(theme.sixteen)
    assert theme.ground(RED) is None and theme.ground(None) is None and theme.ground(DIMMED + RED) is None and theme.ground("#123456") is None


@pytest.mark.parametrize("theme", ALL_WINDOWS, ids=WINDOW_NAMES)
def test_each_text_can_be_read_on_each_background_of_a_theme(theme):
    for ground in SIXTEEN:
        for text in (None, *SIXTEEN):
            for reverse in (False, True):
                ink, behind = theme.both(on_ground(text, ground, reverse=reverse))
                true = (theme.shades[FG] if text is None else theme.sixteen[int(text)], theme.sixteen[int(ground)])[:: -1 if reverse else 1]
                assert behind == true[1] and contrast(ink, behind) >= 3, (text, ground, reverse, ink, behind)
                # the text has its color where that one can be read, and if not the one of black and white that is read best
                best = max("#000000", "#ffffff", key=lambda strong: contrast(strong, behind))
                assert ink == (true[0] if contrast(true[0], behind) >= 3 else best), (text, ground, reverse, ink, behind)
    for text in (None, *SIXTEEN):  # reverse video alone: the color of the window on the shade that the text has there
        plain = None if text is None else ANSI[int(text)]
        assert theme.both(on_ground(text, None, reverse=True)) == (theme.window, theme.shade(plain))
        assert theme.both(on_ground(text, None, reverse=True, dim=True)) == (theme.window, theme.shade(DIM if plain in (None, FG, DIM) else DIMMED + plain))


def test_on_a_background_black_is_black_and_a_text_that_is_hard_to_read_there_is_black_or_white():
    # black on green, as ls and apt write it: the black is one, though a black text on the window is a gray
    assert DARK.both(on_ground("0", "2")) == ("#000000", GREEN_SHADE) and DARK.shade(ANSI[0]) == "#6e7681"
    assert DARK.shade(on_ground("0", "2")) == "#000000" and DARK.ground(on_ground("0", "2")) == GREEN_SHADE
    # white on blue and blue on green, as ls writes them, and a text of the default color on red: none can be read as it is
    assert contrast("#c0c0c0", DARK.shades[BLUE]) < 3 and DARK.both(on_ground("7", "4")) == ("#000000", DARK.shades[BLUE])
    assert contrast(DARK.shades[BLUE], GREEN_SHADE) < 3 and DARK.both(on_ground("4", "2")) == ("#000000", GREEN_SHADE)
    assert contrast("#c9d1d9", RED_SHADE) < 3 and DARK.both(on_ground(None, "1")) == ("#000000", RED_SHADE)
    assert LIGHT.both(on_ground(None, "1")) == ("#ffffff", "#cf222e") and LIGHT.both(on_ground("15", "4")) == ("#ffffff", "#0969da")
    # a text that can be read keeps its color: yellow on black, white on bright black
    assert DARK.both(on_ground("3", "0")) == (DARK.shades[YELLOW], "#000000") and DARK.both(on_ground("15", "8")) == ("#ffffff", "#808080")


def test_the_colors_that_a_program_chose_are_drawn_as_they_are_on_a_background():
    for theme in (DARK, LIGHT):
        # a pale color is not darkened on a light window as a text on the window is, and a pair that is hard to read stays as it is
        assert theme.both(on_ground("#ffffff", "#000000")) == ("#ffffff", "#000000") and theme.both(on_ground("#333333", "#222222")) == ("#333333", "#222222")
        assert theme.both(on_ground("1", "#005f00")) == (theme.shades[RED], "#005f00") and theme.both(on_ground("#eeeeee", "7")) == ("#eeeeee", "#c0c0c0")
        assert theme.both(on_ground(None, "#eeeeee")) == (theme.shades[FG], "#eeeeee")
    assert LIGHT.shade("#ffffff") == "#777777"  # on the window


def test_a_dim_text_on_a_background_is_drawn_nearer_to_its_background():
    for theme in (DARK, LIGHT):
        for text, ground in (("0", "2"), ("15", "0"), ("#ffffff", "#005f00"), ("3", "8")):
            (ink, behind), (dim, same) = theme.both(on_ground(text, ground)), theme.both(on_ground(text, ground, dim=True))
            assert same == behind and 3 <= contrast(dim, behind) < 0.9 * contrast(ink, behind), (text, ground, ink, dim)
            assert all(min(a, b) <= c <= max(a, b) for a, b, c in zip(parts(ink), parts(behind), parts(dim), strict=True))
    assert DARK.both(on_ground("0", "2", dim=True)) == ("#1d4621", GREEN_SHADE)  # a third of the way from black to the green


def test_in_reverse_video_the_dim_color_is_behind_the_text_whatever_the_background_was():
    # the dim color is the one that the text had, and reverse video puts it behind: the text that is read is not dim
    assert DARK.both(on_ground("0", "2", reverse=True, dim=True)) == (GREEN_SHADE, "#1d4621")
    assert DARK.both(on_ground("0", "2", reverse=True)) == (GREEN_SHADE, "#000000")
    # a terminal whose window is its black: the default background and the black one are one color, and the two are drawn alike
    sixteen = ["#000000", "#cd0000", "#00cd00", "#cdcd00", "#0000ee", "#cd00cd", "#00cdcd", "#e5e5e5", *["#7f7f7f"] * 8]
    terminal = recolored(DARK, "#e5e5e5", "#000000", sixteen)
    for text in (None, "1", "7"):
        on_the_window = terminal.both(on_ground(text, None, reverse=True, dim=True))
        assert on_the_window == terminal.both(on_ground(text, "0", reverse=True, dim=True)), text
        assert on_the_window[0] == "#000000" and on_the_window[1] not in ("#000000", "#e5e5e5", *sixteen)


def test_a_pair_with_a_color_that_the_terminal_did_not_give_is_made_easy_to_read_as_in_a_theme():
    given = ["#000000", "#cd0000", "#00cd00", "#cdcd00", None, "#cd00cd", "#00cdcd", None, *["#7f7f7f"] * 8]
    # as the command line fills them in: the shade of the theme for a text on the window, and its color for a background
    colors = [color or DARK.shade(ANSI[number]) for number, color in enumerate(given)]
    grounds = [color or DARK.sixteen[number] for number, color in enumerate(given)]
    terminal = recolored(DARK, "#c9d1d9", "#0d1117", colors, grounds, lent=[4, 7])
    blue = DARK.shades[BLUE]
    # white on blue, neither given: the white of the theme cannot be read on its blue, and the terminal shows another pair there
    assert contrast("#c0c0c0", blue) < 3 and terminal.both(on_ground("7", "4")) == ("#000000", blue)
    assert terminal.both(on_ground("1", "4")) == ("#000000", blue) and contrast("#cd0000", blue) < 3  # one of the two is enough
    assert terminal.both(on_ground("4", "5")) == ("#ffffff", "#cd00cd") and contrast(blue, "#cd00cd") < 3
    assert terminal.both(on_ground("4", None, reverse=True)) == ("#0d1117", blue)  # a pair that is read stays as it is
    # the pairs that the terminal gave are drawn as they are, hard to read or not: a picture shows what that terminal shows
    assert contrast("#cd0000", "#cd00cd") < 3 and terminal.both(on_ground("1", "5")) == ("#cd0000", "#cd00cd")
    assert recolored(DARK, "#c9d1d9", "#0d1117", colors, grounds).both(on_ground("7", "4")) == ("#c0c0c0", blue)  # all of them given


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
    assert 'fill="#3e444c">git - <tspan fill="#1b7c83">log</tspan></text>' in svg
    assert '<tspan fill="#1a7f37" font-weight="bold">❯ </tspan><tspan fill="#0d1117" font-weight="bold">ls</tspan>' in svg
    assert '<tspan fill="#24292f">plain </tspan><tspan fill="#cf222e">red</tspan>' in svg
    # no text has the shade that it has in the dark theme, and only the dots of the title bar are of the same color
    dark = {*DARK.shades.values(), *DARK.canvas, DARK.border, DARK.title_bar, DARK.separator} - set(BUTTONS)
    assert not any(color in svg for color in dark) and all(svg.count(color) == 1 for color in BUTTONS)


@pytest.mark.parametrize("theme", [theme for pair in THEMES.values() for theme in pair], ids=[f"{name}{light}" for name in THEMES for light in ("", "-light")])
def test_each_color_of_a_theme_can_be_read_on_its_window(theme):
    assert set(theme.shades) == {FG, MUTED, *ANSI}  # a shade for each color that a text can have
    assert min(contrast(shade, theme.window) for shade in theme.shades.values()) > 4
    assert contrast(theme.shades[MUTED], theme.title_bar) > 4 and contrast(theme.shades[CYAN], theme.title_bar) > 4


STRONG = [name for name in THEMES if name != "solarized"]  # the themes whose text stands out from the window: Solarized is soft, and means to be


@pytest.mark.parametrize("theme", [theme for name in STRONG for theme in THEMES[name]], ids=[f"{name}{light}" for name in STRONG for light in ("", "-light")])
def test_the_title_of_a_theme_is_easy_to_read_in_its_bar_and_no_stronger_than_the_text(theme):
    title, text = (contrast(theme.shades[color], theme.title_bar) for color in (MUTED, FG))
    assert 7 < title <= text


@pytest.mark.parametrize("theme", THEMES["solarized"], ids=["solarized", "solarized-light"])
def test_the_title_of_solarized_is_as_strong_as_its_text_in_a_bar_of_the_color_of_the_window(theme):
    title, text = (contrast(theme.shades[color], theme.title_bar) for color in (MUTED, FG))
    # no text of Solarized is easy to read as the titles of the other themes are: its title has the most that the scheme gives a text
    assert 4.5 < title == text < 7 and theme.shades[MUTED] == theme.shades[FG]
    assert theme.title_bar == theme.window != theme.separator  # a bar of another tone would take from that contrast; a line still shows where it ends
    assert contrast(theme.shades[WHITE], theme.window) > 12  # the command, which pyclishot writes in the strongest color, is easy to read


def test_a_dim_text_that_has_a_color_is_drawn_in_that_color_a_third_of_the_way_to_the_window():
    lines = [[("cyan", CYAN, False), ("time", DIMMED + CYAN, False), ("path", DIM, False), ("bold", DIMMED + WHITE, True), ("own", DIMMED + "#d7afff", False)]]
    dark, _, _ = build_svg(lines, "t")
    spans = '<tspan fill="#39c5cf">cyan</tspan><tspan fill="#2a8992">time</tspan><tspan fill="#6e7681">path</tspan>'
    assert spans + '<tspan fill="#9ea4aa" font-weight="bold">bold</tspan><tspan fill="#947ab2">own</tspan>' in dark
    assert [round((2 * int("39c5cf"[i : i + 2], 16) + int(DARK.window[1:][i : i + 2], 16)) / 3) for i in (0, 2, 4)] == [0x2A, 0x89, 0x92]
    # on white a third of the way would be too pale: the color stops where it can still be read. A color that a program chose is darkened first
    light, _, _ = build_svg(lines, "t", theme=LIGHT)
    spans = '<tspan fill="#1b7c83">cyan</tspan><tspan fill="#59a0a5">time</tspan><tspan fill="#6e7781">path</tspan>'
    assert spans + '<tspan fill="#5e6064" font-weight="bold">bold</tspan><tspan fill="#b973ff">own</tspan>' in light
    # a color that is already hard to read on the window is not made dimmer
    assert DARK.shade(DIMMED + "#333333") == "#333333" and LIGHT.shade(DIMMED + "#eeeeee") != LIGHT.shade("#eeeeee") == "#777777"


@pytest.mark.parametrize("theme", [theme for pair in THEMES.values() for theme in pair], ids=[f"{name}{light}" for name in THEMES for light in ("", "-light")])
def test_a_dim_color_of_a_theme_is_nearer_to_the_window_than_the_color_and_can_still_be_read(theme):
    for color in set(ANSI) - {FG, DIM}:
        shade, dim = theme.shade(color), theme.shade(DIMMED + color)
        third = "#{:02x}{:02x}{:02x}".format(*(round(255 * (2 * a + b) / 3) for a, b in zip(parts(shade), parts(theme.window), strict=True)))
        assert 3 <= contrast(dim, theme.window) < 0.9 * contrast(shade, theme.window), (color, shade, dim)
        # a third of the way to the window, or as far as the text can be read
        assert dim == third if contrast(third, theme.window) >= 3 else contrast(dim, theme.window) < 3.05, (color, shade, dim, third)
        assert all(min(a, b) <= c <= max(a, b) for a, b, c in zip(parts(shade), parts(theme.window), parts(dim), strict=True))


def test_each_theme_has_a_dark_window_and_a_light_one_that_differ_by_their_colors_only():
    assert list(THEMES) == ["mac", "mac-brown", "dracula", "solarized", "kali", "exegol", "powershell", "bash"] and THEMES["mac"] == (DARK, LIGHT)
    for name, (dark, light) in THEMES.items():
        assert name == "solarized" or contrast("#ffffff", light.window) < 1.05  # a light window is white, or nearly: the cream of Solarized is the least white
        assert luminance(*parts(dark.window)) < 0.05 and luminance(*parts(light.window)) > 0.9
        assert dark.style is light.style  # the same title bar and the same prompt
        assert dark.brightest == 1 and 4.4 < (luminance(*parts(light.window)) + 0.05) / (light.brightest + 0.05) < 4.6


DRACULA = ("#f8f8f2", "#282a36", ["#21222c", "#ff5555", "#50fa7b", "#f1fa8c", "#bd93f9", "#ff79c6", "#8be9fd", "#f8f8f2", "#6272a4", "#ff6e6e", "#69ff94", "#ffffa5", "#d6acff", "#ff92df", "#a4ffff", "#ffffff"])  # fmt: skip
PAPER = ("#586e75", "#fdf6e3", ["#073642", "#dc322f", "#859900", "#b58900", "#268bd2", "#d33682", "#2aa198", "#eee8d5", "#002b36", "#cb4b16", "#586e75", "#657b83", "#839496", "#6c71c4", "#93a1a1", "#fdf6e3"])  # fmt: skip


@pytest.mark.parametrize(("foreground", "background", "palette"), [DRACULA, PAPER], ids=["dark", "light"])
@pytest.mark.parametrize("name", list(THEMES))
def test_a_theme_takes_the_colors_of_a_terminal_and_keeps_its_title_bar_and_its_prompt(name, foreground, background, palette):
    light = luminance(*(int(background[i : i + 2], 16) / 255 for i in (1, 3, 5))) > 0.5
    base = THEMES[name][light]
    theme = recolored(base, foreground, background, palette)
    assert (theme.window, theme.shade(None), theme.palette) == (background, foreground, tuple(palette))
    assert (theme.style, theme.buttons) == (base.style, base.buttons)
    # what pyclishot writes in a color has the one of the terminal: the green of a prompt, the cyan of a highlight
    assert [theme.shade(color) for color in (RED, GREEN, YELLOW, BLUE, PURPLE, CYAN)] == palette[1:7]
    # a color that a program chose is drawn as it is, a pale one on a light window too: the picture shows what the terminal shows
    assert [theme.shade(color) for color in ("#ffffaa", "#000001", palette[15])] == ["#ffffaa", "#000001", palette[15]]
    assert theme.shade(DIMMED + palette[1]) not in (palette[1], background)
    # what a terminal has no color for can be told from the window, and what is written there can be read
    assert theme.canvas[0] != background and theme.canvas[1] != background and theme.shadow == palette[4]
    assert contrast(theme.border, background) > 1.2
    # a bar of the color of the window stays one, and so does the line under it: mac-brown has no line there, Solarized has one
    assert (theme.title_bar == background) == (base.title_bar == base.window) and (theme.separator == background) == (base.separator == base.window)
    strongest, text, title, dim = (contrast(theme.shade(color), background) for color in (WHITE, FG, MUTED, DIM))
    assert strongest >= text >= title > dim >= 3
    # the title is a little grayer than the text where it is still easy to read in its bar, and has the color of the text if not
    in_the_bar = contrast(theme.shade(MUTED), theme.title_bar)
    assert (in_the_bar > 7 and title < text) if foreground == DRACULA[0] else theme.shade(MUTED) == foreground
    # the window is drawn with these colors
    svg, _, _ = build_svg([[("text", None, False), ("red", palette[9], True)]], "title", theme=theme)
    assert (
        f'rx="12" fill="{background}"/>' in svg and f'<tspan fill="{foreground}">text</tspan><tspan fill="{palette[9]}" font-weight="bold">red</tspan>' in svg
    )
    assert f'<stop offset="0" stop-color="{theme.canvas[0]}"/>' in svg


@pytest.mark.parametrize(("foreground", "background", "palette"), [DRACULA, PAPER], ids=["dark", "light"])
def test_with_the_colors_of_a_terminal_a_text_on_a_background_has_these_colors_as_they_are(foreground, background, palette):
    theme = recolored(THEMES["mac"][foreground == PAPER[0]], foreground, background, palette)
    assert theme.sixteen == tuple(palette)
    for text, ground in (("0", "2"), ("7", "4"), ("4", "2"), ("1", "1"), ("15", "0")):  # one that is hard to read there too
        assert theme.both(on_ground(text, ground)) == (palette[int(text)], palette[int(ground)])
        assert theme.both(on_ground(text, ground, reverse=True)) == (palette[int(ground)], palette[int(text)])
    assert theme.both(on_ground(None, "1")) == (foreground, palette[1])
    # in reverse video alone, the window on the color of the text: a bright color and black are the ones of the terminal there too
    assert theme.both(on_ground(None, None, reverse=True)) == (background, foreground)
    assert [theme.both(on_ground(text, None, reverse=True)) for text in ("1", "9", "0")] == [(background, palette[n]) for n in (1, 9, 0)]
    # a color that the terminal did not give is given apart for a background: the shade of a theme is made for a text on the window
    grounds = ["#000000", *palette[1:]]
    other = recolored(THEMES["mac"][foreground == PAPER[0]], foreground, background, ["#6e7681", *palette[1:]], grounds)
    assert other.shade("#6e7681") == "#6e7681" and other.palette[0] == "#6e7681" and other.both(on_ground("0", "2")) == ("#000000", palette[2])


# What the specification of each scheme gives a terminal, for its dark window then its light one: the color of the text, the one of the
# window, then its red, green, yellow, blue, magenta and cyan. The text of Solarized is the tone that it gives to what stands out.
SOLARIZED_COLORS = ["#dc322f", "#859900", "#b58900", "#268bd2", "#d33682", "#2aa198"]
SCHEMES = {
    "dracula": (
        ("#f8f8f2", "#282a36", ["#ff5555", "#50fa7b", "#f1fa8c", "#bd93f9", "#ff79c6", "#8be9fd"]),
        ("#1f1f1f", "#fffbeb", ["#cb3a2a", "#14710a", "#846e15", "#644ac9", "#a3144d", "#036a96"]),
    ),
    "solarized": (("#93a1a1", "#002b36", SOLARIZED_COLORS), ("#586e75", "#fdf6e3", SOLARIZED_COLORS)),
}


def same_hue(color, other):
    turn = abs(colorsys.rgb_to_hls(*parts(color))[0] - colorsys.rgb_to_hls(*parts(other))[0])
    return min(turn, 1 - turn) < 0.01


@pytest.mark.parametrize("light", [False, True], ids=["dark", "light"])
@pytest.mark.parametrize("name", list(SCHEMES))
def test_dracula_and_solarized_draw_the_window_of_a_mac_in_the_colors_of_the_scheme(name, light):
    theme, mac = THEMES[name][light], THEMES["mac"][light]
    text, window, colors = SCHEMES[name][light]
    assert (theme.shade(None), theme.window) == (text, window)
    # the same window with the same text at the same places, after the same prompt: the two pictures differ by their colors only
    lines = [[("❯ ", GREEN, True), ("ls", WHITE, True)], [("plain ", None, False), ("red", RED, False), ("time", DIM, False)]]
    svg, default = build_svg(lines, "git - log", theme=theme)[0], build_svg(lines, "git - log", theme=mac)[0]
    assert theme.style == mac.style and svg != default and re.sub(r"#[0-9a-f]{6}", "#", svg) == re.sub(r"#[0-9a-f]{6}", "#", default)
    assert f'rx="12" fill="{window}"/>' in svg and f'<tspan fill="{text}">plain </tspan>' in svg
    # a color of the scheme is drawn as it is. One that is hard to read on the window keeps its hue and is brought to where it can be read:
    # none of Dracula is, and those of Solarized stop at a contrast of 4, the least that a theme asks of a color
    changed = []
    for color, own in zip((RED, GREEN, YELLOW, BLUE, PURPLE, CYAN), colors, strict=True):
        shade = theme.shade(color)
        if contrast(own, window) > 4:
            assert shade == own, (color, shade, own)
        else:
            assert same_hue(shade, own) and 4 < contrast(shade, window) < 4.1, (color, shade, own, contrast(shade, window))
            changed.append(color)
    assert changed == {"dracula": [[], []], "solarized": [[RED, PURPLE], [GREEN, YELLOW, BLUE, CYAN]]}[name][light]
    # the three dots have the red, the yellow and the green of the scheme: on the cream of Alucard, its bright ones
    dots = {"dracula": [("#ff5555", "#f1fa8c", "#50fa7b"), ("#d74c3d", "#9e841a", "#198d0c")], "solarized": [("#dc322f", "#b58900", "#859900")] * 2}[name][
        light
    ]
    assert theme.buttons == dots and all(f'<circle cx="{x}" cy="61.0" r="6" fill="{color}"/>' in svg for x, color in zip((66, 86, 106), dots, strict=True))


def test_a_dim_text_has_the_tone_that_dracula_and_solarized_give_to_what_matters_less_where_it_can_be_read():
    dracula, alucard = THEMES["dracula"]
    # the comments of Dracula are too dark for a text on its window: the color keeps its hue and gets a contrast of 4.5, as the dim text of kali and of powershell
    assert dracula.shade(DIM) != "#6272a4" and same_hue(dracula.shade(DIM), "#6272a4") and 4.45 < contrast(dracula.shade(DIM), dracula.window) < 4.55
    assert contrast("#6272a4", dracula.window) < 3.1 and alucard.shade(DIM) == "#6c664b"  # the comments of Alucard can be read as they are
    # those of Solarized cannot be read on either window. On the dark one their tone keeps its hue and is brought to a contrast of 4, as the
    # colors of the theme are. On the light one that would be its body text within a hair: a dim text has that tone, the nearest to the text
    dark, light = THEMES["solarized"]
    assert contrast("#586e75", dark.window) < 3 and contrast("#93a1a1", light.window) < 3
    assert dark.shade(DIM) != "#586e75" and same_hue(dark.shade(DIM), "#586e75") and 4 < contrast(dark.shade(DIM), dark.window) < 4.1
    assert light.shade(DIM) == "#657b83" and 4 < contrast(light.shade(DIM), light.window) < 4.2
    # a dim text is fainter than the text, and can be told from it: least of all on the light window of Solarized
    apart = [contrast(theme.shade(DIM), theme.shade(None)) for theme in (dracula, alucard, dark, light)]
    assert all(now > least for now, least in zip(apart, (2.5, 2.5, 1.35, 1.2), strict=True)), apart
    for theme in (dracula, alucard, dark, light):
        assert 4 < contrast(theme.shade(DIM), theme.window) < contrast(theme.shade(None), theme.window)


def test_the_brown_theme_draws_the_window_of_a_mac_in_other_colors():
    lines = [[("$ ", GREEN, True), ("ls", None, True)], [("plain ", None, False), ("red", RED, False)]]
    for mac, theme in zip(THEMES["mac"], THEMES["mac-brown"], strict=True):
        svg, default = build_svg(lines, "git - log", theme=theme)[0], build_svg(lines, "git - log", theme=mac)[0]
        # the same window with the same text at the same places: the two pictures differ by their colors only
        assert svg != default and re.sub(r"#[0-9a-f]{6}", "#", svg) == re.sub(r"#[0-9a-f]{6}", "#", default)
        # the three dots of a Mac at the left end of the title bar, in colors of its own, and the title after them
        assert theme.buttons == ("#ff5f57", "#febc2e", "#28c840") != BUTTONS
        assert all(f'<circle cx="{x}" cy="61.0" r="6" fill="{color}"/>' in svg for x, color in zip((66, 86, 106), theme.buttons, strict=True))
        assert f'<text x="134" y="65.5" font-size="12.5" fill="{theme.shade(FG)}">git - <tspan fill="{theme.shade(CYAN)}">log</tspan></text>' in svg
        assert theme.shade(MUTED) == theme.shade(FG) and mac.shade(MUTED) != mac.shade(FG)  # the title is as strong as the text, not grayer
        # the title bar has the color of the window, and no line shows under it
        assert theme.title_bar == theme.separator == theme.window != mac.window
        assert f'<tspan fill="{theme.shade(GREEN)}" font-weight="bold">$ </tspan><tspan fill="{theme.shade(FG)}" font-weight="bold">ls</tspan>' in svg


def test_exegol_draws_the_window_of_a_mac_with_the_violet_of_exegol_around_it():
    lines = [[("# ", BLUE, True), ("ls", GREEN, False)], [("plain ", None, False), ("red", RED, False)]]
    for mac, theme in zip(THEMES["mac"], THEMES["exegol"], strict=True):
        svg, default = build_svg(lines, "git - log", theme=theme)[0], build_svg(lines, "git - log", theme=mac)[0]
        # the same window in the same colors: only the canvas behind it and the glow around it are others
        assert replace(theme, canvas=mac.canvas, shadow=mac.shadow, style=mac.style) == mac and theme.canvas != mac.canvas and theme.shadow != mac.shadow
        differ = [ours for ours, theirs in zip(svg.split("\n"), default.split("\n"), strict=True) if ours != theirs]
        assert len(differ) == 2 and f'stop-color="{theme.canvas[0]}"' in differ[0] and f'stroke="{theme.shadow}"' in differ[1]
        # the glow is violet, and so is the canvas where it is the least like the window: nearly black behind the dark one, nearly white behind the light one
        assert all(0.7 < colorsys.rgb_to_hls(*parts(color))[0] < 0.75 for color in (theme.shadow, theme.canvas[1]))
        assert contrast(theme.canvas[0], theme.window) < 1.1 and contrast(theme.canvas[1], theme.window) < 1.25


def numbers(element):
    return [float(number) for number in re.findall(r"-?\d+(?:\.\d+)?", element)]


def test_the_title_bar_of_another_terminal_has_its_buttons_at_the_right_end():
    lines = [[("short", None, False)]]
    mac, width, height = build_svg(lines, "a title")
    for theme in (KALI, POWERSHELL, BASH):
        svg, same_width, same_height = build_svg(lines, "a title", theme=theme)
        assert (same_width, same_height) == (width, height) == (654, 184)  # the same window
        assert not any(f'cx="{x}"' in svg for x in (66, 86, 106)) and all(f'cx="{x}"' in mac for x in (66, 86, 106))  # no dot at the left end
        assert texts(svg) == ["a title", "short"]
    # thin shapes in the color of the title: a dash, a square and a cross that ends 30 before the right edge of the window, in the middle of the bar
    for theme, gap in ((KALI, 28), (POWERSHELL, 44)):
        svg, _, _ = build_svg(lines, "a title", theme=theme)
        dash, square, cross = svg[svg.index(f'<g fill="none" stroke="{theme.shade(MUTED)}" stroke-width="1.1"') :].split("\n")[1:4]
        assert cross == '<path d="M580,56.0l10,10M590,56.0l-10,10"/>'
        assert square == f'<rect x="{580 - gap}" y="56.0" width="10" height="10"/>' and dash == f'<path d="M{580 - 2 * gap},61.0h10"/>'
        assert "<circle" not in svg[svg.index("<path") :]
    # round buttons of 18, 26 apart: two gray ones, and close in orange with a white cross
    svg, _, _ = build_svg(lines, "a title", theme=BASH)
    assert [f'<circle cx="{x}" cy="61.0" r="9" fill="{color}"/>' in svg for x, color in zip((536, 562, 588), BASH.buttons, strict=True)] == [True] * 3
    assert BASH.buttons == ("#4b4b4b", "#4b4b4b", "#e95420") and '<path d="M585,58.0l6,6M591,58.0l-6,6" stroke="#ffffff"/>' in svg
    # without title bar, no button either
    assert build_svg(lines, "a title", theme=BASH, title_bar=False)[0].count("<circle") == 0
    assert "<path" not in build_svg(lines, "a title", theme=KALI, title_bar=False)[0]
    # with no background, the buttons move with the window
    alone, _, _ = build_svg(lines, "a title", theme=KALI, background=False)
    assert '<path d="M536.5,12.5l10,10M546.5,12.5l-10,10"/>' in alone


def test_the_title_is_at_the_left_end_of_the_bar_or_in_its_middle_as_in_the_terminal_of_the_theme():
    lines = [[("short", None, False)]]
    title = '<text x="{}" y="65.5" font-size="12.5" fill="{}"{}>{}</text>'
    assert title.format(134, DARK.shade(MUTED), "", "a title") in build_svg(lines, "a title")[0]  # after the dots
    assert title.format(74, POWERSHELL.shade(MUTED), "", "a title") in build_svg(lines, "a title", theme=POWERSHELL)[0]  # where the lines start
    # in the middle of the window, which is 566 wide from 44: 7 characters of 7.525 start 26.34 before 327
    assert title.format(300.66, KALI.shade(MUTED), "", "a title") in build_svg(lines, "a title", theme=KALI)[0]
    assert title.format(300.66, BASH.shade(MUTED), ' font-weight="bold"', "a title") in build_svg(lines, "a title", theme=BASH)[0]
    # the part after the dash is cyan there too, and a light window has the same title at the same place
    cyan = f'git - <tspan fill="{KALI.shade(CYAN)}">log</tspan>'
    assert title.format(293.14, KALI.shade(MUTED), "", cyan) in build_svg(lines, "git - log", theme=KALI)[0]
    assert title.format(300.66, KALI_LIGHT.shade(MUTED), "", "a title") in build_svg(lines, "a title", theme=KALI_LIGHT)[0]


@pytest.mark.parametrize(("theme", "kept", "room"), [(KALI, 102, 24), (POWERSHELL, 134, 41), (BASH, 98, 25)])
def test_the_title_and_the_handle_leave_the_buttons_alone(theme, kept, room):
    def place(svg, text):
        """Where the text that ends with `text` starts."""
        return next(numbers(line)[0] for line in svg.split("\n") if line.endswith(f"{text}</text>"))

    lines = [[("short", None, False)]]
    # the handle ends before what the right end keeps: 30, the room of the three buttons, and 16 before the first one (15 before a round one)
    svg, width, _ = build_svg(lines, "a title", social=HANDLE, theme=theme)
    assert width == 654 and place(svg, HANDLE) + 9 * 7.525 == pytest.approx(44 + 566 - kept, abs=0.01)
    assert texts(svg)[:2] == ["a title", HANDLE] and place(svg, "a title") == (74 if theme is POWERSHELL else 300.66)  # the title does not move
    # a long title widens the window: it ends 3 columns before the handle, and one in the middle stays in the middle
    long = "t" * 80
    wide, wider, _ = build_svg(lines, long, social=HANDLE, theme=theme)
    assert wider > width and place(wide, long) + 83 * 7.525 == pytest.approx(place(wide, HANDLE), abs=0.6)
    assert place(wide, HANDLE) + 9 * 7.525 == pytest.approx(wider - 44 - kept, abs=0.01)
    assert place(wide, long) == (74 if theme is POWERSHELL else pytest.approx(wider / 2 - 40 * 7.525, abs=0.01))
    # a title that nobody wrote is cut instead: the window keeps its width, and the title has the room that the handle leaves
    cut, same, _ = build_svg(lines, "c" * 200, fit=True, social=HANDLE, theme=theme)
    assert same == width and texts(cut)[:2] == ["c" * (room - 1) + "…", HANDLE]
    assert place(cut, "c…") + (room + 3) * 7.525 <= place(cut, HANDLE) + 0.01


def test_the_sign_of_the_kali_prompt_is_drawn_as_a_shape_that_needs_no_font():
    lines = [[("┌──(", GREEN, False), ("kali㉿kali", BLUE, True), (")", GREEN, False)], [("a㉿", None, False)]]
    svg, _, _ = build_svg(lines, "t", theme=KALI)
    assert "㉿" not in svg and texts(svg)[1:] == ["┌──(kali  kali)", "K", "a  ", "K"]  # two blanks keep its two columns in the text
    blue, white = KALI.shade(BLUE), KALI.shade(FG)
    # a K in a circle, in the color of the text around it: in the middle of the columns 8 and 9 of the first line, 1 and 2 of the second one
    assert f'<circle cx="149.85" cy="111" r="6.1" fill="none" stroke="{blue}" stroke-width="1.5"/>' in svg
    assert f'<text x="149.85" y="114" font-size="8.5" font-weight="bold" text-anchor="middle" fill="{blue}">K</text>' in svg
    assert f'<circle cx="90.86" cy="133" r="6.1" fill="none" stroke="{white}" stroke-width="1.1"/>' in svg
    # the line is as wide as with the character, and a line that has no sign is drawn as before
    assert build_svg([[("x" * 70 + "㉿", None, False)]], "t")[1] == build_svg([[("x" * 72, None, False)]], "t")[1]
    assert "<circle" not in build_svg([[("kali@kali", BLUE, True)]], "t", theme=KALI)[0]


def pixels(svg, scale):
    with Image.open(io.BytesIO(svg_to_png(svg, scale))) as png:
        return png.convert("RGB")


def rgb(color):
    return tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))


def test_the_arrow_that_ends_a_block_of_a_prompt_is_a_shape_as_high_as_the_row_in_the_color_of_the_block():
    line = [(" dir ", on_ground("0", "4"), False), ("\ue0b0", BLUE, False), (" ls", None, False)]
    svg, width, _ = build_svg([line], "t")
    blue = DARK.shade(BLUE)
    # the block has five columns from 74, and its row goes from 100 to 122: the arrow starts half a unit inside the block, and its
    # point is at the end of the sixth column, in the middle of the row
    assert rectangles(svg) == [(74.0, 100.0, 42.14, 22.0, blue)]
    assert f'<path d="M115.64,100L124.57,111.0L115.64,122z" fill="{blue}"/>' in svg
    # no font is asked for the arrow: a blank keeps its column in the text, and the window is as wide as with any character there
    assert "\ue0b0" not in svg and texts(svg)[-1] == " dir   ls"
    assert width == build_svg([[(" dir x ls", None, False)]], "t")[1]
    # the one that points to the left starts a block: it is flat at its right, half a unit inside what follows it
    left = build_svg([[("\ue0b2", BLUE, False), (" dir ", on_ground("0", "4"), False)]], "t")[0]
    assert f'<path d="M82.93,100L74.0,111.0L82.93,122z" fill="{blue}"/>' in left
    assert "<path" not in build_svg([[(" dir > ls", BLUE, False)]], "t", title_bar=False)[0]  # a line that has none is drawn as before


def test_a_joint_whose_color_is_a_shade_on_the_window_has_the_background_of_the_block_that_it_touches():
    def filled(*line):
        return re.findall(r'z" fill="(#[0-9a-f]{6})"/>', build_svg([list(line)], "t", title_bar=False)[0])

    ok = " ok "
    gray = DARK.shade(DIM)
    # black is a gray on the window, where a black text would not be read: the arrow that starts a black block is black, as the block is
    assert filled(("\ue0b2", DIM, False), (ok, on_ground("2", "0"), False)) == ["#000000"] and gray != "#000000"
    assert filled((ok, on_ground("0", "15"), False), ("\ue0b0", WHITE, False)) == ["#ffffff"] != [DARK.shade(WHITE)]
    assert filled((ok, on_ground(None, "8"), False), ("\ue0b4", DIM, False)) == ["#808080"]
    assert filled(("\ue0b6", FG, False), (ok, on_ground("0", "7"), False)) == ["#c0c0c0"]
    assert filled((ok, on_ground("0", "2", reverse=True), False), ("\ue0b0", DIM, False)) == ["#000000"]  # in reverse video, black is behind
    # the block is on the flat side of the joint: what is on its other side does not give its background
    assert filled((ok, on_ground(None, "0"), False), ("\ue0b2", DIM, False)) == [gray]
    assert filled(("\ue0b0", DIM, False), (ok, on_ground(None, "0"), False)) == [gray]
    # a joint of another color than its block keeps its own, and so does one that touches no block
    assert filled((ok, on_ground(None, "4"), False), ("\ue0b0", RED, False)) == [RED_SHADE]
    assert filled((ok, on_ground(None, "0"), False), ("\ue0b0", None, False)) == ["#c9d1d9"]
    assert filled((ok, on_ground(None, "#000000"), False), ("\ue0b0", DIM, False)) == [gray]
    assert filled(("\ue0b0", DIM, False)) == filled((ok, None, False), ("\ue0b0", DIM, False)) == [gray]
    # a terminal that gave its colors but one: a text of that one has the shade of the theme, and a block the color that the theme has there
    given = ["#000000", "#cd0000", "#00cd00", "#cdcd00", "#0000ee", "#cd00cd", "#00cdcd", "#e5e5e5", None, *["#ff0000"] * 7]
    colors = [color or DARK.shade(ANSI[number]) for number, color in enumerate(given)]
    terminal = recolored(DARK, "#c9d1d9", "#0d1117", colors, [color or DARK.sixteen[number] for number, color in enumerate(given)], lent=[8])
    assert colors[8] == gray and terminal.solid(colors[8], on_ground(None, "8")) == "#808080"
    assert terminal.solid(colors[1], on_ground(None, "8")) == terminal.solid(colors[1], on_ground(None, "1")) == "#cd0000"


def test_an_arrow_after_the_sign_of_kali_is_two_columns_further_as_after_two_letters():
    def arrows(text):
        return re.findall(r'<path d="(M[\d.]+,100L[\d.]+,111.0L[\d.]+,122z)"', build_svg([[(text, BLUE, False)]], "t")[0])

    # the sign of Kali is as wide as two letters, and it is a shape too: the text of the line has two blanks for it
    assert arrows("㉿\ue0b0") == arrows("ab\ue0b0") == ["M90.36,100L99.28,111.0L90.36,122z"]
    assert arrows("a\ue0b0") == ["M81.93,100L90.86,111.0L81.93,122z"]


@pytest.mark.parametrize("scale", [1, 1.5, 2, 3])
def test_an_arrow_goes_on_with_its_block_and_no_pixel_between_them_shows_another_color(scale):
    blue, yellow = DARK.sixteen[4], DARK.sixteen[3]
    line = [(" " * 5, on_ground("0", "4"), False), ("\ue0b0", on_ground("4", "3"), False), (" " * 5, on_ground("0", "3"), False), ("\ue0b0", YELLOW, False)]
    drawn = pixels(build_svg([line], "t", background=False)[0], scale)
    # with no background the lines start at 30.5, and the row of the first one goes from 56.5 to 78.5: along its middle, the blue
    # block and its arrow, up to the point, then the yellow block and its arrow, then the window

    def along(first, last):
        return {drawn.getpixel((x, round(67.5 * scale))) for x in range(round((30.5 + first * 8.428) * scale) + 1, round((30.5 + last * 8.428) * scale))}

    assert along(0, 5.7) == {rgb(blue)} and along(6.1, 11.7) == {rgb(yellow)} and along(12.1, 14) == {rgb(DARK.window)}
    # over and under the point of the first arrow, its column has the background of the next block
    for y in (57.5, 77.5):
        assert drawn.getpixel((round((30.5 + 5.8 * 8.428) * scale), round(y * scale))) == rgb(yellow)


def test_a_joint_keeps_the_color_of_its_block_where_a_text_would_be_made_easier_to_read():
    joint = on_ground("4", "5")  # blue on purple: a text of that blue is hard to read there
    svg = build_svg([[("\ue0b0", joint, False), ("x", joint, False)]], "t")[0]
    assert f'L82.43,111.0L73.5,122z" fill="{DARK.sixteen[4]}"/>' in svg and '<tspan x="82.43" fill="#000000">x</tspan>' in svg
    assert DARK.solid(joint) == DARK.sixteen[4] and DARK.shade(joint) == "#000000"
    assert DARK.solid(on_ground("4", "5", reverse=True)) == DARK.sixteen[5]  # in reverse video the shape has the other color
    # where a text is drawn as it is, the shape has the color of the text: with no background of its own, or with the colors of a terminal
    assert [DARK.solid(color) for color in (BLUE, None, "#123456")] == [DARK.shade(color) for color in (BLUE, None, "#123456")]
    terminal = recolored(DARK, *DRACULA)
    assert terminal.solid(joint) == terminal.shade(joint) == DRACULA[2][4]


JOINTS = {"\ue0b0": "right", "\ue0b1": "right", "\ue0b4": "right", "\ue0b2": "left", "\ue0b3": "left", "\ue0b6": "left", "\ue0a0": None}


@pytest.mark.parametrize("sign", JOINTS)
def test_each_sign_of_a_prompt_made_of_blocks_is_a_shape_in_its_column(sign):
    scale = 4
    svg = build_svg([[("a" + sign + "b", GREEN, False)]], "t", background=False)[0]
    assert sign not in svg and texts(svg)[-1] == "a b"
    left, top, right, bottom = ImageChops.difference(
        pixels(svg, scale), pixels(build_svg([[("a b", GREEN, False)]], "t", background=False)[0], scale)
    ).getbbox()
    # the second column goes from 38.93 to 47.36 and the row from 56.5 to 78.5: a joint may go half a unit over the column next to it
    assert 38.93 - 0.75 <= left / scale and right / scale <= 47.36 + 0.75 and 56.5 - 0.25 <= top / scale and bottom / scale <= 78.5 + 0.25
    if JOINTS[sign]:  # as high as the row, and wider on the side of the block that it ends
        assert (bottom - top) / scale >= 21.5
        shape = ImageChops.difference(pixels(svg, scale), pixels(build_svg([[("a b", GREEN, False)]], "t", background=False)[0], scale)).convert("L")
        middle = round(43.14 * scale)
        halves = [sum(1 for x in span for y in range(top, bottom) if shape.getpixel((x, y))) for span in (range(left, middle), range(middle, right))]
        assert (halves[0] > halves[1]) == (JOINTS[sign] == "right") and min(halves) > 0


def test_an_icon_of_a_prompt_names_the_font_that_draws_it():
    line = [("\uf418 main ", None, False), ("\U000f0001", RED, True), (" 日本 é ✔", None, False)]
    svg = build_svg([line], "t")[0]
    # the characters that Unicode leaves to each font: a font of icons has them, and another font may have another sign there
    assert '<tspan x="74.0" fill="#c9d1d9" font-family="Symbols Nerd Font">\uf418</tspan>' in svg
    assert f'<tspan x="133.0" fill="{RED_SHADE}" font-weight="bold" font-family="Symbols Nerd Font">\U000f0001</tspan>' in svg
    assert svg.count("font-family=") == 3  # these two and the one of the document: no other character names a font
    assert texts(svg)[-1] == "\uf418 main \U000f0001 日本 é ✔"
    title = build_svg([[("x", None, False)]], "\uf418 main")[0]
    assert '<tspan x="134.0" fill="#aab2bc" font-family="Symbols Nerd Font">\uf418</tspan>' in title  # in a title too


@pytest.mark.parametrize("icon", ["\uf418", "\ue606"])  # a branch, where a font of the system may have a letter, and a sign that no such font has
def test_an_icon_of_a_prompt_is_drawn_with_the_font_that_comes_with_pyclishot(icon):
    svg = build_svg([[(icon, None, False)]], "t", background=False)[0]
    fonts = [str(files("pyclishot") / "fonts" / name) for name in (*FONTS, ICON_FONT)]
    with Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=2, font_files=fonts, skip_system_fonts=True)))) as png:
        alone = png.convert("RGB")  # what these fonts draw when the machine has none
    assert ImageChops.difference(pixels(svg, 2), alone).getbbox() is None  # the fonts of the machine change nothing
    assert ImageChops.difference(alone, pixels(build_svg([[(" ", None, False)]], "t", background=False)[0], 2)).getbbox()  # and the icon is there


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
