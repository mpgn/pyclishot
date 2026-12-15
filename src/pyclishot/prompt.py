"""The prompt of the user's shell: the shell is started in a terminal of its own, and what it draws there is read."""

import codecs
import contextlib
import os
import re
import select
import signal
import subprocess
import sys
import time
from collections.abc import Sequence

from .run import ENDED_BY, handled, leave, settled, user_shell
from .terminal import Prompt, Screen, runs
from .theme import ANSI

try:
    import fcntl
    import struct
    import termios
except ImportError:  # Windows has no pseudo-terminal
    termios = None

REDRAW = b"\x0c"  # Ctrl-L: the line editor of a shell erases the screen and draws its prompt again
# Where Ctrl-L alone is a character to write, as in the vi mode of bash: Ctrl-U takes that character away, and after Escape the key erases the screen
REDRAW_AGAIN = b"\x15\x1b\x0c"
LIMIT = 8.0  # the seconds that a shell has to draw its prompt
QUIET = 0.15  # a prompt is whole when its shell has written nothing for that long
AGAIN = 0.3  # a shell that has read the key and has erased nothing for that long gets the other key
LOOK = 0.02  # seconds at most between two looks at the shell
LAST = 0.5  # the seconds that a shell has to end once its terminal is gone, and the ones that its last words are read for
KEPT = 300  # the characters of what a shell wrote that an error quotes
# A terminal of macOS starts a login shell, and the terminals of the other systems do not. Some startup files are read by a login shell only,
# the .bash_profile of bash for example, and a prompt may be set there
LOGIN = sys.platform == "darwin"
ATTRIBUTES = b"\x1b[?62;22c"  # what a terminal answers when it is asked what it is: one that has colors
# The start of an escape sequence at the very end of what was read: its end comes with what is read next
CUT = re.compile(r"\x1b(?:\[[0-?]*[ -/]*|\][^\x07\x1b\n]*\x1b?|[PX^_][^\x1b\n]*\x1b?|[ -/]*)\Z")


class Refused(Exception):
    """The prompt cannot be had. The message says why, to the person who asked for it."""


class Display(Screen):
    """The screen that a shell draws on. It counts the times that it was erased whole, and it holds what a terminal answers to a shell."""

    def __init__(self, cols: int, palette: Sequence[str] = ANSI) -> None:
        super().__init__(cols, palette=palette)
        self.erased = 0
        self.answers = bytearray()  # to the questions of the shell: what kind of terminal this is, and where the cursor is

    def sequence(self, params: str, intermediate: str, final: str, home: bool = False) -> None:
        if not intermediate and final == "c" and params in ("", "0"):
            self.answers += ATTRIBUTES
        elif not intermediate and final == "n" and params == "6":
            self.answers += f"\x1b[{self.y - self.top + 1};{self.column() + 1}R".encode()
        super().sequence(params, intermediate, final, home)

    def erase_screen(self, mode: int, home: bool = False) -> None:
        super().erase_screen(mode, home)
        # the names of terminals do not agree on how a screen is cleared: all of it at once, or from the top left corner to its end
        self.erased += mode == 2 or (mode == 0 and home)

    def escape(self, code: str) -> None:
        super().escape(code)
        self.erased += code == "c"


def start(shell: str, cols: int) -> None:
    """In the new process, on its new terminal: become the shell, as the one that a terminal starts for a person who types."""
    env = settled(cols)
    # a prompt that tells how deep its shell is tells it for the shell that pyclishot was typed in, not for one that is under pyclishot
    depth = env.get("SHLVL", "")
    if depth.isdigit() and int(depth) > 0:
        env["SHLVL"] = str(int(depth) - 1)
    # a dash before its name is what tells a shell that it is a login shell: a terminal starts one so
    name = "-" + os.path.basename(shell) if LOGIN else shell
    try:
        os.execvpe(shell, [name, "-i"], env)
    except OSError as e:
        os.write(2, f"pyclishot: cannot run {shell}: {e.strerror}\n".encode())


def has_read(line: int) -> bool:
    """Whether the shell has read the key that was typed to it before it started: `line` is the side of the terminal that the shell reads.

    Its line editor reads each key when it is typed. Until it runs, the terminal keeps the key for a program that would read
    a whole line. What a startup file does before that, a logo on a cleared screen for example, is not an answer to the key.
    """
    try:
        by_line = bool(termios.tcgetattr(line)[3] & termios.ICANON)
        waiting = struct.unpack("i", fcntl.ioctl(line, termios.FIONREAD, b"\0\0\0\0"))[0]
    except (OSError, termios.error):  # the terminal does not tell: the wait for a quiet shell is all that is left
        return True
    return not by_line and not waiting


def git_runs(listed: str, shell: int) -> bool:
    """Whether a program named git runs under the process `shell`, in what `ps` listed: the number of each process, the one of its parent, its name.

    Many prompts show the state of a git repository, and some draw first and fill that part in when git has answered.
    """
    parent: dict[int, int] = {}
    named = []
    for line in listed.splitlines():
        fields = line.split(None, 2)
        if len(fields) == 3 and fields[0].isdigit() and fields[1].isdigit():
            parent[int(fields[0])] = int(fields[1])
            if os.path.basename(fields[2].strip()) == "git":  # the name is a whole path on macOS
                named.append(int(fields[0]))
    for process in named:
        above = set()
        while process in parent and process not in above:
            above.add(process)
            process = parent[process]
            if process == shell:
                return True
    return False


def works_on(shell: int) -> bool:
    """Whether git runs under the shell now. Where the programs cannot be listed, nothing is known of it: no."""
    try:
        listed = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,comm="], stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=LIMIT)
    except (OSError, subprocess.SubprocessError):
        return False
    return git_runs(listed.stdout.decode("utf-8", errors="replace"), shell)


def asked(cols: int, palette: Sequence[str] = ANSI, limit: float = LIMIT, quiet: float = QUIET, again: float = AGAIN) -> tuple[Prompt, bool]:
    """The prompt that the shell of the user draws in a terminal `cols` columns wide, and whether it is whole.

    `palette` gives the 16 colors of that terminal, as a screen takes them: with the colors of a terminal, the prompt has them
    as they are, as the output of a command has.

    The shell is started as a terminal starts it, and Ctrl-L is typed to it: its line editor then erases the screen and draws
    the prompt again, without what its startup files printed. The prompt is whole once the shell has written nothing for
    `quiet` seconds, while no git that it started still runs. A shell that has read the key and has erased nothing after `again`
    seconds gets other keys that ask for the same, once. After `limit` seconds, a prompt that was drawn is taken as it is, and told as not
    whole. Refused when the shell drew none: it ended, or it does not draw its prompt again for that key.
    """
    if termios is None:
        raise Refused("this system has no pseudo-terminal to start a shell in")
    shell = user_shell()
    with handled({"SIGCHLD": signal.SIG_DFL, **dict.fromkeys(ENDED_BY, leave)}):
        terminal, line = os.openpty()
        try:
            pid = os.fork()
        except OSError as e:
            os.close(terminal)
            os.close(line)
            raise Refused(f"cannot start {shell}: {e.strerror}") from None
        if pid == 0:
            try:
                os.close(terminal)
                os.login_tty(line)  # the terminal controls the session of the shell: a shell needs that to run its line editor
                start(shell, cols)
            finally:
                os._exit(127)
        try:
            return drawn(shell, pid, terminal, line, Display(cols, palette), limit, quiet, again)
        finally:
            os.close(line)
            os.close(terminal)  # the system tells the shell that its terminal is gone: it ends as when a window is closed
            patience = time.monotonic() + LAST
            with contextlib.suppress(ChildProcessError, ProcessLookupError):  # it ended, and that was seen
                while os.waitpid(pid, os.WNOHANG)[0] == 0:
                    if time.monotonic() > patience:
                        os.kill(pid, signal.SIGKILL)
                        os.waitpid(pid, 0)
                        break
                    time.sleep(0.005)


def drawn(shell: str, pid: int, terminal: int, line: int, screen: Display, limit: float, quiet: float, again: float) -> tuple[Prompt, bool]:
    """Read what the shell `pid` draws on `terminal` until its prompt is whole: what `asked` returns. `line` is the side that the shell reads."""
    decode = codecs.getincrementaldecoder("utf-8")("replace")
    wrote = bytearray()  # all that the shell wrote, for an error that quotes it
    held = ""  # the start of an escape sequence that was read without its end
    key_read = False
    before = 0  # how many times the screen had been erased when the shell had not read the key yet
    typed_again = False

    def take() -> bool:
        """Write on the screen what the shell wrote since the last time, and answer its questions. False: there was nothing."""
        nonlocal held
        if not select.select([terminal], [], [], LOOK)[0]:
            return False
        try:
            data = os.read(terminal, 65536)
        except OSError:
            return False
        wrote.extend(data)
        text = held + decode.decode(data)
        cut = CUT.search(text)
        text, held = (text[: cut.start()], text[cut.start() :]) if cut else (text, "")
        screen.feed(text)
        if screen.answers:
            with contextlib.suppress(OSError):
                os.write(terminal, bytes(screen.answers))
            screen.answers.clear()
        return bool(data)

    def whole() -> bool:
        """The shell has read the key, has erased the screen since, and has drawn something there."""
        return key_read and screen.erased > before and bool(screen.shown())

    # A shell that asks its terminal and does not read the answers fills what the terminal keeps for it: a write that waited for
    # room there would never come back, and nothing would be read any more. Such a write gives up instead.
    os.set_blocking(terminal, False)
    with contextlib.suppress(OSError):  # a shell that is already gone: the loop tells it
        os.write(terminal, REDRAW)  # before the shell is ready: its line editor finds the key when it starts
    start = last = time.monotonic()
    while time.monotonic() - start < limit:
        more = take()
        if not key_read:
            # Looked at once what the shell wrote is read: while the key waits, all of that was written before the shell read it,
            # the logo that a startup file draws on a cleared screen too. Such a clear is not the answer to the key.
            key_read = has_read(line)
            if not key_read:
                before = screen.erased
        if more:
            last = time.monotonic()
            continue
        if os.waitpid(pid, os.WNOHANG)[0]:
            patience = time.monotonic() + LAST
            while take() and time.monotonic() < patience:  # its last words: a program that it left may write with no end
                pass
            raise Refused(f"{shell} ended before it drew a prompt{quoted(wrote)}")
        silent = time.monotonic() - last
        if silent >= quiet and whole():
            if not works_on(pid):
                return taken(screen), True
            last = time.monotonic()  # the next look at git comes after one more wait
        elif silent >= again and key_read and screen.erased == before and not typed_again:
            typed_again = True
            with contextlib.suppress(OSError):
                os.write(terminal, REDRAW_AGAIN)
            last = time.monotonic()
    if whole():  # a prompt that waits for something slow, a remote repository for example, was drawn long before
        return taken(screen), False
    raise Refused(
        f"{shell} did not draw its prompt again in {limit:g} seconds when Ctrl-L was typed to it{quoted(wrote)}. "
        "--theme terminal takes the prompt of a shell that does, as bash, zsh and fish do: to take the one of another shell than "
        "the one that $SHELL names, write SHELL=/path/to/that/shell before pyclishot"
    )


def quoted(wrote: bytes) -> str:
    """The end of what a shell wrote, as an error tells it: on one line, with its control characters written out."""
    if not wrote.strip():
        return " (it wrote nothing)"
    said = wrote.decode("utf-8", errors="replace").strip()[-KEPT:]
    return f" (it wrote {said!r})"


def taken(screen: Screen) -> Prompt:
    """The prompt that a screen holds: the lines that it shows, without the blank ones that start them, and its cursor.

    The lines that left the screen by its top are not a part of it: no prompt is higher than its terminal.
    """
    lines = [list(line) for line in screen.lines]
    first = next((number for number in range(screen.top, len(lines)) if runs(lines[number])), screen.top)
    first = min(first, screen.y)  # the line of the cursor is a line of the prompt, blank or not
    return Prompt(lines[first:], screen.y - first, screen.x)
