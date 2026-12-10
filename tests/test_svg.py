"""Drawing of the window."""

import colorsys
import re
from dataclasses import replace
from xml.dom import minidom

import pytest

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
