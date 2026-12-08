"""The colors of a terminal: asked from the terminal that pyclishot runs in, or kept in a file."""

import json
import os
import re
import select
import signal
import time
from pathlib import Path
from typing import NamedTuple

from .run import ENDED_BY, handled, leave, typed_ahead

try:
    import termios
    import tty
except ImportError:  # Windows: its console is not asked this way
    termios = tty = None

TERMINAL = "/dev/tty"  # the terminal of the person who runs pyclishot, wherever its input and its output go
WAIT = 1.0  # the seconds that a terminal has to answer
LOOK = 0.1  # seconds at most between two looks at the signals: Python sees one that came just before a wait when that wait is over
COLOR = re.compile(r"#[0-9a-fA-F]{6}")
# The questions: each of the 16 colors, the color of the text, the one of the background. Then "what are you?", which every
# terminal answers: a terminal that does not tell its colors is known by that answer, with no wait.
QUESTIONS = "".join(f"\x1b]4;{number};?\x07" for number in range(16)) + "\x1b]10;?\x07\x1b]11;?\x07" + "\x1b[c"
END = rb"(?:\x07|\x1b\\|\x9c)"  # what ends an answer
# An answer: which color it is, then its red, its green and its blue, each with 1 to 4 hexadecimal digits, and for some terminals how opaque
# it is. Its end is asked for: an answer that the end of the wait cut in the middle of its blue would be read as another color
ANSWER = re.compile(rb"\x1b\](4;(\d{1,3})|1[01]);rgba?:([0-9a-fA-F]{1,4})/([0-9a-fA-F]{1,4})/([0-9a-fA-F]{1,4})(?:/[0-9a-fA-F]{1,4})?" + END)
LAST_ANSWER = re.compile(rb"\x1b\[\?[\d;]*c")
ANSWERS = re.compile(rb"\x1b\](?:4;\d+|1[01]);[^\x07\x1b\x9c]*" + END + rb"|" + LAST_ANSWER.pattern)  # all that a terminal answers, color or not
# The start of an answer at the very end of what was read: the end of the wait cut it
CUT = re.compile(rb"\x1b(?:\](?:4(?:;\d*(?:;[^\x07\x1b\x9c]*\x1b?)?)?|1(?:[01](?:;[^\x07\x1b\x9c]*\x1b?)?)?)?|\[(?:\?[\d;]*)?)?\Z")
SHAPE = 'such a file holds {"foreground": "#rrggbb", "background": "#rrggbb", "colors": [the 16 colors, "#rrggbb" each]}'


class Colors(NamedTuple):
    """The colors of a terminal, "#rrggbb" each: the one of its text, the one of its background, and its 16 colors."""

    foreground: str
    background: str
    palette: list[str | None]  # None for a color that the terminal did not give


class Refused(Exception):
    """The colors cannot be had. The message says why, to the person who asked for them."""


def asked(wait: float = WAIT) -> Colors:
    """The colors of the terminal that pyclishot runs in, which is asked for them and has `wait` seconds to answer.

    The terminal is the one of the person who runs pyclishot, also when the input or the output goes elsewhere. Its answer is
    read here and is not shown; what was typed meanwhile is read with it, and is kept for the first command that runs. One of the 16 colors that it does not give is None; without the color of its text and the one
    of its background, there is nothing to draw a window with: Refused.
    """
    if termios is None:
        raise Refused("this system has no terminal that can be asked for its colors: give a file of colors, --colors FILE")
    nobody = "there is no terminal to ask for its colors here: give a file of colors, --colors FILE"
    try:
        fd = os.open(TERMINAL, os.O_RDWR | os.O_NOCTTY)
    except OSError:
        raise Refused(nobody) from None
    try:
        try:
            behind = os.tcgetpgrp(fd) != os.getpgrp()  # started with &: the terminal would stop pyclishot when it changes its settings
        except OSError:  # not the terminal that pyclishot was started from: it stops nobody
            behind = False
        if behind:
            raise Refused(nobody)
        before = termios.tcgetattr(fd)
        # A signal that ends pyclishot during the wait gives the terminal its mode back first. Ctrl-Z would stop pyclishot in that mode,
        # and a shell such as sh then leaves the terminal so: it does nothing here
        with handled({**dict.fromkeys(ENDED_BY, leave), "SIGTSTP": signal.SIG_IGN}):
            try:
                # The answer is not shown, and it is read without waiting for the end of a line. Ctrl-C still ends pyclishot.
                # What was typed before now is kept: it is read with the answer, and it is for the command
                tty.setcbreak(fd, termios.TCSADRAIN)
                os.write(fd, QUESTIONS.encode())
                os.set_blocking(fd, False)  # a read never waits: Ctrl-C takes away what was there to read
                data, end = b"", time.monotonic() + wait
                while not LAST_ANSWER.search(data) and (left := end - time.monotonic()) > 0:
                    if not select.select([fd], [], [], min(left, LOOK))[0]:
                        continue
                    try:
                        answer = os.read(fd, 4096)
                    except BlockingIOError:  # nothing after all
                        continue
                    if not answer:  # the terminal went away: nothing more comes, and it would be read again and again until the end of the wait
                        break
                    data += answer
            finally:
                # at once: a call that waits for the output to be sent gives up when a signal comes, and the mode would stay
                termios.tcsetattr(fd, termios.TCSANOW, before)
    except (OSError, termios.error):  # not a terminal, or one that went away
        raise Refused(nobody) from None
    finally:
        os.close(fd)

    found: dict[bytes, str] = {}
    palette: list[str | None] = [None] * 16
    for kind, number, *parts in ANSWER.findall(data):
        # "ff" and "ffff" are the same red: a part is that much of the largest number that its digits can write
        color = "#{:02x}{:02x}{:02x}".format(*(round(int(part, 16) * 255 / (16 ** len(part) - 1)) for part in parts))
        if not number:
            found[kind] = color
        elif int(number) < 16:
            palette[int(number)] = color
    if b"10" not in found or b"11" not in found:
        raise Refused(
            "this terminal did not give its colors. Some terminals do not, and tmux or screen may not pass the question on: "
            "run pyclishot outside of them, or give a file of colors, --colors FILE"
        )
    # What was read and is no answer was typed, an arrow key as well as a letter: it is for the first command.
    # An answer is only cut when the last one did not come: the terminal answers in the order of the questions
    typed_ahead.extend(ANSWERS.sub(b"", data if LAST_ANSWER.search(data) else CUT.sub(b"", data)))
    return Colors(found[b"10"], found[b"11"], palette)


def read(path: str) -> Colors:
    """The colors that the file `path` holds: a file that `text` wrote, or one that is written in the same way."""
    try:
        data = Path(path).read_bytes()
    except OSError as e:
        raise Refused(f"cannot read {path}: {e.strerror}") from None
    try:
        held = json.loads(data.decode("utf-8-sig"))
    except (ValueError, RecursionError):  # not UTF-8, not JSON, or brackets in brackets without end
        raise Refused(f"{path} is not a file of colors: {SHAPE}") from None
    if not isinstance(held, dict):
        raise Refused(f"{path} is not a file of colors: {SHAPE}")
    palette = held.get("colors")
    if not isinstance(palette, list) or len(palette) != 16:
        raise Refused(f'{path} is not a file of colors: its "colors" are not a list of 16 colors')
    for name, color in (("foreground", held.get("foreground")), ("background", held.get("background")), *((f"color {n}", c) for n, c in enumerate(palette))):
        if not isinstance(color, str) or not COLOR.fullmatch(color):
            # a list or an object is not shown: brackets in brackets may be too many to be written again
            shown = "" if isinstance(color, (list, dict)) else f"{json.dumps(color)}, "
            given = "missing" if color is None else f"{shown}not a color written #rrggbb"
            raise Refused(f"{path} is not a file of colors: its {name} is {given}")
    return Colors(held["foreground"].lower(), held["background"].lower(), [color.lower() for color in palette])


def text(colors: Colors) -> str:
    """What a file of colors holds, for `read`."""
    return json.dumps({"foreground": colors.foreground, "background": colors.background, "colors": colors.palette}, indent=2) + "\n"
