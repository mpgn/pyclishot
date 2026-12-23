"""What a Python program calls to make the picture of itself: `pyclishot.screen()`, for an option --screen of its own.

The program runs once. It splits in two: the new process goes on with it in a terminal of pyclishot, and the first one,
which the shell of the user waits for, only records what is printed there and draws it at the end.
"""

import os
import re
import shlex
import sys
import traceback
from pathlib import Path

recorded = False  # whether this process is already the program that is recorded


def screen(out: str | os.PathLike[str] | None = None, command: str | None = None, option: str = "--screen") -> None:
    """From this line to the end of the program, record what it prints, then draw it with its command in the picture `out`.

    The caller decides when: `if args.screen: pyclishot.screen()`. What was printed before is not in the picture. Call it before the
    program opens a connection or starts a thread: a thread does not follow it in the process where it goes on.

    `out` is a .png file, with an .svg next to it, or an .svg alone: by default the name of the program, in the current folder.
    `command` is the command to draw. By default it is the one of this program without `option`, the option that asks for the picture.
    The system does not tell what was typed before Python started: an alias, a pipe or `uv run` are not in it.

    The program ends with its own exit status, also when it fails or is interrupted: the picture is drawn all the same.
    Where it cannot be made, on Windows or in a folder that cannot be written, the program stops here, before it does its work.
    """
    global recorded
    if recorded:
        return
    # not with the module: a program that is not asked for a picture does not wait for the renderer to load
    from . import cli, run

    if run.pty is None:
        cli.fail(f"{option} records the program in a pseudo-terminal: this system has none. Draw it with: pyclishot -o FILE COMMAND")
    try:
        path, svg_path = cli.files_of(os.fspath(out or f"{program_name()}.png"))
    except ValueError as e:
        cli.fail(str(e))
    for file in dict.fromkeys((svg_path, path)):
        cli.writable(file)
    command = typed(option) if command is None else command
    flush()  # what waits to be written would be written by both processes

    first, status = os.getpid(), 1
    given = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__  # the recording is shown by the real ones, whatever the program put in their place
    try:
        played = run.split(cli.COLS)
        if played is not None:
            output, status = played
            status = status if status >= 0 else 128 - status  # as a shell tells that a signal ended a program
            draw(command, output, path)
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
    sys.stdout, sys.stderr = given
    if hasattr(sys.stdout, "reconfigure"):  # it writes in a terminal now, whatever it was given: a line is shown before the ones of the programs it starts
        sys.stdout.reconfigure(line_buffering=True)


def draw(command: str, output: bytes, path: Path) -> None:
    """Draw the program that was recorded as the command line draws a command with no option."""
    from . import cli
    from .svg import build_svg
    from .terminal import windows

    if output and not output.endswith(b"\n"):
        cli.say()
    [lines] = windows([[(command, output.decode("utf-8", errors="replace"))]], cols=cli.COLS, widest=cli.WIDEST)
    svg, width, height = build_svg(lines, " ".join(command.split()), fit=True)
    cli.save(svg, width, height, path, cli.SCALE)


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


def typed(option: str) -> str:
    """The command that started this program, as it was most likely typed, without `option`.

    Python knows its own words: `python3 ./toto.py`, also when only `./toto.py` was typed. A script that can be run by its name is told so.
    """
    python, *words = sys.orig_argv
    script = sys.argv[0] if sys.argv else ""
    at = words.index(script) if script in words else -1
    before, given = [os.path.basename(python), *words[: at + 1]], [word for word in words[at + 1 :] if word != option]
    if at >= 0 and os.access(script, os.X_OK) and os.path.isfile(script):
        folder, name = os.path.split(script)
        if folder and folder in os.environ.get("PATH", "").split(os.pathsep):
            before = [name]
        elif folder:
            before = [script]
    return shlex.join([*before, *given])
