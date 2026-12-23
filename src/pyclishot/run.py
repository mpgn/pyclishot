"""Run a command and record what it prints."""

import contextlib
import os
import select
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

from .terminal import ROWS

try:
    import fcntl
    import pty
    import struct
    import termios
    import tty
except ImportError:  # Windows has no pseudo-terminal
    pty = None

INTERRUPT = b"\x03"  # Ctrl-C
WAIT = 0.1  # seconds at most between two looks at the terminal of the command
LAST_WORDS = 1.0  # seconds given to a command that is over for its last output, when a program that it started holds its terminal
SETTLE = 0.02  # seconds before the terminal closes: a program that the command starts last and that is to outlive it has set itself up
ENDED_BY = ("SIGTERM", "SIGHUP", "SIGQUIT")  # the signals that end pyclishot: the terminal of the user gets its mode back first
NOT_IGNORED = ("SIGPIPE", "SIGXFZ", "SIGXFSZ")  # Python ignores them, and a program keeps the signals that are ignored when it starts
# The keys that pyclishot read itself before a command ran, with the answer of the terminal that it asked for its colors: the first command gets them
typed_ahead = bytearray()
IUTF8 = 0x4000 if sys.platform in ("linux", "darwin") else 0  # the terminal flag of this name, which Python knows from 3.13 on


def run(command: str, cols: int) -> tuple[bytes, int]:
    """Run `command` with the shell of the user: return what it printed and its exit status.

    The output is also shown while it comes. Where pseudo-terminals exist, the command runs in one that is `cols`
    columns wide: it keeps its colors as in a real terminal, and it can be typed to and interrupted.
    """
    return run_in_pipe(command, cols) if pty is None else run_in_terminal(command, cols)


def user_shell() -> str:
    """The shell named by $SHELL, so that a command is read as where the user types it, or sh without one."""
    shell = os.environ.get("SHELL", "")
    return shell if shell and shutil.which(shell) else "sh"


def show(data: bytes) -> None:
    """Write what the command printed on the standard output, for the person who watches it run."""
    if sys.stdout is None:  # it was closed when pyclishot started
        return
    try:
        sys.stdout.buffer.write(data)
        sys.stdout.flush()
    except OSError:  # nobody reads it any more: the command goes on, and what is written from now on is lost without an error
        with open(os.devnull, "wb") as nowhere:
            os.dup2(nowhere.fileno(), sys.stdout.fileno())


@contextlib.contextmanager
def handled(handlers: dict[str, Any]) -> Iterator[None]:
    """While a command runs, each signal named in `handlers` does what is given for it.

    A signal that is ignored stays so, but for the one that tells the end of the command. Signals cannot be set
    outside the main thread: nothing is done there.
    """
    before = {}
    with contextlib.suppress(ValueError):  # not the main thread
        for name, handler in handlers.items():
            number = getattr(signal, name, None)  # Windows has few of them
            if number is not None and (name == "SIGCHLD" or signal.getsignal(number) not in (signal.SIG_IGN, None)):
                before[number] = signal.signal(number, handler)
    try:
        yield
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)


def leave(number: int, _: object) -> None:
    """End pyclishot as a signal asks, by the way that puts things back in order."""
    raise SystemExit(128 + number)


def at_keyboard() -> bool:
    """Whether somebody can type: the standard input is a terminal, and the shell did not put pyclishot in the background."""
    if sys.__stdin__ is None:  # closed when pyclishot started: its number, 0, may be the one of another file by now
        return False
    try:
        return os.isatty(0) and os.tcgetpgrp(0) == os.getpgrp()
    except OSError:  # a terminal that pyclishot was not started from: it can be read
        return True


@contextlib.contextmanager
def keys_as_typed(keyboard: bool) -> Iterator[None]:
    """While the command runs, each key is read when it is typed and nothing is done with it here: Ctrl-C too goes to the command."""
    mode = None
    if keyboard:
        with contextlib.suppress(termios.error):
            mode = termios.tcgetattr(0)
            tty.setraw(0, termios.TCSADRAIN)  # what was typed before now is kept: it is for the command
    try:
        yield
    finally:
        if mode:
            with contextlib.suppress(termios.error):  # the terminal is gone
                termios.tcsetattr(0, termios.TCSADRAIN, mode)


def kept_apart(fd: int) -> int:
    """Give a file a number above the ones of the standard input and outputs.

    One of these that was closed when pyclishot started leaves its number free: the file that takes it would be read,
    written or replaced in its place.
    """
    if fd > 2:
        return fd
    try:
        return fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 3)
    finally:
        os.close(fd)


def in_new_terminal(controlling: bool) -> tuple[int, int]:
    """Start a process whose standard input and outputs are a new terminal, in a session of its own.

    Return 0 in that process and its number in this one, then the side of the terminal that this one reads and types at,
    as pty.fork() does. Without `controlling`, the terminal is only a file for that session: no key of it is a signal,
    and a program that opens /dev/tty to ask a question finds nothing there, as in a script that no terminal started.
    """
    if controlling:
        return pty.fork()
    terminal, inside = (kept_apart(fd) for fd in os.openpty())
    try:
        pid = os.fork()
    except OSError:
        os.close(terminal)
        os.close(inside)
        raise
    if pid == 0:
        try:
            os.close(terminal)
            os.setsid()
            for fd in (0, 1, 2):
                os.dup2(inside, fd)
        except OSError:
            os._exit(127)
    os.close(inside)
    return pid, terminal


def lead(program: Callable[[], None] | None, cols: int, source: int | None, tell: int, alive: int) -> bool:
    """In the new process, which leads the session of the new terminal: start the program in one more process, tell how it ended, and stay.

    `program` becomes the program there, and comes back only if it could not. Without it, that process goes on from here
    as the program that called pyclishot: this is the one case where True is returned.

    When the leader of a session ends, the system hangs up the programs of its terminal. Were the shell the leader,
    what it leaves behind would be ended before its last output is read: a job in the background, the `tee` of a
    script that writes a log.

    `alive` is a pipe that comes to its end when pyclishot is gone. A pyclishot that is killed has no time to end the program, which
    would go on with nobody to see it, a scan for example: it is ended from here.
    """
    # the signals meant for the command are not for this process: the ones of the keys, and what a script sends to its group
    before = signal.pthread_sigmask(signal.SIG_BLOCK, set(signal.valid_signals()) - {signal.SIGHUP})
    try:
        shell = os.fork()
    except OSError as e:
        os.write(2, f"pyclishot: cannot start a process: {e.strerror}\n".encode())
        return False
    if shell == 0:
        signal.pthread_sigmask(signal.SIG_SETMASK, before)
        if source is not None:
            os.dup2(source, 0)
        if program:
            program()
            return False
        sized(cols)
        return True
    signal.signal(signal.SIGHUP, signal.SIG_DFL)  # the end of the terminal ends this process, and the system then hangs up the others
    with open(os.devnull, "r+b") as nowhere:  # the terminal is held open by the programs that write in it only
        for fd in (0, 1, 2):
            os.dup2(nowhere.fileno(), fd)
    if source is not None:
        os.close(source)
    status = waited_for(shell, alive)
    if status is None:
        hang_up(0, signal.SIGTERM)  # nohup makes a program deaf to the hang-up alone
        os._exit(0)
    os.write(tell, struct.pack("i", status))
    os.close(tell)
    os.read(alive, 1)  # pyclishot ends this process before the pipe comes to its end, but when it is killed
    hang_up(0)
    os._exit(0)


def waited_for(shell: int, alive: int) -> int | None:
    """In the leader of the session: the status of the shell once it has ended, or None if pyclishot is gone before."""
    woken, wake = os.pipe()  # the end of a child process wakes up what reads this pipe
    os.set_blocking(wake, False)
    signal.set_wakeup_fd(wake, warn_on_full_buffer=False)
    signal.signal(signal.SIGCHLD, lambda *_: None)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGCHLD})  # it was blocked until now: a shell that has already ended is told too
    while True:
        ready = select.select([alive, woken], [], [])[0]
        pid, status = os.waitpid(shell, os.WNOHANG)
        if pid:
            return status
        if alive in ready:
            return None
        os.read(woken, 64)  # a shell that was only stopped


def hang_up(group: int, *before: int) -> None:
    """Tell the programs of a group that their terminal is gone, after the signals `before`. The group 0 is the one of this process."""
    for number in (*before, signal.SIGHUP, signal.SIGCONT):
        # Nobody is left to tell once the first signal has ended them all: macOS calls it a lack of permission.
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(group, number)


def sized(cols: int) -> None:
    """In a new process whose terminal is new: set the terminal up, `cols` columns wide."""
    with contextlib.suppress(OSError, termios.error):
        fcntl.ioctl(1, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, min(cols, 0xFFFF), 0, 0))
        attributes = termios.tcgetattr(1)
        attributes[0] |= getattr(termios, "IUTF8", IUTF8)  # what is typed is UTF-8: Backspace takes a whole character away
        termios.tcsetattr(1, termios.TCSANOW, attributes)


def settled(cols: int) -> dict[str, str]:
    """In a new process whose terminal is new: set things up for a shell, and return its environment."""
    sized(cols)
    for name in NOT_IGNORED:
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), signal.SIG_DFL)
    # no pager, the size of the terminal for the programs that do not ask it, and a terminal type that has colors
    env = {**os.environ, "PAGER": "cat", "GIT_PAGER": "cat", "MANPAGER": "cat", "COLUMNS": str(cols), "LINES": str(ROWS)}
    if env.get("TERM", "") in ("", "dumb"):
        env["TERM"] = "xterm-256color"
    return env


def start(command: str, cols: int) -> None:
    """In the process that is to run the command in the new terminal: set things up for it, then become the shell."""
    env = settled(cols)
    shell = user_shell()
    try:
        os.execvpe(shell, [shell, "-c", command], env)
    except OSError as e:
        os.write(2, f"pyclishot: cannot run {shell}: {e.strerror}\n".encode())


def run_in_terminal(command: str, cols: int) -> tuple[bytes, int]:
    played = in_terminal(lambda: start(command, cols), cols)
    assert played is not None  # only a process that goes on has nothing to return
    return played


def split(cols: int) -> tuple[bytes, int] | None:
    """Go on in two processes: in the new one, the program that called this goes on in a terminal of its own, and None is returned.

    In the first process, return what the program printed and its exit status, once it has ended.
    """
    return in_terminal(None, cols)


def in_terminal(program: Callable[[], None] | None, cols: int) -> tuple[bytes, int] | None:
    """Run in a new terminal what lead() starts there, and return what it printed and its exit status, or None in the process that goes on."""
    keyboard = at_keyboard()
    opened = []  # what the new processes need, and this one does not
    with handled({"SIGCHLD": signal.SIG_DFL}):  # where the end of child processes is ignored, the system does not keep their status
        try:
            source = None
            if not keyboard:
                # Nobody types: the command reads what pyclishot was given to read, as a command in a script does,
                # and nothing if that is a terminal out of reach. Its new terminal is only where it writes.
                piped = sys.__stdin__ is not None and not os.isatty(0)
                source = fcntl.fcntl(0, fcntl.F_DUPFD_CLOEXEC, 3) if piped else kept_apart(os.open(os.devnull, os.O_RDONLY))
                opened.append(source)
            report, tell = (kept_apart(fd) for fd in os.pipe())  # the leader of the new session tells the status of the shell by it
            opened.append(tell)
            alive, hold = (kept_apart(fd) for fd in os.pipe())  # the leader reads the end of it when this process, which alone holds it, is gone
            opened.append(alive)
            try:
                leader, terminal = in_new_terminal(keyboard)
                if leader == 0:
                    goes_on = False
                    try:
                        os.close(report)
                        os.close(hold)
                        goes_on = lead(program, cols, source, tell, alive)
                    finally:
                        if not goes_on:
                            os._exit(127)
                    return None
            except BaseException:
                os.close(report)
                os.close(hold)
                raise
        finally:
            for fd in opened:
                os.close(fd)
        try:
            terminal = kept_apart(terminal)
            output, status = record(report, terminal, keyboard, leader)
        except SystemExit as e:
            # A signal ends pyclishot: the program gets it too. It may have more to do then than at the hang-up below, and is given
            # a moment for it, or it may be deaf to that hang-up: what nohup starts is.
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(leader, int(e.code or 0) - 128)
            select.select([report], [], [], LAST_WORDS)
            raise
        finally:
            os.close(report)
            # A command that still runs is told that its terminal is gone. Where the terminal controls the session, the
            # system does it: it ends the leader, then hangs up the programs in the terminal.
            os.close(terminal)
            if not keyboard:
                hang_up(leader)
            with contextlib.suppress(ProcessLookupError):
                os.kill(leader, signal.SIGKILL)  # whatever was done about the signal of the system
            _, left = os.waitpid(leader, 0)
            os.close(hold)  # after the end of the leader: it would take this for the end of pyclishot
    # a leader that ended without a word about the shell ended as the shell did: a script that signals its whole group
    return output, os.waitstatus_to_exitcode(left if status is None else status)


def record(report: int, terminal: int, typing: bool, leader: int) -> tuple[bytes, int | None]:
    """Take what a command prints on its terminal until `report` tells its status, and give it the keys that are typed.

    Return what it printed and the status: None if `report` closed without one. Without `typing`, the terminal does
    not control the session that `leader` leads.
    """
    output = bytearray()
    keyboard = typing

    def read() -> bytes | None:
        """What was printed since the last time. None: nothing yet. Empty: no more of it, no program holds the terminal."""
        try:
            data = os.read(terminal, 65536)
        except BlockingIOError:
            return None
        except OSError:  # how Linux tells it
            return b""
        output.extend(data)
        return data

    def interrupt(*_: object) -> None:
        """Ctrl-C that comes as a signal is typed to the command: it stops the command, not pyclishot."""
        with contextlib.suppress(OSError):
            os.write(terminal, INTERRUPT)
            if not typing:  # the key is shown, and it is no signal there
                os.killpg(leader, signal.SIGINT)

    typed = bytes(typed_ahead) if typing else b""  # read from the keyboard, and not yet written to the terminal
    typed_ahead.clear()
    held = True  # a program holds the terminal: there may be more to read
    pause = 0.001  # seconds before the next look at a command that left its terminal: it is most often about to end
    ended, status = False, None
    os.set_blocking(terminal, False)  # a write gives up when the command does not read: waiting would stop us from reading
    with handled({"SIGINT": interrupt, **dict.fromkeys(ENDED_BY, leave)}), keys_as_typed(keyboard):
        while not ended:
            sources = [report] + [terminal] * held + [0] * (keyboard and not typed)
            readable, writable, _ = select.select(sources, [terminal] if typed else [], [], WAIT if held else pause)
            if terminal in readable or not held:  # a terminal that no program holds can be opened again
                data = read()
                if data:
                    show(data)
                held = data != b""
                pause = 0.001 if held else min(2 * pause, WAIT)
            if writable:
                try:
                    typed = typed[os.write(terminal, typed) :]
                except BlockingIOError:  # no room after all
                    pass
                except OSError:
                    typed = b""
            elif 0 in readable:
                try:
                    typed = os.read(0, 1024)
                except OSError:
                    typed = b""
                keyboard = bool(typed)
            if report in readable:
                word = os.read(report, 4)
                ended, status = True, struct.unpack("i", word)[0] if len(word) == 4 else None
        # The last output of the command is still to read, then the terminal closes. A program that the command left
        # running can hold it open and go on printing: it is given a moment, in which the time to show does not count.
        deadline = time.monotonic() + LAST_WORDS
        while held and (wait := deadline - time.monotonic()) > 0 and select.select([terminal], [], [], wait)[0]:
            data = read()
            if data:
                shown = time.monotonic()
                show(data)
                deadline += time.monotonic() - shown
            held = data != b""
        if not held:  # the end of the terminal ends what the command left running, but for what took steps against it
            time.sleep(SETTLE)
    return bytes(output), status


def run_in_pipe(command: str, cols: int) -> tuple[bytes, int]:
    """Without a terminal, programs drop their colors unless they obey one of these variables."""
    env = {**os.environ, "COLUMNS": str(cols), "LINES": str(ROWS), "FORCE_COLOR": "1", "CLICOLOR_FORCE": "1"}
    output = bytearray()

    def copy(pipe: Any) -> None:
        while data := pipe.read1(65536):
            output.extend(data)
            show(data)

    # Ctrl-C reaches the command too, which shares the console: pyclishot waits for it to end, and draws what it printed.
    with handled({"SIGINT": lambda *_: None}):
        # the command reads what pyclishot was given to read
        stdin = None if sys.__stdin__ else subprocess.DEVNULL
        process = subprocess.Popen(command, shell=True, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
        reader = threading.Thread(target=copy, args=(process.stdout,), daemon=True)
        reader.start()
        status = process.wait()
        reader.join(LAST_WORDS)  # a program that the command left running holds the pipe open
    return bytes(output), status
