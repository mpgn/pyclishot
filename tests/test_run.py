"""Running a command and recording what it prints."""

import contextlib
import os
import select
import shutil
import signal
import subprocess
import sys
import time

import pytest

from pyclishot.colors import QUESTIONS
from pyclishot.run import run, run_in_pipe
from pyclishot.terminal import ROWS

PYTHON = f'"{sys.executable}"'
PYCLISHOT = [sys.executable, "-m", "pyclishot"]
needs_terminal = pytest.mark.skipif(sys.platform == "win32", reason="no pseudo-terminal on Windows")


@pytest.fixture
def piped(tmp_path):
    """Make of some bytes the standard input, as `pyclishot ... < file` does."""
    keyboard = os.dup(0)

    def pipe(data: bytes) -> None:
        (tmp_path / "input").write_bytes(data)
        with open(tmp_path / "input", "rb") as file:
            os.dup2(file.fileno(), 0)

    yield pipe
    os.dup2(keyboard, 0)
    os.close(keyboard)


def test_output_and_status_are_returned(capfd):
    output, status = run(f'{PYTHON} -c "print(6 * 7)"', 80)
    assert (output.split(), status) == ([b"42"], 0)
    assert capfd.readouterr().out.split() == ["42"]  # the output is also shown while the command runs


def test_failure_is_reported_by_the_status():
    output, status = run(f'{PYTHON} -c "import sys; print(1); sys.exit(3)"', 80)
    assert (output.split(), status) == ([b"1"], 3)


@needs_terminal
def test_command_sees_a_terminal_of_the_asked_width():
    output, _ = run(f'{PYTHON} -c "import os, sys; print(sys.stdout.isatty(), sys.stderr.isatty(), *os.get_terminal_size())"', 97)
    assert output.split() == [b"True", b"True", b"97", str(ROWS).encode()]


@needs_terminal
def test_command_is_a_shell_command_and_errors_are_recorded_too():
    output, status = run("echo one; echo two >&2; printf '%s\\n' a b | tr a-z A-Z; exit 4", 80)
    assert (output, status) == (b"one\r\ntwo\r\nA\r\nB\r\n", 4)
    output, status = run("no-such-command-here", 80)
    assert b"not found" in output and status == 127


@needs_terminal
def test_command_is_run_by_the_shell_of_the_user(tmp_path, monkeypatch):
    shell = tmp_path / "myshell"
    shell.write_text('#!/bin/sh\necho "myshell $1: $2"\n')
    shell.chmod(0o755)
    monkeypatch.setenv("SHELL", str(shell))
    assert run("cd x; and y 'z'", 80) == (b"myshell -c: cd x; and y 'z'\r\n", 0)


@needs_terminal
@pytest.mark.parametrize("shell", ["", "/no/such/shell", None])
def test_sh_runs_the_command_when_no_shell_is_named(monkeypatch, shell):
    if shell is None:
        monkeypatch.delenv("SHELL")
    else:
        monkeypatch.setenv("SHELL", shell)
    assert run("echo $0", 80) == (b"sh\r\n", 0)


@needs_terminal
@pytest.mark.parametrize(("term", "seen"), [("dumb", "xterm-256color"), ("", "xterm-256color"), ("vt220", "vt220")])
def test_pagers_are_off_and_the_terminal_type_has_colors(monkeypatch, term, seen):
    monkeypatch.setenv("TERM", term)
    monkeypatch.setenv("PAGER", "less")
    monkeypatch.setenv("MANPAGER", "less -R")
    output, _ = run('echo "$PAGER $GIT_PAGER $MANPAGER $TERM $COLUMNS $LINES"', 80)
    assert output.decode().split() == ["cat", "cat", "cat", seen, "80", str(ROWS)]


@needs_terminal
def test_without_a_keyboard_the_command_reads_the_input_of_pyclishot(piped):
    piped(b"bob\nand the rest\n")
    # the command reads it as a command of a script does: nothing is typed in its terminal, which shows no answer
    assert run("read name; echo hello $name; test -t 0 || echo not typed; test -t 1 && echo to a terminal", 80) == (
        b"hello bob\r\nnot typed\r\nto a terminal\r\n",
        0,
    )
    assert os.read(0, 100) == b"and the rest\n"  # what the command did not read is left: a loop that reads commands goes on


@needs_terminal
@pytest.mark.parametrize(("data", "output"), [(b"", b"next\r\nlast\r\n"), (b"abc", b"abcnext\r\nlast\r\n")])
def test_at_the_end_of_the_input_a_command_that_reads_goes_on(piped, data, output):
    piped(data)
    assert run("cat; echo next; cat; echo last", 80) == (output, 0)


@needs_terminal
def test_input_that_no_command_reads_does_not_block(piped):
    piped(b"yes\n" * 250_000)
    output, status = run(f"{PYTHON} -c \"for _ in range(3000): print('x' * 100)\"", 80)
    assert (output.count(b"x"), status) == (300_000, 0)
    assert os.read(0, 4) == b"yes\n"  # and none of it was taken


@needs_terminal
def test_a_pipeline_that_ends_early_shows_no_error():
    # Python ignores the signal that ends a program whose reader is gone: a command must not take that after it
    assert run("yes | head -1; seq 1 100000 | head -2", 80) == (b"y\r\n1\r\n2\r\n", 0)


@needs_terminal
def test_what_is_typed_is_read_as_utf8():
    assert b" iutf8" in run("stty -a <&1", 80)[0]  # so that Backspace erases a whole character


@needs_terminal
@pytest.mark.parametrize(
    ("command", "lines"),
    [
        ("(sleep 0.2; echo late) & echo now", [b"now", b"late"]),  # a job in the background
        ("seq 1 3000 | (sleep 0.2; cat) & echo first", [b"first", *(b"%d" % number for number in range(1, 3001))]),  # the `tee` of a script that logs
    ],
)
def test_what_a_command_leaves_behind_prints_its_last_output(command, lines):
    # the end of the shell is not the end of its terminal
    output, status = run(command, 80)
    # the lines and not the bytes: in a burst of output, the terminal of macOS now and then ends a line with two carriage returns
    assert (output.split(), status) == (lines, 0) and output.endswith(b"\r\n")


@needs_terminal
@pytest.mark.parametrize("refused", [("SIGCONT",), ("SIGHUP", "SIGCONT")])  # by their names: Windows lacks these signals
def test_a_system_that_refuses_to_signal_processes_that_have_ended_is_obeyed(monkeypatch, piped, refused):
    # macOS: once the end of the terminal has ended all the processes of the command, telling them more is not permitted
    told = []

    def signal_group(group, number, signal_group=os.killpg):
        told.append(number)
        if signal.Signals(number).name in refused:
            raise PermissionError(1, "Operation not permitted")
        signal_group(group, number)

    monkeypatch.setattr(os, "killpg", signal_group)
    piped(b"")
    assert run("echo done", 80) == (b"done\r\n", 0)
    assert told == [signal.SIGHUP, signal.SIGCONT]


@needs_terminal
def test_a_command_that_signals_its_whole_group_ends_with_its_own_status():
    assert run("trap 'echo told' TERM; kill 0; exit 4", 80) == (b"told\r\n", 4)
    assert run("kill 0; echo not reached", 80) == (b"", -signal.SIGTERM)


@needs_terminal
def test_without_a_keyboard_a_question_asked_on_the_terminal_does_not_wait(piped):
    piped(b"")
    # as in a script that no terminal started, there is no terminal to ask on, and a program knows it at once
    asked = "if (exec </dev/tty) 2>/dev/null; then echo a terminal to ask on; else echo none to ask on; fi; test -t 1 && echo one to write on"
    assert run(asked, 80) == (b"none to ask on\r\none to write on\r\n", 0)


@needs_terminal
@pytest.mark.parametrize("command", ["trap '' HUP; sleep 60 & echo $!", "trap '' HUP; (while sleep 0.2; do echo tick; done) & echo $!"])
def test_a_program_left_behind_does_not_hold_the_picture(command):
    # the program ignores the signal that tells the end of its terminal: it goes on, and the test ends it
    start = time.monotonic()
    output, status = run(command, 80)  # the terminal stays open as long as the program runs, and it may go on printing
    os.kill(int(output.split()[0]), signal.SIGKILL)
    assert status == 0 and time.monotonic() - start < 30


@needs_terminal
@pytest.mark.parametrize("keeper", ["nohup", "setsid"])
def test_a_program_started_last_to_outlive_its_terminal_does(keeper, monkeypatch):
    if shutil.which(keeper) is None:
        pytest.skip(f"no {keeper} here")
    monkeypatch.setattr("pyclishot.run.SETTLE", 0.5)  # the mechanism is tested, not the time that a busy machine needs
    output, status = run(f"{keeper} sleep 60 >/dev/null 2>&1 & echo $!", 80)
    time.sleep(0.1)
    pid = int(output.split()[0])
    try:
        assert status == 0 and runs(pid)
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)


@needs_terminal
def test_a_command_that_leaves_its_terminal_is_waited_for():
    # closing the terminal at once would end the command with a signal
    assert run("exec >/dev/null 2>&1 </dev/null; sleep 0.5; exit 5", 80) == (b"", 5)
    assert [run("exec >&- 2>&- <&-; exit 0", 80) for _ in range(20)] == [(b"", 0)] * 20


def picture(tmp_path) -> str:
    """The SVG that the pyclishot of a test wrote."""
    return (tmp_path / "shot.svg").read_text(encoding="utf-8")


def run_pyclishot(tmp_path, command, redirection, **options):
    """Run pyclishot from a shell, for the redirections that Python cannot ask for: `<&-` closes the standard input."""
    return subprocess.run(
        ["sh", "-c", f'exec "$@" {redirection}', "sh", *PYCLISHOT, "-o", str(tmp_path / "shot.svg"), command], check=False, timeout=120, **options
    )


@needs_terminal
@pytest.mark.parametrize("redirection", ["<&-", ">&-", "2>&-", "<&- >&- 2>&-"])
def test_closed_standard_streams_are_done_without(tmp_path, redirection):
    assert run_pyclishot(tmp_path, "echo one; cat; echo two", redirection, stdin=subprocess.DEVNULL, capture_output=True).returncode == 0
    assert ">one<" in picture(tmp_path) and ">two<" in picture(tmp_path)


@needs_terminal
def test_nothing_of_another_file_is_typed_when_the_standard_input_is_closed(tmp_path):
    # the descriptor of a closed standard input is free: the next file that the program opens takes it
    done = run_pyclishot(tmp_path, "cat", "<&-", capture_output=True)
    assert (done.returncode, done.stdout.decode().split()) == (0, [str(tmp_path / "shot.svg")])


@pytest.mark.parametrize("end", ["'\\n'", "''"])  # after an output that ends in the middle of a line, pyclishot ends the line itself
def test_the_command_goes_on_when_nobody_reads_the_standard_output_any_more(tmp_path, end):
    command = f"{PYTHON} -c \"import time; print('one', flush=True); time.sleep(0.5); print('two', end={end})\""
    with subprocess.Popen([*PYCLISHOT, "-o", str(tmp_path / "shot.svg"), command], stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        process.stdout.close()
        assert process.wait(timeout=120) == 0 and process.stderr.read() == b""
    assert ">two<" in picture(tmp_path)


@needs_terminal
def test_what_is_said_of_a_command_that_fails_goes_nowhere_else_when_nobody_can_read_it(tmp_path):
    done = run_pyclishot(tmp_path, "echo hi; exit 3", "2>&-", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)  # no standard error
    assert done.returncode == 0 and done.stdout.split() == [b"hi", str(tmp_path / "shot.svg").encode()]
    with subprocess.Popen([*PYCLISHOT, "-o", str(tmp_path / "shot.svg"), "echo hi; exit 3"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as process:
        process.stderr.close()  # and one that nobody reads
        assert process.wait(timeout=120) == 0


@needs_terminal
def test_at_a_keyboard_keys_go_to_the_command_and_ctrl_c_stops_it(tmp_path):
    # "ready" is printed by the process that sleeps: Ctrl-C does not come while the shell starts it
    command = "printf 'name? '; read name; echo hello $name; sh -c 'echo ready; exec sleep 60'; echo end"
    pid, keyboard = at_a_keyboard([*PYCLISHOT, "-o", str(tmp_path / "shot.svg"), command])
    try:
        screen = read_until(keyboard, b"name? ")
        os.write(keyboard, b"bob\r")
        screen = read_until(keyboard, b"ready", screen)
        os.write(keyboard, b"\x03")
        screen = read_until(keyboard, b"was stopped by signal 2", screen)
        read_until(keyboard, b"shot.svg", screen)
        assert ended(pid, keyboard) == 0
    finally:
        os.close(keyboard)
    assert ">name? bob<" in picture(tmp_path) and ">hello bob<" in picture(tmp_path) and ">end<" not in picture(tmp_path)


@needs_terminal
def test_at_a_keyboard_the_command_can_ask_on_its_terminal_and_what_it_leaves_behind_is_read(tmp_path):
    command = "(exec </dev/tty) && echo a terminal to ask on; (sleep 0.2; echo late) & echo now"
    pid, keyboard = at_a_keyboard([*PYCLISHOT, "-o", str(tmp_path / "shot.svg"), command])
    try:
        read_until(keyboard, b"shot.svg")
        assert ended(pid, keyboard) == 0
    finally:
        os.close(keyboard)
    assert all(f">{line}<" in picture(tmp_path) for line in ("a terminal to ask on", "now", "late"))


@needs_terminal
def test_what_was_typed_before_pyclishot_took_the_keyboard_is_for_the_command(tmp_path):
    pid, keyboard = at_a_keyboard([*PYCLISHOT, "-o", str(tmp_path / "shot.svg"), "printf 'name? '; read name; echo hello $name"])
    try:
        os.write(keyboard, b"bob\r")  # pyclishot has not started yet
        read_until(keyboard, b"shot.svg")
        assert ended(pid, keyboard) == 0
    finally:
        os.close(keyboard)
    assert "hello bob<" in picture(tmp_path)  # the answer was there before the question: it is shown above it


@needs_terminal
def test_what_was_typed_while_the_terminal_was_asked_for_its_colors_is_for_the_command(tmp_path):
    answer = b"\x1b]10;rgb:f8f8/f8f8/f2f2\x07\x1b]11;rgb:2828/2a2a/3636\x07\x1b[?62;22c"  # its text, its background, and what it is
    pid, keyboard = at_a_keyboard([*PYCLISHOT, "-o", str(tmp_path / "shot.svg"), "--colors", "terminal", "printf 'name? '; read name; echo hello $name"])
    try:
        os.write(keyboard, b"bob\r")  # pyclishot has not started yet
        screen = read_until(keyboard, QUESTIONS.encode())
        os.write(keyboard, answer)
        read_until(keyboard, b"shot.svg", screen)
        assert ended(pid, keyboard) == 0
    finally:
        os.close(keyboard)
    assert "hello bob<" in picture(tmp_path) and 'fill="#282a36"' in picture(tmp_path)  # in the window of that terminal


def at_a_keyboard(argv):
    """Start a program in a new terminal, of which the test is the keyboard and the screen: return its process and the terminal."""
    import pty

    pid, keyboard = pty.fork()
    if pid == 0:
        try:
            os.execv(argv[0], argv)
        finally:
            os._exit(127)
    return pid, keyboard


def read_until(keyboard, text, screen=b""):
    """Read what is shown in the terminal until `text` is there: return all of it."""
    while text not in screen:
        assert select.select([keyboard], [], [], 60)[0], f"{text!r} did not come after {screen!r}"
        try:
            data = os.read(keyboard, 65536)
        except OSError:
            data = b""
        assert data, f"{text!r} did not come in {screen!r}"
        screen += data
    return screen


def ended(pid, keyboard, wait=60):
    """The exit status of a program that runs in a terminal, once it has ended: what it still shows is read until then.

    On macOS a program cannot end while its terminal holds something that it wrote and that nobody has read: a test
    that waits for the program without reading, after a Ctrl-C that makes Python write where it was, would wait for ever.
    """
    end = time.monotonic() + wait
    while True:
        done, status = os.waitpid(pid, os.WNOHANG)
        if done:
            return os.waitstatus_to_exitcode(status)
        assert time.monotonic() < end, "the program did not end"
        shown = b""
        if select.select([keyboard], [], [], 0.05)[0]:
            with contextlib.suppress(OSError):  # Linux: nobody is left at the other end of the terminal
                shown = os.read(keyboard, 65536)
        if not shown:
            time.sleep(0.02)


@needs_terminal
def test_ending_pyclishot_ends_the_command_and_gives_the_keyboard_back(tmp_path):
    import termios

    pid, keyboard = at_a_keyboard([*PYCLISHOT, "-o", str(tmp_path / "shot.svg"), "echo $$; exec sleep 60"])
    try:
        before = termios.tcgetattr(keyboard)
        command = int(read_until(keyboard, b"\n").split()[0])
        assert not termios.tcgetattr(keyboard)[3] & termios.ICANON  # the keys go to the command as they are typed
        os.kill(pid, signal.SIGTERM)
        assert ended(pid, keyboard) == 128 + signal.SIGTERM
        assert termios.tcgetattr(keyboard)[3] == before[3]
    finally:
        os.close(keyboard)
    for _ in range(100):  # the command is told that its terminal is gone
        if not runs(command):
            break
        time.sleep(0.05)
    else:
        os.kill(command, signal.SIGKILL)
        pytest.fail("the command still runs")
    assert not (tmp_path / "shot.svg").exists()


# A program that prints nothing, as a scan of machines that do not answer: it says in a file that it still works
SCAN = "import time\nfor _ in range(300):\n    print('.', file=open('ticks', 'a'), flush=True)\n    time.sleep(0.1)\n"


def left_working(folder, argv, by, before="") -> tuple[int, bool]:
    """Start `argv`, which runs SCAN with nobody at the keyboard, and send it the signal `by`: return its status, and whether the scan goes on."""
    ticks = folder / "ticks"
    # its output goes to a file: a pipe would be held open by what goes on
    with open(folder / "said", "wb") as said:
        process = subprocess.Popen(["sh", "-c", f'{before}exec "$@"', "sh", *argv], cwd=folder, stdin=subprocess.DEVNULL, stdout=said, stderr=said)
    deadline = time.monotonic() + 30
    while not (ticks.exists() and ticks.stat().st_size > 4) and time.monotonic() < deadline and process.poll() is None:
        time.sleep(0.05)
    assert process.poll() is None, (folder / "said").read_text()
    process.send_signal(by)
    status = process.wait(timeout=30)
    time.sleep(0.5)  # what is told to end does so in its own time
    done = ticks.stat().st_size
    time.sleep(0.5)
    return status, ticks.stat().st_size > done


@needs_terminal
@pytest.mark.parametrize("before", ["", "trap '' HUP; "], ids=["", "nohup"])  # nohup makes a program, and those it starts, deaf to a hang-up
@pytest.mark.parametrize(("by", "status"), [("SIGTERM", 128 + 15), ("SIGKILL", -9)])
def test_a_command_does_not_go_on_unseen_when_pyclishot_is_stopped_or_killed(tmp_path, by, status, before):
    (tmp_path / "scan.py").write_text(SCAN, encoding="utf-8")
    argv = [*PYCLISHOT, "-o", "shot.svg", f"{PYTHON} scan.py"]
    assert left_working(tmp_path, argv, getattr(signal, by), before) == (status, False)


def runs(pid: int) -> bool:
    """Whether a process still runs. One that ended is still there until its parent asks how: in a container, sometimes never."""
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, check=False).stdout.strip()
    return bool(state) and not state.startswith("Z")


@needs_terminal
def test_in_the_background_of_a_terminal_pyclishot_does_not_touch_the_keyboard(tmp_path):
    # as under `timeout`: reading the keyboard or setting its mode would stop pyclishot
    script = "import os, subprocess, sys; sys.exit(subprocess.run(sys.argv[1:], preexec_fn=os.setpgrp).returncode)"
    command = "read answer; echo answer=$answer; test -t 0 || echo no keyboard"
    pid, keyboard = at_a_keyboard([sys.executable, "-c", script, *PYCLISHOT, "-o", str(tmp_path / "shot.svg"), command])
    try:
        read_until(keyboard, b"shot.svg")
        assert ended(pid, keyboard) == 0
    finally:
        os.close(keyboard)
    assert ">answer=<" in picture(tmp_path) and ">no keyboard<" in picture(tmp_path)


@needs_terminal
def test_an_interrupt_sent_to_pyclishot_stops_the_command_and_the_picture_is_made(tmp_path):
    command = "sh -c 'echo ready; exec sleep 60'; echo end"
    with subprocess.Popen(
        [*PYCLISHOT, "-o", str(tmp_path / "shot.svg"), command], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    ) as process:
        assert process.stdout.readline() == b"ready\r\n"
        process.send_signal(signal.SIGINT)
        out, err = process.communicate(timeout=60)
    assert b"was stopped by signal 2" in err and b"shot.svg" in out and process.returncode == 0  # what went wrong is told first
    assert ">ready<" in picture(tmp_path) and ">^C<" in picture(tmp_path) and ">end<" not in picture(tmp_path)


@needs_terminal
def test_the_status_is_known_where_the_end_of_child_processes_is_ignored(tmp_path):
    script = "import os, signal, sys; signal.signal(signal.SIGCHLD, signal.SIG_IGN); os.execv(sys.executable, [sys.executable, *sys.argv[1:]])"
    done = subprocess.run(
        [sys.executable, "-c", script, "-m", "pyclishot", "-o", str(tmp_path / "shot.svg"), "echo hi; exit 3"], capture_output=True, check=False
    )
    assert done.returncode == 0 and b"ended with status 3" in done.stderr and (tmp_path / "shot.svg").exists()


def test_without_a_terminal_a_program_left_behind_does_not_hold_the_picture():
    left = "import subprocess, sys; print(subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']).pid)"
    start = time.monotonic()
    output, status = run_in_pipe(f'{PYTHON} -c "{left}"', 80)  # the program holds the pipe that the output comes by
    os.kill(int(output), signal.SIGTERM)
    assert status == 0 and time.monotonic() - start < 30


@needs_terminal
def test_without_a_terminal_the_command_reads_the_input_of_pyclishot(piped):
    piped(b"bob\n")
    assert run_in_pipe("read name; echo hello $name", 80) == (b"hello bob\n", 0)


def test_without_a_terminal_colors_are_asked_for(capfd):
    output, status = run_in_pipe(
        f"{PYTHON} -c \"import os, sys; print(os.environ['FORCE_COLOR'], os.environ['CLICOLOR_FORCE'], os.environ['COLUMNS']); sys.exit(2)\"", 77
    )
    assert (output.split(), status) == ([b"1", b"1", b"77"], 2)
    assert capfd.readouterr().out.split() == ["1", "1", "77"]
