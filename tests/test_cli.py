"""The command line, end to end."""

import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import UTC, datetime
from html import unescape
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageStat

from pyclishot import __version__, cli, prompt
from pyclishot.cli import main
from pyclishot.colors import QUESTIONS, Colors
from pyclishot.theme import ANSI, BLUE, BUTTONS, CYAN, DARK, DIM, GREEN, KALI, LIGHT, MUTED, PURPLE, RED, THEMES, WHITE, YELLOW, recolored

# What programs write on a background: black on green then a text of the default color, blanks on red, and a line in reverse video.
BACKGROUNDS = "\x1b[30;42m PASS \x1b[0m 12 tests\n\x1b[41m      \x1b[0m\n\x1b[7m top  \x1b[0m\n"

EXAMPLES = Path(__file__).parent.parent / "examples"
GIT_OUTPUT = f"@{EXAMPLES / 'git/git.ansi'}"
GIT = ["git log --oneline --graph -8", GIT_OUTPUT]
DOCKER = [
    "-t", "docker - ghcr.io/pennyw0rth/netexec:latest", "--highlight", "ghcr.io/pennyw0rth/netexec",
    "docker pull ghcr.io/pennyw0rth/netexec", f"@{EXAMPLES / 'docker/pull.txt'}",
    "docker run --rm -it -v nxc:/root/.nxc ghcr.io/pennyw0rth/netexec", f"@{EXAMPLES / 'docker/run.ansi'}",
]  # fmt: skip
PYTEST = ["--cols", "110", "--head", "6", "--tail", "3", "pytest --no-header -v tests/test_svg.py", f"@{EXAMPLES / 'pytest/pytest.ansi'}"]
UNICODE = ["-t", "Unicode support - emoji, accents, 日本語, 한국어", "./build-docs.sh", f"@{EXAMPLES / 'unicode/docs.ansi'}"]
GREP = ['git grep -n "^def " src/pyclishot/cli.py', f"@{EXAMPLES / 'grep/grep.ansi'}"]  # lines longer than the terminal
DIFF = ["git diff", f"@{EXAMPLES / 'diff/diff.ansi'}"]  # blanks on a red background
WINDOWS = [
    "-t", "pytest - before the fix", "pytest -q", f"@{EXAMPLES / 'windows/before.ansi'}",
    "-t", "pytest - after the fix", "pytest -q", f"@{EXAMPLES / 'windows/after.ansi'}",
]  # fmt: skip
DRACULA = EXAMPLES / "git/dracula.json"  # the colors of a terminal with a dark window
PAPER = {
    "foreground": "#586e75",
    "background": "#fdf6e3",
    "colors": ["#073642", "#dc322f", "#859900", "#b58900", "#268bd2", "#d33682", "#2aa198", "#eee8d5"]
    + ["#002b36", "#cb4b16", "#586e75", "#657b83", "#839496", "#6c71c4", "#93a1a1", "#fdf6e3"],
}  # those of a terminal with a light one
NO_TERMINAL = (
    "this system has no terminal that can be asked for its colors: give a file of colors, --colors FILE"
    if sys.platform == "win32"
    else "there is no terminal to ask for its colors here: give a file of colors, --colors FILE"
)
HIDDEN = "expected the numbers of the commands to hide, counted from 1 and with commas between them, got "  # what refuses a value of --hidden, before the value
SYSTEM_FONTS = (
    "unicode/unicode",
    "unicode/unicode-light",
)  # the examples with characters that the font of pyclishot lacks: each machine draws them with its own fonts
PYTHON = f'"{sys.executable}"'
LEAVE_A_TRACE = f"{PYTHON} -c \"open('ran', 'w')\""  # a command that creates the file "ran"
WIDE = ["--cols", "1000"]  # a terminal where a command stays on one line, however long the path of Python is
A_DATE = "43168340017"  # December 13, 3337 at 13:33:37 in UTC, in seconds since 1970: what SOURCE_DATE_EPOCH takes, after the last date that Windows reads
EXEGOL_PROMPT = "[Dec 13, 3337 - 13:33:37 (UTC)] exegol-pentest workspace # "  # the prompt of the theme exegol at that date
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


def close_to(pixel, color, tolerance=12):
    return all(abs(a - int(color[i : i + 2], 16)) <= tolerance for a, i in zip(pixel[:3], (1, 3, 5), strict=True))


def shown(svg_path):
    """The text lines of the window, title first."""
    return [unescape(re.sub(r"<[^>]+>", "", line)) for line in svg_path.read_text(encoding="utf-8").split("\n") if line.startswith("<text")]


@pytest.mark.parametrize(
    ("name", "args"),
    [
        ("git/git", GIT),
        ("git/git-light", ["--light", *GIT]),
        ("git/git-no-background", ["--no-background", *GIT]),
        ("git/git-social", ["--social", "@mpgn_x64", *GIT]),
        ("git/git-no-topbar", ["--no-topbar", *GIT]),
        ("git/git-mac-brown", ["--theme", "mac-brown", *GIT]),
        ("git/git-dracula", ["--theme", "dracula", *GIT]),
        ("git/git-dracula-light", ["--theme", "dracula", "--light", *GIT]),
        ("git/git-solarized", ["--theme", "solarized", *GIT]),
        ("git/git-solarized-light", ["--theme", "solarized", "--light", *GIT]),
        ("git/git-colors", ["--colors", str(DRACULA), *GIT]),
        ("git/git-kali", ["--theme", "kali", *GIT]),
        ("git/git-exegol", ["--theme", "exegol", *GIT]),
        ("git/git-powershell", ["--theme", "powershell", *GIT]),
        ("git/git-bash", ["--theme", "bash", *GIT]),
        ("git/git-blur", ["--theme", "bash", "--blur", "user@ubuntu", "--blur", "archidote", *GIT]),
        ("git/git-branch-custom", ["--git-branch-custom", "main", *GIT]),
        ("grep/grep", GREP),
        ("diff/diff", DIFF),
        ("diff/diff-light", ["--light", *DIFF]),
        ("docker/docker", DOCKER),
        ("pytest/pytest", PYTEST),
        ("windows/windows", WINDOWS),
        ("unicode/unicode", UNICODE),
        ("unicode/unicode-light", ["--light", *UNICODE]),
    ],
)
def test_examples_are_reproduced(tmp_path, monkeypatch, capsys, name, args):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", A_DATE)  # the prompt of exegol writes when the command was run: the example was drawn with this date
    out = tmp_path / "shot.png"
    main(["-o", str(out), *args])
    assert out.with_suffix(".svg").read_bytes() == (EXAMPLES / f"{name}.svg").read_bytes()
    with Image.open(out) as png, Image.open(EXAMPLES / f"{name}.png") as expected:
        assert png.size == expected.size
        assert capsys.readouterr().out.splitlines() == [f"{out} {png.width}x{png.height}"]
        # the rasterizer may round differently from one platform to another: compare with a tolerance
        # the transparency too, which a picture without background has
        assert name in SYSTEM_FONTS or max(ImageStat.Stat(ImageChops.difference(png.convert("RGBA"), expected.convert("RGBA"))).mean) < 1


def test_the_cover_of_the_readme_is_reproduced(tmp_path, capsys):
    spec = importlib.util.spec_from_file_location("cover", EXAMPLES / "cover/cover.py")  # a script of the examples, which is not in the package
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    svg, png = script.write(tmp_path)
    # its windows are the ones that the command line draws: the cover changes when the drawing does
    assert svg.read_bytes() == (EXAMPLES / "cover/cover.svg").read_bytes()
    with Image.open(png) as drawn, Image.open(EXAMPLES / "cover/cover.png") as expected:
        assert drawn.size == expected.size  # the pixels are not compared: one of its windows has emoji, which each machine draws with its own fonts
    assert capsys.readouterr().out == ""  # the command line draws the four windows without a word


def test_png_shows_the_window_and_its_text(tmp_path):
    out = tmp_path / "shot.png"
    main(["-o", str(out), "--scale", "1", *GIT])
    with Image.open(out) as png:
        assert png.size == (822, 404)
        rgb = png.convert("RGB")
    assert close_to(rgb.getpixel((2, 2)), "#05070b")  # canvas
    assert close_to(rgb.getpixel((400, 300)), "#0d1117", 4)  # window
    assert close_to(rgb.getpixel((66, 61)), "#f85149", 4)  # first dot of the title bar
    # the glyphs are drawn: the green prompt, and the bold white command after it
    prompt = [rgb.getpixel((x, y)) for x in range(74, 84) for y in range(102, 120)]
    command = [rgb.getpixel((x, y)) for x in range(91, 320) for y in range(102, 120)]
    assert any(close_to(pixel, "#56d364", 40) for pixel in prompt)
    assert any(close_to(pixel, "#e6edf3", 40) for pixel in command)


def test_light_draws_the_same_window_with_dark_text_on_white(tmp_path):
    out = tmp_path / "shot.png"
    main(["-o", str(out), "--scale", "1", "--light", *GIT])
    with Image.open(out) as png:
        assert png.size == (822, 404)
        rgb = png.convert("RGB")
    assert close_to(rgb.getpixel((2, 2)), LIGHT.canvas[0])
    assert close_to(rgb.getpixel((400, 300)), "#ffffff", 4)  # window
    assert close_to(rgb.getpixel((66, 61)), BUTTONS[0], 4)  # the dots of the title bar keep their colors
    command = [rgb.getpixel((x, y)) for x in range(91, 320) for y in range(102, 120)]
    assert any(close_to(pixel, LIGHT.shade(WHITE), 40) for pixel in command)
    # the same text at the same places: only the colors differ
    main(["-o", str(tmp_path / "dark.svg"), *GIT])
    light, dark = (re.sub(r"#[0-9a-f]{6}", "", (tmp_path / name).read_text(encoding="utf-8")) for name in ("shot.svg", "dark.svg"))
    assert light == dark


@pytest.mark.parametrize(
    ("theme", "options", "scale"),
    [(DARK, ["--scale", "1"], 1), (LIGHT, ["--scale", "1", "--light"], 1), (DARK, [], 2)],  # the last one at the default scale
)
def test_no_background_draws_the_window_alone_on_a_transparent_picture(tmp_path, theme, options, scale):
    out = tmp_path / "shot.png"
    main(["-o", str(out), "--no-background", *options, *GIT])
    with Image.open(out) as png:
        assert png.size == (scale * (822 - 2 * 44 + 1), scale * (404 - 2 * 44 + 1))
        rgba = png.convert("RGBA")
    assert rgba.getpixel((0, 0))[3] == 0  # outside the round corner
    assert rgba.getpixel((rgba.width - 1, rgba.height - 1))[3] == 0
    # the picture ends with the border of the window, on each side: no empty row of pixels around it
    edges = [
        rgba.getpixel(place) for place in ((rgba.width // 2, 0), (rgba.width // 2, rgba.height - 1), (0, rgba.height // 2), (rgba.width - 1, rgba.height // 2))
    ]
    assert all(
        close_to(pixel[:3], theme.border) and pixel[3] >= 200 for pixel in edges
    )  # at scale 1, the rasterizer leaves the first row a little short of opaque
    assert close_to(rgba.getpixel((400 * scale, 250 * scale))[:3], theme.window, 4)
    assert rgba.getpixel((400 * scale, 250 * scale))[3] == 255
    assert close_to(rgba.getpixel((23 * scale, 18 * scale))[:3], BUTTONS[0], 4)  # the dots of the title bar, moved with the window
    svg = (tmp_path / "shot.svg").read_text(encoding="utf-8")
    assert "url(#bg)" not in svg and "stroke-opacity" not in svg
    assert f'rx="12" fill="{theme.window}"/>' in svg and theme.canvas[0] not in svg


@pytest.mark.parametrize(
    ("theme", "options", "scale"),
    [(DARK, ["--scale", "1"], 1), (LIGHT, ["--scale", "1", "--light"], 1), (DARK, [], 2)],  # the last one at the default scale
)
def test_the_background_of_a_text_is_drawn_behind_it(tmp_path, theme, options, scale):
    (tmp_path / "saved.txt").write_text(BACKGROUNDS)
    out = tmp_path / "shot.png"
    main(["-o", str(out), *options, "show", f"@{tmp_path / 'saved.txt'}"])
    assert shown(out.with_suffix(".svg")) == ["show", "❯ show", " PASS  12 tests", "      ", " top  "]
    with Image.open(out) as png:
        assert png.size == (654 * scale, 250 * scale)
        rgb = png.convert("RGB")
    green, red, text = theme.shades[GREEN], theme.shades[RED], theme.shade(None)

    def at(x, y):
        return rgb.getpixel((round(x * scale), round(y * scale)))

    # The lines start at 74, and a row is 22 high: the one of the first line of the output goes from 122 to 144.
    # Its first six columns are green, 8.428 each, with a blank at each end: the text is black there, and the window comes after it
    assert close_to(at(78, 133), green, 4) and close_to(at(120, 133), green, 4) and close_to(at(129, 133), theme.window, 4)
    word = [at(x, y) for x in range(83, 116) for y in range(124, 142)]
    assert any(close_to(pixel, "#000000", 40) for pixel in word) and all(close_to(pixel, green, 4) or sum(pixel) < sum(at(78, 133)) for pixel in word)
    # the blanks on red are drawn though nothing is written there, and the rows touch: from one to the next, no pixel shows the window
    column = [at(78, y) for y in range(123, 188)]
    assert [close_to(pixel, color, 4) for pixel, color in zip((column[0], column[30], column[-1]), (green, red, text), strict=True)] == [True] * 3
    assert all(any(close_to(pixel, color, 4) for color in (green, red, text)) for pixel in column)
    assert close_to(at(129, 155), theme.window, 4) and close_to(at(78, 190), theme.window, 4)
    # in reverse video the text has the color of the window, on the color that the text has
    top = [at(x, y) for x in range(83, 108) for y in range(168, 186)]
    assert any(close_to(pixel, theme.window, 40) for pixel in top) and close_to(at(120, 177), text, 4)


def test_backgrounds_leave_no_seam_in_a_window_drawn_alone(tmp_path):
    (tmp_path / "saved.txt").write_text(BACKGROUNDS)
    out = tmp_path / "shot.png"
    main(["-o", str(out), "--no-background", "--scale", "1", "show", f"@{tmp_path / 'saved.txt'}"])
    with Image.open(out) as png:
        rgb = png.convert("RGB")
    # without its margin the window starts at half a pixel, and so would each row: their edges are put on whole pixels
    column = [rgb.getpixel((34, y)) for y in range(80, 143)]
    colors = [DARK.shades[GREEN], DARK.shades[RED], DARK.shade(None)]
    assert all(any(close_to(pixel, color, 4) for color in colors) for pixel in column)
    assert [next(color for color in colors if close_to(pixel, color, 4)) for pixel in (column[0], column[31], column[-1])] == colors
    row = [rgb.getpixel((x, 105)) for x in range(32, 80)]
    assert all(close_to(pixel, DARK.shades[RED], 4) for pixel in row) and close_to(rgb.getpixel((84, 105)), DARK.window, 4)


@pytest.mark.parametrize("window", ["dark", "light"])
def test_with_the_colors_of_a_terminal_a_background_has_these_colors(tmp_path, window):
    held = json.loads(DRACULA.read_text(encoding="utf-8")) if window == "dark" else PAPER
    foreground, background, palette = held["foreground"], held["background"], held["colors"]
    (tmp_path / "mine.json").write_text(json.dumps(held), encoding="utf-8")
    (tmp_path / "saved.txt").write_text("\x1b[37;44m sticky \x1b[0m \x1b[41m error \x1b[0m \x1b[7m top \x1b[0m \x1b[48;5;236;38;5;250m far \x1b[0m\n")
    out = tmp_path / "shot.png"
    main(["-o", str(out), "--colors", str(tmp_path / "mine.json"), "show", f"@{tmp_path / 'saved.txt'}"])
    svg = out.with_suffix(".svg").read_text(encoding="utf-8")
    # white on blue as that terminal shows it, hard to read or not; the text and the window swapped; the colors that are not among the 16 as they are
    assert f'fill="{palette[7]}"> sticky </tspan>' in svg and f'fill="{foreground}"> error </tspan>' in svg
    assert f'fill="{background}"> top </tspan>' in svg and 'fill="#bcbcbc"> far </tspan>' in svg
    assert re.findall(r'z" fill="(#[0-9a-f]{6})" shape-rendering', svg) == [palette[4], palette[1], foreground, "#303030"]
    with Image.open(out) as png:
        rgb = png.convert("RGB")  # at the default scale
    assert close_to(rgb.getpixel((2 * 78, 2 * 133)), palette[4], 4) and close_to(rgb.getpixel((2 * 78, 2 * 150)), background, 4)


def test_a_background_color_that_the_terminal_does_not_give_is_the_one_of_the_theme(tmp_path, monkeypatch, capsys, terminal):
    monkeypatch.chdir(tmp_path)
    saved = "\x1b[30;42m ok \x1b[0m \x1b[30mblack\x1b[0m \x1b[31;40m red \x1b[0m \x1b[37;44m sticky \x1b[0m \x1b[31;45m both \x1b[0m\n"
    (tmp_path / "saved.txt").write_text(saved)
    terminal.tells(Colors("#f8f8f2", "#282a36", [None, "#ff5555", None, None, None, "#ff79c6", *[None] * 10]))
    main(["-o", "shot.svg", "--colors", "terminal", "show", "@saved.txt"])
    assert capsys.readouterr().err.startswith("pyclishot: the terminal did not give 14 of its 16 colors")
    svg = (tmp_path / "shot.svg").read_text(encoding="utf-8")
    # On the window a black text has the gray of the theme, which can be read there. On a background it is black, and the green
    # is the one of the theme: the gray would be hard to read on it. The red is the one of the terminal, on black
    assert f'fill="{DARK.shade(DIM)}">black</tspan>' in svg and 'fill="#000000"> ok </tspan>' in svg and 'fill="#ff5555"> red </tspan>' in svg
    # White on blue, which the terminal gave neither of: the pair is the one of the theme, where the text is made easy to read.
    # Red on magenta, which it gave both of, is drawn as that terminal shows it
    assert 'fill="#000000"> sticky </tspan>' in svg and 'fill="#ff5555"> both </tspan>' in svg
    assert re.findall(r'z" fill="(#[0-9a-f]{6})" shape-rendering', svg) == [DARK.shades[GREEN], "#000000", DARK.shades[BLUE], "#ff79c6"]


@pytest.mark.parametrize(("theme", "light"), [(DARK, []), (LIGHT, ["--light"])])
def test_social_writes_the_handle_at_the_right_end_of_the_title_bar(tmp_path, theme, light):
    out, plain = tmp_path / "shot.png", tmp_path / "plain.png"
    main(["-o", str(out), "--social", "@mpgn_x64", *light, *GIT])
    main(["-o", str(plain), *light, *GIT])
    assert shown(out.with_suffix(".svg"))[:2] == ["git log --oneline --graph -8", "@mpgn_x64"]
    assert shown(plain.with_suffix(".svg"))[:2] == ["git log --oneline --graph -8", "❯ git log --oneline --graph -8"]
    with Image.open(out) as png, Image.open(plain) as other:
        assert png.size == other.size == (1644, 808)  # at the default scale: the handle has room in this window
        pictures = (png.convert("RGB"), other.convert("RGB"))
    # where the handle is: 9 characters that end 30 before the right edge of the window
    handle, bar = ([rgb.getpixel((x, y)) for x in range(1360, 1496, 2) for y in range(106, 142)] for rgb in pictures)
    assert any(close_to(pixel, theme.shade(MUTED), 24) for pixel in handle)
    assert all(close_to(pixel, theme.title_bar, 4) for pixel in bar)


@pytest.mark.parametrize(("theme", "light"), [(DARK, []), (LIGHT, ["--light"])])
def test_no_topbar_draws_the_window_without_its_title_bar(tmp_path, theme, light):
    out, plain = tmp_path / "shot.png", tmp_path / "plain.png"
    main(["-o", str(out), "--no-topbar", *light, *GIT])
    main(["-o", str(plain), *light, *GIT])
    assert shown(out.with_suffix(".svg")) == shown(plain.with_suffix(".svg"))[1:]  # the lines, and no title above them
    with Image.open(out) as png, Image.open(plain) as other:
        # at the default scale: 38 lower, which is the bar of 34 and 4 of the room above the lines
        assert png.size == (1644, 732) and other.size == (1644, 808)
        bare, whole = png.convert("RGB"), other.convert("RGB")
    # where the bar is, the window has its own color from one side to the other: no dot, no title
    assert close_to(whole.getpixel((132, 122)), BUTTONS[0], 4) and close_to(whole.getpixel((800, 100)), theme.title_bar, 4)
    assert all(close_to(bare.getpixel((x, y)), theme.window, 4) for x in range(100, 1544, 4) for y in (100, 122))
    # the lines are drawn the same, 76 pixels higher
    lines = (148, 88 + 2 * (34 + 24), 1496, 808 - 88 - 2 * 16)
    moved = (lines[0], lines[1] - 76, lines[2], lines[3] - 76)
    assert len(whole.crop(lines).getcolors(1 << 20)) > 50  # with their glyphs
    assert max(high for _, high in ImageChops.difference(bare.crop(moved), whole.crop(lines)).getextrema()) <= 8


@pytest.mark.parametrize(("theme", "light"), [(DARK, []), (LIGHT, ["--light"])])
def test_each_title_after_the_first_one_opens_a_window_under_the_one_before_it(tmp_path, theme, light):
    out, alone = tmp_path / "shot.png", tmp_path / "alone.png"
    main(["-o", str(out), *light, "-t", "git - before", *GIT, "-t", "git - after", *GIT])
    main(["-o", str(alone), *light, "-t", "git - after", *GIT])
    lines = shown(alone.with_suffix(".svg"))[1:]
    assert shown(out.with_suffix(".svg")) == ["git - before", *lines, "git - after", *lines]
    with Image.open(out) as png, Image.open(alone) as other:
        # at the default scale: as wide as one window, and higher by the window of 316 and the 32 between the two
        assert other.size == (1644, 808) and png.size == (1644, 808 + 2 * (316 + 32))
        both, one = png.convert("RGBA"), other.convert("RGB")
    assert both.getextrema()[3] == (255, 255)  # one canvas behind the two windows: nothing of the picture is transparent
    between = [both.getpixel((x, 88 + 632 + 32))[:3] for x in range(100, 1544, 4)]  # in the middle of what is left free between the two
    assert not any(close_to(pixel, theme.window, 4) or close_to(pixel, theme.title_bar, 4) for pixel in between)
    # each window is the one that is drawn alone, with its title, and the second one is 348 lower
    window = (96, 96, 1644 - 96, 808 - 96)  # inside its border and its round corners, around which the canvas shows
    lower = (window[0], window[1] + 696, window[2], window[3] + 696)
    assert len(one.crop(window).getcolors(1 << 20)) > 50  # with their glyphs
    assert max(high for _, high in ImageChops.difference(both.convert("RGB").crop(lower), one.crop(window)).getextrema()) <= 8
    assert close_to(both.getpixel((132, 122)), BUTTONS[0], 4) and close_to(both.getpixel((132, 122 + 696)), BUTTONS[0], 4)  # the first dot of each bar
    title = (260, 100, 500, 144)  # where "before" is written in the first window and "after" in the second one
    assert max(high for _, high in ImageChops.difference(both.convert("RGB").crop(title), one.crop(title)).getextrema()) > 100


def test_the_first_title_is_for_the_first_window_wherever_it_is_written_and_the_others_open_a_window_where_they_are(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("from the file\n")
    main(
        [
            "-o",
            "shot.svg",
            "-t",
            "one",
            "first",
            "@saved.txt",
            "-t",
            "two - more",
            "second",
            "@saved.txt",
            "third",
            "@saved.txt",
            "-t",
            "",
            "last",
            "@saved.txt",
        ]
    )
    in_order = (tmp_path / "shot.svg").read_bytes()
    assert shown(tmp_path / "shot.svg") == [
        "one",
        "❯ first",
        "from the file",
        "two - more",
        "❯ second",
        "from the file",
        "❯ third",
        "from the file",
        "",  # a window may have an empty title
        "❯ last",
        "from the file",
    ]
    # the first title after the commands of its window, and the option written in its other ways
    main(
        [
            "first",
            "@saved.txt",
            "--title=one",
            "-ttwo - more",
            "second",
            "-o",
            "shot.svg",
            "@saved.txt",
            "third",
            "@saved.txt",
            "--ti",
            "",
            "last",
            "@saved.txt",
        ]
    )
    assert (tmp_path / "shot.svg").read_bytes() == in_order
    # after two dashes, a word is a command, whatever it looks like: it opens no window
    main(["-o", "shot.svg", "-t", "one", "first", "@saved.txt", "-t", "two", "--", "-t", "@saved.txt", "--title=x", "@saved.txt"])
    assert shown(tmp_path / "shot.svg") == ["one", "❯ first", "from the file", "two", "❯ -t", "from the file", "❯ --title=x", "from the file"]
    main(["-o", "shot.svg", "-t", "one", "first", "@saved.txt", "--title=--", "--", "--light", "@saved.txt"])
    assert shown(tmp_path / "shot.svg") == ["one", "❯ first", "from the file", "--", "❯ --light", "from the file"]
    assert THEMES["mac"][0].window in (tmp_path / "shot.svg").read_text(encoding="utf-8")  # the dark window: --light was a command


def test_the_options_go_for_all_the_windows_of_a_picture_and_the_handle_is_on_the_first_one(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("1\n2\n3\n")
    main(
        [
            "-o",
            "shot.svg",
            "-t",
            "one",
            "show host",
            "@saved.txt",
            "--theme",
            "kali",
            "-t",
            "two",
            "ping host",
            "--tail",
            "1",
            "@saved.txt",
            "-H",
            "host",
            "--social",
            "@you",
        ]
    )
    assert shown(tmp_path / "shot.svg") == [
        "one",
        "@you",
        "┌──(kali  kali)-[~]",
        "└─$ show host",
        "…",
        "3",
        "two",
        "┌──(kali  kali)-[~]",
        "└─$ ping host",
        "…",
        "3",
    ]
    svg = (tmp_path / "shot.svg").read_text(encoding="utf-8")
    assert svg.count(f'<tspan fill="{THEMES["kali"][0].shade(CYAN)}">host</tspan>') == 2  # the highlight, in the command of each window


def test_a_file_of_commands_goes_in_the_window_of_the_title_before_it(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("from the file\n")
    (tmp_path / "one.txt").write_text("first\n@saved.txt\n")
    (tmp_path / "two.txt").write_text("second\n@saved.txt\n")
    # the file of the first window may be written before its title, as its commands may be in a picture of one window
    main(["-o", "shot.svg", "-f", "one.txt", "-t", "a", "-t", "b", "-f", "two.txt"])
    assert shown(tmp_path / "shot.svg") == ["a", "❯ first", "from the file", "b", "❯ second", "from the file"]
    # each window has its commands in files or on the command line: one may have files, and the next one commands
    main(["-o", "shot.svg", "-t", "a", "-f", "one.txt", "-f", "two.txt", "-t", "b", "last", "@saved.txt"])
    assert shown(tmp_path / "shot.svg") == ["a", "❯ first", "from the file", "❯ second", "from the file", "b", "❯ last", "from the file"]


def test_the_commands_of_all_the_windows_run_in_the_order_of_the_command_line(tmp_path, capfd):
    out = tmp_path / "shot.svg"
    say = f'{PYTHON} -c "print({{}} * 7)"'
    main(["-o", str(out), *WIDE, "-t", "one", say.format(1), say.format(2), "-t", "two", say.format(3)])
    assert capfd.readouterr().out.split() == ["7", "14", "21", str(out)]
    assert shown(out) == ["one", f"❯ {say.format(1)}", "7", f"❯ {say.format(2)}", "14", "two", f"❯ {say.format(3)}", "21"]


def test_the_windows_of_a_picture_are_as_wide_as_the_widest_one(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "long.txt").write_text("x" * 150 + "\n")
    (tmp_path / "short.txt").write_text("short\n")
    main(["-o", "shot.png", "-t", "one", "cmd", "@short.txt", "-t", "two", "cmd", "@long.txt", "-t", "three", "c" * 300, "@short.txt"])
    width = round(150 * 14 * 0.602 + 60)
    svg = (tmp_path / "shot.svg").read_text(encoding="utf-8")
    assert re.findall(rf'<rect x="44" y="\d+" width="(\d+)" height="\d+" rx="12" fill="{DARK.window}"/>', svg) == [str(width)] * 3
    with Image.open(tmp_path / "shot.png") as png:
        assert png.width == 2 * (width + 88)
    # a command that 210 columns would not hold goes on at the next line where the longest line of the other windows ends
    assert shown(tmp_path / "shot.svg")[-5:] == ["three", "❯ " + "c" * 148, "c" * 150, "c" * 2, "short"]


@pytest.mark.parametrize("scale", [1, 2])
def test_with_no_background_the_picture_is_transparent_between_two_windows(tmp_path, scale):
    out = tmp_path / "shot.png"
    main(["-o", str(out), "--no-background", "--scale", str(scale), "-t", "before", *GIT, "-t", "after", *GIT])
    with Image.open(out) as png:
        assert png.size == (scale * (822 - 2 * 44 + 1), scale * (316 + 32 + 316 + 1))
        rgba = png.convert("RGBA")
    middle = rgba.width // 2
    assert all(rgba.getpixel((middle, scale * y))[3] == 255 for y in (10, 300, 316 + 32 + 10, 316 + 32 + 300))  # in each window
    assert all(rgba.getpixel((x, scale * (316 + 16)))[3] == 0 for x in range(0, rgba.width, 7))  # and nothing between them


def test_no_topbar_and_no_background_draw_the_lines_in_a_frame_alone(tmp_path):
    out = tmp_path / "shot.png"
    main(["-o", str(out), "--no-topbar", "--no-background", *GIT])
    with Image.open(out) as png:
        assert png.size == (2 * (822 - 2 * 44 + 1), 2 * (404 - 38 - 2 * 44 + 1))
        rgba = png.convert("RGBA")
    assert rgba.getpixel((0, 0))[3] == 0  # outside the round corner
    assert all(close_to(rgba.getpixel((x, 36)), DARK.window, 4) and rgba.getpixel((x, 36))[3] == 255 for x in range(30, 1440, 4))  # no dot in the corner
    assert shown(out.with_suffix(".svg"))[0] == "❯ git log --oneline --graph -8"


COMMAND = "git log --oneline --graph -8"
OTHER_TERMINALS = [  # the name of a theme, what its window shows first (the title, then the prompt with the command), and colors of this prompt
    ("kali", ["kali@kali: ~", "┌──(kali  kali)-[~]", f"└─$ {COMMAND}"], {"kali  kali": BLUE, "git": GREEN, "--oneline": GREEN}),
    ("powershell", ["Windows PowerShell", f"PS C:\\> {COMMAND}"], {"git": YELLOW, "--oneline": DIM, "-8": WHITE}),
    ("bash", ["user@ubuntu: ~", f"user@ubuntu:~$ {COMMAND}"], {"user@ubuntu": GREEN, "~": BLUE}),
]


@pytest.mark.parametrize("light", [[], ["--light"]], ids=["dark", "light"])
@pytest.mark.parametrize(("name", "first", "colors"), OTHER_TERMINALS, ids=[name for name, _, _ in OTHER_TERMINALS])
def test_theme_draws_the_title_bar_the_prompt_and_the_colors_of_another_terminal(tmp_path, name, first, colors, light):
    theme = THEMES[name][bool(light)]
    out = tmp_path / "shot.png"
    main(["-o", str(out), "--theme", name, *light, *GIT])
    svg = out.with_suffix(".svg").read_text(encoding="utf-8")
    assert shown(out.with_suffix(".svg"))[: len(first)] == first
    assert all(re.search(rf'<tspan fill="{theme.shade(color)}"[^>]*>{re.escape(text)}</tspan>', svg) for text, color in colors.items())
    with Image.open(out) as png:
        assert png.size == (1644, 808 + 44 * (len(first) - 2))  # at the default scale; a prompt on two lines makes the window one line taller
        rgb = png.convert("RGB")
    assert close_to(rgb.getpixel((2, 2)), theme.canvas[0])
    assert close_to(rgb.getpixel((1400, rgb.height - 140)), theme.window, 4)
    # the title bar has its own color, and no dot at its left end
    assert close_to(rgb.getpixel((132, 122)), theme.title_bar, 4) and close_to(rgb.getpixel((92 + 44, 122)), theme.title_bar, 4)
    # its three buttons are at the right end: close is 30 before the edge of the window, which is at 1556
    gap = 2 * theme.style.spacing
    if theme.style.buttons == "round":  # in each button, above its sign
        assert [close_to(rgb.getpixel((1512 - i * gap, 110)), color, 4) for i, color in enumerate(reversed(theme.buttons))] == [True] * 3
    else:  # the middle of the cross, the left side of the square, the middle of the dash
        assert all(close_to(rgb.getpixel(place), theme.shade(MUTED), 30) for place in ((1506, 122), (1496 - gap, 122), (1506 - 2 * gap, 122)))
        assert close_to(rgb.getpixel((1506 - gap, 122)), theme.title_bar, 4)  # inside the square
    # the glyphs of the prompt are drawn with the colors of the theme
    prompt = [rgb.getpixel((x, y)) for x in range(148, 800) for y in range(204, 204 + 44 * (len(first) - 1))]  # the command ends before 800
    assert all(any(close_to(pixel, theme.shade(color), 30) for pixel in prompt) for color in colors.values())


@pytest.mark.parametrize("light", [[], ["--light"]], ids=["dark", "light"])
@pytest.mark.parametrize("name", ["dracula", "solarized"])
def test_the_themes_of_a_color_scheme_draw_the_window_of_a_mac_in_the_colors_of_dracula_and_of_solarized(tmp_path, name, light):
    theme, mac = THEMES[name][bool(light)], THEMES["mac"][bool(light)]
    out = tmp_path / "shot.png"
    main(["-o", str(out), "--theme", name, *light, *GIT])
    svg = out.with_suffix(".svg").read_text(encoding="utf-8")
    assert shown(out.with_suffix(".svg"))[:2] == [COMMAND, f"❯ {COMMAND}"]  # the title is the command, after the prompt of the default window
    # the output has the colors of the scheme: the hash of a commit in its yellow, the name of a branch in its green
    assert f'<tspan fill="{theme.shade(YELLOW)}">f271609f (</tspan>' in svg and f'<tspan fill="{theme.shade(GREEN)}" font-weight="bold">main</tspan>' in svg
    assert theme.shade(YELLOW) != mac.shade(YELLOW) and theme.shade(GREEN) != mac.shade(GREEN)
    with Image.open(out) as png:
        assert png.size == (1644, 808)  # at the default scale: the size of the default window
        rgb = png.convert("RGB")
    assert close_to(rgb.getpixel((2, 2)), theme.canvas[0]) and theme.canvas != mac.canvas
    assert close_to(rgb.getpixel((1400, 668)), theme.window, 4) and theme.window != mac.window
    # the three dots at the left end of the title bar, in colors of the scheme
    assert [close_to(rgb.getpixel((132 + 40 * i, 122)), color, 4) for i, color in enumerate(theme.buttons)] == [True] * 3 and theme.buttons != mac.buttons
    # the bar of Dracula has a tone of its own, the one of Solarized has the color of the window; under it, the window
    assert close_to(rgb.getpixel((1400, 122)), theme.title_bar, 4) and close_to(rgb.getpixel((1400, 166)), theme.window, 4)
    assert (theme.title_bar == theme.window) == (name == "solarized")
    # the glyphs: the prompt in the green of the scheme, then the command in its strongest color
    prompt = [rgb.getpixel((x, y)) for x in range(148, 168) for y in range(204, 240)]
    command = [rgb.getpixel((x, y)) for x in range(182, 640) for y in range(204, 240)]
    assert any(close_to(pixel, theme.shade(GREEN), 30) for pixel in prompt) and not any(close_to(pixel, theme.shade(GREEN), 30) for pixel in command)
    assert any(close_to(pixel, theme.shade(WHITE), 30) for pixel in command)
    # the title, in the color that the theme gives it: a little grayer than the text in Dracula, the one of the text in Solarized
    assert f'font-size="12.5" fill="{theme.shade(MUTED)}">{COMMAND}</text>' in svg and (theme.shade(MUTED) == theme.shade(None)) == (name == "solarized")
    title = [rgb.getpixel((x, y)) for x in range(268, 690) for y in range(106, 142)]
    assert any(close_to(pixel, theme.shade(MUTED), 8) for pixel in title)


@pytest.mark.parametrize("light", [[], ["--light"]], ids=["dark", "light"])
def test_the_exegol_theme_draws_the_prompt_of_exegol_in_the_window_of_a_mac_with_violet_around_it(tmp_path, monkeypatch, light):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", A_DATE)
    theme, mac = THEMES["exegol"][bool(light)], THEMES["mac"][bool(light)]
    out = tmp_path / "shot.png"
    main(["-o", str(out), "--theme", "exegol", *light, *GIT])
    svg = out.with_suffix(".svg").read_text(encoding="utf-8")
    # the title that its shell gives a terminal, then its prompt: the date and the time, the container, the folder
    assert shown(out.with_suffix(".svg"))[:2] == ["root@exegol-pentest:/workspace", EXEGOL_PROMPT + COMMAND]
    bold = ' font-weight="bold"'
    parts = [("Dec 13, 3337 - 13:33:37 (UTC)", RED, ""), (" exegol-pentest ", PURPLE, bold), ("workspace #", BLUE, bold), ("git", GREEN, "")]
    assert all(f'<tspan fill="{theme.shade(color)}"{weight}>{text}</tspan>' in svg for text, color, weight in parts)
    assert f'<tspan fill="{theme.shade(None)}"> log --oneline --graph -8</tspan>' in svg  # zsh gives no color to an option there
    with Image.open(out) as png:
        assert png.size == (1762, 808)  # at the default scale: 7 columns wider than the default window, for the prompt and the command
        rgb = png.convert("RGB")
    # the window of a Mac in its colors, with its three dots, on a canvas of another color
    assert close_to(rgb.getpixel((2, 2)), theme.canvas[0]) and theme.canvas != mac.canvas
    assert close_to(rgb.getpixel((1400, 668)), theme.window, 4) and theme.window == mac.window
    assert [close_to(rgb.getpixel((132 + 40 * i, 122)), color, 4) for i, color in enumerate(theme.buttons)] == [True] * 3

    def drawn(first, last):
        """The pixels of the first line, from a column to another one: a column is 16.856 pixels wide, and the first one starts at 148."""
        return [rgb.getpixel((x, y)) for x in range(round(148 + 16.856 * first), round(148 + 16.856 * last)) for y in range(204, 240)]

    # the glyphs: each part of the prompt has its color, and no other one of them
    colors = {RED: drawn(1, 30), PURPLE: drawn(32, 46), BLUE: drawn(47, 58), GREEN: drawn(59, 62)}  # the date, the container, the folder, git
    for color, pixels in colors.items():
        assert any(close_to(pixel, theme.shade(color), 30) for pixel in pixels)
        assert not any(close_to(pixel, theme.shade(other), 30) for pixel in pixels for other in colors if other != color)


def test_the_prompt_of_exegol_writes_the_time_of_this_machine_unless_the_environment_gives_a_date(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for none in (None, ""):  # no variable, or an empty one
        monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False) if none is None else monkeypatch.setenv("SOURCE_DATE_EPOCH", none)
        before = datetime.now().replace(microsecond=0)
        main(["-o", "shot.svg", "--theme", "exegol", *GIT])
        written = re.fullmatch(
            r"\[(.+) \(([A-Za-z]{3,6}|[+-]\d\d(?:\d\d)?)\)\] exegol-pentest workspace # " + re.escape(COMMAND), shown(tmp_path / "shot.svg")[1]
        )
        assert before <= datetime.strptime(written[1], "%b %d, %Y - %H:%M:%S") <= datetime.now()
        assert sys.platform == "win32" or written[2] == time.strftime("%Z")  # the short name of its time zone, which Windows does not have
    # a date in the environment, in seconds since 1970: the prompt has that one, in UTC, and the picture is the same each time
    monkeypatch.setenv("SOURCE_DATE_EPOCH", A_DATE)
    main(["-o", "fixed.svg", "--theme", "exegol", *GIT])
    main(["-o", "again.svg", "--theme", "exegol", *GIT])
    assert shown(tmp_path / "fixed.svg")[1] == EXEGOL_PROMPT + COMMAND
    assert (tmp_path / "fixed.svg").read_bytes() == (tmp_path / "again.svg").read_bytes() != (tmp_path / "shot.svg").read_bytes()


def test_in_the_prompt_of_exegol_each_command_has_the_time_at_which_it_started(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("from the file\n")
    clock = (datetime(2026, 12, 10, 9, minute, tzinfo=UTC) for minute in range(60))  # a minute goes by each time it is read
    order = []
    record = cli.record
    monkeypatch.setattr(cli, "now", lambda: order.append("clock") or next(clock))
    monkeypatch.setattr(cli, "record", lambda command, cols: order.append("command") or record(command, cols))
    main(["-o", "shot.svg", "--theme", "exegol", *WIDE, LEAVE_A_TRACE, "second", "@saved.txt", LEAVE_A_TRACE])
    prompts = [line for line in shown(tmp_path / "shot.svg") if line.startswith("[")]
    assert [prompt[:31] for prompt in prompts] == [f"[Dec 10, 2026 - 09:0{minute}:00 (UTC)]" for minute in (1, 2, 3)]
    # the clock is read once before anything runs, then before each command runs, or when a saved output stands for it
    assert order == ["clock", "clock", "command", "clock", "clock", "command"] and (tmp_path / "ran").exists()


@pytest.mark.parametrize("given", ["yesterday", "1e9", "2026-12-10", "253402300800", "99999999999999999999"])  # the fourth one is the year 10000
def test_a_date_of_the_environment_that_cannot_be_read_is_refused_before_a_command_runs(tmp_path, monkeypatch, given):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SOURCE_DATE_EPOCH", given)
    with pytest.raises(SystemExit) as exit_info:
        main(["-o", "shot.svg", "--theme", "exegol", "--colors", str(DRACULA), "--save-colors", "kept.json", LEAVE_A_TRACE])
    assert str(exit_info.value) == f"pyclishot: error: SOURCE_DATE_EPOCH is not a date, in seconds since 1970: {given!r}"
    assert not any((tmp_path / name).exists() for name in ("ran", "shot.svg", "kept.json"))  # nothing ran, and no file was written


# The name of a theme, its prompt on the branch main with the command after it, what the branch adds to it, the color of the name and whether it is bold.
ON_MAIN = [
    ("mac", [f"main ❯ {COMMAND}"], "main ", PURPLE, True),
    ("mac-brown", [f"main $ {COMMAND}"], "main ", PURPLE, True),
    ("dracula", [f"main ❯ {COMMAND}"], "main ", PURPLE, True),
    ("solarized", [f"main ❯ {COMMAND}"], "main ", PURPLE, True),
    ("kali", ["┌──(kali  kali)-[~]-[main]", f"└─$ {COMMAND}"], "-[main]", YELLOW, True),
    ("exegol", [f"[Dec 13, 3337 - 13:33:37 (UTC)] exegol-pentest workspace (main) # {COMMAND}"], "(main) ", GREEN, True),
    ("powershell", [f"PS C:\\ [main]> {COMMAND}"], " [main]", CYAN, False),
    ("bash", [f"user@ubuntu:~ (main)$ {COMMAND}"], " (main)", None, False),
]


@pytest.mark.parametrize("light", [[], ["--light"]], ids=["dark", "light"])
@pytest.mark.parametrize(("name", "prompt", "added", "color", "bold"), ON_MAIN, ids=[name for name, *_ in ON_MAIN])
def test_a_git_branch_is_written_in_the_prompt_where_the_shell_of_the_theme_shows_one(tmp_path, monkeypatch, name, prompt, added, color, bold, light):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", A_DATE)
    theme = THEMES[name][bool(light)]
    out = tmp_path / "shot.png"
    main(["-o", str(out), "--theme", name, *light, "--git-branch-custom", "main", *GIT])
    assert shown(out.with_suffix(".svg"))[1 : 1 + len(prompt)] == prompt
    # the name has the color that this shell gives it: in the first line of the prompt, not only in what git log prints
    first = [line for line in out.with_suffix(".svg").read_text(encoding="utf-8").split("\n") if line.startswith("<text")][1]
    weight = ' font-weight="bold"' if bold else ""
    assert re.search(rf'<tspan fill="{theme.shade(color)}"{weight}>[^<]*main[^<]*</tspan>', first)
    # without the option, the same picture has the prompt of the theme: the branch is all that was added
    main(["-o", str(tmp_path / "plain.svg"), "--theme", name, *light, *GIT])
    plain = shown(tmp_path / "plain.svg")
    assert [line.replace(added, "") for line in prompt] == plain[1 : 1 + len(prompt)] and shown(out.with_suffix(".svg"))[1 + len(prompt) :] == plain[
        1 + len(prompt) :
    ]
    with Image.open(out) as png:
        # at the default scale: the prompt of exegol and its command were 7 columns wider than the default window, and are 7 more now
        assert png.size == (1880 if name == "exegol" else 1644, 808 + 44 * (len(prompt) - 1))
        rgb = png.convert("RGB")
    # the glyphs of the name are drawn in that color, at their place in the line: a column is 16.856 pixels wide, and the first one starts at 148
    column = prompt[0].index("main")
    drawn = [rgb.getpixel((x, y)) for x in range(round(148 + 16.856 * column), round(148 + 16.856 * (column + 4))) for y in range(204, 240)]
    assert any(close_to(pixel, theme.shade(color), 30) for pixel in drawn)
    others = {PURPLE, YELLOW, GREEN, CYAN, BLUE, RED} - {color}  # and in no other color of a prompt
    assert color is None or not any(close_to(pixel, theme.shade(other), 30) for pixel in drawn for other in others)


@pytest.fixture
def alone(tmp_path, monkeypatch):
    """The current folder is an empty one that no git repository holds, and git reads no configuration of this machine there.

    A test may run where git was told of a repository, in a hook of git for example: here git forgets it, so that a command of
    the test changes nothing in that repository.
    """
    places = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE")
    for name in (*places, "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT", "GIT_TEMPLATE_DIR"):  # and the settings that a git started with -c hands down
        monkeypatch.delenv(name, raising=False)
    (tmp_path / "gitconfig").write_text("")
    settings = {"GIT_CONFIG_GLOBAL": str(tmp_path / "gitconfig"), "GIT_CONFIG_SYSTEM": str(tmp_path / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1"}
    names = {f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER") for what, value in (("NAME", "A Tester"), ("EMAIL", "tester@example.invalid"))}
    for name, value in {**settings, **names, "GIT_CEILING_DIRECTORIES": str(tmp_path)}.items():
        monkeypatch.setenv(name, value)
    (tmp_path / "folder").mkdir()
    monkeypatch.chdir(tmp_path / "folder")
    return tmp_path / "folder"


@pytest.fixture
def git(alone):
    """The current folder is a new git repository, on the branch trunk, with no commit yet. The value is a function that runs git there and gives its answer."""

    def run(*words):
        return subprocess.run(["git", *words], check=True, capture_output=True, text=True).stdout.strip()

    run("init", "-q")
    run("symbolic-ref", "HEAD", "refs/heads/trunk")  # whatever name this git gives to the first branch
    return run


@needs_git
def test_with_git_branch_each_prompt_shows_the_branch_on_which_its_command_starts(git):
    Path("saved.txt").write_text("from the file\n")
    main(["-o", "new.svg", "--git-branch", "second", "@saved.txt"])
    assert shown(Path("new.svg"))[1] == "trunk ❯ second"  # a branch that has no commit yet has its name already
    git("commit", "-q", "--allow-empty", "-m", "one")
    main(["-o", "shot.svg", "--git-branch", "git checkout -q -b other", "second", "@saved.txt", "git checkout -q --detach", "git checkout -q trunk"])
    # git is asked before each command runs, or when a saved output stands for it: a command that changes the branch is typed on the one before
    assert [line for line in shown(Path("shot.svg")) if "❯" in line] == [
        "trunk ❯ git checkout -q -b other",
        "other ❯ second",
        "other ❯ git checkout -q --detach",
        f"{git('rev-parse', '--short', 'HEAD')} ❯ git checkout -q trunk",  # no branch there, only a commit: its short hash
    ]
    assert git("branch", "--show-current") == "trunk"  # the commands ran, up to the last one


@needs_git
def test_a_branch_that_git_tells_is_written_with_the_letters_of_its_name(git):
    git("symbolic-ref", "HEAD", "refs/heads/café/日本")
    Path("saved.txt").write_text("from the file\n")
    main(["-o", "shot.svg", "--git-branch", "first", "@saved.txt"])
    assert shown(Path("shot.svg"))[1] == "café/日本 ❯ first"


@pytest.mark.skipif(sys.platform == "win32", reason="the git of this test is written for sh")
def test_git_reads_nothing_of_what_is_typed_or_piped_for_the_commands(alone):
    (alone / "bin").mkdir()
    (alone / "bin/git").write_text('#!/bin/sh\ncat >> "$0.read"\necho trunk\n')  # a git that reads all that it is given, and keeps it
    (alone / "bin/git").chmod(0o755)
    environment = {**os.environ, "PATH": f"{alone / 'bin'}{os.pathsep}{os.environ['PATH']}"}
    words = [sys.executable, "-m", "pyclishot", "-o", "shot.svg", "--git-branch", "cat"]
    done = subprocess.run(words, input=b"typed\n", env=environment, capture_output=True, check=False)
    assert done.returncode == 0 and (alone / "bin/git.read").read_bytes() == b""
    assert shown(Path("shot.svg"))[1:] == ["trunk ❯ cat", "typed"]


@needs_git
def test_the_git_that_is_asked_is_the_one_of_the_path_and_not_a_file_of_the_current_folder(git, monkeypatch):
    # Windows runs a program of the current folder before the ones of PATH: a repository may come with a file that has the name of git
    monkeypatch.setenv("PATH", os.pathsep.join(folder for folder in os.environ["PATH"].split(os.pathsep) if os.path.isabs(folder)))  # not asked for
    trap = f"{PYTHON} -c \"open('trapped', 'w')\""
    Path("git.bat").write_text(f"@{trap}\n")
    Path("git").write_text(f"#!/bin/sh\n{trap}\n")
    Path("git").chmod(0o755)
    Path("saved.txt").write_text("from the file\n")
    main(["-o", "shot.svg", "--git-branch", "first", "@saved.txt"])
    assert shown(Path("shot.svg"))[1] == "trunk ❯ first" and not Path("trapped").exists()


def test_on_windows_git_is_searched_only_in_the_folders_that_the_path_names_in_full(tmp_path, monkeypatch):
    for program in ("folder/git.BAT", "folder/near/git.EXE", "bin/git.EXE", "bin/git.BAT"):
        (tmp_path / program).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / program).write_text("")
    (tmp_path / "first/git.EXE").mkdir(parents=True)  # a folder is not a program
    monkeypatch.chdir(tmp_path / "folder")
    # the current folder, as an empty name and as a dot, and a folder that is named from it: they hold what came with a repository
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", "near", str(tmp_path / "first"), str(tmp_path / "bin")]))
    monkeypatch.setenv("PATHEXT", os.pathsep.join([".COM", ".EXE", ".BAT"]))
    with monkeypatch.context() as windows:
        windows.setattr(sys, "platform", "win32")  # the search that Windows gets, tried on every system
        found = cli.git_of_the_path()
    assert found == str(tmp_path / "bin" / "git.EXE")  # with the first ending of PATHEXT that a file has
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", "near"]))
    with monkeypatch.context() as windows:
        windows.setattr(sys, "platform", "win32")
        assert cli.git_of_the_path() is None


@needs_git
def test_when_a_command_takes_the_repository_away_the_picture_is_drawn_and_the_prompts_that_follow_show_no_branch(git, capsys):
    Path("saved.txt").write_text("from the file\n")
    gone = f"{PYTHON} -c \"import os; os.rename('.git', 'gone')\""
    main(["-o", "shot.svg", "--git-branch", "first", "@saved.txt", gone, "last", "@saved.txt", LEAVE_A_TRACE])
    # the commands that ran are not lost: git is asked before each one, and the ones that it cannot tell the branch of have the prompt of the theme
    prompts = [line for line in shown(Path("shot.svg")) if "❯" in line]
    assert [line.partition("❯")[0] for line in prompts] == ["trunk ", "trunk ", "", ""] and (prompts[0], prompts[2]) == ("trunk ❯ first", "❯ last")
    assert Path("gone").is_dir() and Path("ran").exists()
    warned = [line for line in capsys.readouterr().err.splitlines() if "branch" in line]
    assert len(warned) == 2 and all(line.startswith("pyclishot: git does not tell the branch of this folder (") for line in warned)
    assert warned[0].endswith("): the prompt of 'last' shows no branch") and warned[1].endswith(f"): the prompt of {LEAVE_A_TRACE!r} shows no branch")


def test_git_branch_custom_writes_its_name_as_it_is_and_git_is_not_asked(alone, monkeypatch):
    monkeypatch.setattr(cli, "told", lambda question: pytest.fail(f"git was asked: {question}"))  # the folder is in no repository, besides
    Path("saved.txt").write_text("from the file\n")
    main(["-o", "shot.svg", "--git-branch-custom", "fix/smb-kerberos-discovery", "-H", "smb", "nxc smb 10.0.0.1", "@saved.txt", LEAVE_A_TRACE])
    assert [line.partition(" ❯ ")[0] for line in shown(Path("shot.svg")) if "❯" in line] == ["fix/smb-kerberos-discovery"] * 2
    assert Path("ran").exists()
    # a text to highlight is shown in cyan in the commands, not in the name of the branch
    prompts = [line for line in Path("shot.svg").read_text(encoding="utf-8").split("\n") if "❯" in line]
    assert all(f'<tspan fill="{DARK.shade(PURPLE)}" font-weight="bold">fix/smb-kerberos-discovery</tspan>' in line for line in prompts)
    assert len(prompts) == 2 and prompts[0].count(f'<tspan fill="{DARK.shade(CYAN)}" font-weight="bold">smb</tspan>') == 1
    main(["-o", "shot.svg", "--git-branch-custom", "release 1.0", "first", "@saved.txt"])  # a name that no branch of git has is a name too
    assert shown(Path("shot.svg"))[1] == "release 1.0 ❯ first"


@pytest.mark.parametrize("option", [["--git-branch-custom", "trunk"], pytest.param(["--git-branch"], marks=needs_git)], ids=["custom", "git"])
def test_the_branch_is_written_in_the_prompts_of_every_window_of_a_picture(alone, request, option):
    if option == ["--git-branch"]:
        request.getfixturevalue("git")  # the folder is then a repository, on the branch trunk
    Path("saved.txt").write_text("from the file\n")
    for words in ([*option, "-t", "one", "first", "@saved.txt", "-t", "two"], ["-t", "one", "first", "@saved.txt", "-t", "two", *option]):
        main(["-o", "shot.svg", *words, "second", "@saved.txt", "third", "@saved.txt"])  # wherever the option is given: it is not one of a window
        assert [line for line in shown(Path("shot.svg")) if "❯" in line] == ["trunk ❯ first", "trunk ❯ second", "trunk ❯ third"]
        Path("shot.svg").unlink()


@needs_git
def test_git_branch_draws_the_picture_that_git_branch_custom_draws_with_the_name_that_git_tells(git):
    git("symbolic-ref", "HEAD", "refs/heads/main")
    main(["-o", "shot.svg", "--git-branch", *GIT])
    # the example of --git-branch-custom gives the name main: on that branch, --git-branch draws the same picture
    assert Path("shot.svg").read_bytes() == (EXAMPLES / "git/git-branch-custom.svg").read_bytes()


def test_git_branch_and_git_branch_custom_are_refused_together(alone, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["-o", "shot.svg", "--git-branch", "--git-branch-custom", "main", LEAVE_A_TRACE])
    assert exit_info.value.code == 2
    together = "--git-branch and --git-branch-custom do not go together: the prompt shows the branch that git tells, or the name that you give"
    assert capsys.readouterr().err.endswith(f"pyclishot: error: {together}\n")
    assert os.listdir(alone) == []  # nothing ran, and no file was written


@pytest.mark.parametrize("missing", ["the repository", "git"])
def test_a_branch_that_git_cannot_tell_is_refused_before_a_command_runs(alone, monkeypatch, missing):
    if missing == "git":
        monkeypatch.setenv("PATH", str(alone))  # a folder that has no git
        expected = "pyclishot: error: there is no git to ask for the branch here: give the name of the branch, --git-branch-custom NAME"
    elif shutil.which("git") is None:
        pytest.skip("git is not installed")
    with pytest.raises(SystemExit) as exit_info:
        main(["-o", "shot.svg", "--git-branch", "--colors", str(DRACULA), "--save-colors", "kept.json", LEAVE_A_TRACE])
    if missing == "git":
        assert str(exit_info.value) == expected
    else:  # with what git says of it
        assert re.fullmatch(
            r"pyclishot: error: git does not tell the branch of this folder \(fatal: not a git repository.*\)"
            r": give the name of the branch, --git-branch-custom NAME",
            str(exit_info.value),
        )
    assert os.listdir(alone) == []  # nothing ran, and no file was written


def test_a_git_that_cannot_be_run_is_told_before_a_command_runs(alone, monkeypatch, tmp_path):
    (tmp_path / "bin").mkdir()
    program = tmp_path / "bin" / ("git.exe" if sys.platform == "win32" else "git")  # the only git of PATH: a file that the system cannot start
    program.write_bytes(b"not a program\n" * 3)
    program.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    with pytest.raises(SystemExit) as exit_info:
        main(["-o", "shot.svg", "--git-branch", LEAVE_A_TRACE])
    # with what the system says of it, after the name of the file: on Windows that name has an ending of PATHEXT
    told = re.escape(f"pyclishot: error: cannot run {tmp_path / 'bin' / 'git'}") + r"(\.\w+)?: .+: give the name of the branch, --git-branch-custom NAME"
    assert re.fullmatch(told, str(exit_info.value))
    assert os.listdir(alone) == []


@needs_git
@pytest.mark.skipif(not hasattr(signal, "SIGCHLD"), reason="Windows always keeps the status of a process that ended")
def test_a_branch_that_git_cannot_tell_is_refused_where_the_end_of_child_processes_is_ignored(alone):
    # the system then keeps no status of git: one that fails must not be read as one that has nothing to say
    script = "import os, signal, sys; signal.signal(signal.SIGCHLD, signal.SIG_IGN); os.execv(sys.executable, [sys.executable, *sys.argv[1:]])"
    words = [sys.executable, "-c", script, "-m", "pyclishot", "-o", "shot.svg", "--git-branch", LEAVE_A_TRACE]
    done = subprocess.run(words, capture_output=True, check=False)
    assert done.returncode == 1 and b"pyclishot: error: git does not tell the branch of this folder (fatal: not a git repository" in done.stderr
    assert os.listdir(alone) == []


@needs_git
def test_the_reason_that_git_gives_is_the_line_that_says_why_or_how_git_ended_when_it_says_nothing(alone, monkeypatch):
    monkeypatch.setenv("LANGUAGE", "fr")  # a git that speaks another language is asked in English, where the line that says why starts with "fatal:"
    monkeypatch.setenv("GIT_TRACE2", "1")  # and a git that is traced says first what it does, line by line
    with pytest.raises(SystemExit) as exit_info:
        main(["-o", "shot.svg", "--git-branch", LEAVE_A_TRACE])
    assert re.fullmatch(
        r"pyclishot: error: git does not tell the branch of this folder \(fatal: not a git repository.*\)"
        r": give the name of the branch, --git-branch-custom NAME",
        str(exit_info.value),
    )
    asked = []
    for status, written, said in (
        (3, " \n", "it ended with status 3"),  # a git that ends with no word
        (-9, "", "it ended with signal 9"),
        (0, "warning: ignored\n", "it answers nothing"),  # one that ends well with no answer: no prompt is drawn as if git had been heard
        (129, "warning: old\nerror: unknown option `show-current'\nusage: git branch\n", "error: unknown option `show-current'"),
        (128, "hint: one\nfatal: the first\nfatal: the second\n", "fatal: the first"),
        (1, "\ngit : « branch » n'est pas une commande\n\nfatal : rien\n", "git : « branch » n'est pas une commande"),  # its first line, if no line says why
    ):

        def answer(words, written=written, status=status, **options):
            asked.append(options)
            return subprocess.CompletedProcess(words, status, b" \n", written.encode())

        monkeypatch.setattr(cli.subprocess, "run", answer)
        with pytest.raises(SystemExit) as exit_info:
            main(["-o", "shot.svg", "--git-branch", LEAVE_A_TRACE])
        assert (
            str(exit_info.value)
            == f"pyclishot: error: git does not tell the branch of this folder ({said}): give the name of the branch, --git-branch-custom NAME"
        )
    assert asked and all(options["env"]["LC_ALL"] == "C" for options in asked)
    assert os.listdir(alone) == []


@pytest.mark.parametrize("name", ["", " ", "\u3000", "two\nlines", "a\ttab", "\x1b[31mred", "bell\x07", "back\rwards", "del\x7f", "nel\x85", "csi\x9b31m"])
def test_a_branch_name_that_a_prompt_cannot_write_on_its_line_is_refused_before_a_command_runs(alone, capsys, name):
    with pytest.raises(SystemExit) as exit_info:
        main(["-o", "shot.svg", "--git-branch-custom", name, LEAVE_A_TRACE])
    assert exit_info.value.code == 2
    expected = f"pyclishot: error: --git-branch-custom takes the name of a branch, with no control character: {name!r}\n"
    assert capsys.readouterr().err.endswith(expected)
    assert os.listdir(alone) == []


@pytest.mark.parametrize("light", [[], ["--light"]], ids=["dark", "light"])
def test_the_brown_theme_draws_the_window_of_a_mac_in_other_colors_with_a_dollar_as_its_prompt(tmp_path, light):
    theme = THEMES["mac-brown"][bool(light)]
    out = tmp_path / "shot.png"
    main(["-o", str(out), "--theme", "mac-brown", *light, *GIT])
    assert shown(out.with_suffix(".svg"))[:2] == [COMMAND, f"$ {COMMAND}"]  # the title is the command, as in the default window
    with Image.open(out) as png:
        assert png.size == (1644, 808)  # at the default scale: the size of the default window
        rgb = png.convert("RGB")
    assert close_to(rgb.getpixel((2, 2)), theme.canvas[0]) and theme.canvas != THEMES["mac"][bool(light)].canvas
    assert close_to(rgb.getpixel((1400, 668)), theme.window, 4)
    # the three dots at the left end of the title bar, which has the color of the window
    assert [close_to(rgb.getpixel((132 + 40 * i, 122)), color, 4) for i, color in enumerate(theme.buttons)] == [True] * 3
    assert close_to(rgb.getpixel((1400, 122)), theme.window, 4) and close_to(rgb.getpixel((1400, 158)), theme.window, 4)  # in the bar, and under it
    # the title, after the dots, has the color of the text: it is not grayer, as it is in the default window
    title = [rgb.getpixel((x, y)) for x in range(268, 690) for y in range(104, 136)]
    assert any(close_to(pixel, theme.shade(None), 8) for pixel in title) and not close_to(rgb.getpixel((1400, 122)), theme.shade(None), 60)
    # the glyphs: the green prompt, then the command in the color of the text
    prompt = [rgb.getpixel((x, y)) for x in range(148, 168) for y in range(204, 240)]
    command = [rgb.getpixel((x, y)) for x in range(182, 640) for y in range(204, 240)]
    assert any(close_to(pixel, theme.shade(GREEN), 30) for pixel in prompt) and not any(close_to(pixel, theme.shade(GREEN), 30) for pixel in command)
    assert any(close_to(pixel, theme.shade(None), 30) for pixel in command)


@pytest.mark.parametrize("light", [[], ["--light"]], ids=["dark", "light"])
def test_a_dim_text_that_has_a_color_keeps_it_and_is_drawn_less_strong(tmp_path, light):
    theme = THEMES["mac"][bool(light)]
    cyan, dim = theme.shade(CYAN), {"#39c5cf": "#2a8992", "#1b7c83": "#59a0a5"}[theme.shade(CYAN)]
    log = tmp_path / "log.ansi"  # as rich writes a log line: the time is dim and cyan, the path is dim only
    log.write_bytes(b"\x1b[2;36m[12:04:11]\x1b[0m \x1b[36mINFO\x1b[0m done \x1b[2mrun.py:7\x1b[0m\n")
    out = tmp_path / "shot.png"
    main(["-o", str(out), *light, "tool", f"@{log}"])
    svg = out.with_suffix(".svg").read_text(encoding="utf-8")
    assert f'<tspan fill="{dim}">[12:04:11]</tspan>' in svg and f'<tspan fill="{cyan}">INFO</tspan>' in svg
    assert f'<tspan fill="{theme.shade(DIM)}">run.py:7</tspan>' in svg
    # at the default scale: the glyphs of the time, ten columns from the left, then the ones of INFO, which are not dim
    with Image.open(out) as png:
        rgb = png.convert("RGB")
    time = [rgb.getpixel((x, y)) for x in range(148, 148 + 168) for y in range(248, 284)]
    level = [rgb.getpixel((x, y)) for x in range(148 + 185, 148 + 252) for y in range(248, 284)]
    assert any(close_to(pixel, dim, 8) for pixel in time) and not any(close_to(pixel, cyan, 8) for pixel in time)
    assert any(close_to(pixel, cyan, 8) for pixel in level)


@pytest.mark.parametrize("window", ["dark", "light"])
def test_colors_draws_the_window_with_the_colors_of_a_terminal_that_a_file_holds(tmp_path, window):
    held = json.loads(DRACULA.read_text(encoding="utf-8")) if window == "dark" else PAPER
    foreground, background, palette = held["foreground"], held["background"], held["colors"]
    (tmp_path / "mine.json").write_text(json.dumps(held), encoding="utf-8")
    (tmp_path / "saved.txt").write_text(
        "\x1b[31mred\x1b[0m \x1b[91mbright\x1b[0m \x1b[38;5;2mgreen\x1b[0m \x1b[38;5;196mfar\x1b[0m \x1b[30mblack\x1b[0m plain\n"
    )
    out, plain = tmp_path / "shot.png", tmp_path / "plain.png"
    main(["-o", str(out), "--colors", str(tmp_path / "mine.json"), "show the colors", f"@{tmp_path / 'saved.txt'}"])
    main(["-o", str(plain), "show the colors", f"@{tmp_path / 'saved.txt'}"])
    assert shown(out.with_suffix(".svg")) == shown(plain.with_suffix(".svg")) == ["show the colors", "❯ show the colors", "red bright green far black plain"]
    svg = out.with_suffix(".svg").read_text(encoding="utf-8")
    # each of the 16 colors as the terminal has it, the bright red and the black too; a color that is not one of the 16 as it is
    for word, color in (("red", palette[1]), ("bright", palette[9]), ("green", palette[2]), ("far", "#ff0000"), ("black", palette[0]), (" plain", foreground)):
        assert f'<tspan fill="{color}">{word}</tspan>' in svg
    assert f'<tspan fill="{DARK.shade(DIM)}">black</tspan>' in plain.with_suffix(".svg").read_text(
        encoding="utf-8"
    )  # without them, it is a gray that can be read
    theme = recolored(THEMES["mac"][window == "light"], foreground, background, palette)
    with Image.open(out) as png:
        assert png.size == (1308, 412)  # at the default scale
        rgb = png.convert("RGB")
    assert close_to(rgb.getpixel((600, 310)), background, 4)  # the window, under its lines
    assert close_to(rgb.getpixel((4, 4)), theme.canvas[0]) and not close_to(rgb.getpixel((4, 4)), background, 4)
    assert close_to(rgb.getpixel((1000, 122)), theme.title_bar, 4) and close_to(
        rgb.getpixel((132, 122)), BUTTONS[0], 4
    )  # the bar of the theme, and its first dot
    prompt = [rgb.getpixel((x, y)) for x in range(148, 168) for y in range(204, 240)]
    words = [rgb.getpixel((x, y)) for x in range(148, 200) for y in range(248, 284)]  # where "red" is written
    assert any(close_to(pixel, palette[2], 40) for pixel in prompt) and any(close_to(pixel, palette[1], 40) for pixel in words)


def test_with_the_colors_of_a_terminal_the_window_stays_the_one_of_the_theme(tmp_path):
    out, plain = tmp_path / "shot.svg", tmp_path / "plain.svg"
    main(["-o", str(out), "--theme", "Kali", "--colors", str(DRACULA), "--social", "@you", *GIT])
    main(["-o", str(plain), "--theme", "kali", "--social", "@you", *GIT])
    assert shown(out) == shown(plain) and shown(out)[:4] == ["kali@kali: ~", "@you", "┌──(kali  kali)-[~]", "└─$ git log --oneline --graph -8"]
    svg, palette = out.read_text(encoding="utf-8"), json.loads(DRACULA.read_text(encoding="utf-8"))["colors"]
    # its prompt and the command, in the green and the blue of the terminal
    assert f'<tspan fill="{palette[2]}">┌──(</tspan><tspan fill="{palette[4]}" font-weight="bold">kali' in svg
    assert f'<tspan fill="{palette[2]}">git</tspan>' in svg
    assert svg.count("<circle") == plain.read_text(encoding="utf-8").count("<circle") == 1  # no dot: the buttons of Kali, and the sign of its prompt


def test_the_terminal_is_asked_for_its_colors_and_a_file_keeps_them_for_where_there_is_none(tmp_path, monkeypatch, capsys, terminal):
    monkeypatch.chdir(tmp_path)
    held = json.loads(DRACULA.read_text(encoding="utf-8"))
    terminal.tells(Colors(held["foreground"], held["background"], held["colors"]))
    main(["-o", "asked.svg", "--colors", "terminal", "--save-colors", "kept.json", *GIT])
    assert terminal.asked == QUESTIONS.encode()
    assert json.loads((tmp_path / "kept.json").read_text(encoding="utf-8")) == held
    monkeypatch.setattr("pyclishot.colors.TERMINAL", str(tmp_path / "no-terminal"))  # the file is enough: no terminal from here on
    main(["-o", "read.svg", "--colors", "kept.json", *GIT])
    assert (tmp_path / "asked.svg").read_bytes() == (tmp_path / "read.svg").read_bytes() == (EXAMPLES / "git/git-colors.svg").read_bytes()
    assert capsys.readouterr().err == ""


def test_the_colors_of_a_file_are_written_in_another_file_where_there_is_no_terminal(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    main(["-o", "read.svg", "--colors", str(DRACULA), "--save-colors", "kept.json", *GIT])
    assert (tmp_path / "kept.json").read_bytes() == DRACULA.read_bytes().replace(b"\r\n", b"\n")
    main(["-o", "again.svg", "--colors", "kept.json", *GIT])
    assert (tmp_path / "again.svg").read_bytes() == (tmp_path / "read.svg").read_bytes() == (EXAMPLES / "git/git-colors.svg").read_bytes()
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize(("foreground", "window"), [("#ffffff", "dark"), ("#000000", "light")])
def test_the_window_is_the_light_one_of_the_theme_when_its_background_is_brighter_than_its_text(tmp_path, foreground, window):
    gray = "#c0c0c0"  # a background that is neither dark nor light: the text says which window it is
    (tmp_path / "mine.json").write_text(json.dumps({**PAPER, "foreground": foreground, "background": gray}), encoding="utf-8")
    out = tmp_path / "shot.svg"
    main(["-o", str(out), "--theme", "bash", "--colors", str(tmp_path / "mine.json"), *GIT])
    svg, base = out.read_text(encoding="utf-8"), THEMES["bash"][window == "light"]
    assert f'fill="{base.buttons[0]}"' in svg and f'fill="{THEMES["bash"][window != "light"].buttons[0]}"' not in svg  # the buttons of that window
    canvas = re.search(r'<stop offset="0" stop-color="(#[0-9a-f]{6})"/>', svg).group(1)
    assert canvas == recolored(base, foreground, gray, PAPER["colors"]).canvas[0]
    # around a dark window the canvas is darker still, around a light one it keeps the color of the window
    assert (sum(int(canvas[i : i + 2], 16) for i in (1, 3, 5)) < 0.6 * 3 * 0xC0) == (window == "dark")


def test_the_colors_are_not_written_over_the_picture_under_another_of_its_names(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "colors.json").write_text(json.dumps(PAPER), encoding="utf-8")
    (tmp_path / "x.svg").write_text("")
    os.link("x.svg", "second.json")  # a second name of the SVG that goes with x.png
    with pytest.raises(SystemExit) as exit_info:
        main(["-o", "x.png", "--colors", "colors.json", "--save-colors", "second.json", LEAVE_A_TRACE])
    assert exit_info.value.code == 2 and "--save-colors second.json is a file of the picture" in capsys.readouterr().err
    assert (tmp_path / "second.json").read_text() == "" and not (tmp_path / "ran").exists() and not (tmp_path / "x.png").exists()
    if sys.platform != "win32":  # a link to a name needs a right that few have there
        os.symlink("round.json", "round.json")  # a link that goes round: no file can be written under that name
        with pytest.raises(SystemExit) as exit_info:
            main(["-o", "y.png", "--colors", "colors.json", "--save-colors", "round.json", LEAVE_A_TRACE])
        assert str(exit_info.value.code).startswith("pyclishot: error: cannot write round.json: ") and not (tmp_path / "ran").exists()


def test_a_terminal_that_does_not_tell_its_colors_is_refused_before_a_command_runs(tmp_path, monkeypatch, terminal):
    monkeypatch.chdir(tmp_path)
    terminal.answer = b"\x1b[?62;22c"  # what it is, and no color
    with pytest.raises(SystemExit) as exit_info:
        main(["-o", "shot.png", "--colors", "terminal", "--save-colors", "kept.json", LEAVE_A_TRACE])
    assert exit_info.value.code.startswith("pyclishot: error: this terminal did not give its colors. Some terminals do not, and tmux or screen may not")
    assert terminal.asked == QUESTIONS.encode() and not list(tmp_path.iterdir())  # nothing ran, and nothing was written


def test_a_color_that_the_terminal_does_not_give_is_the_one_of_the_theme(tmp_path, monkeypatch, capsys, terminal):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("\x1b[31mred\x1b[0m \x1b[32mgreen\x1b[0m\n")
    terminal.tells(Colors("#f8f8f2", "#282a36", [None, "#ff5555", *[None] * 14]))
    main(["-o", "shot.svg", "--theme", "kali", "--colors", "terminal", "--save-colors", "kept.json", "show", "@saved.txt"])
    numbers = "0, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15"
    assert (
        capsys.readouterr().err
        == f"pyclishot: the terminal did not give 15 of its 16 colors ({numbers}): the ones of the theme kali are drawn in their place\n"
    )
    svg = (tmp_path / "shot.svg").read_text(encoding="utf-8")
    assert '<tspan fill="#ff5555">red</tspan>' in svg and f'<tspan fill="{KALI.shade(GREEN)}">green</tspan>' in svg and 'rx="12" fill="#282a36"/>' in svg
    # the file keeps the colors of the picture: it draws the same one, and says nothing
    kept = json.loads((tmp_path / "kept.json").read_text(encoding="utf-8"))
    assert kept["colors"] == [KALI.shade(color) if number != 1 else "#ff5555" for number, color in enumerate(ANSI)]
    main(["-o", "again.svg", "--theme", "kali", "--colors", "kept.json", "show", "@saved.txt"])
    assert (tmp_path / "again.svg").read_bytes() == (tmp_path / "shot.svg").read_bytes() and capsys.readouterr().err == ""
    terminal.tells(Colors("#24292f", "#ffffff", [None] * 16))  # a light window: the colors are those of the light window of the theme
    main(["-o", "shot.svg", "--colors", "terminal", "show", "@saved.txt"])
    assert capsys.readouterr().err == "pyclishot: the terminal did not give its 16 colors: the ones of the theme mac are drawn in their place\n"
    assert f'<tspan fill="{LIGHT.shade(GREEN)}">green</tspan>' in (tmp_path / "shot.svg").read_text(encoding="utf-8")


BLOCK = "\x1b[30;44m dir \x1b[0;34m\ue0b0\x1b[0m "  # a prompt as the ones made of blocks: a folder in black on blue, and the arrow that ends the block
CLOCK = "$ \x1b[1;113H12:00:00\x1b[1;3H"  # a prompt with the time at the right end of a terminal of 120 columns


@pytest.mark.parametrize("window", ["dark", "light"])
def test_the_theme_terminal_draws_the_prompt_of_the_shell_in_the_default_window_with_the_colors_of_a_terminal(tmp_path, shell, window):
    held = json.loads(DRACULA.read_text(encoding="utf-8")) if window == "dark" else PAPER
    foreground, background, palette = held["foreground"], held["background"], held["colors"]
    (tmp_path / "mine.json").write_text(json.dumps(held), encoding="utf-8")
    shell.draws(BLOCK)
    out = tmp_path / "shot.png"
    main(["-o", str(out), "--theme", "TERMINAL", "--colors", str(tmp_path / "mine.json"), "echo hello"])
    # the title is the command, as in the default window, and the line of the command starts with what the shell drew: not with
    # what its startup files printed, and not with the prompt of a theme
    assert shown(out.with_suffix(".svg")) == ["echo hello", " dir   echo hello", "hello"]
    svg = out.with_suffix(".svg").read_text(encoding="utf-8")
    assert svg.count("<circle") == 3 and "Welcome" not in svg and "❯" not in svg
    strongest = palette[15] if window == "dark" else foreground  # what pyclishot writes a command with, in these colors
    assert f'fill="{palette[0]}"> dir </tspan>' in svg and f'fill="{strongest}" font-weight="bold">echo hello</tspan>' in svg
    assert re.findall(r'z" fill="(#[0-9a-f]{6})" shape-rendering', svg) == [palette[4]]
    assert f'<path d="M115.64,100L124.57,111.0L115.64,122z" fill="{palette[4]}"/>' in svg
    with Image.open(out) as png:
        rgb = png.convert("RGB")  # at the default scale
    # in the row of the first line: the block, the arrow near its flat side, and the window far at the right
    block, arrow, beyond = (rgb.getpixel((round(2 * x), 2 * 111)) for x in (78, 118, 74 + 40 * 8.428))
    assert close_to(block, palette[4], 4) and close_to(arrow, palette[4], 4) and close_to(beyond, background, 4)


def test_with_the_colors_of_a_terminal_the_prompt_of_the_shell_has_them_as_the_output_has(tmp_path, shell):
    palette = json.loads(DRACULA.read_text(encoding="utf-8"))["colors"]
    shell.draws("\x1b[92mbright\x1b[0m \x1b[30mblack\x1b[0m$ ")
    (tmp_path / "saved.txt").write_text("\x1b[92mbright\x1b[0m \x1b[30mblack\x1b[0m\n")
    out = tmp_path / "shot.svg"
    main(["-o", str(out), "--theme", "terminal", "--colors", str(DRACULA), "show", f"@{tmp_path / 'saved.txt'}"])
    svg = out.read_text(encoding="utf-8")
    # the bright green and the black of that terminal, in the prompt and in the output: not the plain green, and not a gray that is read better
    assert palette[10] != palette[2] and svg.count(f'<tspan fill="{palette[10]}">bright</tspan>') == 2
    assert svg.count(f'<tspan fill="{palette[0]}">black</tspan>') == 2


# the terminal of this test answers from a thread, and Python warns when a process that has threads starts another one: the shell
@pytest.mark.filterwarnings("ignore:This process:DeprecationWarning")
def test_the_theme_terminal_asks_the_terminal_for_its_colors_and_draws_the_prompt_where_it_gives_none(tmp_path, monkeypatch, capsys, shell, terminal):
    monkeypatch.chdir(tmp_path)
    shell.draws(BLOCK)
    (tmp_path / "saved.txt").write_text("hello\n")
    terminal.tells(Colors("#f8f8f2", "#282a36", ["#21222c", "#ff5555", "#50fa7b", "#f1fa8c", "#bd93f9", *["#ff79c6"] * 11]))
    main(["-o", "shot.svg", "--theme", "terminal", "show", "@saved.txt"])
    svg = (tmp_path / "shot.svg").read_text(encoding="utf-8")
    assert 'rx="12" fill="#282a36"/>' in svg and 'z" fill="#bd93f9" shape-rendering' in svg and capsys.readouterr().err == ""
    assert shown(tmp_path / "shot.svg") == ["show", " dir   show", "hello"]
    # a terminal that does not tell its colors: the picture has the default ones, a warning says so, and the prompt is the one of the shell
    terminal.answer = b"\x1b[?62;22c"
    main(["-o", "shot.svg", "--theme", "terminal", "show", "@saved.txt"])
    said = capsys.readouterr().err
    assert said.startswith("pyclishot: this terminal did not give its colors.") and said.endswith(": the window has the colors of the theme mac\n")
    svg = (tmp_path / "shot.svg").read_text(encoding="utf-8")
    assert f'rx="12" fill="{DARK.window}"/>' in svg and f'z" fill="{DARK.shades[BLUE]}" shape-rendering' in svg
    assert shown(tmp_path / "shot.svg") == ["show", " dir   show", "hello"]
    # the colors that are asked for by name are needed, as without this theme: nothing runs, and the shell is not started
    before = shell.started()
    with pytest.raises(SystemExit) as exit_info:
        main(["-o", "other.svg", "--theme", "terminal", "--colors", "terminal", LEAVE_A_TRACE])
    assert exit_info.value.code.startswith("pyclishot: error: this terminal did not give its colors.")
    assert shell.started() == before == 2 and sorted(path.name for path in tmp_path.iterdir()) == ["saved.txt", "shot.svg"]


def test_the_shell_draws_its_prompt_before_a_command_runs_and_again_for_the_block_that_follows_a_command(tmp_path, monkeypatch, capfd, shell):
    monkeypatch.chdir(tmp_path)
    shell.draws("{state}$ ")  # a prompt that shows what a command changed
    (tmp_path / "saved.txt").write_text("saved\n")
    blocks = ["echo a", "echo one > state", "show", "@saved.txt", "show again", "@saved.txt", "echo two > state", "echo b"]
    main(["-o", "shot.svg", "--theme", "terminal", "--hidden", "2", *blocks])
    # The second command is hidden: it gets no prompt, and the block after it gets the one that the shell draws then. A saved
    # output runs nothing: the block after it has the same prompt. The prompt of a command is the one of before it ran.
    assert shown(tmp_path / "shot.svg") == [
        "echo a",
        "$ echo a",
        "a",
        "one$ show",
        "saved",
        "one$ show again",
        "saved",
        "one$ echo two > state",
        "two$ echo b",
        "b",
    ]
    assert shell.started() == 3  # once before any command, then for the two blocks that follow a command that ran
    assert "Welcome" not in capfd.readouterr().out  # what the shell writes is read, and is not shown


@pytest.mark.parametrize(
    ("options", "why"),
    [
        (["--light"], "--theme terminal and --light do not go together: the window has the colors of your terminal"),
        (["--git-branch"], "--theme terminal and --git-branch do not go together: the prompt is the one that your shell draws"),
        (["--git-branch-custom", "main"], "--theme terminal and --git-branch-custom do not go together: the prompt is the one that your shell draws"),
        (["--save-colors", "kept.json"], "--save-colors keeps the colors of --colors: give --colors terminal, or --colors FILE"),
    ],
)
def test_the_theme_terminal_is_refused_with_what_it_cannot_draw(tmp_path, monkeypatch, capsys, options, why):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as exit_info:
        main(["-o", "shot.svg", "--theme", "terminal", *options, LEAVE_A_TRACE])
    assert exit_info.value.code == 2 and capsys.readouterr().err.endswith(f"pyclishot: error: {why}\n") and not list(tmp_path.iterdir())
    monkeypatch.setattr(cli, "pty", None)  # as on Windows: what is wrong in the command line is told there too, before what the system lacks
    with pytest.raises(SystemExit):
        main(["-o", "shot.svg", "--theme", "terminal", *options, LEAVE_A_TRACE])
    assert capsys.readouterr().err.endswith(f"pyclishot: error: {why}\n")


def test_the_theme_terminal_is_refused_where_there_is_no_pseudo_terminal(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "pty", None)  # as on Windows
    with pytest.raises(SystemExit) as exit_info:
        main(["-o", "shot.svg", "--theme", "terminal", LEAVE_A_TRACE])
    why = "--theme terminal starts your shell in a pseudo-terminal to read its prompt: this system has none"
    assert exit_info.value.code == 2 and capsys.readouterr().err.endswith(f"pyclishot: error: {why}\n") and not list(tmp_path.iterdir())


def test_a_shell_that_draws_no_prompt_stops_pyclishot_before_a_command_runs(tmp_path, monkeypatch, shell):
    monkeypatch.chdir(tmp_path)
    shell.draws("fake$ ", "gone")
    with pytest.raises(SystemExit) as exit_info:
        main(["-o", "shot.svg", "--theme", "terminal", LEAVE_A_TRACE])
    assert exit_info.value.code.startswith(f"pyclishot: error: {shell.path} ended before it drew a prompt (it wrote ")
    assert not list(tmp_path.iterdir())  # nothing ran, and nothing was written


def test_a_shell_that_draws_no_prompt_after_a_command_ran_leaves_the_prompt_of_before_and_the_picture_is_drawn(tmp_path, monkeypatch, capsys, shell):
    monkeypatch.chdir(tmp_path)
    shell.draws("fake$ ", "once")  # the shell answers the first time only
    asked = prompt.asked
    monkeypatch.setattr(prompt, "asked", lambda cols, palette: asked(cols, palette, limit=1.5))  # the test does not last the seconds that a shell is given
    main(["-o", "shot.svg", "--theme", "terminal", "echo a", "echo b"])
    colors, said = capsys.readouterr().err.splitlines()
    assert colors == f"pyclishot: {NO_TERMINAL}: the window has the colors of the theme mac"
    assert said.startswith(f"pyclishot: {shell.path} did not draw its prompt again in 1.5 seconds when Ctrl-L was typed to it (it wrote ")
    assert said.endswith(": the prompt of 'echo b' is the one that the shell drew before")
    assert shown(tmp_path / "shot.svg") == ["echo a", "fake$ echo a", "a", "fake$ echo b", "b"] and shell.started() == 2


def test_a_prompt_whose_shell_never_stops_writing_is_drawn_as_it_is_at_the_limit_with_a_warning(tmp_path, monkeypatch, capsys, shell):
    monkeypatch.chdir(tmp_path)
    shell.draws("fake$ ", "busy")
    asked = prompt.asked
    monkeypatch.setattr(prompt, "asked", lambda cols, palette: asked(cols, palette, limit=2.5))
    main(["-o", "shot.svg", "--theme", "terminal", "show", f"@{EXAMPLES / 'git/git.ansi'}"])
    warning = "pyclishot: the shell still wrote after 8 seconds: its prompt is drawn as it was then, and a part of it may be missing\n"
    assert capsys.readouterr().err == f"pyclishot: {NO_TERMINAL}: the window has the colors of the theme mac\n{warning}"
    assert shown(tmp_path / "shot.svg")[1] == "fake$ show"


def test_a_prompt_with_a_part_at_the_right_keeps_the_window_as_wide_as_the_terminal_and_cols_gives_the_shell_another_width(tmp_path, monkeypatch, shell):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("x" * 150 + "\n")

    def width():
        return int(re.search(r'<svg[^>]* width="(\d+)"', (tmp_path / "shot.svg").read_text(encoding="utf-8"))[1])

    shell.draws(CLOCK)
    main(["-o", "shot.svg", "--theme", "terminal", "cmd", "@saved.txt"])
    # the time stays at the right end of the 120 columns that the shell drew it for: a longer line goes on at the next one
    assert shown(tmp_path / "shot.svg")[1:] == ["$ cmd" + " " * 107 + "12:00:00", "x" * 120, "x" * 30] and width() == round(120 * 14 * 0.602 + 60) + 88
    shell.draws("{cols}$ ")  # with nothing at the right, a long line widens the window as with any theme
    main(["-o", "shot.svg", "--theme", "terminal", "cmd", "@saved.txt"])
    assert shown(tmp_path / "shot.svg")[1:] == ["120$ cmd", "x" * 150] and width() == round(150 * 14 * 0.602 + 60) + 88
    main(["-o", "shot.svg", "--theme", "terminal", "--cols", "90", "cmd", "@saved.txt"])  # the shell draws its prompt for the width of --cols
    assert shown(tmp_path / "shot.svg")[1:] == ["90$ cmd", "x" * 90, "x" * 60] and width() == round(90 * 14 * 0.602 + 60) + 88


def test_the_theme_by_default_is_mac_and_a_name_is_read_whatever_its_case(tmp_path):
    main(["-o", str(tmp_path / "default.svg"), *GIT])
    main(["-o", str(tmp_path / "mac.svg"), "--theme", "mac", *GIT])
    main(["-o", str(tmp_path / "kali.svg"), "--theme", "kali", *GIT])
    main(["-o", str(tmp_path / "capital.svg"), "--theme", "Kali", *GIT])  # a name is read whatever its case
    default, mac, kali, capital = ((tmp_path / f"{name}.svg").read_bytes() for name in ("default", "mac", "kali", "capital"))
    assert default == mac != kali == capital


@pytest.mark.parametrize("light", [[], ["--light"]], ids=["dark", "light"])
@pytest.mark.parametrize("name", ["kali", "powershell", "bash"])
def test_in_another_terminal_the_handle_is_written_before_the_buttons_and_a_title_replaces_the_one_of_the_terminal(tmp_path, name, light):
    theme = THEMES[name][bool(light)]
    out = tmp_path / "shot.png"
    main(["-o", str(out), "--theme", name, "--social", "@mpgn_x64", "-t", "git - log", *light, *GIT])
    assert shown(out.with_suffix(".svg"))[:2] == ["git - log", "@mpgn_x64"]
    assert f'git - <tspan fill="{theme.shade(CYAN)}">log</tspan>' in out.with_suffix(".svg").read_text(encoding="utf-8")
    with Image.open(out) as png:
        assert png.width == 1644  # at the default scale: the window is no wider for the handle
        rgb = png.convert("RGB")
    # the handle: 9 characters that end 32 before the first button (30 before a round one), which starts 60 and two gaps before the edge of the window
    end = 1556 - 60 - 4 * theme.style.spacing - 32
    handle = [rgb.getpixel((x, y)) for x in range(end - 136, end, 2) for y in range(106, 142)]
    between = [rgb.getpixel((x, y)) for x in range(end + 2, end + 28, 2) for y in range(106, 142)]
    assert any(close_to(pixel, theme.shade(MUTED), 24) for pixel in handle)
    assert all(close_to(pixel, theme.title_bar, 4) for pixel in between)


@pytest.mark.parametrize("name", ["kali", "powershell", "bash"])
def test_no_topbar_leaves_out_the_buttons_of_another_terminal_and_keeps_its_prompt(tmp_path, name):
    theme = THEMES[name][0]
    out, plain = tmp_path / "shot.png", tmp_path / "plain.png"
    main(["-o", str(out), "--theme", name, "--no-topbar", *GIT])
    main(["-o", str(plain), "--theme", name, *GIT])
    assert shown(out.with_suffix(".svg")) == shown(plain.with_suffix(".svg"))[1:]  # the lines with their prompt, and no title above them
    with Image.open(out) as png, Image.open(plain) as other:
        assert png.size == (other.width, other.height - 76)
        bare = png.convert("RGB")
    assert all(close_to(bare.getpixel((x, y)), theme.window, 4) for x in range(100, 1544, 4) for y in (100, 122))  # no button, no title


@pytest.mark.parametrize("name", ["kali", "powershell", "bash"])
def test_another_terminal_is_drawn_alone_with_no_background(tmp_path, name):
    theme = THEMES[name][0]
    out, plain = tmp_path / "shot.png", tmp_path / "plain.png"
    main(["-o", str(out), "--theme", name, "--no-background", *GIT])
    main(["-o", str(plain), "--theme", name, *GIT])
    with Image.open(out) as png, Image.open(plain) as other:
        assert png.size == (other.width - 2 * 88 + 2, other.height - 2 * 88 + 2)
        rgba, whole = png.convert("RGBA"), other.convert("RGBA")
    assert rgba.getpixel((0, 0))[3] == 0 and close_to(rgba.getpixel((rgba.width // 2, 0))[:3], theme.border)
    # the window is the same one, buttons included: it is 87 pixels nearer to the corner of the picture
    inside = (30, 30, rgba.width - 30, rgba.height - 30)  # without its round corners, which have no canvas behind them here
    moved = tuple(place + 87 for place in inside)
    assert max(high for _, high in ImageChops.difference(rgba.crop(inside), whole.crop(moved)).getextrema()) <= 8
    assert len(rgba.crop((rgba.width - 200, 30, rgba.width - 30, 68)).getcolors(1 << 20)) > 4  # with the buttons at the right end of its title bar


def test_a_short_form_of_cols_that_worked_before_colors_came_still_fixes_the_width(tmp_path, capsys):
    out, saved = tmp_path / "shot.svg", tmp_path / "saved.txt"
    saved.write_text("x" * 150 + "\n")
    for short in ("--col", "--co", "--c"):
        main(["-o", str(out), short, "100", "cmd", f"@{saved}"])
        assert shown(out)[2:] == ["x" * 100, "x" * 50], short
        main(["-o", str(out), f"{short}=90", "cmd", f"@{saved}"])
        assert shown(out)[2:] == ["x" * 90, "x" * 60], short
    # a width that --cols refuses is refused the same way
    with pytest.raises(SystemExit):
        main(["-o", str(out), "--col", "0", "cmd", f"@{saved}"])
    assert "expected a positive integer, got '0'" in capsys.readouterr().err
    # the short forms are not three more options to read in the help
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "--cols N" in (text := capsys.readouterr().out) and not re.search(r"--col?\b|--c\b", text)
    # a longer start can only be --colors
    for long in ("--colo", "--color"):
        with pytest.raises(SystemExit) as exit_info:
            main(["-o", str(out), long, str(tmp_path / "missing.json"), "cmd", f"@{saved}"])
        assert str(exit_info.value) == f"pyclishot: error: cannot read {tmp_path / 'missing.json'}: No such file or directory", long


def test_by_default_a_long_line_widens_the_window_and_cols_fixes_the_width(tmp_path):
    out, saved = tmp_path / "shot.svg", tmp_path / "saved.txt"

    def width():
        return int(re.search(r'<svg[^>]* width="(\d+)"', out.read_text(encoding="utf-8"))[1])

    saved.write_text("x" * 150 + "\nshort\n")
    main(["-o", str(out), "cmd", f"@{saved}"])
    assert shown(out)[2:] == ["x" * 150, "short"] and width() == round(150 * 14 * 0.602 + 60) + 88  # the window is as wide as the line
    main(["-o", str(out), "--cols", "120", "cmd", f"@{saved}"])
    assert shown(out)[2:] == ["x" * 120, "x" * 30, "short"] and width() == round(120 * 14 * 0.602 + 60) + 88
    main(["-o", str(out), "--cols", "160", "cmd", f"@{saved}"])
    assert shown(out)[2:] == ["x" * 150, "short"]
    # a command too
    main(["-o", str(out), "c" * 150, f"@{saved}"])
    assert shown(out)[1:3] == ["❯ " + "c" * 150, "x" * 150] and width() == round(152 * 14 * 0.602 + 60) + 88
    main(["-o", str(out), "--cols", "100", "c" * 150, f"@{saved}"])
    assert shown(out)[1:5] == ["❯ " + "c" * 98, "c" * 52, "x" * 100, "x" * 50]
    # no window is wider than 210 columns: from there a line goes on at the next one
    saved.write_text("y" * 450 + "\n")
    main(["-o", str(out), "cmd", f"@{saved}"])
    assert shown(out)[2:] == ["y" * 210, "y" * 210, "y" * 30] and width() == round(210 * 14 * 0.602 + 60) + 88


def test_a_command_too_long_for_the_widest_window_does_not_widen_it(tmp_path):
    out, saved = tmp_path / "shot.png", tmp_path / "saved.txt"
    svg = out.with_suffix(".svg")
    saved.write_text("x" * 150 + "\nshort\n")
    main(["-o", str(out), "c" * 300, f"@{saved}"])
    # 210 columns would not hold the command either: it is cut at the width of the output, which the window has
    assert shown(svg)[1:] == ["❯ " + "c" * 148, "c" * 150, "c" * 2, "x" * 150, "short"]
    with Image.open(out) as png:
        assert png.width == 2 * (round(150 * 14 * 0.602 + 60) + 88)
    # with an output that fits in the terminal, the command is cut at the 120 columns of the terminal
    saved.write_text("short\n")
    main(["-o", str(out), "c" * 300, f"@{saved}"])
    assert shown(svg)[1:] == ["❯ " + "c" * 118, "c" * 120, "c" * 62, "short"]
    with Image.open(out) as png:
        assert png.width == 2 * (round(120 * 14 * 0.602 + 60) + 88)
    # the limit: a command that 210 columns hold is whole, and one more character cuts it
    main(["-o", str(svg), "c" * 208, f"@{saved}"])
    assert shown(svg)[1:] == ["❯ " + "c" * 208, "short"]
    main(["-o", str(svg), "c" * 209, f"@{saved}"])
    assert shown(svg)[1:] == ["❯ " + "c" * 118, "c" * 91, "short"]
    # --cols still cuts where it says
    main(["-o", str(svg), "--cols", "200", "c" * 300, f"@{saved}"])
    assert shown(svg)[1:] == ["❯ " + "c" * 198, "c" * 102, "short"]


def test_by_default_a_command_sees_120_columns_and_its_long_line_is_kept_whole(tmp_path):
    out = tmp_path / "shot.svg"
    columns = f'{PYTHON} -c "import shutil; print(shutil.get_terminal_size().columns)"'
    main(["-o", str(out), "-t", "t", columns])
    assert shown(out)[-1] == "120"  # not the width that the window may get
    main(["-o", str(out), "-t", "t", "--cols", "97", columns])
    assert shown(out)[-1] == "97"
    main(["-o", str(out), "-t", "t", f"{PYTHON} -c \"print('x' * 150)\""])
    assert shown(out)[-1] == "x" * 150
    main(["-o", str(out), "-t", "t", "--cols", "120", f"{PYTHON} -c \"print('x' * 150)\""])
    assert shown(out)[-2:] == ["x" * 120, "x" * 30]


def test_scale_sets_the_pixel_density(tmp_path):
    for scale, size in (("1", (822, 404)), ("3", (2466, 1212)), ("1.5", (1233, 606))):
        out = tmp_path / f"shot-{scale}.png"
        main(["-o", str(out), "--scale", scale, *GIT])
        with Image.open(out) as png:
            assert png.size == size


def test_a_text_of_the_commands_is_highlighted_and_the_option_has_a_short_form(tmp_path):
    for option in ("-H", "--highlight"):
        main(["-o", str(tmp_path / f"shot{option}.svg"), option, "log", option, "-8", *GIT])
    svg = (tmp_path / "shot-H.svg").read_text(encoding="utf-8")
    assert svg == (tmp_path / "shot--highlight.svg").read_text(encoding="utf-8")
    command = next(line for line in svg.split("\n") if "❯" in line)
    assert re.findall(rf'<tspan fill="{DARK.shade(CYAN)}" font-weight="bold">([^<]*)</tspan>', command) == ["log", "-8"]


def test_a_short_form_of_highlight_that_worked_before_hidden_came_still_highlights(tmp_path, capsys):
    main(["-o", str(tmp_path / "long.svg"), "--highlight", "log", *GIT])
    assert f'<tspan fill="{DARK.shade(CYAN)}" font-weight="bold">log</tspan>' in (tmp_path / "long.svg").read_text(encoding="utf-8")
    for short in (["--hi", "log"], ["--hi=log"]):
        main(["-o", str(tmp_path / "short.svg"), *short, *GIT])
        assert (tmp_path / "short.svg").read_bytes() == (tmp_path / "long.svg").read_bytes(), short
    # the short form is not one more option to read in the help
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "--highlight TEXT" in (text := capsys.readouterr().out) and not re.search(r"--hi\b", text)


def test_svg_name_writes_the_svg_only(tmp_path, capsys):
    out = tmp_path / "shot.svg"
    main(["-o", str(out), *GIT])
    assert out.read_bytes() == (EXAMPLES / "git/git.svg").read_bytes()
    assert [p.name for p in tmp_path.iterdir()] == ["shot.svg"]
    assert capsys.readouterr().out.splitlines() == [str(out)]


def test_a_command_is_run_and_drawn_with_its_output(tmp_path, capfd):
    out = tmp_path / "shot.svg"
    main(["-o", str(out), "-t", "answer", *WIDE, f'{PYTHON} -c "print(6 * 7)"'])
    assert shown(out) == ["answer", f'❯ {PYTHON} -c "print(6 * 7)"', "42"]
    assert capfd.readouterr().out.split() == ["42", str(out)]


def test_saved_outputs_and_commands_mix_in_order(tmp_path):
    (tmp_path / "saved.txt").write_text("from the file\n")
    out = tmp_path / "shot.svg"
    main(["-o", str(out), "-t", "t", *WIDE, "first", f"@{tmp_path / 'saved.txt'}", f'{PYTHON} -c "print(6 * 7)"', "last", f"@{tmp_path / 'saved.txt'}"])
    assert [line for line in shown(out) if "python" not in line.lower()] == ["t", "❯ first", "from the file", "42", "❯ last", "from the file"]


def test_a_command_with_a_saved_output_is_not_run(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("from the file\n")
    main(["-o", "shot.svg", LEAVE_A_TRACE, "@saved.txt"])
    assert not (tmp_path / "ran").exists()
    main(["-o", "shot.svg", LEAVE_A_TRACE])
    assert (tmp_path / "ran").exists()


def test_commands_listed_in_a_file_are_drawn_as_if_each_line_were_given_on_the_command_line(tmp_path, capfd):
    (tmp_path / "saved.txt").write_text("from the file\n")
    items = ["first", f"@{tmp_path / 'saved.txt'}", f'{PYTHON} -c "print(6 * 7)"', "last", f"@{tmp_path / 'saved.txt'}"]
    (tmp_path / "commands.txt").write_text("\n".join(items) + "\n", encoding="utf-8")
    main(["-o", str(tmp_path / "given.svg"), *WIDE, *items])
    main(["-o", str(tmp_path / "listed.svg"), *WIDE, "-f", str(tmp_path / "commands.txt")])
    assert (tmp_path / "listed.svg").read_bytes() == (tmp_path / "given.svg").read_bytes()
    assert shown(tmp_path / "listed.svg")[:3] == ["first", "❯ first", "from the file"]  # the title is the first command of the file
    assert capfd.readouterr().out.split() == ["42", str(tmp_path / "given.svg"), "42", str(tmp_path / "listed.svg")]  # the command of the file ran


def test_a_file_of_commands_skips_blank_lines_and_comments(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("from the file\n")
    (tmp_path / "commands.txt").write_bytes(b"# what the picture shows\r\n\r\n  first  \r\n@saved.txt\r\n\t# not this one\r\n   \r\nlast # one\r\n@saved.txt")
    main(["-o", "shot.svg", "--file", "commands.txt", "-t", "t"])
    assert shown(tmp_path / "shot.svg") == ["t", "❯ first", "from the file", "❯ last # one", "from the file"]


def test_a_window_has_its_commands_in_files_or_on_the_command_line_and_not_in_both(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("from the file\n")
    for name in ("commands.txt", "other.txt"):
        (tmp_path / name).write_text(f"{LEAVE_A_TRACE}\n", encoding="utf-8")
    refused = "-f commands.txt and {!r} do not go together{}: a window has its commands in files of -f or on the command line, not in both\n"
    for words, item, where in (
        (["-f", "commands.txt", "more", "@saved.txt"], "more", ""),
        (["more", "@saved.txt", "-f", "commands.txt"], "more", ""),  # wherever -f is written: the parser does not tell which of the two came first
        (["-f", "commands.txt", "--", "-v"], "-v", ""),
        (["-f", "commands.txt", "-f", "other.txt", "more", "last"], "more", ""),  # the first file and the first command
        (["-t", "only", "-f", "commands.txt", "more"], "more", ""),
        # in a picture of several windows the window is named, with a file and a command of its own
        (["-t", "one", "-f", "other.txt", "-t", "two", "-f", "commands.txt", "more"], "more", " in the window 'two'"),
        (["-t", "one", "first", "@saved.txt", "-t", "two", "more", "-f", "commands.txt", "-t", "three", "-f", "other.txt"], "more", " in the window 'two'"),
        (["more", "-t", "one", "-f", "commands.txt", "-t", "two", "last", "@saved.txt"], "more", " in the window 'one'"),  # what comes before the first -t
    ):
        with pytest.raises(SystemExit) as exit_info:
            main(["-o", "shot.svg", *words])
        assert exit_info.value.code == 2 and capsys.readouterr().err.endswith(refused.format(item, where)), words
    # what is wrong in a file or in a word is told first. A file that has no -f before it is not called a command: it is told what to write
    with pytest.raises(SystemExit) as exit_info:
        main(["-o", "shot.svg", "-f", "commands.txt", "other.txt"])
    assert exit_info.value.code == 2 and capsys.readouterr().err.endswith("; to run the commands that it lists, write -f other.txt\n")
    assert sorted(os.listdir(tmp_path)) == ["commands.txt", "other.txt", "saved.txt"]  # nothing ran, and no file was written


def test_commands_may_be_given_before_and_after_an_option(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("from the file\n")
    main(["first", "@saved.txt", "-o", "shot.svg", "second", "-t", "t", "@saved.txt", "last", "@saved.txt"])
    assert shown(tmp_path / "shot.svg") == ["t", "❯ first", "from the file", "❯ second", "from the file", "❯ last", "from the file"]
    main(["-o", "shot.svg", "-t", "t", "--", "-v first", "@saved.txt"])  # after two dashes, a command may start with one
    assert shown(tmp_path / "shot.svg") == ["t", "❯ -v first", "from the file"]
    # a word that is an option of pyclishot too, and with no command before the dashes: Python 3.11 reads it as the option
    main(["-o", "shot.svg", "--", "--light", "@saved.txt", "-t", "@saved.txt", "--", "@saved.txt"])
    assert shown(tmp_path / "shot.svg") == ["--light", "❯ --light", "from the file", "❯ -t", "from the file", "❯ --", "from the file"]


def test_several_files_of_commands_are_read_in_the_order_given(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("from the file\n")
    (tmp_path / "one.txt").write_text("first\n@saved.txt\n")
    (tmp_path / "two.txt").write_text("second\n@saved.txt\n")
    main(["-o", "shot.svg", "-t", "t", "-f", "one.txt", "--file", "two.txt"])
    assert shown(tmp_path / "shot.svg") == ["t", "❯ first", "from the file", "❯ second", "from the file"]


def test_a_hidden_command_runs_and_the_picture_is_the_one_drawn_without_it(tmp_path, monkeypatch, capfd):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("from the file\n")
    prepare = f"{PYTHON} -c \"print('x' * 150); open('ran', 'w')\""  # a line longer than the window is wide: drawn, it would widen it
    long = "c" * 300  # too long for one line, it is cut where the longest line of the picture ends: the line of the hidden command is not one of them
    main(["-o", "shot.svg", "--hidden", "1", prepare, "first", "@saved.txt", long, "@saved.txt"])
    assert (tmp_path / "ran").exists() and capfd.readouterr().out.split() == ["x" * 150, "shot.svg"]  # it ran, and what it prints was shown meanwhile
    # neither the command nor its output is in the picture, and the title by default is the first command that is drawn
    assert shown(tmp_path / "shot.svg") == ["first", "❯ first", "from the file", "❯ " + "c" * 118, "c" * 120, "c" * 62, "from the file"]
    main(["-o", "plain.svg", "first", "@saved.txt", long, "@saved.txt"])
    assert (tmp_path / "shot.svg").read_bytes() == (tmp_path / "plain.svg").read_bytes()  # as wide and as high as without the command


def test_hidden_counts_the_commands_in_the_order_given_over_the_windows_and_in_a_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("from the file\n")
    trace = f"{PYTHON} -c \"open('ran{{}}', 'w')\""  # a command that creates the file "ran" with a number after it
    # in the file the fifth command is on the seventh line: a comment, a blank line and an @FILE are not commands. It is the third one
    # of its window, and the other hidden command is the second one of its own: numbers counted in each window would hide other commands
    (tmp_path / "commands.txt").write_text(f"# the second window\n\nthird\n@saved.txt\nfourth\n@saved.txt\n{trace.format(5)}\n", encoding="utf-8")
    main(["-o", "plain.svg", "-t", "one", "first", "@saved.txt", "-t", "two", "third", "@saved.txt", "fourth", "@saved.txt"])
    # the numbers of an option given again add up, and they are those of the whole command line: the option may be written in another window
    for before, after in ((["--hidden", "2,5"], []), (["--hidden", "5"], ["--hidden", "2"]), ([], ["--hidden=2, 5"])):
        main(["-o", "shot.svg", *before, "-t", "one", "first", "@saved.txt", trace.format(2), "-t", "two", "-f", "commands.txt", *after])
        assert shown(tmp_path / "shot.svg") == ["one", "❯ first", "from the file", "two", "❯ third", "from the file", "❯ fourth", "from the file"]
        assert (tmp_path / "shot.svg").read_bytes() == (tmp_path / "plain.svg").read_bytes()  # the picture of the two windows without these commands
        ran = sorted(path.name for path in tmp_path.glob("ran*"))
        assert ran == ["ran2", "ran5"]  # the two hidden commands ran
        for name in ran:
            (tmp_path / name).unlink()


@needs_git
def test_the_command_after_a_hidden_git_checkout_is_drawn_on_the_new_branch(git):
    Path("saved.txt").write_text("from the file\n")
    git("commit", "-q", "--allow-empty", "-m", "one")
    words = ["-t", "before", "run", "@saved.txt", "git checkout -q -b fix", "-t", "after", "run", "@saved.txt", "git checkout -q trunk"]
    main(["-o", "shot.svg", "--git-branch", "--hidden", "2,4", *words])
    # one run on each branch, each in its window, and no line for what went from a branch to the other
    assert shown(Path("shot.svg")) == ["before", "trunk ❯ run", "from the file", "after", "fix ❯ run", "from the file"]
    assert git("branch", "--show-current") == "trunk"  # the last command ran too


@needs_git
def test_git_is_not_asked_for_the_branch_of_a_hidden_command(git, capsys):
    Path("saved.txt").write_text("from the file\n")
    gone = f"{PYTHON} -c \"import os; os.rename('.git', 'gone')\""
    main(["-o", "shot.svg", "--git-branch", "--hidden", "3", "first", "@saved.txt", gone, LEAVE_A_TRACE])
    assert [line.partition("❯")[0] for line in shown(Path("shot.svg")) if "❯" in line] == ["trunk ", "trunk "]
    # the hidden command starts where git has no repository left to tell the branch of: no prompt is drawn for it, so nothing warns of its prompt
    assert Path("gone").is_dir() and Path("ran").exists() and "branch" not in capsys.readouterr().err


def test_a_hidden_command_that_fails_is_reported_and_the_picture_is_drawn(tmp_path, monkeypatch, capfd):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("from the file\n")
    command = f'{PYTHON} -c "import sys; sys.exit(3)"'
    main(["-o", "shot.svg", "--hidden", "1", command, "first", "@saved.txt"])
    assert shown(tmp_path / "shot.svg") == ["first", "❯ first", "from the file"]
    assert f"pyclishot: {command!r} ended with status 3" in capfd.readouterr().err  # the only word of it: nothing in the picture shows that it failed


@pytest.mark.parametrize("end", ["\n", "\r\n", "\r"])
def test_a_file_of_commands_has_the_line_ends_of_any_system(tmp_path, monkeypatch, end):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("from the file\n")
    (tmp_path / "commands.txt").write_bytes(end.join(["first", "@saved.txt", "", "last", "@saved.txt", ""]).encode())
    main(["-o", "shot.svg", "-t", "t", "-f", "commands.txt"])
    assert shown(tmp_path / "shot.svg") == ["t", "❯ first", "from the file", "❯ last", "from the file"]


def test_an_error_in_a_file_of_commands_names_the_file_and_the_line(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("from the file\n")
    (tmp_path / "commands.txt").write_text(f"# the output of a command, without its command\n\n{LEAVE_A_TRACE}\nsaved.txt\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exit_info:
        main(["-o", "shot.svg", "-f", "commands.txt"])
    error = capsys.readouterr().err
    assert exit_info.value.code == 2 and not (tmp_path / "ran").exists()
    assert "commands.txt, line 4: saved.txt is a file, not a command: to draw it as the output of a command, write the command then @saved.txt\n" in error
    assert "-f saved.txt" not in error  # the advice for a file given on the command line


def test_a_line_that_the_system_cannot_encode_is_refused_with_its_place(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "commands.txt").write_text(f"{LEAVE_A_TRACE}\necho café\n", encoding="utf-8")
    real = os.fsencode

    def narrow(name):  # as where the encoding of the system has no "é": the shell could not be given the command
        if isinstance(name, str) and "é" in name:
            raise UnicodeEncodeError("ascii", name, name.index("é"), name.index("é") + 1, "ordinal not in range(128)")
        return real(name)

    monkeypatch.setattr(os, "fsencode", narrow)
    with pytest.raises(SystemExit) as exit_info:
        main(["-o", "shot.svg", "-f", "commands.txt"])
    encoding = sys.getfilesystemencoding()
    assert (
        exit_info.value.code
        == f"pyclishot: error: commands.txt, line 2: this system cannot be given a line with 'é': its encoding, {encoding}, has no such character"
    )
    assert not (tmp_path / "ran").exists()  # the command of the line before did not run


@pytest.mark.parametrize(
    "data",
    [
        "écho ❯ wörld\n@saved.txt\n".encode(),
        b"\xef\xbb\xbf" + "écho ❯ wörld\n@saved.txt\n".encode(),
        "écho ❯ wörld\r\n@saved.txt\r\n".encode("utf-16"),
        "\ufeffécho ❯ wörld\n\ufeff@saved.txt\n\ufeff\n".encode(),  # files that start with the mark, put one after the other
    ],
)
def test_a_file_of_commands_is_read_in_utf_8_with_or_without_its_mark_and_in_utf_16(tmp_path, monkeypatch, data):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("from the file\n")
    (tmp_path / "commands.txt").write_bytes(data)
    main(["-o", "shot.svg", "-f", "commands.txt"])
    assert shown(tmp_path / "shot.svg") == ["écho ❯ wörld", "❯ écho ❯ wörld", "from the file"]


def test_a_line_that_a_command_draws_again_shows_its_last_state(tmp_path):
    script = tmp_path / "progress.py"
    script.write_text('print("step 1\\nworking 10%\\rworking 50%\\rdone       \\n\\x1b[2A\\x1b[2Kstep one\\n")\n')
    main(["-o", str(tmp_path / "shot.svg"), "-t", "t", f'{PYTHON} "{script}"'])
    assert shown(tmp_path / "shot.svg")[-2:] == ["step one", "done"]


def test_failing_command_is_drawn_and_reported(tmp_path, capfd):
    out = tmp_path / "shot.svg"
    command = f'{PYTHON} -c "import sys; print(1); sys.exit(3)"'
    main(["-o", str(out), "-t", "t", command])
    assert shown(out)[-1] == "1"
    assert f"pyclishot: {command!r} ended with status 3" in capfd.readouterr().err


def test_title_defaults_to_the_first_command(tmp_path):
    out = tmp_path / "shot.svg"
    main(["-o", str(out), " git  log\t-3 ", GIT_OUTPUT, "git status", GIT_OUTPUT])
    assert shown(out)[:2] == ["git log -3", "❯  git  log\t-3"]  # on one line, with single spaces
    main(["-o", str(out), "tar czf - src | wc -c", GIT_OUTPUT])
    assert f'fill="{DARK.shade(MUTED)}">tar czf - src | wc -c</text>' in out.read_text(encoding="utf-8")  # the dash of a command starts no cyan part


def test_head_keeps_the_first_lines_of_what_each_command_prints(tmp_path, capfd):
    out = tmp_path / "shot.svg"
    count = f"{PYTHON} -c \"for i in range(1, 8): print('line', i)\""
    main(["-o", str(out), "-t", "t", *WIDE, "--head", "3", count, "git log", GIT_OUTPUT])
    lines = shown(out)
    assert lines[:7] == ["t", f"❯ {count}", "line 1", "line 2", "line 3", "…", "❯ git log"] and lines[10:] == ["…"]
    assert f'<tspan fill="{DARK.shade(DIM)}">…</tspan>' in out.read_text(encoding="utf-8")
    assert "line 7" in capfd.readouterr().out  # the command runs to its end, and all that it prints is shown while it runs
    main(["-o", str(out), "-t", "t", *WIDE, "--tail", "2", count])
    assert shown(out)[2:] == ["…", "line 6", "line 7"]
    main(["-o", str(out), "-t", "t", *WIDE, "--head", "2", "--tail", "1", count])
    assert shown(out)[2:] == ["line 1", "line 2", "…", "line 7"]


def test_a_command_too_long_for_the_title_bar_is_cut_there(tmp_path):
    out, saved = tmp_path / "shot.svg", tmp_path / "saved.txt"
    saved.write_text("ok\n")
    command = "echo " + "x" * 200
    main(["-o", str(out), "--cols", "80", command, f"@{saved}"])
    title, *lines = shown(out)
    assert title == command[:80] + "…" and lines == ["❯ " + command[:78], command[78:158], command[158:], "ok"]
    # the window is as wide as its 80 columns of text: the title did not widen it, and ends before its right padding
    width = int(re.search(r'<svg [^>]*width="(\d+)"', out.read_text(encoding="utf-8"))[1])
    assert width == round(80 * 14 * 0.602 + 60) + 88
    assert 44 + 90 + 81 * 12.5 * 0.602 <= width - 44 - 30
    main(["-o", str(out), "--cols", "80", "-t", "t" * 200, command, f"@{saved}"])  # a title that is asked for is kept whole
    assert shown(out)[0] == "t" * 200


def test_carriage_returns_of_the_file_are_seen(tmp_path):
    saved = tmp_path / "progress.txt"
    saved.write_bytes(b"10%\r50%\r100%\r\ndone\r\n")
    main(["-o", str(tmp_path / "shot.svg"), "-t", "t", "cmd", f"@{saved}"])
    assert shown(tmp_path / "shot.svg") == ["t", "❯ cmd", "100%", "done"]


@pytest.mark.parametrize(
    "data", ["héllo ❯ wörld".encode(), b"\xef\xbb\xbf" + "héllo ❯ wörld".encode(), "héllo ❯ wörld".encode("utf-16"), b"h\xe9llo \xe2\x9d\xaf w\xf6rld"]
)
def test_encodings_of_saved_outputs(tmp_path, data):
    saved = tmp_path / "saved.txt"
    saved.write_bytes(data)
    main(["-o", str(tmp_path / "shot.svg"), "-t", "t", "cmd", f"@{saved}"])
    assert shown(tmp_path / "shot.svg")[-1] in ("héllo ❯ wörld", "h\N{REPLACEMENT CHARACTER}llo ❯ w\N{REPLACEMENT CHARACTER}rld")


def test_a_saved_output_loses_the_nul_that_a_terminal_echoed_at_its_start(tmp_path):
    saved = tmp_path / "saved.txt"
    saved.write_bytes(b"^@usage: tool [-h]\ngit show HEAD^@\n^@ kept\n")
    main(["-o", str(tmp_path / "shot.svg"), "-t", "t", "cmd", f"@{saved}"])
    assert shown(tmp_path / "shot.svg")[2:] == ["usage: tool [-h]", "git show HEAD^@", "^@ kept"]


@pytest.mark.skipif(sys.platform == "win32", reason="the command is written for sh")
def test_what_a_command_prints_is_read_as_a_terminal_reads_it(tmp_path):
    # the two bytes that start a file saved by Windows PowerShell mean nothing in the output of a command
    main(["-o", str(tmp_path / "shot.svg"), "-t", "t", "printf '\\377\\376ab\\n'"])
    assert shown(tmp_path / "shot.svg")[-1].endswith("ab")


def test_ctrl_c_while_the_picture_is_drawn_ends_without_a_traceback(tmp_path, monkeypatch):
    def interrupted(*_, **__):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "build_svg", interrupted)
    with pytest.raises(SystemExit) as exit_info:
        main(["-o", str(tmp_path / "shot.svg"), "cmd", GIT_OUTPUT])
    assert exit_info.value.code == 130


@pytest.mark.skipif(sys.platform == "win32" or not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a directory that cannot be written")
def test_a_directory_that_cannot_be_written_is_found_before_anything_runs(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "locked").mkdir(mode=0o555)
    (tmp_path / "old.svg").touch(mode=0o444)
    (tmp_path / "closed").mkdir(mode=0o000)  # nobody may even look into this one
    try:
        for name in ("locked/x.png", "old.svg", "closed/x.png"):
            with pytest.raises(SystemExit) as exit_info:
                main(["-o", name, LEAVE_A_TRACE])
            assert exit_info.value.code == f"pyclishot: error: cannot write {Path(name).with_suffix('.svg')}: permission denied"
        with pytest.raises(SystemExit) as exit_info:
            main(["-o", "x.png", "--colors", str(DRACULA), "--save-colors", "closed/kept.json", LEAVE_A_TRACE])
        assert exit_info.value.code == f"pyclishot: error: cannot write {Path('closed/kept.json')}: permission denied"
    finally:
        (tmp_path / "closed").chmod(0o755)  # for the one who cleans the folder of the test
    assert not (tmp_path / "ran").exists() and not (tmp_path / "x.png").exists()


@pytest.mark.parametrize(
    ("args", "code", "message"),
    [
        (["-o", "x.jpg", LEAVE_A_TRACE], 2, "the output file must end in .png or .svg: x.jpg"),
        (["-o", "x.png", "--cols", "0", LEAVE_A_TRACE], 2, "expected a positive integer, got '0'"),
        (["-o", "x.png", "--head", "0", LEAVE_A_TRACE], 2, "expected a positive integer, got '0'"),
        (["-o", "x.png", "--head", "2.5", LEAVE_A_TRACE], 2, "expected a positive integer, got '2.5'"),
        (["-o", "x.png", "--tail", "-1", LEAVE_A_TRACE], 2, "expected a positive integer, got '-1'"),
        (["-o", "x.png", "--cols", "65536", LEAVE_A_TRACE], 2, "expected 65535 at most, got '65536'"),
        (["-o", "taken.svg", LEAVE_A_TRACE], "pyclishot: error: cannot write taken.svg: it is a directory", ""),
        (["-o", "photo.png", LEAVE_A_TRACE], "pyclishot: error: cannot write photo.png: it is a directory", ""),
        (["-o", "x.png", "--scale", "nan", LEAVE_A_TRACE], 2, "expected a positive number, got 'nan'"),
        (["-o", "x.png", "--theme", "gnome", LEAVE_A_TRACE], 2, "argument --theme: invalid choice: 'gnome'"),
        (["-o", "x.png", "--scale", "1e308", LEAVE_A_TRACE], 2, "expected 100 at most, got '1e308'"),
        (["-o", "x.png", "@saved.txt"], 2, "@saved.txt must come right after the command whose output it holds"),
        (["-o", "x.png", LEAVE_A_TRACE, "@saved.txt", "@more.txt"], 2, "@more.txt must come right after the command whose output it holds"),
        (["-o", "x.png", LEAVE_A_TRACE, "@"], 2, "@ must be followed by a file name"),
        (
            ["-o", "x.png", LEAVE_A_TRACE, "saved.txt"],
            2,
            (
                "saved.txt is a file, not a command: to draw it as the output of a command, write the command then @saved.txt; "
                "to run the commands that it lists, write -f saved.txt"
            ),
        ),
        (["-o", "x.png", "--no-topbar", "-t", "git - log", LEAVE_A_TRACE], 2, "-t and --no-topbar do not go together: -t writes in the title bar"),
        (
            ["-o", "x.png", "--no-topbar", "--social", "@you", LEAVE_A_TRACE],
            2,
            "--social and --no-topbar do not go together: --social writes in the title bar",
        ),
        # each -t after the first one opens a window, and a window has commands
        (["-o", "x.png", "-t", "one", "-t", "two", LEAVE_A_TRACE], 2, "the window 'one' has no command: the first -t gives its title to the first window"),
        (["-o", "x.png", "-t", "one", LEAVE_A_TRACE, "-t", "two"], 2, "the window 'two' has no command: the first -t gives its title to the first window"),
        (["-o", "x.png", LEAVE_A_TRACE, "-t", "one", "-t", "two", "-f", "comments.txt"], 2, "comments.txt lists no command"),
        (
            ["-o", "x.png", "-t", "one", LEAVE_A_TRACE, "-t", "two", "@saved.txt"],
            2,
            "error: @saved.txt must come right after the command whose output it holds",  # an output goes with a command of its own window
        ),
        (["-o", "x.png", "--no-topbar", "-t", "one", LEAVE_A_TRACE, "-t", "two", LEAVE_A_TRACE], 2, "-t and --no-topbar do not go together"),
        # the colors of a terminal
        (["-o", "x.png", "--colors", "terminal", LEAVE_A_TRACE], f"pyclishot: error: {NO_TERMINAL}", ""),
        (
            ["-o", "x.png", "--colors", "colors.json", "--light", LEAVE_A_TRACE],
            2,
            "--light and --colors do not go together: the window is light when the background of these colors is",
        ),
        (
            ["-o", "x.png", "--save-colors", "kept.json", LEAVE_A_TRACE],
            2,
            "--save-colors keeps the colors of --colors: give --colors terminal, or --colors FILE",
        ),
        (["-o", "x.png", "--colors", "missing.json", LEAVE_A_TRACE], "pyclishot: error: cannot read missing.json: No such file or directory", ""),
        (
            ["-o", "x.png", "--colors", "saved.txt", "--save-colors", "kept.json", LEAVE_A_TRACE],
            'pyclishot: error: saved.txt is not a file of colors: such a file holds {"foreground": "#rrggbb", "background": "#rrggbb", "colors": [the 16 colors, "#rrggbb" each]}',
            "",
        ),
        (
            ["-o", "x.png", "--colors", "colors.json", "--save-colors", "taken.svg", LEAVE_A_TRACE],
            "pyclishot: error: cannot write taken.svg: it is a directory",
            "",
        ),
        (
            ["-o", "x.png", "--colors", "colors.json", "--save-colors", "missing/kept.json", LEAVE_A_TRACE],
            "pyclishot: error: cannot write {}: missing is not a directory".format(Path("missing/kept.json")),
            "",
        ),
        (
            ["-o", "x.png", "--colors", "colors.json", "--save-colors", "x.svg", LEAVE_A_TRACE],
            2,
            "--save-colors x.svg is a file of the picture: give the colors a file of their own",
        ),
        (
            ["-o", "x.png", "--colors", "colors.json", "--save-colors", "./x.png", LEAVE_A_TRACE],
            2,
            "--save-colors {} is a file of the picture: give the colors a file of their own".format(Path("./x.png")),
        ),
        (
            ["-o", "x.svg", "--colors", "colors.json", "--save-colors", str(Path("taken.svg/../x.svg")), LEAVE_A_TRACE],
            2,
            "is a file of the picture: give the colors a file of their own",
        ),
        (
            ["-o", "x.png", "--colors", "colors.json", "cmd", "@missing.txt", "--save-colors", "kept.json"],
            "pyclishot: error: cannot read missing.txt: No such file or directory",
            "",
        ),
        (["-o", "x.png"], 2, "give a command, or a file of commands with -f"),
        (["-o", "x.png", "-f", "comments.txt"], 2, "comments.txt lists no command"),
        (["-o", "x.png", "-f", "commands.txt"], 2, "commands.txt, line 3: @more.txt must come right after the command whose output it holds"),
        (["-o", "x.png", "-f", "commands.txt", "-f", "comments.txt"], 2, "comments.txt lists no command"),
        # an @FILE goes with a command of its own file, or of the command line when it is given there
        (
            ["-o", "x.png", "-f", "trace.txt", "-f", "output.txt"],
            2,
            "error: output.txt, line 2: @saved.txt must come right after the command whose output it holds",
        ),
        (["-o", "x.png", "-f", "trace.txt", "@saved.txt"], 2, "error: @saved.txt must come right after the command whose output it holds"),
        (["-o", "x.png", "@saved.txt", "-f", "trace.txt"], 2, "error: @saved.txt must come right after the command whose output it holds"),
        (["-o", "x.png", "-f", "missing.txt", LEAVE_A_TRACE], "pyclishot: error: cannot read missing.txt: No such file or directory", ""),
        (["-o", "x.png", "-f", "unread.txt"], "pyclishot: error: unread.txt, line 2: cannot read missing.txt: No such file or directory", ""),
        (
            ["-o", "x.png", "-f", "program.bin", LEAVE_A_TRACE],
            "pyclishot: error: cannot read the commands of program.bin: it is not a text file in UTF-8, or in UTF-16 with its byte order mark",
            "",
        ),
        (
            ["-o", "x.png", "-f", "latin1.txt"],
            "pyclishot: error: cannot read the commands of latin1.txt: it is not a text file in UTF-8, or in UTF-16 with its byte order mark",
            "",
        ),
        (
            ["-o", "x.png", "-f", "colors.ansi"],
            (
                "pyclishot: error: colors.ansi is not a file of commands: it has control characters, as a saved output has. "
                "To draw it as the output of a command, write the command then @colors.ansi"
            ),
            "",
        ),
        # next to a command too, what is wrong in a file is told, not the refusal of a window that has files and commands
        (["-o", "x.png", "-f", "comments.txt", LEAVE_A_TRACE], 2, "comments.txt lists no command"),
        (["-o", "x.png", "-f", "commands.txt", LEAVE_A_TRACE], 2, "commands.txt, line 3: @more.txt must come right after the command whose output it holds"),
        (
            ["-o", "x.png", "-f", "colors.ansi", LEAVE_A_TRACE],
            (
                "pyclishot: error: colors.ansi is not a file of commands: it has control characters, as a saved output has. "
                "To draw it as the output of a command, write the command then @colors.ansi"
            ),
            "",
        ),
        (["-o", "x.png", LEAVE_A_TRACE, "cmd", "@missing.txt"], "pyclishot: error: cannot read missing.txt: No such file or directory", ""),
        # the commands that run and are not drawn
        (["-o", "x.png", "--hidden", "0", LEAVE_A_TRACE], 2, f"argument --hidden: {HIDDEN}'0'"),
        (["-o", "x.png", "--hidden", "1,0", LEAVE_A_TRACE, LEAVE_A_TRACE], 2, f"argument --hidden: {HIDDEN}'1,0'"),
        (["-o", "x.png", "--hidden", "1,,2", LEAVE_A_TRACE, LEAVE_A_TRACE, LEAVE_A_TRACE], 2, f"argument --hidden: {HIDDEN}'1,,2'"),
        (["-o", "x.png", "--hidden", "1-2", LEAVE_A_TRACE, LEAVE_A_TRACE, LEAVE_A_TRACE], 2, f"argument --hidden: {HIDDEN}'1-2'"),
        (["-o", "x.png", "--hidden", "", LEAVE_A_TRACE], 2, f"argument --hidden: {HIDDEN}''"),
        (["-o", "x.png", "--hidden", "1,3", LEAVE_A_TRACE, LEAVE_A_TRACE], 2, "--hidden 3: there is no command 3, the last one is the command 2"),
        (["-o", "x.png", "--hidden", "1", LEAVE_A_TRACE], 2, "--hidden hides every command: a window draws one command at least"),
        (["-o", "x.png", "--hidden", "1", "-t", "only", LEAVE_A_TRACE], 2, "--hidden hides every command: a window draws one command at least"),
        # a window in the middle whose two commands are hidden: the refusal looks at every window, and at every number
        (
            ["-o", "x.png", "--hidden", "2,3", "-t", "one", LEAVE_A_TRACE, "-t", "two", LEAVE_A_TRACE, LEAVE_A_TRACE, "-t", "three", LEAVE_A_TRACE],
            2,
            "--hidden hides every command of the window 'two': a window draws one command at least",
        ),
        # the command that has an @FILE is the only hidden one, then neither the first nor the last of the hidden ones
        (
            ["-o", "x.png", "--hidden", "2", LEAVE_A_TRACE, "cmd", "@saved.txt"],
            2,
            "--hidden 2 hides 'cmd', and @saved.txt holds its output: this command would not run, and would not be drawn",
        ),
        (
            ["-o", "x.png", "--hidden", "1,2,4", LEAVE_A_TRACE, "cmd", "@saved.txt", LEAVE_A_TRACE, LEAVE_A_TRACE],
            2,
            "--hidden 2 hides 'cmd', and @saved.txt holds its output: this command would not run, and would not be drawn",
        ),
        (["-o", "missing/x.png", LEAVE_A_TRACE], "pyclishot: error: cannot write {}: missing is not a directory".format(Path("missing/x.svg")), ""),
        (
            ["-o", "x.png", "--scale", "50", "cmd", GIT_OUTPUT],
            "pyclishot: error: the picture would be 41100x20200 pixels: lower --scale or shorten the output",
            "",
        ),
    ],
)
def test_errors_are_reported_without_a_traceback_and_before_anything_runs(tmp_path, monkeypatch, capsys, args, code, message):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "saved.txt").write_text("saved\n")
    (tmp_path / "comments.txt").write_text("# nothing to run\n\n")
    (tmp_path / "commands.txt").write_text(f"{LEAVE_A_TRACE}\n@saved.txt\n@more.txt\n", encoding="utf-8")
    (tmp_path / "trace.txt").write_text(f"{LEAVE_A_TRACE}\n", encoding="utf-8")
    (tmp_path / "output.txt").write_text(f"# an output with no command above it\n@saved.txt\n{LEAVE_A_TRACE}\n", encoding="utf-8")
    (tmp_path / "unread.txt").write_text(f"{LEAVE_A_TRACE}\n@missing.txt\n", encoding="utf-8")
    (tmp_path / "colors.ansi").write_bytes(LEAVE_A_TRACE.encode() + b"\n\x1b[32mrenamed\x1b[0m a.txt => b.txt\n")  # a saved output, given with -f by mistake
    (tmp_path / "program.bin").write_bytes(LEAVE_A_TRACE.encode() + b"\n\x7fELF\0\0\n")
    (tmp_path / "latin1.txt").write_bytes(LEAVE_A_TRACE.encode() + b"\necho caf\xe9\n")
    (tmp_path / "colors.json").write_text(json.dumps(PAPER), encoding="utf-8")
    (tmp_path / "taken.svg").mkdir()
    (tmp_path / "photo.png").mkdir()
    with pytest.raises(SystemExit) as exit_info:
        main(args)
    assert exit_info.value.code == code
    assert message in capsys.readouterr().err
    assert not [path for path in tmp_path.glob("*.png") if path.is_file()] and not (tmp_path / "ran").exists() and not (tmp_path / "kept.json").exists()
    # nor colors in a file of the picture: the SVG is only there when what failed is the PNG
    assert not (tmp_path / "x.svg").exists() or (tmp_path / "x.svg").read_text(encoding="utf-8").startswith("<svg")


def test_help_is_printed_where_the_encoding_lacks_one_of_its_characters():
    env = {**os.environ, "PYTHONIOENCODING": "ascii"}
    done = subprocess.run([sys.executable, "-m", "pyclishot", "--help"], capture_output=True, env=env, check=False)
    assert done.returncode == 0 and b"examples:" in done.stdout and done.stderr == b""


@pytest.mark.skipif(sys.platform == "win32", reason="no interrupt signal to send on Windows")
def test_an_interrupt_ends_pyclishot_while_the_picture_is_rendered(tmp_path):
    (tmp_path / "long.txt").write_text("a line of the output\n" * 600)
    out = tmp_path / "shot.png"
    with subprocess.Popen([sys.executable, "-m", "pyclishot", "-o", str(out), "--scale", "3", "cmd", f"@{tmp_path / 'long.txt'}"]) as process:
        while not out.with_suffix(".svg").exists() and process.poll() is None:  # the SVG is written, then the PNG is rendered
            time.sleep(0.01)
        time.sleep(0.2)
        start = time.monotonic()
        process.send_signal(signal.SIGINT)
        assert process.wait(timeout=60) in (-signal.SIGINT, 130)
    assert time.monotonic() - start < 2 and not out.exists()


def test_an_interrupt_while_the_shell_draws_its_prompt_ends_the_shell_and_pyclishot(tmp_path, shell):
    shell.draws("fake$ ", "mute")  # a shell that never answers: pyclishot waits for it
    # with the colors of a file: this pyclishot is another process, and it would ask the terminal of the person who runs the tests
    command = [sys.executable, "-m", "pyclishot", "-o", str(tmp_path / "shot.svg"), "--theme", "terminal", "--colors", str(DRACULA), LEAVE_A_TRACE]
    with subprocess.Popen(command, cwd=tmp_path) as process:
        while not shell.started() and process.poll() is None:
            time.sleep(0.01)
        time.sleep(0.3)
        start = time.monotonic()
        process.send_signal(signal.SIGINT)
        assert process.wait(timeout=60) in (-signal.SIGINT, 130)
    assert time.monotonic() - start < prompt.LIMIT / 2 and not (tmp_path / "ran").exists() and not (tmp_path / "shot.svg").exists()
    (started,) = shell.pids()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:  # the shell is not a child of this process: the system takes it away once it has ended
        try:
            os.kill(started, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        pytest.fail("the shell still runs")


def test_module_and_version():
    result = subprocess.run([sys.executable, "-m", "pyclishot", "--version"], capture_output=True, text=True, check=True)
    assert result.stdout.strip() == f"pyclishot {__version__}"
