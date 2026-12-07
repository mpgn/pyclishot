"""Draws the cover of the README: four windows one over the other, each with another command in the window of another terminal.

    uv run python examples/cover/cover.py

Each window is the one that the command line draws with the options of WINDOWS, from a saved output of examples/. The script puts the four
on one canvas, writes the name of the tool in the corner that they leave free, then writes cover.svg and cover.png next to itself.

The window of Kali has emoji, Japanese and Korean, which each machine draws with its own fonts: draw the cover on a machine that has fonts for them.
"""

import contextlib
import io
import re
import tempfile
from pathlib import Path

from pyclishot.cli import main
from pyclishot.render import png_size, svg_to_png
from pyclishot.theme import DARK, FONT_FAMILY, GREEN, OUTER, WHITE

HERE = Path(__file__).parent
EXAMPLES = HERE.parent
# from the back to the front: the options of a window, its command, and the saved output that stands for what the command prints
WINDOWS = [
    # the end of the output only: its first lines are long, and would make this window much wider than the others
    (["--theme", "bash", "--tail", "10"], 'git grep -n "^def " src/pyclishot/cli.py', "grep/grep.ansi"),
    (["--theme", "kali", "--light", "-t", "Unicode support - emoji, accents, 日本語, 한국어"], "./build-docs.sh", "unicode/docs.ansi"),
    (["--theme", "powershell", "--cols", "110", "--head", "6", "--tail", "3"], "pytest --no-header -v tests/test_svg.py", "pytest/pytest.ansi"),
    (["--social", "@mpgn_x64"], "git log --oneline --graph -8", "git/git.ansi"),
]
MARGIN = 64  # between the windows and the edge of the picture
STEP = (150, 118)  # from a window to the next one: the title bar, the prompt and the start of the first lines of each window stay in view
NAME_SIZE = 60
SCALE = 2  # the one of the command line


def drawn(options: list[str], command: str, output: str) -> tuple[str, int, int]:
    """The window that `pyclishot OPTIONS COMMAND @OUTPUT` draws, without the canvas behind it: its SVG elements, then its width and its height.

    The window is at (OUTER, OUTER) of these elements, as in a picture of pyclishot, with its glow around it.
    """
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "window.svg"
        with contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO())):  # the command line says which file it wrote, in bytes
            main(["-o", str(out), *options, command, f"@{EXAMPLES / output}"])
        root, *rows, _ = out.read_text(encoding="utf-8").split("\n")
    # a picture starts with its canvas: the gradient, then the rectangle that it fills. The cover has its own
    assert rows[0] == "<defs>" and rows[2] == "</defs>" and rows[3].endswith(' fill="url(#bg)"/>'), rows[:4]
    width, height = (int(number) for number in re.findall(r' (?:width|height)="(\d+)"', root))
    return "\n".join(rows[4:]), width - 2 * OUTER, height - 2 * OUTER


def cover() -> tuple[str, int, int]:
    """The SVG of the cover, then its width and its height."""
    windows = [drawn(*window) for window in WINDOWS]
    corners = [(MARGIN + i * STEP[0], MARGIN + i * STEP[1]) for i in range(len(windows))]
    width = max(x + w for (x, _), (_, w, _) in zip(corners, windows, strict=True)) + MARGIN
    height = max(y + h for (_, y), (_, _, h) in zip(corners, windows, strict=True)) + MARGIN
    canvas = "".join(f'<stop offset="{i}" stop-color="{color}"/>' for i, color in enumerate(DARK.canvas))
    rows = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="\'{FONT_FAMILY}\',monospace">',
        "<defs>",
        f'<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">{canvas}</linearGradient>',
        "</defs>",
        f'<rect width="{width}" height="{height}" fill="url(#bg)"/>',
    ]
    for (x, y), (elements, _, _) in zip(corners, windows, strict=True):
        rows += [f'<g transform="translate({x - OUTER} {y - OUTER})">', elements, "</g>"]
    # the name, as a command at the prompt of pyclishot, in the middle of the free corner: at the right of the first window, above the third one
    free = (corners[0][0] + windows[0][1], MARGIN, width - MARGIN, corners[2][1])
    x, y = (free[0] + free[2]) // 2, (free[1] + free[3]) // 2 + NAME_SIZE // 3
    prompt, name = (f'<tspan fill="{DARK.shade(color)}">{text}</tspan>' for color, text in ((GREEN, "❯"), (WHITE, " pyclishot")))
    rows.append(f'<text x="{x}" y="{y}" font-size="{NAME_SIZE}" font-weight="bold" text-anchor="middle" xml:space="preserve">{prompt}{name}</text>')
    return "\n".join([*rows, "</svg>"]), width, height


def write(folder: Path) -> tuple[Path, Path]:
    """Writes cover.svg and cover.png in a folder, and gives the two files."""
    svg, _, _ = cover()
    files = folder / "cover.svg", folder / "cover.png"
    files[0].write_text(svg, encoding="utf-8", newline="\n")  # the same bytes on every system, as for a picture of pyclishot
    files[1].write_bytes(svg_to_png(svg, SCALE))
    return files


if __name__ == "__main__":
    svg_file, png_file = write(HERE)
    print(svg_file)
    print("{} {}x{}".format(png_file, *png_size(png_file.read_bytes())))
