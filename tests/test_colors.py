"""The colors of a terminal: asking it for them, and the file that keeps them."""

import json
import os
import shlex
import signal
import sys
import time

import pytest
from test_run import at_a_keyboard, ended, needs_terminal, read_until

from pyclishot import colors
from pyclishot.colors import QUESTIONS, Colors, Refused, asked, read, text
from pyclishot.run import typed_ahead

DRACULA = Colors(
    "#f8f8f2",
    "#282a36",
    ["#21222c", "#ff5555", "#50fa7b", "#f1fa8c", "#bd93f9", "#ff79c6", "#8be9fd", "#f8f8f2"]
    + ["#6272a4", "#ff6e6e", "#69ff94", "#ffffa5", "#d6acff", "#ff92df", "#a4ffff", "#ffffff"],
)
WHAT_IT_IS = b"\x1b[?62;22c"  # the answer to the last question


@pytest.mark.parametrize("end", [b"\x07", b"\x1b\\"], ids=["BEL", "ST"])
def test_the_terminal_is_asked_for_its_text_its_background_and_its_16_colors(terminal, end):
    terminal.tells(DRACULA, end)
    assert asked() == DRACULA
    assert terminal.asked == QUESTIONS.encode()
    # 16 colors, the text and the background, then what every terminal answers
    assert QUESTIONS.count("\x1b]4;") == 16 and "\x1b]4;15;?" in QUESTIONS and QUESTIONS.endswith("\x1b]10;?\x07\x1b]11;?\x07\x1b[c")


def test_a_color_has_one_to_four_digits_for_each_part_and_may_come_with_how_opaque_it_is(terminal):
    terminal.answer = b"\x1b]10;rgb:f/0/8\x07\x1b]11;rgba:28/2a/36/ffff\x07\x1b]4;1;rgb:fff/000/800\x07\x1b]4;2;rgb:FFFF/8080/0000\x07" + WHAT_IT_IS
    found = asked()
    assert (found.foreground, found.background, found.palette[1:3]) == ("#ff0088", "#282a36", ["#ff0080", "#ff8000"])


def test_a_color_that_the_terminal_does_not_give_is_none_and_what_is_not_an_answer_is_left_out(terminal):
    typed = b"ls\r"  # keys that were typed while pyclishot started
    terminal.tells(Colors("#000000", "#ffffff", [None, "#cc0000", None, None, "#0000cc", *[None] * 11]))
    terminal.answer = typed + b"\x1b]4;200;rgb:11/22/33\x07" + terminal.answer  # this terminal has more than 16 colors
    assert asked() == Colors("#000000", "#ffffff", [None, "#cc0000", None, None, "#0000cc", *[None] * 11])
    # the keys are kept for the first command. Enter comes as the end of a line, or as it was typed with Python 3.12.0 and 3.12.1
    assert typed_ahead in (b"ls\n", b"ls\r")


def test_a_key_that_sends_an_escape_is_kept_with_the_keys_typed_after_it(terminal):
    terminal.tells(DRACULA)
    first, others = terminal.answer.split(b"\x07", 1)
    terminal.answer = b"ab\x1b[Dcd" + first + b"\x07\x1bf" + others + b"!\x1b"  # the left arrow, Alt-f between two answers, and Esc last
    assert asked() == DRACULA
    assert typed_ahead == b"ab\x1b[Dcd\x1bf!\x1b"


def test_an_answer_that_the_end_of_the_wait_cut_is_not_read_as_a_color(terminal):
    whole = b"\x1b]10;rgb:f8f8/f8f8/f2f2\x07\x1b]11;rgb:2828/2a2a/3636\x07"
    terminal.answer = whole + b"\x1b]4;1;rgb:ffff/5555/5"  # the rest of this red comes too late
    assert asked(wait=0.3) == Colors("#f8f8f2", "#282a36", [None] * 16)
    assert typed_ahead == b""  # and it is not taken for keys that were typed
    for cut in (b"\x1b", b"\x1b]", b"\x1b]4;1", b"\x1b]4;1;rg", b"\x1b]4;1;rgb:ffff/55", b"\x1b]11;rgb:28/2a/36\x1b", b"\x1b[", b"\x1b[?62;"):
        terminal.answer, terminal.asked = b"\x1b[A" + whole + b"y" + cut, b""
        assert asked(wait=0.2) == Colors("#f8f8f2", "#282a36", [None] * 16)
    assert typed_ahead == b"\x1b[Ay" * 8  # the keys that were typed before each of these answers, and nothing of them
    terminal.answer = whole[:-4]  # the background stops at the first digit of its blue
    with pytest.raises(Refused, match="this terminal did not give its colors"):
        asked(wait=0.3)


def test_a_terminal_that_does_not_tell_its_colors_is_refused_without_a_wait(terminal):
    terminal.answer = WHAT_IT_IS  # as tmux answers: what it is, and no color
    start = time.monotonic()
    with pytest.raises(Refused, match="this terminal did not give its colors"):
        asked(wait=30)
    assert time.monotonic() - start < 5
    terminal.answer = b"\x1b]4;1;rgb:cc/00/00\x07\x1b]10;rgb:ff/ff/ff\x07" + WHAT_IT_IS  # no window can be drawn without its background
    with pytest.raises(Refused, match="this terminal did not give its colors"):
        asked()


def test_a_terminal_that_answers_nothing_is_waited_for_no_longer_than_asked(terminal):
    start = time.monotonic()
    with pytest.raises(Refused, match="this terminal did not give its colors"):
        asked(wait=0.3)
    assert 0.25 < time.monotonic() - start < 5


def test_a_terminal_that_goes_away_is_not_waited_for(terminal):
    terminal.leaves = True
    start = time.monotonic()
    with pytest.raises(Refused):
        asked(wait=30)
    assert time.monotonic() - start < 5


def test_the_terminal_gets_its_mode_back_without_a_wait_that_a_signal_would_end(terminal, monkeypatch):
    import termios

    put_back, when_asked = termios.tcsetattr, []
    monkeypatch.setattr(termios, "tcsetattr", lambda fd, when, mode: when_asked.append(when) or put_back(fd, when, mode))
    terminal.tells(DRACULA)
    asked()
    # a call that waits for the output to be sent gives up when a signal comes: Ctrl-C at that moment would leave the terminal without echo
    assert when_asked and when_asked[-1] == termios.TCSANOW


def test_the_terminal_is_left_as_it_was(terminal):
    import termios

    def mode():
        """The mode of the terminal, without the note that the system keeps there for itself: macOS marks a terminal that
        goes back to whole lines, until it is read again, so that what was typed meanwhile is read as a line."""
        attributes = termios.tcgetattr(terminal.line)
        attributes[3] &= ~getattr(termios, "PENDIN", 0)
        return attributes

    before = mode()
    assert before[3] & termios.ECHO  # it shows what is typed, which it must not do with its answer
    terminal.tells(DRACULA)
    asked()
    assert mode() == before
    terminal.answer = WHAT_IT_IS
    with pytest.raises(Refused):
        asked()
    assert mode() == before


def test_without_a_terminal_there_is_nobody_to_ask(tmp_path, monkeypatch):
    with pytest.raises(Refused, match="no terminal to ask" if colors.termios else "this system has no terminal"):  # the fixture of the tests names none
        asked()
    (tmp_path / "file").write_text("not a terminal")
    monkeypatch.setattr(colors, "TERMINAL", str(tmp_path / "file"))
    with pytest.raises(Refused, match="no terminal to ask" if colors.termios else "this system has no terminal"):
        asked()
    assert (tmp_path / "file").read_text() == "not a terminal"  # no question was written to it
    monkeypatch.setattr(colors, "termios", None)  # as on Windows
    with pytest.raises(Refused, match="this system has no terminal that can be asked for its colors: give a file of colors"):
        asked()


def test_a_file_of_colors_gives_back_the_colors_that_were_written_in_it(tmp_path):
    kept = tmp_path / "kept.json"
    kept.write_text(text(DRACULA), encoding="utf-8")
    assert read(str(kept)) == DRACULA
    held = json.loads(kept.read_text(encoding="utf-8"))
    assert list(held) == ["foreground", "background", "colors"] and held["colors"] == DRACULA.palette and text(DRACULA).endswith("]\n}\n")
    # written by hand: in capitals, and with the mark that some editors start a file with
    kept.write_bytes(
        b"\xef\xbb\xbf" + text(DRACULA).upper().replace("FOREGROUND", "foreground").replace("BACKGROUND", "background").replace("COLORS", "colors").encode()
    )
    assert read(str(kept)) == DRACULA


@pytest.mark.parametrize(
    ("held", "message"),
    [
        (b"\x1b[31mred\x1b[0m\n", "is not a file of colors: such a file holds"),
        (b"\xff\xfe{\x00}\x00", "is not a file of colors: such a file holds"),
        (b'["#000000"]', "is not a file of colors: such a file holds"),
        (b"[" * 100_000, "is not a file of colors: such a file holds"),
        (b'{"foreground": "#000000", "background": "#ffffff"}', 'its "colors" are not a list of 16 colors'),
        (json.dumps({"foreground": "#000000", "background": "#ffffff", "colors": ["#111111"] * 8}).encode(), 'its "colors" are not a list of 16 colors'),
        (json.dumps({"background": "#ffffff", "colors": ["#111111"] * 16}).encode(), "its foreground is missing"),
        (
            json.dumps({"foreground": "#000000", "background": "white", "colors": ["#111111"] * 16}).encode(),
            'its background is "white", not a color written #rrggbb',
        ),
        (
            json.dumps({"foreground": "#000000", "background": "#ffffff", "colors": [*["#111111"] * 3, "#fff", *["#111111"] * 12]}).encode(),
            'its color 3 is "#fff", not a color written #rrggbb',
        ),
        (json.dumps({"foreground": "#000000", "background": "#ffffff", "colors": [*["#111111"] * 15, 255]}).encode(), "its color 15 is 255, not a color"),
        (
            json.dumps({"foreground": ["#000000"], "background": "#ffffff", "colors": ["#111111"] * 16}).encode(),
            "its foreground is not a color written #rrggbb",
        ),
        # brackets in brackets, as many as Python can read: they are not written again in the message
        (b'{"foreground": ' + b'{"a":' * 50_000 + b"1" + b"}" * 50_000 + b', "background": "#ffffff", "colors": []}', "is not a file of colors: "),
        (
            b'{"foreground": "#000000", "background": "#ffffff", "colors": [' + b'"#111111",' * 15 + b'{"a":' * 50_000 + b"1" + b"}" * 50_000 + b"]}",
            "is not a file of colors: ",
        ),
    ],
)
def test_a_file_that_does_not_hold_the_colors_is_refused_with_what_is_wrong(tmp_path, held, message):
    (tmp_path / "kept.json").write_bytes(held)
    with pytest.raises(Refused) as refused:
        read(str(tmp_path / "kept.json"))
    assert str(refused.value).startswith(str(tmp_path / "kept.json")) and message in str(refused.value)


def test_a_file_of_colors_that_cannot_be_read_is_refused(tmp_path):
    with pytest.raises(Refused, match="cannot read .*missing.json: No such file or directory"):
        read(str(tmp_path / "missing.json"))


@needs_terminal
def test_ctrl_z_while_the_terminal_is_asked_does_not_stop_pyclishot_with_the_keys_hidden():
    import termios

    asking = f"{shlex.quote(sys.executable)} -c 'from pyclishot.colors import asked; asked(1)'"
    # a shell that puts each command in a job of its own, as the one of a person does: a program that no shell watches is never stopped
    pid, keyboard = at_a_keyboard(["/bin/sh", "-c", f"set -m; {asking}; echo status $? end"])
    try:
        before = termios.tcgetattr(keyboard)
        read_until(keyboard, QUESTIONS.encode())
        os.write(keyboard, b"\x1a")
        assert b"status 1 end" in read_until(keyboard, b" end")  # it went on to the end of its wait, and no color came
        assert ended(pid, keyboard) == 0
        assert termios.tcgetattr(keyboard)[3] == before[3]
    finally:
        os.close(keyboard)


@needs_terminal
@pytest.mark.parametrize("by", ["SIGTERM", "SIGHUP", "SIGQUIT", "Ctrl-C"])  # by their names: Windows lacks some of these signals
def test_ending_pyclishot_while_the_terminal_is_asked_gives_it_its_mode_back(by):
    import termios

    pid, keyboard = at_a_keyboard([sys.executable, "-c", "from pyclishot.colors import asked\nasked(60)"])
    try:
        before = termios.tcgetattr(keyboard)
        assert before[3] & termios.ECHO and before[3] & termios.ICANON
        read_until(keyboard, QUESTIONS.encode())  # this terminal answers nothing: pyclishot waits
        assert not termios.tcgetattr(keyboard)[3] & (termios.ECHO | termios.ICANON)
        if by == "Ctrl-C":
            os.write(keyboard, b"\x03")
        else:
            os.kill(pid, getattr(signal, by))
        # Python ends by the signal itself when Ctrl-C is caught by nothing, as it is in this short program: it writes where it was first
        assert ended(pid, keyboard) == (-signal.SIGINT if by == "Ctrl-C" else 128 + getattr(signal, by))
        assert termios.tcgetattr(keyboard)[3] == before[3]
    finally:
        os.close(keyboard)
