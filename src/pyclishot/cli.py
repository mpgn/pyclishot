"""Command line interface."""

import argparse
import contextlib
import math
import os
import re
import shutil
import signal
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import __version__, colors, leaks, prompt, tools
from .blur import Blur
from .render import png_size, svg_to_png
from .run import handled, pty, run, show
from .svg import build_svg
from .terminal import Prompt, windows
from .theme import ANSI, THEMES, Theme, light, recolored

MAX_PIXELS = 100_000_000  # refuse to rasterize more than this: memory and time grow with the pixel count
MAX_COLS = 65535  # the widest terminal that the system can tell a program about
COLS = 120  # the width of the terminal that a command sees, unless --cols fixes another one
WIDEST = 210  # without --cols, a line longer than the terminal widens the window instead of going on at the next line: up to this many columns
SCALE = 2  # PNG pixels per SVG unit
MAX_SCALE = 100  # the smallest window is over the limit of pixels well before
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")  # what a text does not hold: the escape that starts a color, for example
UNPRINTED = re.compile(r"[\x00-\x1f\x7f-\x9f]")  # what one line of a text does not hold: the same, and what ends a line or moves along it
TERMINAL = "terminal"  # the theme that is the terminal of the user: the default window, with the colors of that terminal and the prompt of its shell
DEFAULT_THEME = "mac"

USAGE = "%(prog)s -o FILE [-t TITLE]... [-H TEXT]... [--head N] [--tail N] [--hidden N[,N...]]... [--cols N] [--scale N] [--theme NAME] [--light] [--colors terminal|FILE] [--save-colors FILE] [--git-branch] [--git-branch-custom NAME] [--no-background] [--no-topbar] [--social HANDLE] [--blur TEXT]... [--blur-auto] [--blur-target] [-f FILE]... [COMMAND [@FILE]]..."
EXAMPLES = """\
examples:
  pyclishot -o git.png "git log --oneline --graph -8"
  pyclishot -o scan.png -t "nmap - lab" "nmap -sV 10.0.0.5" @scan.txt
  pyclishot -o demo.png -f commands.txt
  pyclishot -o fix.png -t "before" "pytest -q" @before.txt -t "after" "pytest -q" @after.txt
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


def numbers(value: str) -> list[int]:
    """The numbers of commands that --hidden takes: "2,4" is the second command and the fourth one."""
    try:
        found = [int(item) for item in value.split(",")]
    except ValueError:  # an empty item too: "2,,4"
        found = []
    if not found or min(found) < 1:
        raise argparse.ArgumentTypeError(f"expected the numbers of the commands to hide, counted from 1 and with commas between them, got {value!r}")
    return found


def build_parser(part: bool = False) -> argparse.ArgumentParser:
    """The parser of the command line. With `part`, the one of a part of it, which gives the commands of one window: -o may be in another part."""
    p = argparse.ArgumentParser(
        prog="pyclishot",
        usage=USAGE,
        description="Run commands and draw what they print as a PNG screenshot of a terminal window.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "-o", "--out", required=not part, metavar="FILE", help="output PNG, an SVG is written next to it (with a .svg name, only the SVG is written)"
    )
    p.add_argument(
        "-f",
        "--file",
        action="append",
        default=[],
        metavar="FILE",
        help="read the commands from FILE, one per line and with no quotes around them, as if each line were given here: "
        "a line may be @FILE, blank lines and lines that start with # are skipped (repeatable; not with commands given here for the same window)",
    )
    p.add_argument(
        "-t",
        "--title",
        action="append",
        default=[],
        help='window title, e.g. "git - log": the part after " - " is cyan (default: the first command, or the title that the terminal of --theme has). '
        "Given again, it opens another window under the first one, with this title and the commands that follow it: "
        "all the windows are in one picture",
    )
    p.add_argument(
        "-H",
        "--highlight",
        action="append",
        default=[],
        metavar="TEXT",
        help="text shown in cyan where a command contains it, e.g. an image name (repeatable; a text that starts with a dash is written --highlight=TEXT)",
    )
    # --hidden came after --highlight: --hi, which meant --highlight until then, would be refused as ambiguous, and a script that has it would stop working
    p.add_argument("--hi", dest="highlight", action="append", metavar="TEXT", help=argparse.SUPPRESS)
    p.add_argument("--head", type=positive(int, "integer"), metavar="N", help="draw the first N lines only of what each command prints")
    p.add_argument("--tail", type=positive(int, "integer"), metavar="N", help="draw the last N lines only; with --head, the first lines and the last ones")
    p.add_argument(
        "--hidden",
        action="append",
        default=[],
        type=numbers,
        metavar="N[,N...]",
        help="run the commands that have these numbers, but do not draw them: neither the command nor what it prints. The commands are counted from 1 "
        "in the order in which they are given, over all the windows: --hidden 2,4 hides the second one and the fourth one. "
        "For a command that only prepares what the next one shows, a git checkout between two runs for example (repeatable)",
    )
    p.add_argument(
        "--cols",
        type=positive(int, "integer", MAX_COLS),
        metavar="N",
        help="fix the width of the terminal at N columns: the commands see it, and a longer line goes on at the next line "
        f"(default: the commands see {COLS} columns, and a longer line widens the window instead, up to {WIDEST} columns)",
    )
    # --colors came after --cols: the short forms that meant --cols until then would be refused as ambiguous, and a script that has one would stop working
    p.add_argument("--col", "--co", "--c", dest="cols", type=positive(int, "integer", MAX_COLS), metavar="N", help=argparse.SUPPRESS)
    p.add_argument("--scale", type=positive(float, "number", MAX_SCALE), default=SCALE, metavar="N", help=f"PNG pixels per SVG unit (default: {SCALE})")
    p.add_argument(
        "--theme",
        type=str.lower,  # Kali and PowerShell are names too
        choices=[*THEMES, TERMINAL],
        default=DEFAULT_THEME,
        metavar="NAME",
        help=f"the terminal that the window looks like: {', '.join(THEMES)} (default: {DEFAULT_THEME}). "
        "Each has its title bar, its prompt before a command and its colors; the commands still run in your own shell. "
        f"{TERMINAL} is your own terminal: the default window with the colors of the terminal that pyclishot runs in, and the prompt "
        "that your shell draws there before each command (not with --light, --git-branch or --git-branch-custom; not on Windows)",
    )
    p.add_argument("--light", action="store_true", help="draw the light window of the theme: dark text on white, or on cream in dracula and solarized")
    p.add_argument(
        "--colors",
        metavar="terminal|FILE",
        help="draw the window with the colors of a terminal in place of the ones of --theme: the color of its text, the one of its background "
        'and its 16 colors. "terminal" asks the terminal that pyclishot runs in; FILE is a file of colors, as --save-colors writes it. '
        "The title bar and the prompt stay the ones of --theme, and the window is light when that background is lighter than that text (not with --light)",
    )
    p.add_argument(
        "--save-colors",
        metavar="FILE",
        help="with --colors, write the colors of the picture in FILE: --colors FILE then draws with them where there is no terminal to ask",
    )
    p.add_argument(
        "--git-branch",
        action="store_true",
        help="show the git branch of the current folder in the prompt, where the shell of --theme shows one: git is asked for it "
        "before each command, so that a command that changes the branch is drawn on the one where it was typed",
    )
    p.add_argument(
        "--git-branch-custom",
        metavar="NAME",
        help="show NAME in the prompt as the git branch, and do not ask git: for an output that was saved on another branch, "
        "or for a folder that is not a git repository (not with --git-branch)",
    )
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
    p.add_argument(
        "--blur",
        action="append",
        default=[],
        metavar="TEXT",
        help="hide TEXT wherever the picture writes it, in a prompt, a command, an output or a title: the name of a machine, an account or a password for "
        "example. It is drawn blurred, and neither the PNG nor the SVG holds it (repeatable; a text that starts with a dash is written --blur=TEXT)",
    )
    p.add_argument(
        "--blur-auto",
        action="store_true",
        help="hide the keys, the tokens and the passwords that Betterleaks finds in the commands and in what they print, as --blur does. A command of "
        f"{', '.join(tool.name for tool in tools.KNOWN)} is read with rules of its own too: they find the password of its options, and the hashes. "
        "Not every secret is found: look at the picture before you post it (Betterleaks comes with pyclishot on Linux and macOS, not on Windows, "
        "where --blur-auto still reads a command of these tools)",
    )
    p.add_argument(
        "--blur-target",
        action="store_true",
        help="hide the IP addresses, and the domain that a command of a known tool names. The name of a machine stays: hide it with --blur",
    )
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


def tell(option: str, kinds: Mapping[str, int], nothing: str) -> None:
    """Say what an option hid that nobody named: how many texts of each kind, and none of them."""
    found = ", ".join(f"{count} x {kind}" for kind, count in kinds.items() if count) or nothing
    warn(f"pyclishot: {option} found {found}: look at the picture before you post it")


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


def now() -> datetime:
    """The date and the time, for a theme whose prompt writes when a command was run: the ones of this machine, in its time zone.

    With SOURCE_DATE_EPOCH in the environment they are the ones that it gives, in seconds since 1970, in UTC: the variable that
    makes a build give the same files each time makes pyclishot draw the same picture each time.
    """
    given = os.environ.get("SOURCE_DATE_EPOCH")
    if not given:
        return datetime.now().astimezone()
    try:
        # counted from 1970 and not read by fromtimestamp, which takes the dates that the system knows: on Windows they stop soon after the year 3000
        return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(seconds=int(given))
    except (ValueError, OverflowError):  # not a number, or one that no date has
        fail(f"SOURCE_DATE_EPOCH is not a date, in seconds since 1970: {given!r}")


class Untold(Exception):
    """git did not tell the branch: why, in words that an error or a warning can start with."""


def git_of_the_path() -> str | None:
    """The git that the folders of PATH hold, if they hold one."""
    if sys.platform != "win32":
        return shutil.which("git")
    # On Windows shutil.which looks in the current folder before the ones of PATH, as cmd.exe does. That folder is the one whose
    # branch is asked: a git.bat that came with the files of a repository would be run in the place of git. Only the folders that
    # PATH names in full are searched: one that is named from the current folder holds what came with the repository too.
    endings = [ending for ending in (os.environ.get("PATHEXT") or ".COM;.EXE;.BAT;.CMD").split(os.pathsep) if ending]
    folders = [folder for folder in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(folder)]
    programs = (os.path.join(folder, "git" + ending) for folder in folders for ending in endings)
    return next((program for program in programs if os.path.isfile(program)), None)


def told(question: Sequence[str]) -> str:
    """What git answers to `question`, the words that follow its name on a command line: the first line of it.

    Raises Untold when there is no git to ask, when it cannot be run, or when it fails. An answer may be empty: git gives one
    for the branch where only a commit is checked out.
    """
    git = git_of_the_path()
    if git is None:
        raise Untold("there is no git to ask for the branch here")
    try:
        # Where the end of child processes is ignored, the system does not keep the status of git: a git that fails would look like
        # one that has nothing to say. No input: git has nothing to read here, and what is typed or piped is for the commands.
        # git is asked in English, the language of the sentence that quotes it: the line that says why is found by its first word.
        english = {**os.environ, "LC_ALL": "C"}
        with handled({"SIGCHLD": signal.SIG_DFL}):
            answer = subprocess.run([git, *question], stdin=subprocess.DEVNULL, capture_output=True, check=False, env=english)
    except OSError as e:
        raise Untold(f"cannot run {git}: {e.strerror or e}") from None
    if answer.returncode:
        said = [line.strip() for line in answer.stderr.decode("utf-8", errors="replace").splitlines() if line.strip()]
        # the line that says why, "fatal: not a git repository" for example: a git that warns, or that is traced, writes other lines before it
        why = next((line for line in said if line.startswith(("fatal:", "error:"))), said[0] if said else "")
        ended = f"status {answer.returncode}" if answer.returncode > 0 else f"signal {-answer.returncode}"
        raise Untold(f"git does not tell the branch of this folder ({why or 'it ended with ' + ended})")
    return answer.stdout.decode("utf-8", errors="replace").strip().partition("\n")[0]


def branch_now() -> str:
    """The git branch of the current folder, as git tells it now: what a prompt shows of it.

    Where no branch is checked out, only a commit, it is the short hash of that commit: a shell shows that hash there, each with
    marks of its own that are not drawn. Raises Untold when git tells neither.
    """
    branch = told(["branch", "--show-current"]) or told(["rev-parse", "--short", "HEAD"])
    if not branch:  # what no git does: a prompt with no branch would be drawn, and nothing would say that git was not heard
        raise Untold("git does not tell the branch of this folder (it answers nothing)")
    return branch


def prompted(cols: int, theme: Theme) -> Prompt:
    """The prompt that the shell of the user draws now, in a terminal `cols` columns wide. Raises prompt.Refused when the shell draws none.

    With the colors of a terminal in `theme`, the prompt has these colors as they are.
    """
    drawn, whole = prompt.asked(cols, theme.palette or ANSI)
    if not whole:
        warn(f"pyclishot: the shell still wrote after {prompt.LIMIT:g} seconds: its prompt is drawn as it was then, and a part of it may be missing")
    return drawn


def timed(command: str, output: str | None, cols: int, git: bool = False, branch: str = "") -> tuple[str, str, datetime, str]:
    """A command, what it shows in a terminal `cols` columns wide unless `output` is the saved output that stands for it, and when it was run.

    The last value is the git branch that the prompt of this command shows: `branch`, or with `git` the one that git tells now
    for the current folder. It is empty when git does not tell the branch: a warning then says so.
    """
    when = now()  # read before the command runs: a prompt that writes the time shows the one at which the command was typed
    if git:
        try:
            branch = branch_now()  # read before the command runs too: the command may change the branch
        except Untold as e:
            # git told the branch when pyclishot started: a command took the repository away since. What has run is not lost for that:
            # the picture is drawn, and this prompt shows no branch, as the one of a shell in a folder that git does not follow.
            warn(f"pyclishot: {e}: the prompt of {command!r} shows no branch")
            branch = ""
    return command, record(command, cols) if output is None else output, when, branch


def writable(path: Path) -> None:
    """Stop here if the file `path` cannot be written, rather than once the commands have run."""
    # os.path and not the Path: for a folder that nobody may look into, the Path of Python 3.13 and before raises where os.path answers no
    if not os.path.isdir(path.parent):
        fail(f"cannot write {path}: {path.parent} is not a directory")
    if os.path.isdir(path):
        fail(f"cannot write {path}: it is a directory")
    if not os.access(path if os.path.exists(path) else path.parent, os.W_OK):
        fail(f"cannot write {path}: permission denied")


def one_file(path: Path, other: Path) -> bool:
    """Whether the two paths name one file, so that what is written to one replaces the other: a link is followed, and a second name of a file is seen."""
    try:
        return path.resolve() == other.resolve() or (path.exists() and other.exists() and path.samefile(other))
    except (OSError, RuntimeError):  # links that go round (a RuntimeError before Python 3.13), a current directory that is gone: the write says it
        return False


def colored(name: str, source: str, keep: Path | None, needed: bool = True) -> Theme:
    """The theme `name` with the colors of the terminal that pyclishot runs in, or with those of the file `source`.

    The window is the light one of the theme when the background of these colors is brighter than their text. A color that the
    terminal did not give is the one of the theme: its shade for a text, and for the background of a text the color that the
    theme has there. With `keep`, the colors of the picture are written in that file. Unless they are `needed`, colors that
    cannot be had do not stop pyclishot: a warning says so, and the theme is the dark one of `name`, as it is.
    """
    try:
        found = colors.asked() if source == "terminal" else colors.read(source)
    except colors.Refused as e:
        if needed:
            fail(str(e))
        warn(f"pyclishot: {e}: the window has the colors of the theme {name}")
        return THEMES[name][False]
    theme = THEMES[name][light(found.foreground, found.background)]
    missing = [str(number) for number, color in enumerate(found.palette) if color is None]
    if missing:
        which = "its 16 colors" if len(missing) == 16 else f"{len(missing)} of its 16 colors ({', '.join(missing)})"
        warn(f"pyclishot: the terminal did not give {which}: the ones of the theme {name} are drawn in their place")
    palette = [color or theme.shade(ANSI[number]) for number, color in enumerate(found.palette)]
    if keep is not None:
        try:
            keep.write_text(colors.text(colors.Colors(found.foreground, found.background, palette)), encoding="utf-8", newline="\n")
        except OSError as e:
            fail(f"cannot write {keep}: {e.strerror}")
    grounds = [color or theme.sixteen[number] for number, color in enumerate(found.palette)]
    return recolored(theme, found.foreground, found.background, palette, grounds, map(int, missing))


def main(argv: Sequence[str] | None = None) -> None:
    if sys.stdout is not None:
        with contextlib.suppress(AttributeError, OSError, ValueError):  # not a text file of Python
            sys.stdout.reconfigure(errors="replace")  # the help is printed too where the encoding lacks one of its characters
    try:
        draw(argv)
    except KeyboardInterrupt:  # Ctrl-C while no command runs
        raise SystemExit(130) from None


def parsed(parser: argparse.ArgumentParser, words: Sequence[str]) -> argparse.Namespace:
    """The options and the commands of `words`: a command may come after an option as well as before it.

    What follows two dashes is a command, whatever it looks like. The parser does not get these words: before Python 3.12,
    it forgets the two dashes that come right after an option, and reads what follows as options.
    """
    end = words.index("--") if "--" in words else len(words)
    args = parser.parse_intermixed_args(words[:end])
    args.blocks = [*args.blocks, *words[end + 1 :]]
    return args


def titles_at(words: Sequence[str]) -> list[int]:
    """Where the command line gives a title: the place of each word that is -t or --title, or that starts with one of them.

    These are the words that the parser reads as this option, with its value in the same word (-tTITLE, --title=TITLE) or in the next one.
    """
    places = []
    for place, word in enumerate(words):
        if word == "--":  # what follows is a command, whatever it looks like
            break
        name = word.partition("=")[0]
        # --ti is the shortest name that only --title starts with; one dash and a t is -t, with or without the title after it
        if (len(name) >= len("--ti") and "--title".startswith(name)) or (word.startswith("-t") and not word.startswith("--")):
            places.append(place)
    return places


def per_window(parser: argparse.ArgumentParser, words: Sequence[str], args: argparse.Namespace) -> list[argparse.Namespace]:
    """The files of commands and the commands of each window, in the order of the windows.

    The first -t gives its title to the first window, wherever it is written. Each -t after it opens a window: the commands
    and the -f that follow it are those of that window, up to the next -t. What comes before the second -t is for the first window.
    """
    if len(args.title) < 2:
        return [args]
    places = titles_at(words)
    if len(places) != len(args.title):  # a way to write the option that is not known here
        parser.error("cannot tell where each window starts: write each title as -t TITLE")
    starts = [0, *places[1:]]
    alone = build_parser(part=True)
    return [parsed(alone, words[start:end]) for start, end in zip(starts, [*starts[1:], len(words)], strict=True)]


def draw(argv: Sequence[str] | None) -> None:
    parser = build_parser()
    words = sys.argv[1:] if argv is None else list(argv)
    args = parsed(parser, words)
    groups: list[list[tuple[str, str | None, str]]] = []  # the blocks of each window
    for number, part in enumerate(per_window(parser, words, args)):
        sources: list[list[tuple[str, str | None]]] = []
        for path in part.file:  # in the order of the files
            lines = listed(path)
            if not lines:
                parser.error(f"{path} lists no command")
            sources.append(lines)
        sources.append([(item, None) for item in part.blocks])
        group = [block for items in sources for block in parse_blocks(parser, items)]  # source by source: an @FILE does not reach a command of another file
        if part.file and part.blocks:
            # the parser does not tell whether a file was written before a command or after it. With one of the two in a window,
            # the commands run in the order in which they are written: the order in which --hidden counts them
            where = f" in the window {args.title[number]!r}" if len(args.title) > 1 else ""  # a command before the first -t is in the first window
            parser.error(
                f"-f {part.file[0]} and {part.blocks[0]!r} do not go together{where}: "
                "a window has its commands in files of -f or on the command line, not in both"
            )
        if not group and len(args.title) > 1:
            parser.error(
                f"the window {args.title[number]!r} has no command: the first -t gives its title to the first window, "
                "and each -t after it opens another window, with the commands that follow it"
            )
        groups.append(group)
    blocks = [block for group in groups for block in group]
    if not blocks:
        parser.error("give a command, or a file of commands with -f")
    window_of = [window for window, group in enumerate(groups) for _ in group]  # the window of each command, in the order in which they run
    hidden = {number for given in args.hidden for number in given}  # the commands that run and are not drawn, counted from 1 in that order
    if hidden and max(hidden) > len(blocks):
        parser.error(f"--hidden {max(hidden)}: there is no command {max(hidden)}, the last one is the command {len(blocks)}")
    for number in sorted(hidden):
        command, path, _ = blocks[number - 1]
        if path is not None:
            parser.error(f"--hidden {number} hides {command!r}, and @{path} holds its output: this command would not run, and would not be drawn")
    drawn = {window for number, window in enumerate(window_of, 1) if number not in hidden}  # the windows that draw a command
    for window in range(len(groups)):
        if window not in drawn:
            which = f" of the window {args.title[window]!r}" if len(args.title) > 1 else ""
            parser.error(f"--hidden hides every command{which}: a window draws one command at least")
    for option, given in (("-t", bool(args.title)), ("--social", bool(args.social))):
        if given and not args.topbar:
            parser.error(f"{option} and --no-topbar do not go together: {option} writes in the title bar")
    if not all(text.strip() for text in args.blur):
        parser.error("--blur takes the text to hide: it is empty")
    if args.colors is not None and args.light:
        parser.error("--light and --colors do not go together: the window is light when the background of these colors is lighter than their text")
    own = args.theme == TERMINAL  # the window is the terminal of the user: its colors, and the prompt of its shell
    if own:
        for option, given in (("--light", args.light), ("--git-branch", args.git_branch), ("--git-branch-custom", args.git_branch_custom is not None)):
            if given:
                why = "the window has the colors of your terminal" if option == "--light" else "the prompt is the one that your shell draws"
                parser.error(f"--theme {TERMINAL} and {option} do not go together: {why}")
    if args.save_colors is not None and args.colors is None:
        parser.error("--save-colors keeps the colors of --colors: give --colors terminal, or --colors FILE")
    try:
        betterleaks = args.blur_auto and has_betterleaks(command for number, (command, _, _) in enumerate(blocks, 1) if number not in hidden)
    except leaks.Refused as e:
        fail(str(e))
    if own and pty is None:  # told last: what is wrong in the command line is wrong on every system
        parser.error(f"--theme {TERMINAL} starts your shell in a pseudo-terminal to read its prompt: this system has none")
    branch = args.git_branch_custom
    if branch is not None and args.git_branch:
        parser.error("--git-branch and --git-branch-custom do not go together: the prompt shows the branch that git tells, or the name that you give")
    if branch is not None and (not branch.strip() or UNPRINTED.search(branch)):  # a prompt writes the name on its line, as it is
        parser.error(f"--git-branch-custom takes the name of a branch, with no control character: {branch!r}")
    try:
        out, svg_path = files_of(args.out)
    except ValueError as e:
        parser.error(str(e))

    # what can fail is checked before a command runs
    keep = None if args.save_colors is None else Path(args.save_colors)
    if keep is not None and any(one_file(keep, path) for path in (svg_path, out)):  # the picture would be written over the colors
        parser.error(f"--save-colors {keep} is a file of the picture: give the colors a file of their own")
    for path in dict.fromkeys([svg_path, out, *([] if keep is None else [keep])]):
        writable(path)
    now()  # a date that SOURCE_DATE_EPOCH gives and that cannot be read
    if args.git_branch:
        try:
            branch_now()
        except Untold as e:
            fail(f"{e}: give the name of the branch, --git-branch-custom NAME")
    outputs: list[str | None] = []
    for _, path, where in blocks:
        try:
            outputs.append(None if path is None else saved(Path(path).read_bytes()))  # bytes: text mode would turn the carriage returns into line feeds
        except OSError as e:
            fail(f"{where}cannot read {path}: {e.strerror}")
    # the terminal is asked for its colors before a command writes on it
    name = DEFAULT_THEME if own else args.theme
    if own and args.colors is None:  # the colors of the terminal where it gives them: the prompt of the shell is drawn without them too
        theme = colored(name, "terminal", None, needed=False)
    else:
        theme = THEMES[name][args.light] if args.colors is None else colored(name, args.colors, keep)
    cols, widest = (COLS, WIDEST) if args.cols is None else (args.cols, None)  # a width that is asked for is kept: no line widens the window
    shell = None  # the prompt that the shell of the user draws, when the window is its terminal
    if own:
        try:
            shell = prompted(cols, theme)  # asked once before a command runs: a shell that draws none stops pyclishot here
        except prompt.Refused as e:
            fail(str(e))
    stale = False  # a command ran since the shell drew its prompt: the folder, the branch or the time that it shows may have changed
    shown: list[list[tuple[str, str, datetime, str, Prompt | None]]] = [[] for _ in groups]  # window by window, what each one draws
    for number, ((command, _, _), output, window) in enumerate(zip(blocks, outputs, window_of, strict=True), 1):
        if stale and number not in hidden:
            try:
                shell, stale = prompted(cols, theme), False
            except prompt.Refused as e:  # what has run is not lost for that: the picture is drawn
                warn(f"pyclishot: {e}: the prompt of {command!r} is the one that the shell drew before")
        # in the order of the command line, a hidden command like the others. git is not asked for its branch: no prompt is drawn for it
        played = timed(command, output, cols, args.git_branch and number not in hidden, branch or "")
        stale = stale or (own and output is None)
        if number not in hidden:
            shown[window].append((*played, shell))

    ran = [(command, raw) for group in shown for command, raw, *_ in group]
    blur = blurred(args.blur, ran, [*args.title, args.social], cols, args.blur_auto, args.blur_target, betterleaks)
    first, *others = windows(shown, args.highlight, cols, args.head, args.tail, widest, theme, blur)
    # by default the title of the terminal that the theme looks like, or the first command that is drawn, on one line: it is cut to the width of the window
    title, *below = map(blur.title, args.title or [theme.style.title or " ".join(shown[0][0][0].split())])
    svg, width, height = build_svg(
        first,
        title,
        fit=not args.title,
        theme=theme,
        background=args.background,
        social=blur.title(args.social),
        title_bar=args.topbar,
        below=list(zip(others, below, strict=True)),
    )
    for number in sorted(blur.unseen):  # the text is not said again: it may be a password, and this may go to a log
        warn(f"pyclishot: --blur hides nothing: its text{f' number {number}' if len(args.blur) > 1 else ''} is written nowhere in the picture")
    try:
        save(svg, width, height, out, args.scale)
    except TooLarge as e:
        fail(f"{e}: lower --scale or shorten the output")


def has_betterleaks(commands: Iterable[str]) -> bool:
    """Whether --blur-auto asks Betterleaks too. Where it is missing, a command of a tool that has rules here does without it.

    Raises leaks.Refused where it is missing and one of the `commands` needs it.
    """
    try:
        leaks.package()
    except leaks.Refused:
        if not all(map(tools.known, commands)):
            raise
        return False
    return True


def blurred(texts: Sequence[str], blocks: Sequence[tuple[str, str]], others: Sequence[str], cols: int, auto: bool, target: bool, betterleaks: bool) -> Blur:
    """What a picture hides: the `texts`, and what nobody named, with `auto` the secrets and with `target` the addresses and the domains.

    They are looked for in the `blocks`, each command with what it printed in a terminal `cols` columns wide, and in the `others`, the texts
    of the title bar. How many were found is said. With `betterleaks`, which has_betterleaks() tells, the secrets are the ones that it finds too.
    """
    if not auto and not target:
        return Blur(texts)
    printed = [(command, leaks.printed(raw, cols)) for command, raw in blocks]
    rules = tools.Rules(printed, others, auto=auto, target=target)
    found = rules.everywhere()
    if auto:
        kinds, read_by = rules.secrets, rules.names
        if betterleaks:
            try:
                with handled({"SIGINT": signal.SIG_DFL}):  # as for the renderer in save()
                    leaked, by_rule = leaks.secrets([*(text for block in printed for text in block), *others])
            except leaks.Refused as e:  # no picture: it would show what it was asked to hide
                fail(str(e))
            found += leaked
            kinds, read_by = by_rule | kinds, [*read_by, "betterleaks"]
        told = Counter([*kinds.values(), *["account in a path"] * len(rules.accounts)])
        tell(f"--blur-auto ({', '.join(read_by)})", told, "no secret")  # says which rules: a tool is not known when an alias or a script runs it
    if target:
        tell("--blur-target", Counter({"address": len(rules.addresses), "domain": len(rules.domains)}), "no address and no domain")
    return Blur(texts, found, rules.places)


def files_of(name: str) -> tuple[Path, Path]:
    """The files of the picture `name`: the one that is asked for, and the SVG, which is the same with a .svg name."""
    out = Path(name)
    if out.suffix.lower() not in (".png", ".svg"):
        raise ValueError(f"the output file must end in .png or .svg: {name}")
    return out, out if out.suffix.lower() == ".svg" else out.with_suffix(".svg")


class TooLarge(Exception):
    """A picture that has too many pixels for a PNG: its SVG alone is written."""


def save(svg: str, width: int, height: int, out: Path, scale: float) -> None:
    """Write the files of a picture, the PNG with `scale` pixels for each one of the SVG, and say which.

    Raises TooLarge, once the SVG is written, when the PNG would be too large.
    """
    out, svg_path = files_of(str(out))
    try:
        svg_path.write_text(svg, encoding="utf-8", newline="\n")
    except OSError as e:
        fail(f"cannot write {svg_path}: {e.strerror}")
    if out == svg_path:
        say(str(svg_path))
        return

    size = round(width * scale), round(height * scale)
    if size[0] * size[1] > MAX_PIXELS:
        with contextlib.suppress(OSError):
            out.unlink()  # the PNG of another run, beside the new SVG, would be taken for the picture of this one
        raise TooLarge(f"the picture would be {size[0]}x{size[1]} pixels")
    try:
        with handled({"SIGINT": signal.SIG_DFL}):  # the renderer does not look at what Python was told: Ctrl-C ends pyclishot at once
            png = svg_to_png(svg, scale)
    except ValueError as e:
        fail(f"cannot render {svg_path}: {e}")
    try:
        out.write_bytes(png)
    except OSError as e:
        fail(f"cannot write {out}: {e.strerror}")
    say("{} {}x{}".format(out, *png_size(png)))
