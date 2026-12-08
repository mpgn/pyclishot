import os
import sys
import threading

import pytest

from pyclishot import colors, run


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
