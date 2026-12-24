"""pyclishot.screen(): a program that makes the picture of itself, and that runs once."""

import inspect
import ipaddress
import os
import shlex
import signal
import subprocess
import sys
import time
from importlib.util import find_spec

import pytest
from PIL import Image
from test_blur import rows
from test_run import SCAN, at_a_keyboard, ended, left_working, needs_terminal, read_until

from pyclishot import library
from pyclishot.cli import DEFAULT_THEME, main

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
    done = play(tmp_path, [*toto(lines, "'toto.svg'"), "x", "--screen"])  # a PNG of that height takes long to draw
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

    def command(script, *words, option="--screen", out=None, python="/usr/bin/python3"):
        monkeypatch.setattr(sys, "orig_argv", [python, *words])
        monkeypatch.setattr(sys, "argv", [script])
        return library.typed(option, out), library.program_name()

    assert command("toto.py", "toto.py", "a", "--screen", "b c") == ("python3 toto.py a 'b c'", "toto")
    assert command("toto.py", "-W", "error", "toto.py", "--shot", option="--shot") == ("python3 -W error toto.py", "toto")
    assert command("./tool.py", "./tool.py", "a", "--screen") == ("./tool.py a", "tool")
    assert command(f"{tmp_path}/bin/tool", f"{tmp_path}/bin/tool", "a", "--screen") == ("tool a", "tool")
    monkeypatch.setenv("PATH", f"/usr/bin:{tmp_path}/bin/")  # the picture is not to show the home folder for a / that is written there
    assert command(f"{tmp_path}/bin/tool", f"{tmp_path}/bin/tool", "a", "--screen") == ("tool a", "tool")
    assert command("/x/scan/__main__.py", "-m", "scan", "--screen", "a") == ("python3 -m scan a", "scan")
    assert command("-c", "-c", "x()", "--screen") == (shlex.join(["python3", "-c", "x()"]), "screen")
    # on macOS, the python of python.org and of Homebrew starts another program, which is an application
    app = "/Library/Frameworks/Python.framework/Versions/3.13/Resources/Python.app/Contents/MacOS/Python"
    monkeypatch.setattr(sys, "executable", "/usr/local/bin/python3.13")
    assert command("toto.py", "toto.py", "a", "--screen", python=app) == ("python3.13 toto.py a", "toto")
    # an option that takes the name of the picture: the word after it is that name, and not a target
    assert command("toto.py", "toto.py", "a", "--screen", "./b.png", out="b.png") == ("python3 toto.py a", "toto")
    assert command("toto.py", "toto.py", "--screen=b.png", "a", "b.png", out="b.png") == ("python3 toto.py a b.png", "toto")
    assert command("toto.py", "toto.py", "--screen", "a", out="a.png") == ("python3 toto.py a", "toto")


SECRET = "Sapin'4417"  # with a quote, which the command writes in another way


@needs_terminal
def test_a_text_to_hide_is_nowhere_in_the_picture_and_still_on_the_terminal(tmp_path, toto):
    lines = "print('login with', args.password, 'on', args.target)"
    argv = toto(lines, "blur=[args.password, args.token, [args.target]]")
    source = (tmp_path / "toto.py").read_text(encoding="utf-8")
    options = 'parser.add_argument("-p", "--password")\nparser.add_argument("--token")\nargs = parser'
    (tmp_path / "toto.py").write_text(source.replace("args = parser", options), encoding="utf-8")
    done = play(tmp_path, [*argv, "srv-9", "-p", SECRET, "--screen"])
    assert done.returncode == 0, done.stderr
    assert (done.stderr, f"login with {SECRET} on srv-9" in done.stdout) == ("", True)  # a text that is not given, the token, is no error
    svg = (tmp_path / "toto.svg").read_text(encoding="utf-8")
    assert "login with" in svg and not any(part in svg for part in ("Sapin", "4417", "srv-9"))


@needs_terminal
def test_the_secrets_and_the_addresses_are_looked_for_when_asked(tmp_path, toto):
    line = "SMB         192.0.2.10      445    SRV01            [+] corp.example\\\\alice:Sapin-4417 (Pwn3d!)"
    argv = toto(f"print('{line}')", "blur_auto=True, blur_target=True, command='nxc smb 192.0.2.10 -u alice -p Sapin-4417'")
    # as where Betterleaks has no package: the rules of nxc are used without it
    (tmp_path / "toto.py").write_text(
        "import sys\nsys.modules['betterleaks_sdk'] = None\n" + (tmp_path / "toto.py").read_text(encoding="utf-8"), encoding="utf-8"
    )
    done = play(tmp_path, [*argv, "x", "--screen"])
    assert done.returncode == 0, done.stderr
    assert "--blur-auto (nxc) found 1 x password: " in done.stderr and "--blur-target found 1 x address: " in done.stderr
    svg = (tmp_path / "toto.svg").read_text(encoding="utf-8")
    assert "alice" in svg and "SRV01" in svg and not any(secret in svg for secret in ("Sapin-4417", "192.0.2.10"))


@needs_terminal
@pytest.mark.skipif(find_spec("betterleaks_sdk") is None, reason="Betterleaks has no Python package for this system")
def test_betterleaks_looks_for_the_secrets_of_any_program(tmp_path, toto):
    token = "ghp_" + "x7Kq2Vw9Lr4Tz8Nc1Hd6" + "Jm3Pb5Yf0Gs2Ae7U"  # in two parts: a scan of this file would find it
    done = play(tmp_path, [*toto(f"print('GITHUB_TOKEN={token}')", "blur_auto=True"), "x", "--screen"])
    assert done.returncode == 0, done.stderr
    assert "--blur-auto (betterleaks) found 1 x github" in done.stderr
    svg = (tmp_path / "toto.svg").read_text(encoding="utf-8")
    assert "GITHUB_TOKEN" in svg and token[4:] not in svg


@needs_terminal
def test_without_betterleaks_a_program_that_needs_it_stops_before_its_work(tmp_path, toto):
    argv = toto("print('work')", "blur_auto=True")
    (tmp_path / "toto.py").write_text(
        "import sys\nsys.modules['betterleaks_sdk'] = None\n" + (tmp_path / "toto.py").read_text(encoding="utf-8"), encoding="utf-8"
    )
    done = play(tmp_path, [*argv, "x", "--screen"])
    assert (done.returncode, done.stdout, runs(tmp_path)) == (1, "", 0)
    assert done.stderr == "pyclishot: error: blur_auto needs Betterleaks, which is not installed here: give each text to hide with blur\n"


@needs_terminal
@pytest.mark.parametrize(("theme", "light"), [("Dracula", False), ("dracula", True), ("exegol", False)])  # the prompt of Exegol writes the time
def test_the_window_is_the_one_of_the_command_line_with_the_same_theme_and_the_same_width(tmp_path, toto, monkeypatch, theme, light):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1767225600")
    long = "x" * 90
    argv = toto(f"print('\\033[31mred\\033[0m {long}', os.get_terminal_size().columns)", f"theme='{theme}', light={light}, cols=60, command='toto x'")
    assert play(tmp_path, [*argv, "x", "--screen"]).returncode == 0
    (tmp_path / "out.txt").write_text(f"\033[31mred\033[0m {long} 60\n", encoding="utf-8")
    main(["-o", str(tmp_path / "cli.svg"), "--theme", theme, "--cols", "60", *["--light"] * light, "toto x", f"@{tmp_path / 'out.txt'}"])
    assert (tmp_path / "toto.svg").read_text(encoding="utf-8") == (tmp_path / "cli.svg").read_text(encoding="utf-8")


@needs_terminal
@pytest.mark.parametrize(
    ("given", "why"),
    [
        ("theme='nord'", "theme is one of mac, "),
        ("cols=0", "cols is a number of columns, from 1 to 65535: 0"),
        ("cols='80'", "cols is a number of columns, from 1 to 65535: '80'"),
        ("blur=True", "blur takes the texts to hide, blur=[password] for example"),
    ],
)
def test_an_argument_that_cannot_be_used_stops_the_program_before_its_work(tmp_path, toto, given, why):
    done = play(tmp_path, [*toto("print('work')", given), "x", "--screen"])
    assert (done.returncode, done.stdout, runs(tmp_path)) == (1, "", 0)
    assert done.stderr.startswith(f"pyclishot: error: {why}")


def test_the_texts_to_hide_are_given_alone_or_in_lists_and_the_empty_ones_are_left_out():
    network = ipaddress.ip_network("192.0.2.0/24")  # it gives its addresses one by one to who asks
    assert library.texts(None) == library.texts([]) == library.texts(["", None, " "]) == library.texts(False) == []
    assert library.texts("abc") == library.texts(b"abc") == library.texts(iter(["abc"])) == ["abc"]
    assert library.texts([["a", None], ("b",), 445, network]) == ["a", "b", "445", "192.0.2.0/24"]
    assert library.texts("a'b") == ["a'b", "a'\"'\"'b"]


def test_the_default_theme_is_the_one_of_the_command_line():
    assert inspect.signature(library.screen).parameters["theme"].default == DEFAULT_THEME


@needs_terminal
@pytest.mark.parametrize("before", ["", "trap '' HUP; "], ids=["", "nohup"])
@pytest.mark.parametrize(("by", "status"), [("SIGTERM", 128 + 15), ("SIGKILL", -9)])
def test_the_program_does_not_go_on_unseen_when_it_is_stopped_or_killed(tmp_path, toto, by, status, before):
    assert left_working(tmp_path, [*toto(SCAN), "x", "--screen"], getattr(signal, by), before) == (status, False)


# A program that saves what it has found when a signal comes. Where the function is given to the system: before the call, or after it
SAVES = """\
import os, pyclishot, pyclishot.cli, signal, sys, time
found = []
def save(*_):
    with open("saved", "a") as file:
        file.write(f"{len(found) > 0}\\n")
    sys.exit(5)
signal.signal(signal.SIGTERM, save); signal.signal(signal.SIGALRM, save)
signal.setitimer(signal.ITIMER_REAL, SECONDS)
pyclishot.screen()
def tick():
    found.append(1); print(".", file=open("ticks", "a"), flush=True); time.sleep(0.1)
"""


@needs_terminal
def test_what_the_program_does_when_it_is_stopped_is_done_once_with_what_it_has(tmp_path):
    (tmp_path / "toto.py").write_text(SAVES.replace("SECONDS", "0") + "while True: tick()\n", encoding="utf-8")
    assert left_working(tmp_path, [sys.executable, "toto.py"], signal.SIGTERM) == (128 + signal.SIGTERM, False)
    assert (tmp_path / "saved").read_text() == "True\n"


@needs_terminal
def test_a_timer_that_was_started_before_goes_on_in_the_program(tmp_path):
    (tmp_path / "toto.py").write_text(SAVES.replace("SECONDS", "3") + "print('start')\nwhile True: tick()\n", encoding="utf-8")
    assert play(tmp_path, [sys.executable, "toto.py"]).returncode == 5
    assert (tmp_path / "saved").read_text() == "True\n" and rows(tmp_path / "toto.svg")[2:] == ["start"]


@needs_terminal
def test_ctrl_c_while_the_picture_is_drawn_runs_no_line_of_the_program(tmp_path):
    lines = "import pyclishot, pyclishot.library, signal, time\nsignal.signal(signal.SIGINT, lambda *_: open('handled', 'w').close())\n"
    lines += "def draw(*_):\n    open('drawing', 'w').close()\n    time.sleep(30)\npyclishot.library.draw = draw\npyclishot.screen()\n"
    (tmp_path / "toto.py").write_text(lines, encoding="utf-8")
    process = subprocess.Popen([sys.executable, "toto.py"], cwd=tmp_path, stdin=subprocess.DEVNULL)
    deadline = time.monotonic() + 30
    while not (tmp_path / "drawing").exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    process.send_signal(signal.SIGINT)
    assert (process.wait(timeout=20), (tmp_path / "handled").exists()) == (128 + signal.SIGINT, False)


@needs_terminal
def test_an_output_too_long_for_a_png_is_no_error_and_leaves_no_older_png(tmp_path):
    (tmp_path / "toto.png").write_bytes(b"the picture of another run")
    lines = "import pyclishot, pyclishot.cli\npyclishot.cli.MAX_PIXELS = 1000\npyclishot.screen()\nprint('hi')\n"
    (tmp_path / "toto.py").write_text(lines, encoding="utf-8")
    done = play(tmp_path, [sys.executable, "toto.py"])
    assert done.returncode == 0, done.stderr
    assert "too many for a PNG: only toto.svg is written" in done.stderr and "--scale" not in done.stderr
    assert not (tmp_path / "toto.png").exists() and rows(tmp_path / "toto.svg")[2:] == ["hi"]


@needs_terminal
def test_inside_a_loop_of_asyncio_the_program_is_told_so_before_its_work(tmp_path):
    lines = "import asyncio, pyclishot\nasync def main():\n    pyclishot.screen()\n    print('work')\nasyncio.run(main())\n"
    (tmp_path / "toto.py").write_text(lines, encoding="utf-8")
    done = play(tmp_path, [sys.executable, "toto.py"])
    assert (done.returncode, done.stdout) == (1, "") and "pyclishot: error: call pyclishot.screen() before asyncio.run()" in done.stderr
    (tmp_path / "toto.py").write_text(lines.replace("    pyclishot.screen()\n", "").replace("asyncio.run", "pyclishot.screen()\nasyncio.run"), encoding="utf-8")
    assert play(tmp_path, [sys.executable, "toto.py"]).returncode == 0
    assert rows(tmp_path / "toto.svg")[2:] == ["work"]


@needs_terminal
@pytest.mark.parametrize("method", ["spawn", "forkserver"])
def test_the_workers_of_a_program_make_no_picture_of_their_own(tmp_path, toto, method):
    # each one runs this file again, with the options that were typed
    lines = "from concurrent.futures import ProcessPoolExecutor\nfrom multiprocessing import get_context\nif __name__ == '__main__':\n"
    lines += f"    with ProcessPoolExecutor(2, get_context('{method}')) as pool: print(list(pool.map(abs, [-1, -2])))"
    done = play(tmp_path, [*toto(lines), "x", "--screen"])
    assert (done.returncode, done.stdout.count("toto.png")) == (0, 1), done.stderr
    assert rows(tmp_path / "toto.svg")[2:] == ["[1, 2]"]


@needs_terminal
@pytest.mark.parametrize(
    ("start", "pictures"), [("", 1), ("from multiprocessing.forkserver import main; ", 0), ("import sys; from multiprocessing.forkserver import main; ", 0)]
)
def test_a_worker_is_known_by_the_line_that_each_release_of_python_starts_it_with(tmp_path, start, pictures):
    # the second line is the one of Python 3.12 for example, the third one came with 3.13.13 and 3.14.4: this Python writes only one of them
    (tmp_path / "toto.py").write_text("import pyclishot\npyclishot.screen('toto.svg')\nprint('hi')\n", encoding="utf-8")
    done = play(tmp_path, [sys.executable, "-c", f"{start}import runpy; runpy.run_path('toto.py')", "--screen"])
    assert (done.returncode, len(list(tmp_path.glob("*.svg")))) == (0, pictures), done.stderr
