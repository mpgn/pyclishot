"""pyclishot.screen(): a program that makes the picture of itself, and that runs once."""

import os
import shlex
import signal
import subprocess
import sys

import pytest
from PIL import Image
from test_blur import rows
from test_run import at_a_keyboard, ended, needs_terminal, read_until

from pyclishot import library

# What each program does before its own lines: it reads its option and asks for its picture, as the README shows
START = """\
import argparse, os, signal, subprocess, sys, time
import pyclishot
parser = argparse.ArgumentParser()
parser.add_argument("target")
parser.add_argument("--screen", action="store_true")
args = parser.parse_args()
if args.screen:
    pyclishot.screen({})
with open("runs", "a") as file:
    file.write("run\\n")
"""


@pytest.fixture
def toto(tmp_path):
    """Write the program toto.py, whose lines are given, and return how it is started."""

    def write(lines: str, given: str = "") -> list[str]:
        (tmp_path / "toto.py").write_text(START.format(given) + lines + "\n", encoding="utf-8")
        return [sys.executable, "toto.py"]

    return write


def play(folder, argv, **options):
    """Run a program with nobody at the keyboard, and return how it ended."""
    given = {"stdin": subprocess.DEVNULL, "capture_output": True, "text": True, "encoding": "utf-8", "timeout": 60, **options}
    return subprocess.run(argv, cwd=folder, check=False, **given)


def runs(folder) -> int:
    """How many times the program did its work."""
    return len((folder / "runs").read_text().splitlines()) if (folder / "runs").exists() else 0


PYTHON = os.path.basename(sys.executable)


@needs_terminal
def test_a_program_that_runs_once_makes_the_picture_of_its_command_and_its_output(tmp_path, toto):
    script = tmp_path / "scanner"  # another program, as nmap: it says how often it was started, and what it writes in
    script.write_text("#!/bin/sh\necho scan >> scans\ntest -t 1 && printf '\\033[32mport 22 open\\033[0m\\n'\n", encoding="utf-8")
    script.chmod(0o755)
    argv = toto("print('scan of', args.target)\nsubprocess.run(['./scanner'])\nprint('done', sys.stdout.isatty())")
    done = play(tmp_path, [*argv, "--screen", "two words"])
    assert done.returncode == 0, done.stderr
    command = f"{PYTHON} toto.py 'two words'"
    assert rows(tmp_path / "toto.svg") == [command, f"❯ {command}", "scan of two words", "port 22 open", "done True"]
    assert "port 22 open" in done.stdout and "toto.png" in done.stdout  # shown while it runs, then the name of the picture
    assert (runs(tmp_path), (tmp_path / "scans").read_text()) == (1, "scan\n")
    with Image.open(tmp_path / "toto.png") as png:
        assert png.format == "PNG"


@needs_terminal
def test_without_the_option_nothing_changes(tmp_path, toto):
    done = play(tmp_path, [*toto("print(args.target, sys.stdout.isatty(), 'pyclishot.cli' in sys.modules)"), "tata"])
    assert (done.stdout, done.stderr, done.returncode) == ("tata False False\n", "", 0)  # nor is the renderer loaded
    assert not list(tmp_path.glob("toto.*g"))


@needs_terminal
def test_what_was_printed_before_is_shown_once_and_is_not_in_the_picture(tmp_path):
    (tmp_path / "toto.py").write_text("import pyclishot\nprint('before')\npyclishot.screen()\nprint('after')\n", encoding="utf-8")
    done = play(tmp_path, [sys.executable, "toto.py"])
    assert done.stdout.splitlines()[:2] == ["before", "after"] and done.stdout.count("before") == 1
    assert rows(tmp_path / "toto.svg")[2:] == ["after"]


@needs_terminal
@pytest.mark.parametrize(
    ("line", "status", "said"),
    [
        ("sys.exit(3)", 3, "start"),
        ("raise ValueError('boom')", 1, "ValueError: boom"),
        ("os.kill(os.getpid(), signal.SIGKILL)", 128 + 9, "start"),
        ("os._exit(4)", 4, "start"),
    ],
)
def test_a_program_that_fails_keeps_its_status_and_is_drawn(tmp_path, toto, line, status, said):
    done = play(tmp_path, [*toto(f"print('start')\n{line}"), "x", "--screen"])
    assert (done.returncode, runs(tmp_path)) == (status, 1)
    assert said in rows(tmp_path / "toto.svg") and (tmp_path / "toto.png").exists()


@needs_terminal
def test_what_the_program_does_at_its_end_is_done_once(tmp_path, toto):
    lines = "import atexit\natexit.register(print, 'closed')\ntry:\n    print('open')\nfinally:\n    print('left')"
    before = "import atexit\natexit.register(lambda: open('ends', 'a').write('end '))\n"
    argv = toto(lines)
    (tmp_path / "toto.py").write_text(before + (tmp_path / "toto.py").read_text(encoding="utf-8"), encoding="utf-8")
    assert play(tmp_path, [*argv, "x", "--screen"]).returncode == 0
    assert rows(tmp_path / "toto.svg")[2:] == ["open", "left", "closed"]
    assert (tmp_path / "ends").read_text() == "end "


@needs_terminal
def test_at_a_keyboard_the_program_asks_and_ctrl_c_stops_it(tmp_path, toto, monkeypatch):
    monkeypatch.chdir(tmp_path)
    argv = toto("print('hello', input('name? '))\nprint('ready')\ntime.sleep(60)\nprint('end')")
    pid, keyboard = at_a_keyboard([*argv, "x", "--screen"])
    try:
        screen = read_until(keyboard, b"name? ")
        os.write(keyboard, b"bob\r")
        screen = read_until(keyboard, b"ready", screen)
        os.write(keyboard, b"\x03")
        read_until(keyboard, b"toto.png", screen)
        assert ended(pid, keyboard) == 128 + signal.SIGINT
    finally:
        os.close(keyboard)
    drawn = rows(tmp_path / "toto.svg")
    assert drawn[2:4] == ["name? bob", "hello bob"] and "KeyboardInterrupt" in "\n".join(drawn) and "end" not in drawn
    assert runs(tmp_path) == 1


@needs_terminal
def test_the_program_reads_the_input_that_it_was_given(tmp_path, toto):
    done = play(tmp_path, [*toto("print(sys.stdin.read().upper())"), "x", "--screen"], stdin=None, input="one\ntwo")
    assert done.returncode == 0 and rows(tmp_path / "toto.svg")[2:4] == ["ONE", "TWO"]


@needs_terminal
def test_a_long_output_is_whole_and_c_code_that_writes_much_does_not_block(tmp_path, toto):
    # PyDLL keeps the lock of Python while it writes: a thread of this process could not read what fills the terminal
    lines = "import ctypes\nctypes.PyDLL(None).write(1, b'y' * 40000, 40000)\nprint()\nfor i in range(300): print('line', i)"
    done = play(tmp_path, [*toto(lines), "x", "--screen"])
    assert done.returncode == 0 and rows(tmp_path / "toto.svg")[-300:] == [f"line {i}" for i in range(300)]


@needs_terminal
def test_the_picture_and_the_command_can_be_named(tmp_path, toto):
    argv = toto("print('hi')\npyclishot.screen('again.png')", "'shot.svg', command='toto.py | grep hi'")  # a second call changes nothing
    done = play(tmp_path, [*argv, "x", "--screen"])
    assert done.returncode == 0, done.stderr
    assert rows(tmp_path / "shot.svg") == ["toto.py | grep hi", "❯ toto.py | grep hi", "hi"]
    assert not list(tmp_path.glob("*.png")) and not (tmp_path / "again.svg").exists()


@needs_terminal
@pytest.mark.parametrize(("out", "why"), [("no/shot.png", "no is not a directory"), ("shot.jpg", "must end in .png or .svg")])
def test_a_picture_that_cannot_be_written_stops_the_program_before_its_work(tmp_path, toto, out, why):
    done = play(tmp_path, [*toto("print('work')", repr(out)), "x", "--screen"])
    assert (done.returncode, done.stdout, runs(tmp_path)) == (1, "", 0)
    assert done.stderr.startswith("pyclishot: error: ") and why in done.stderr


@needs_terminal
def test_a_picture_that_cannot_be_drawn_at_the_end_is_an_error(tmp_path, toto):
    done = play(tmp_path, [*toto("print('work')\nos.mkdir('toto.svg')"), "x", "--screen"])
    assert done.returncode == 1 and "work" in done.stdout and "cannot write toto.svg" in done.stderr


@needs_terminal
def test_the_outputs_that_the_program_replaced_are_still_its_own(tmp_path):
    lines = "import io, sys, pyclishot\nreal, sys.stdout = sys.stdout, io.StringIO()\npyclishot.screen()\nprint('kept')\nprint('got', sys.stdout.getvalue(), file=real)"
    (tmp_path / "toto.py").write_text(lines, encoding="utf-8")
    assert play(tmp_path, [sys.executable, "toto.py"]).returncode == 0
    assert rows(tmp_path / "toto.svg")[2] == "got kept"


def test_without_a_pseudo_terminal_the_program_is_told_so_before_its_work(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(library, "recorded", False)
    monkeypatch.setattr("pyclishot.run.pty", None)
    with pytest.raises(SystemExit, match="--screen records the program in a pseudo-terminal: this system has none"):
        library.screen()


@pytest.mark.skipif(sys.platform == "win32", reason="the commands are written for sh")
def test_the_command_is_the_one_that_was_typed_without_the_option(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "bin").mkdir()
    for name in ("toto.py", "tool.py", "bin/tool"):
        (tmp_path / name).write_text("")
    for name in ("tool.py", "bin/tool"):
        (tmp_path / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"/usr/bin:{tmp_path}/bin")

    def command(script, *words, option="--screen"):
        monkeypatch.setattr(sys, "orig_argv", ["/usr/bin/python3", *words])
        monkeypatch.setattr(sys, "argv", [script])
        return library.typed(option), library.program_name()

    assert command("toto.py", "toto.py", "a", "--screen", "b c") == ("python3 toto.py a 'b c'", "toto")
    assert command("toto.py", "-W", "error", "toto.py", "--shot", option="--shot") == ("python3 -W error toto.py", "toto")
    assert command("./tool.py", "./tool.py", "a", "--screen") == ("./tool.py a", "tool")
    assert command(f"{tmp_path}/bin/tool", f"{tmp_path}/bin/tool", "a", "--screen") == ("tool a", "tool")
    assert command("/x/scan/__main__.py", "-m", "scan", "--screen", "a") == ("python3 -m scan a", "scan")
    assert command("-c", "-c", "x()", "--screen") == (shlex.join(["python3", "-c", "x()"]), "screen")
