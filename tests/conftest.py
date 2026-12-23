import os
import shutil
import sys
import threading
from pathlib import Path

import pytest

from pyclishot import colors, leaks, run


@pytest.fixture(autouse=True)
def commands_are_run_by_sh(monkeypatch):
    """The commands of the tests are written for sh, whatever the shell of the person who runs them."""
    monkeypatch.setenv("SHELL", "/bin/sh")


@pytest.fixture(autouse=True)
def no_terminal_is_asked(monkeypatch, tmp_path):
    """A test never asks the terminal of the person who runs the tests for its colors: there is none, unless the test makes one."""
    monkeypatch.setattr(colors, "TERMINAL", str(tmp_path / "no-terminal"))
    yield
    run.typed_ahead.clear()  # what a test typed to the terminal that it made is not for a command of another test


@pytest.fixture
def no_betterleaks(monkeypatch):
    """The rules of the tools alone, as on Windows. Betterleaks keeps threads once it is loaded: test_leaks.py runs it in a process of its own."""

    def missing():
        raise leaks.Refused("Betterleaks is missing")

    monkeypatch.setattr(leaks, "package", missing)


class Terminal:
    """A terminal for pyclishot to ask for its colors: once it has all the questions, it writes `answer`. It keeps what it was `asked`.

    One that `leaves` answers nothing: it goes away once it has the questions, as when its window is closed.
    """

    def __init__(self) -> None:
        import pty  # not on Windows

        self.answer, self.asked, self.leaves = b"", b"", False
        self.screen, self.line = pty.openpty()  # the side of the terminal, and the one that a program opens by its name
        self.name = os.ttyname(self.line)
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def tells(self, found: colors.Colors, end: bytes = b"\x07") -> None:
        """Answer with these colors, each part of a color with four digits as xterm writes it, and say last what kind of terminal this is."""

        def parts(color: str) -> bytes:
            return "/".join(color[i : i + 2] * 2 for i in (1, 3, 5)).encode()

        palette = b"".join(b"\x1b]4;%d;rgb:%s%s" % (number, parts(color), end) for number, color in enumerate(found.palette) if color)
        self.answer = palette + b"\x1b]10;rgb:%s%s\x1b]11;rgb:%s%s\x1b[?62;22c" % (parts(found.foreground), end, parts(found.background), end)

    def serve(self) -> None:
        try:
            while data := os.read(self.screen, 4096):
                self.asked += data
                if self.asked.endswith(colors.QUESTIONS.encode()):
                    if self.leaves:
                        os.close(self.screen)
                        self.screen = -1
                        return
                    os.write(self.screen, self.answer)
        except OSError:  # the line was closed
            pass

    def close(self) -> None:
        os.close(self.line)
        self.thread.join(5)
        if self.screen >= 0:
            os.close(self.screen)


@pytest.fixture
def terminal(monkeypatch):
    """The terminal that pyclishot asks, for a test that says what it answers. Not on Windows, which has no pseudo-terminal."""
    if sys.platform == "win32":
        pytest.skip("no pseudo-terminal on Windows")
    made = Terminal()
    monkeypatch.setattr(colors, "TERMINAL", made.name)
    yield made
    made.close()


class Shell:
    """The shell that draws a prompt for the tests: `tests/shell.py`, which its docstring describes, started as the one that $SHELL names."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, folder: Path) -> None:
        self.setenv, self.log = monkeypatch.setenv, folder / "started"
        launcher = folder / "shell"
        launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{Path(__file__).with_name("shell.py")}" "$@"\n', encoding="utf-8")
        launcher.chmod(0o755)
        # A program that the system lists under the name of git: Python, under that name. The Python of macOS becomes another program
        # when it starts, and the system lists that one: there it is sleep, which a Linux may refuse to run under another name.
        (folder / "git").symlink_to(shutil.which("sleep") if sys.platform == "darwin" else sys.executable)
        for name, value in (("SHELL", launcher), ("FAKE_LOG", self.log), ("FAKE_GIT", folder / "git"), ("FAKE_SHELL", "")):
            monkeypatch.setenv(name, str(value))
        self.path = str(launcher)

    def draws(self, prompt: str, *ways: str) -> None:
        """What the shell draws as its prompt, and what it does in another way than a shell: the words that `tests/shell.py` knows."""
        self.setenv("FAKE_PROMPT", prompt)
        self.setenv("FAKE_SHELL", ",".join(ways))

    def pids(self) -> list[int]:
        """The number of the process of each shell that was started to draw its prompt."""
        return [int(line) for line in self.log.read_text(encoding="utf-8").splitlines()] if self.log.exists() else []

    def started(self) -> int:
        """How many times the shell was started to draw its prompt."""
        return len(self.pids())


@pytest.fixture
def shell(monkeypatch, tmp_path_factory):
    """A shell whose prompt is the same on every machine, for a test that says what it draws. Not on Windows, which has no pseudo-terminal."""
    if run.pty is None:
        pytest.skip("no pseudo-terminal on Windows")
    return Shell(monkeypatch, tmp_path_factory.mktemp("shell"))
