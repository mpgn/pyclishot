"""What a Python program calls to make the picture of itself: `pyclishot.screen()`, for an option --screen of its own.

The program runs once. It splits in two: the new process goes on with it in a terminal of pyclishot, and the first one,
which the shell of the user waits for, only records what is printed there and draws it at the end.
"""

import contextlib
import os
import re
import shlex
import signal
import sys
import traceback
from collections.abc import Callable, Collection, Iterator
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import datetime

    from .blur import Blur
    from .theme import Theme

recorded = False  # whether this process is already the program that is recorded


def screen(
    out: str | os.PathLike[str] | None = None,
    *,
    blur: object = None,
    blur_auto: bool = False,
    blur_target: bool = False,
    theme: str = "mac",
    light: bool = False,
    cols: int | None = None,
    command: str | None = None,
    option: str = "--screen",
) -> None:
    """From this line to the end of the program, record what it prints, then draw it with its command in the picture `out`.

    The caller decides when: `if args.screen: pyclishot.screen()`. What was printed before is not in the picture. Call it before the
    program opens a connection or starts a thread: a thread does not follow it in the process where it goes on. For the same reason, a
    program of asyncio calls it before `asyncio.run()`: inside, the program stops here and says so.

    `out` is a .png file, with an .svg next to it, or an .svg alone: by default the name of the program, in the current folder.

    `blur`, `blur_auto`, `blur_target`, `theme`, `light` and `cols` are the options of the command line that have these names. `blur` is a text
    to hide or several, `blur=[args.password, args.target]` for example: what is None or empty there is left out, as an option that was not given.
    `blur_auto` hides the secrets that are found, and not every one is. It knows a tool by its name in the command: in a program that starts
    nxc, the rules of nxc are not used. `blur_target` hides the IP addresses. With `cols`, the program sees a terminal of that width, and a
    longer line goes on at the next line of the picture.

    `command` is the command to draw. By default it is the one of this program without `option`, the option that asks for the picture, and
    without the name of the picture where that option takes it. The system does not tell what was typed before Python started: an alias,
    a pipe or `uv run` are not in it.

    The program ends with its own exit status, also when it fails or is interrupted with Ctrl-C: the picture is drawn all the same. It is not
    when the program is ended from outside, by `kill` or `timeout`. An output that is too long for a PNG is drawn in the .svg file alone.
    Where it cannot be made, on Windows, in a folder that cannot be written or with a theme that does not exist, the program stops here,
    before it does its work.
    """
    global recorded
    if recorded or is_worker():
        return
    # not with the module: a program that is not asked for a picture does not wait for the renderer to load
    from . import cli, leaks, run
    from .theme import THEMES

    if run.pty is None:
        cli.fail(f"{option} records the program in a pseudo-terminal: this system has none. Draw it with: pyclishot -o FILE COMMAND")
    if in_a_loop():
        cli.fail("call pyclishot.screen() before asyncio.run(): a loop that already runs cannot go on in another process")
    try:
        path, svg_path = cli.files_of(os.fspath(out or f"{program_name()}.png"))
    except ValueError as e:
        cli.fail(str(e))
    for file in dict.fromkeys((svg_path, path)):
        cli.writable(file)
    theme = str(theme).lower()  # Kali and PowerShell are names too
    if theme not in THEMES:
        cli.fail(f"theme is one of {', '.join(THEMES)}: {theme!r}")
    if cols is not None and not (isinstance(cols, int) and 0 < cols <= cli.MAX_COLS):
        cli.fail(f"cols is a number of columns, from 1 to {cli.MAX_COLS}: {cols!r}")
    try:
        hidden = texts(blur)
    except ValueError as e:
        cli.fail(str(e))
    command = typed(option, out) if command is None else command
    try:
        betterleaks = blur_auto and cli.has_betterleaks([command])
    except leaks.Refused:  # its own words name the options of the command line
        cli.fail("blur_auto needs Betterleaks, which is not installed here: give each text to hide with blur")
    when = cli.now()  # some themes write in the prompt when the command was typed
    width = cli.COLS if cols is None else cols
    flush()  # what waits to be written would be written by both processes
    give_back = set_aside()

    first, status = os.getpid(), 1
    given = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__  # the recording is shown by the real ones, whatever the program put in their place
    try:
        played = run.split(width)
        if played is not None:
            output, status = played
            status = status if status >= 0 else 128 - status  # as a shell tells that a signal ended a program
            if output and not output.endswith(b"\n"):
                cli.say()
            printed = output.decode("utf-8", errors="replace")
            found = cli.blurred(hidden, [(command, printed)], [], width, blur_auto, blur_target, betterleaks)
            draw((command, printed, when), path, THEMES[theme][light], cols, found)
    except SystemExit as e:  # the picture cannot be written, or a signal ends the recording
        if isinstance(e.code, str):
            cli.warn(e.code)
        status = e.code if isinstance(e.code, int) else status or 1
    except KeyboardInterrupt:  # Ctrl-C while the picture is drawn
        status = status or 130
    except BaseException:  # noqa: BLE001 - nothing may go up from here: the lines of the program that called this would run a second time
        traceback.print_exc()
        status = status or 1
    finally:
        if os.getpid() == first:  # the program goes on in the other process: not one line of it is run here
            flush()
            os._exit(status)
    recorded = True
    give_back()
    sys.stdout, sys.stderr = given
    if hasattr(sys.stdout, "reconfigure"):  # it writes in a terminal now, whatever it was given: a line is shown before the ones of the programs it starts
        sys.stdout.reconfigure(line_buffering=True)


def draw(block: "tuple[str, str, datetime]", path: Path, theme: "Theme", cols: int | None, blur: "Blur") -> None:
    """Draw the program that was recorded as the command line draws a command. `block` is that command, what it printed and when it was run.

    That a text of `blur` is written nowhere is not said, as the command line does: a program gives its password each time, printed or not.
    """
    from . import cli
    from .svg import build_svg
    from .terminal import windows

    width, widest = (cli.COLS, cli.WIDEST) if cols is None else (cols, None)  # a width that is asked for is kept: no line widens the window
    [lines] = windows([[block]], cols=width, widest=widest, theme=theme, blur=blur)
    title = blur.title(theme.style.title or " ".join(block[0].split()))
    try:
        cli.save(*build_svg(lines, title, fit=True, theme=theme), path, cli.SCALE)
    except cli.TooLarge as e:  # the program did its work, and the picture can be seen: it is no error
        cli.warn(f"pyclishot: {e}, too many for a PNG: only {cli.files_of(str(path))[1]} is written")


def texts(blur: object) -> list[str]:
    """The texts to hide: the one that is given, or those of a list, and of a list in it, as the values of an option that takes several.

    Raises ValueError for True: it would hide the word True, and nothing else.
    """
    if blur is None or blur is False:
        return []
    if blur is True:
        raise ValueError("blur takes the texts to hide, blur=[password] for example: blur_auto=True looks for the secrets")
    if isinstance(blur, (Collection, Iterator)) and not isinstance(blur, (str, bytes)):
        return [text for item in blur for text in texts(item)]
    text = os.fsdecode(blur) if isinstance(blur, bytes) else str(blur)
    # the command is drawn as a shell takes it: a quote in a password is written there in another way
    return [form for form in dict.fromkeys((text, text.replace("'", "'\"'\"'"))) if form.strip()]


def is_worker() -> bool:
    """Whether this process was started by the module multiprocessing for a program, and not by a user.

    Such a process may run the file of the program again, with the options that the user typed: it is not to make a picture of its own.
    It is known by the lines that it was started with. Since Python 3.13.13 and 3.14.4, those of a "forkserver" begin with another import.
    """
    return any(re.match(r"(import sys; )?from multiprocessing\.\w+ import ", word) for word in sys.orig_argv)


def in_a_loop() -> bool:
    """Whether a loop of asyncio is running where this is called."""
    asyncio = sys.modules.get("asyncio")  # a program that has not imported it has no loop
    if asyncio is None:
        return False
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def set_aside() -> Callable[[], None]:
    """Take from this process the signals and the timers of the program, and return what gives them back where it goes on.

    The functions that a program gives for signals are lines of that program: one that runs in the process that records would work on what
    the program had before it was recorded, and could write that over what it has done since. The system does not copy the timers.
    """
    timers = {timer: signal.setitimer(timer, 0) for timer in (signal.ITIMER_REAL, signal.ITIMER_VIRTUAL, signal.ITIMER_PROF)}
    handlers = {number: handler for number in signal.valid_signals() if callable(handler := signal.getsignal(number))}
    usual = {signal.SIGINT: signal.default_int_handler, **dict.fromkeys((signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT, signal.SIGCHLD), signal.SIG_DFL)}

    def give_back() -> None:
        with contextlib.suppress(ValueError):  # not the main thread, which alone sets signals
            for number, handler in handlers.items():
                signal.signal(number, handler)
        for timer, left in timers.items():
            signal.setitimer(timer, *left)

    with contextlib.suppress(ValueError):
        for number in handlers:
            signal.signal(number, usual.get(number, signal.SIG_IGN))  # one that is meant for the program is not to end the recording
    return give_back


def flush() -> None:
    """Write what the program has printed so far. That nobody reads it is not an error."""
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:
            try:
                stream.flush()
            except (OSError, ValueError):  # a pipe that nobody reads, a file that was closed
                pass


def program_name() -> str:
    """The name of this program for its picture: toto for toto.py, and the name of the package for `python -m package`."""
    program = Path(sys.argv[0] if sys.argv else "")
    name = program.parent.name if program.name == "__main__.py" else program.stem
    return name if re.match(r"\w", name) else "screen"  # `python -c` and a program read from the standard input have none


def typed(option: str, out: str | os.PathLike[str] | None = None) -> str:
    """The command that started this program, as it was most likely typed, without `option` and the name of the picture `out` that follows it.

    Python knows its own words: `python3 ./toto.py`, also when only `./toto.py` was typed. A script that can be run by its name is told so.
    """
    python, *words = sys.orig_argv
    if "/Python.app/Contents/MacOS/" in python:  # on macOS, the python that is typed may start this one: Python keeps the name of the first
        python = sys.executable
    script = sys.argv[0] if sys.argv else ""
    at = words.index(script) if script in words else -1
    before, given = [os.path.basename(python), *words[: at + 1]], without(words[at + 1 :], option, out)
    if at >= 0 and os.access(script, os.X_OK) and os.path.isfile(script):
        folder, name = os.path.split(script)
        # a folder may be written with a / at its end in PATH: the command is not to show it, and the name of the user in it
        if folder and os.path.normpath(folder) in map(os.path.normpath, filter(None, os.environ.get("PATH", "").split(os.pathsep))):
            before = [name]
        elif folder:
            before = [script]
    return shlex.join([*before, *given])


def without(words: list[str], option: str, out: str | os.PathLike[str] | None) -> list[str]:
    """The words of a command without `option`, written alone, --screen=FILE or --screen FILE.

    Whether the option takes a value is not known here: the word after it is one when it is `out`, the picture that the program asks for.
    """
    kept: list[str] = []
    before = ""
    for word in words:
        value = before == option and out is not None and Path(word) == Path(out)
        if word != option and not word.startswith(f"{option}=") and not value:
            kept.append(word)
        before = word
    return kept
