"""Command line interface."""

import argparse
import contextlib
import math
import os
import re
import shutil
import signal
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from . import __version__
from .render import png_size, svg_to_png
from .run import handled, run, show
from .svg import build_svg
from .terminal import window
from .theme import THEMES

MAX_PIXELS = 100_000_000  # refuse to rasterize more than this: memory and time grow with the pixel count
MAX_COLS = 65535  # the widest terminal that the system can tell a program about
COLS = 120  # the width of the terminal that a command sees, unless --cols fixes another one
WIDEST = 210  # without --cols, a line longer than the terminal widens the window instead of going on at the next line: up to this many columns
MAX_SCALE = 100  # the smallest window is over the limit of pixels well before
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")  # what a text does not hold: the escape that starts a color, for example

USAGE = "%(prog)s -o FILE [-t TITLE] [-H TEXT]... [--head N] [--tail N] [--cols N] [--scale N] [--theme NAME] [--light] [--no-background] [--no-topbar] [--social HANDLE] [-f FILE]... [COMMAND [@FILE]]..."
EXAMPLES = """\
examples:
  pyclishot -o git.png "git log --oneline --graph -8"
  pyclishot -o scan.png -t "nmap - lab" "nmap -sV 10.0.0.5" @scan.txt
  pyclishot -o demo.png -f commands.txt
"""


def positive(kind: Callable[[str], float], name: str, most: float = math.inf) -> Callable[[str], float]:
    def convert(value: str) -> float:
        try:
            number = kind(value)
        except ValueError:
            number = 0
        if not 0 < number < math.inf:
            raise argparse.ArgumentTypeError(f"expected a positive {name}, got {value!r}")
        if number > most:
            raise argparse.ArgumentTypeError(f"expected {most} at most, got {value!r}")
        return number

    return convert


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pyclishot",
        usage=USAGE,
        description="Run commands and draw what they print as a PNG screenshot of a terminal window.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("-o", "--out", required=True, metavar="FILE", help="output PNG, an SVG is written next to it (with a .svg name, only the SVG is written)")
    p.add_argument(
        "-f",
        "--file",
        action="append",
        default=[],
        metavar="FILE",
        help="read the commands from FILE, one per line and with no quotes around them, as if each line were given here: "
        "a line may be @FILE, blank lines and lines that start with # are skipped (repeatable)",
    )
    p.add_argument(
        "-t",
        "--title",
        help='window title, e.g. "git - log": the part after " - " is cyan (default: the first command, or the title that the terminal of --theme has)',
    )
    p.add_argument(
        "-H",
        "--highlight",
        action="append",
        default=[],
        metavar="TEXT",
        help="text shown in cyan where a command contains it, e.g. an image name (repeatable; a text that starts with a dash is written --highlight=TEXT)",
    )
    p.add_argument("--head", type=positive(int, "integer"), metavar="N", help="draw the first N lines only of what each command prints")
    p.add_argument("--tail", type=positive(int, "integer"), metavar="N", help="draw the last N lines only; with --head, the first lines and the last ones")
    p.add_argument(
        "--cols",
        type=positive(int, "integer", MAX_COLS),
        metavar="N",
        help="fix the width of the terminal at N columns: the commands see it, and a longer line goes on at the next line "
        f"(default: the commands see {COLS} columns, and a longer line widens the window instead, up to {WIDEST} columns)",
    )
    p.add_argument("--scale", type=positive(float, "number", MAX_SCALE), default=2, metavar="N", help="PNG pixels per SVG unit (default: 2)")
    p.add_argument(
        "--theme",
        type=str.lower,  # Kali and PowerShell are names too
        choices=list(THEMES),
        default="mac",
        metavar="NAME",
        help=f"the terminal that the window looks like: {', '.join(THEMES)} (default: mac). "
        "Each has its title bar, its prompt before a command and its colors; the commands still run in your own shell",
    )
    p.add_argument("--light", action="store_true", help="draw a light window: dark text on white")
    p.add_argument(
        "--no-background",
        dest="background",
        action="store_false",
        help="draw the window alone, with no gradient and no glow around it: the PNG is transparent around its corners",
    )
    p.add_argument(
        "--no-topbar",
        dest="topbar",
        action="store_false",
        help="draw the window with no title bar: no dots and no title above the lines (not with -t or --social, which write in that bar)",
    )
    p.add_argument("--social", default="", metavar="HANDLE", help='your handle on a social network, e.g. "@you": written at the right end of the title bar')
    p.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument(
        "blocks",
        nargs="*",
        metavar="COMMAND [@FILE]",
        help="a command, run by your shell and drawn with what it prints. To draw an output that you saved in a file, without running the command, "
        'write @FILE after the command: "nmap -sV host" @scan.txt. Give at least one command, here or in the file of -f',
    )
    return p


def parse_blocks(parser: argparse.ArgumentParser, items: Sequence[tuple[str, str | None]]) -> list[tuple[str, str | None, str]]:
    """Pair each command with the file given after it as @FILE, if any: a block is the command, this file or None, and what starts an error about the file.

    An item comes with the place where a file of commands gives it, or None when the command line gives it: an error starts with that place.
    The items are those of one file of commands, or those of the command line: an @FILE goes with a command of its own file.
    """
    blocks: list[tuple[str, str | None, str]] = []
    for item, place in items:
        where = f"{place}: " if place else ""
        if item.startswith("@"):
            if item == "@":
                parser.error(f"{where}@ must be followed by a file name")
            if not blocks or blocks[-1][1] is not None:
                parser.error(f"{where}{item} must come right after the command whose output it holds")
            blocks[-1] = (blocks[-1][0], item[1:], where)
        elif os.path.isfile(item) and shutil.which(item) is None:
            advice = "" if place else f"; to run the commands that it lists, write -f {item}"  # a line of a file of commands is not the place for -f
            parser.error(f"{where}{item} is a file, not a command: to draw it as the output of a command, write the command then @{item}{advice}")
        else:
            blocks.append((item, None, ""))
    return blocks


def decoded(data: bytes, errors: str = "replace") -> str:
    """The text that a file holds. What is not text becomes the replacement character, or with "strict" as `errors` it is refused."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):  # UTF-16, as written by a redirection in Windows PowerShell 5
        return data.decode("utf-16", errors=errors)
    return data.decode("utf-8-sig", errors=errors)


def saved(data: bytes) -> str:
    """The text of an output that was saved in a file."""
    return decoded(data).removeprefix("^@")  # the NUL that a capture of `docker run -it` starts with, as the terminal echoed it


def listed(path: str) -> list[tuple[str, str]]:
    """What the file of commands `path` lists, one item per line, each with its place ("FILE, line N"): a command, or the @FILE of the command above it.

    The items are what the command line would hold, without the spaces around them. Blank lines are skipped, and so are the lines that start with #:
    a shell would not run them either. These lines are run, not only drawn: a file that may not hold the text that its author wrote is refused, where
    a saved output is read as well as it can be. A file with control characters is refused too: it is a saved output, given here by mistake.
    """
    try:
        data = Path(path).read_bytes()
    except OSError as e:
        fail(f"cannot read {path}: {e.strerror}")
    try:
        text = decoded(data, errors="strict")
    except UnicodeDecodeError:  # Latin-1 for example: "café" would be run with another character in place of its "é"
        text = None
    if text is None or "\0" in text:  # a picture or a program has NUL characters
        fail(f"cannot read the commands of {path}: it is not a text file in UTF-8, or in UTF-16 with its byte order mark")
    if CONTROL.search(text):  # the shell would run each line of it: a line with ">" empties a file
        fail(
            f"{path} is not a file of commands: it has control characters, as a saved output has. "
            f"To draw it as the output of a command, write the command then @{path}"
        )
    items = []
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")  # the line ends of any system
    for number, line in enumerate(lines, 1):
        item = line.strip().removeprefix("\ufeff").lstrip()  # the mark that starts a file, in a file that was put after another one
        if not item or item.startswith("#"):
            continue
        place = f"{path}, line {number}"
        try:
            os.fsencode(item)
        except UnicodeEncodeError as e:  # the command would not start, and nothing would say why
            fail(f"{place}: this system cannot be given a line with {item[e.start]!r}: its encoding, {sys.getfilesystemencoding()}, has no such character")
        items.append((item, place))
    return items


def fail(message: str) -> None:
    raise SystemExit(f"pyclishot: error: {message}")


def say(line: str = "") -> None:
    """Write a line on the standard output. That nobody reads it is not an error."""
    if sys.stdout is not None:
        show((line + os.linesep).encode(sys.stdout.encoding or "utf-8", errors="replace"))


def warn(line: str) -> None:
    """Write a line on the standard error. That nobody reads it is not an error."""
    if sys.stderr is None:  # closed when pyclishot started: print() would write on the standard output instead
        return
    try:
        print(line, file=sys.stderr, flush=True)
    except OSError:  # what could not be written is not tried again when pyclishot ends
        with open(os.devnull, "w") as nowhere:
            os.dup2(nowhere.fileno(), sys.stderr.fileno())


def record(command: str, cols: int) -> str:
    """Run a command and return what it printed."""
    try:
        output, status = run(command, cols)
    except OSError as e:
        fail(f"cannot run {command!r}: {e.strerror or e}")
    if output and not output.endswith(b"\n"):
        say()
    if status:
        warn(f"pyclishot: {command!r} " + (f"ended with status {status}" if status > 0 else f"was stopped by signal {-status}"))
    return output.decode("utf-8", errors="replace")


def writable(path: Path) -> None:
    """Stop here if the file `path` cannot be written, rather than once the commands have run."""
    if not path.parent.is_dir():
        fail(f"cannot write {path}: {path.parent} is not a directory")
    if path.is_dir():
        fail(f"cannot write {path}: it is a directory")
    if not os.access(path if path.exists() else path.parent, os.W_OK):
        fail(f"cannot write {path}: permission denied")


def main(argv: Sequence[str] | None = None) -> None:
    if sys.stdout is not None:
        with contextlib.suppress(AttributeError, OSError, ValueError):  # not a text file of Python
            sys.stdout.reconfigure(errors="replace")  # the help is printed too where the encoding lacks one of its characters
    try:
        draw(argv)
    except KeyboardInterrupt:  # Ctrl-C while no command runs
        raise SystemExit(130) from None


def draw(argv: Sequence[str] | None) -> None:
    parser = build_parser()
    args = parser.parse_intermixed_args(argv)  # a command may come after an option as well as before it
    sources: list[list[tuple[str, str | None]]] = []
    for path in args.file:  # the commands of the files come first, in the order of the files
        lines = listed(path)
        if not lines:
            parser.error(f"{path} lists no command")
        sources.append(lines)
    sources.append([(item, None) for item in args.blocks])
    blocks = [block for items in sources for block in parse_blocks(parser, items)]  # source by source: an @FILE does not reach a command of another file
    if not blocks:
        parser.error("give a command, or a file of commands with -f")
    for option, given in (("-t", args.title is not None), ("--social", bool(args.social))):
        if given and not args.topbar:
            parser.error(f"{option} and --no-topbar do not go together: {option} writes in the title bar")
    out = Path(args.out)
    kind = out.suffix.lower()
    if kind not in (".png", ".svg"):
        parser.error(f"the output file must end in .png or .svg: {args.out}")
    svg_path = out if kind == ".svg" else out.with_suffix(".svg")

    # what can fail is checked before a command runs
    for path in dict.fromkeys([svg_path, out]):
        writable(path)
    outputs: list[str | None] = []
    for _, path, where in blocks:
        try:
            outputs.append(None if path is None else saved(Path(path).read_bytes()))  # bytes: text mode would turn the carriage returns into line feeds
        except OSError as e:
            fail(f"{where}cannot read {path}: {e.strerror}")
    cols, widest = (COLS, WIDEST) if args.cols is None else (args.cols, None)  # a width that is asked for is kept: no line widens the window
    shown = [(command, record(command, cols) if output is None else output) for (command, _, _), output in zip(blocks, outputs, strict=True)]

    theme = THEMES[args.theme][args.light]
    lines = window(shown, args.highlight, cols, args.head, args.tail, widest, theme)
    # by default the title of the terminal that the theme looks like, or the first command on one line: it is cut to the width of the window
    title = (theme.style.title or " ".join(blocks[0][0].split())) if args.title is None else args.title
    svg, width, height = build_svg(lines, title, fit=args.title is None, theme=theme, background=args.background, social=args.social, title_bar=args.topbar)
    try:
        svg_path.write_text(svg, encoding="utf-8", newline="\n")
    except OSError as e:
        fail(f"cannot write {svg_path}: {e.strerror}")
    if kind == ".svg":
        say(str(svg_path))
        return

    size = round(width * args.scale), round(height * args.scale)
    if size[0] * size[1] > MAX_PIXELS:
        fail(f"the picture would be {size[0]}x{size[1]} pixels: lower --scale or shorten the output")
    try:
        with handled({"SIGINT": signal.SIG_DFL}):  # the renderer does not look at what Python was told: Ctrl-C ends pyclishot at once
            png = svg_to_png(svg, args.scale)
    except ValueError as e:
        fail(f"cannot render {svg_path}: {e}")
    try:
        out.write_bytes(png)
    except OSError as e:
        fail(f"cannot write {out}: {e.strerror}")
    say("{} {}x{}".format(out, *png_size(png)))
