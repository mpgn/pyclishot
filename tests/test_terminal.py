"""From a raw capture to the lines shown in the window."""

import random
import sys
import time
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from pyclishot.terminal import ROWS, Prompt, Screen, dated, output_lines, prompt_line, prompt_of, reaches_the_edge, typed, window, windows
from pyclishot.theme import (
    BASH,
    BLUE,
    CYAN,
    DARK,
    DIM,
    DIMMED,
    EXEGOL,
    FG,
    GREEN,
    JOINT,
    KALI,
    LIGHT,
    MAC_BROWN,
    NAME,
    NUMBER,
    OPTION,
    POWERSHELL,
    PURPLE,
    QUOTED,
    RED,
    THEMES,
    WHEN,
    WHITE,
    YELLOW,
    on_ground,
    recolored,
)

CAPTURES = Path(__file__).parent / "captures"
ACUTE = "\N{COMBINING ACUTE ACCENT}"
ZHONG, WEN, FACE = "\N{CJK UNIFIED IDEOGRAPH-4E2D}", "\N{CJK UNIFIED IDEOGRAPH-6587}", "\N{GRINNING FACE}"  # wide characters
CET = timezone(timedelta(hours=1), "CET")
MORNING = datetime(2026, 12, 10, 9, 26, 28, tzinfo=CET)  # when a command was run


def plain(raw, cols=120):
    return ["".join(text for text, _, _ in line) for line in output_lines(raw, cols)]


def small(raw):
    """The lines of a screen 10 columns wide and 6 lines high, with the ones that scrolled off its top."""
    screen = Screen(10, 6)
    screen.feed(raw)
    return ["".join(text for text, _, _ in line) for line in screen.shown()]


# Every expected screen of this table is the one that tmux 3.2a shows for the same bytes.
LIKE_A_TERMINAL = {
    # the cursor moves, and what is written next replaces what is there
    "carriage return": ("abcdef\rXY", ["XYcdef"]),
    "backspace": ("abc\b\bX", ["aXc"]),
    "backspace at the first column": ("\b\bab", ["ab"]),
    "erasing typed characters": ("abc\b \b\b \bX", ["aX"]),
    "tabs": ("a\tb\tc\td", ["a       bc", "d"]),
    "tab near the end": ("abcdefgh\tX", ["abcdefgh X"]),
    "tab erases nothing": ("abcdefghij\ra\tX", ["abcdefghXj"]),
    "vertical tab": ("abc\x0bdef", ["abc", "   def"]),
    "form feed": ("abc\x0cdef", ["abc", "   def"]),
    "up": ("a\nb\nc\x1b[2AX", ["aX", "b", "c"]),
    "up stops at the top": ("a\nb\x1b[9AX", ["aX", "b"]),
    "down": ("abc\x1b[2BX", ["abc", "", "   X"]),
    "forward": ("a\x1b[3CX", ["a   X"]),
    "forward stops at the end": ("abc\x1b[99CX", ["abc      X"]),
    "back": ("abcdef\x1b[4DX", ["abXdef"]),
    "back stops at the start": ("abc\x1b[99DX", ["Xbc"]),
    "next line": ("abc\x1b[EX", ["abc", "X"]),
    "previous line": ("abc\ndef\x1b[FX", ["Xbc", "def"]),
    "column": ("abcdef\x1b[3GX", ["abXdef"]),
    "column 0 is column 1": ("abc\x1b[0GX", ["Xbc"]),
    "column past the end": ("abc\x1b[99GX", ["abc      X"]),
    "column, other form": ("abcdef\x1b[3`X", ["abXdef"]),
    "line": ("a\nb\nc\x1b[2dX", ["a", "bX", "c"]),
    "position": ("abc\ndef\x1b[1;2HX", ["aXc", "def"]),
    "position, other form": ("abc\ndef\x1b[1;2fX", ["aXc", "def"]),
    "position without numbers": ("abc\ndef\x1b[HX", ["Xbc", "def"]),
    "position with zeros": ("abc\ndef\x1b[0;0HX", ["Xbc", "def"]),
    "position with a line only": ("abc\ndef\x1b[1HX", ["Xbc", "def"]),
    "position with a column only": ("abc\ndef\x1b[;3HX", ["abX", "def"]),
    "position past the screen": ("abc\x1b[99;99HX", ["abc", "", "", "", "", "         X"]),
    "index": ("abc\x1bDdef", ["abc", "   def"]),
    "new line": ("abc\x1bEdef", ["abc", "def"]),
    "reverse index": ("a\nb\nc\x1bMX", ["a", "bX", "c"]),
    "reverse index at the top": ("abc\ndef\x1b[H\x1bMX", ["X", "abc", "def"]),
    "reverse index at the top pushes the last line out": ("1\n2\n3\n4\n5\n6\x1b[H\x1bMX", ["X", "1", "2", "3", "4", "5"]),
    "save and restore": ("ab\x1b7\ncd\x1b8X", ["abX", "cd"]),
    "save and restore, other form": ("ab\x1b[s\ncd\x1b[uX", ["abX", "cd"]),
    "both forms share what they save": ("ab\x1b[s\ncd\x1b8X", ["abX", "cd"]),
    "restore without save": ("abc\ndef\x1b8X", ["Xbc", "def"]),
    "repeat": ("ab\x1b[3bc", ["abbbbc"]),
    "repeat stops at the end of the line": ("abcdefgh-\x1b[4bX", ["abcdefgh--", "X"]),
    "repeat of nothing": ("\x1b[3bX", ["X"]),
    "repeat after a move": ("ab\x1b[1G\x1b[2bX", ["Xb"]),
    # erasing
    "erase to the end of the line": ("abcdef\x1b[3G\x1b[KX", ["abX"]),
    "erase to the end of the line, with 0": ("abcdef\x1b[3G\x1b[0KX", ["abX"]),
    "erase the start of the line": ("abcdef\x1b[3G\x1b[1KX", ["  Xdef"]),
    "erase the line": ("abcdef\x1b[3G\x1b[2KX", ["  X"]),
    "erase to the end of the screen": ("aaa\nbbb\nccc\x1b[2;2H\x1b[JX", ["aaa", "bX"]),
    "erase the start of the screen": ("aaa\nbbb\nccc\x1b[2;2H\x1b[1JX", ["", " Xb", "ccc"]),
    "erase the start of a screen that scrolled": ("1\n2\n3\n4\n5\n6\n7\n8\n9\x1b[3;2H\x1b[1JX", ["1", "2", "3", "", "", " X", "7", "8", "9"]),
    "erase characters": ("abcdef\x1b[2G\x1b[3XZ", ["aZ  ef"]),
    "erase more characters than there are": ("abcdef\x1b[2G\x1b[99XZ", ["aZ"]),
    # inserting and deleting
    "insert characters": ("abcdef\x1b[2G\x1b[3@Z", ["aZ  bcdef"]),
    "insert characters pushes the end out": ("abcdefghij\x1b[2G\x1b[3@Z", ["aZ  bcdefg"]),
    "insert characters after the text": ("abc\x1b[8G\x1b[2@Z", ["abc    Z"]),
    "delete characters": ("abcdef\x1b[2G\x1b[3PZ", ["aZf"]),
    "delete more characters than there are": ("abcdef\x1b[2G\x1b[99PZ", ["aZ"]),
    "insert a line": ("a\nb\nc\x1b[2;1H\x1b[LX", ["a", "X", "b", "c"]),
    "insert a line keeps the column": ("a\nb\nccc\x1b[2;2H\x1b[LX", ["a", " X", "b", "ccc"]),
    "insert lines pushes the last ones out": ("1\n2\n3\n4\n5\n6\x1b[2;1H\x1b[2LX", ["1", "X", "", "2", "3", "4"]),
    "insert more lines than the screen has": ("a\nb\nc\x1b[2;1H\x1b[99LX", ["a", "X"]),
    "delete a line": ("a\nb\nc\x1b[1;1H\x1b[MX", ["X", "c"]),
    "delete a line keeps the column": ("aaa\nbbb\nccc\x1b[1;2H\x1b[MX", ["bXb", "ccc"]),
    "delete lines of a screen that scrolled": ("1\n2\n3\n4\n5\n6\n7\n8\n9\x1b[2;1H\x1b[2MX", ["1", "2", "3", "4", "X", "8", "9"]),
    "delete more lines than there are": ("a\nb\nc\x1b[2;1H\x1b[99MX", ["a", "X"]),
    # a line longer than the screen goes on at the start of the next one
    "wrap": ("abcdefghijk", ["abcdefghij", "k"]),
    "wrap at the bottom": ("1\n2\n3\n4\n5\nabcdefghijkl", ["1", "2", "3", "4", "5", "abcdefghij", "kl"]),
    "full line then line feed": ("abcdefghij\nX", ["abcdefghij", "X"]),
    "full line then carriage return and line feed": ("abcdefghij\r\nX", ["abcdefghij", "X"]),
    # after a full line, the cursor is still on its last column
    "full line then carriage return": ("abcdefghij\rX", ["Xbcdefghij"]),
    "full line then backspace": ("abcdefghij\bX", ["abcdefghiX"]),
    "full line then two backspaces": ("abcdefghij\b\bX", ["abcdefghXj"]),
    "full line then tab": ("abcdefghij\tX", ["abcdefghij", "X"]),
    "full line then forward": ("abcdefghij\x1b[CX", ["abcdefghiX"]),
    "full line then back": ("abcdefghij\x1b[DX", ["abcdefghiX"]),
    "full line then up": ("1\nabcdefghij\x1b[AX", ["1        X", "abcdefghij"]),
    "full line then down": ("abcdefghij\x1b[BX", ["abcdefghij", "         X"]),
    "full line then column": ("abcdefghij\x1b[10GX", ["abcdefghiX"]),
    "full line then position": ("abcdefghij\x1b[1;10HX", ["abcdefghiX"]),
    "full line then line": ("abcdefghij\x1b[2dX", ["abcdefghij", "", "X"]),
    "full line then save and restore": ("abcdefghij\x1b7\r\x1b8X", ["abcdefghiX"]),
    "full line then erase to the end": ("abcdefghij\x1b[KX", ["abcdefghij", "X"]),
    "full line then erase the start": ("abcdefghij\x1b[1KX", ["", "X"]),
    "full line then erase a character": ("abcdefghij\x1b[XY", ["abcdefghij", "Y"]),
    "full line then delete a character": ("abcdefghij\x1b[PY", ["abcdefghij", "Y"]),
    "full line then insert a character": ("abcdefghij\x1b[@Y", ["abcdefghij", "Y"]),
    "full line then insert a line": ("abcdefghij\x1b[LX", ["", "Xbcdefghij"]),
    "full line then a color": ("abcdefghij\x1b[31mX", ["abcdefghij", "X"]),
    "full line then a window title": ("abcdefghij\x1b]0;t\x07X", ["abcdefghij", "X"]),
    # the screen scrolls, and the cursor stays on it
    "up stops at the top of a screen that scrolled": ("1\n2\n3\n4\n5\n6\n7\n8\x1b[9AX", ["1", "2", "3X", "4", "5", "6", "7", "8"]),
    "down stops at the bottom and does not scroll": ("1\n2\n3\n4\n5\n6\n7\n8\x1b[9BX\x1b[9BY", ["1", "2", "3", "4", "5", "6", "7", "8XY"]),
    "new line at the bottom": ("1\n2\n3\n4\n5\n6\x1bEX", ["1", "2", "3", "4", "5", "6", "X"]),
    "index at the bottom": ("1\n2\n3\n4\n5\n6abc\x1bDX", ["1", "2", "3", "4", "5", "6abc", "    X"]),
    "restore on a screen that scrolled": ("1\n2\x1b7\n3\n4\n5\n6\n7\n8\n9\x1b8X", ["1", "2", "3", "4", "5X", "6", "7", "8", "9"]),
    # the screen of full-screen programs
    "alternate screen": ("main\x1b[?1049halt\x1b[?1049lX", ["mainX"]),
    "alternate screen still shown": ("main\n\x1b[?1049halt", ["", "alt"]),
    "alternate screen with other modes": ("main\x1b[?25;1049halt\x1b[?25;1049lX", ["mainX"]),
    "alternate screen asked twice": ("main\x1b[?1049ha\x1b[?1049hb\x1b[?1049lX", ["mainX"]),
    "alternate screen left without entering": ("main\x1b[?1049lX", ["mainX"]),
    "alternate screen left twice": ("main\x1b[?1049halt\x1b[?1049l\x1b[4;1Hlow\x1b[?1049lX", ["mainX", "", "", "low"]),
    "alternate screen entered the older way": ("main\x1b[?47halt\x1b[3;3H\x1b[?1049lX", ["main", "", "  X"]),
    "alternate screen after scrolling": ("1\n2\n3\n4\n5\n6\n7\n8\x1b[?1049halt\x1b[?1049lX", ["1", "2", "3", "4", "5", "6", "7", "8X"]),
    "older alternate screen leaves the cursor where it is": ("main\n\x1b[?47halt\x1b[3;3H\x1b[?47lX", ["main", "", "  X"]),
    "another older alternate screen": ("main\x1b[?1047halt\x1b[?1047lX", ["main   X"]),
    # what a terminal obeys without showing anything
    "cursor keys mode": ("a\x1b[?1hb\x1b[?1lc", ["abc"]),
    "cursor hidden, pasting mode": ("a\x1b[?25lb\x1b[?2004hc", ["abc"]),
    "cursor shape": ("a\x1b[2 qb", ["ab"]),
    "window title": ("a\x1b]0;title\x07b", ["ab"]),
    "window title on two lines": ("a\x1b]0;ti\ntle\x07b", ["ab"]),
    "clipboard on two lines": ("a\x1b]52;c;QUJD\nREVG\x1b\\b", ["ab"]),
    "hyperlink": ("a\x1b]8;;http://x\x1b\\b\x1b]8;;\x1b\\c", ["abc"]),
    "device control string": ("a\x1bPq#0\x1b\\b", ["ab"]),
    "device control string on two lines": ("a\x1bPq\n#0\x1b\\b", ["ab"]),
    "character sets": ("a\x1b(Bb\x1b)0c", ["abc"]),
    "shift out, shift in": ("a\x0eb\x0fc", ["abc"]),
    "bell, NUL, DEL": ("a\x07b\x00c\x7fd", ["abcd"]),
    "sequence cut by the end of the capture": ("abc\x1b[12", ["abc"]),
    # characters that take no column
    "accent after its letter": (f"e{ACUTE}x", [f"e{ACUTE}x"]),
    "accent at the end of a full line": (f"abcdefghie{ACUTE}X", [f"abcdefghie{ACUTE}", "X"]),
    "accent without a letter": (f"{ACUTE}x", ["x"]),
    # characters that take two columns
    "wide characters": (f"a{ZHONG}{FACE}b\x1b[7GX", [f"a{ZHONG}{FACE}bX"]),
    "column after a wide character": (f"{ZHONG}\x1b[3GX", [f"{ZHONG}X"]),
    "tab after a wide character": (f"{ZHONG}\tx", [f"{ZHONG}      x"]),
    "wide character at the end of a line": (f"abcdefgh{ZHONG}X", [f"abcdefgh{ZHONG}", "X"]),
    "wide character with one column left": (f"abcdefghi{ZHONG}X", ["abcdefghi", f"{ZHONG}X"]),
    "wide characters wrap": (f"a{ZHONG}{WEN}{ZHONG}{WEN}{ZHONG}X", [f"a{ZHONG}{WEN}{ZHONG}{WEN}", f"{ZHONG}X"]),
    "accent after a wide character": (f"{ZHONG}{ACUTE}x", [f"{ZHONG}{ACUTE}x"]),
    "writing over a wide character": (f"{ZHONG}{WEN}\rab", [f"ab{WEN}"]),
    "writing over the first half of a wide character": (f"{ZHONG}{WEN}\ra", [f"a {WEN}"]),
    "writing over the second half of a wide character": (f"ab{ZHONG}\bX", ["ab X"]),
    "wide character over a half of two others": (f"{ZHONG}{WEN}\x1b[2G{FACE}", [f" {FACE}"]),
    "wide character over narrow ones": (f"abcd\r{ZHONG}", [f"{ZHONG}cd"]),
    "erasing from the second half of a wide character": (f"a{ZHONG}b\x1b[3G\x1b[K", [f"a{ZHONG}"]),
    "inserting in a wide character": (f"a{ZHONG}b\x1b[3G\x1b[@", [f"a{ZHONG} b"]),
    # a program can keep rows still, for a progress bar under what it prints: only the others scroll
    "rows that scroll, from the top": ("\x1b[1;3ra\nb\nc\nd\ne", ["a", "b", "c", "d", "e"]),
    "a row below the ones that scroll stays": ("\x1b[1;3r\x1b[5;1Hstatus\x1b[1;1Ha\nb\nc\nd\ne", ["a", "b", "c", "d", "e", "", "status"]),
    "first row 0 is the first row": ("\x1b[0;3ra\nb\nc\nd", ["a", "b", "c", "d"]),
    "a line wraps at the last row that scrolls": ("\x1b[1;2rabcdefghijklmnopqrstuvwxyz", ["abcdefghij", "klmnopqrst", "uvwxyz"]),
    "choosing the rows sends the cursor home": ("abc\x1b[2;4rX", ["Xbc"]),
    "rows given the wrong way round": ("abc\x1b[4;2rX", ["abcX"]),
    "one row cannot scroll": ("abc\x1b[3;3rX", ["abcX"]),
    "all the rows scroll again": ("\x1b[2;4r\x1b[r1\n2\n3\n4\n5\n6\n7\n8", ["1", "2", "3", "4", "5", "6", "7", "8"]),
    "up stops at the rows that scroll": ("\x1b[2;4r\x1b[3;1Hx\x1b[9AX", ["", " X", "x"]),
    "up from above the rows that scroll": ("\x1b[3;5r\x1b[2;1Hx\x1b[9AX", [" X", "x"]),
    "down stops at the rows that scroll": ("\x1b[2;4r\x1b[3;1Hx\x1b[9BX", ["", "", "x", " X"]),
    "down from below the rows that scroll": ("\x1b[1;3r\x1b[4;1Hx\x1b[9BX", ["", "", "", "x", "", " X"]),
    "previous line stops at the rows that scroll": ("\x1b[2;4r\x1b[4;3Hx\x1b[9FX", ["", "X", "", "  x"]),
    "next line stops at the rows that scroll": ("\x1b[2;4r\x1b[2;3Hx\x1b[9EX", ["", "  x", "", "X"]),
    "a position is counted from the top of the screen": ("\x1b[3;5r\x1b[1;1HX\x1b[6;1HY", ["X", "", "", "", "", "Y"]),
    "one line up scrolls the rows the other way": ("\x1b[2;4r\x1b[2;1Ha\nb\nc\x1b[2;1H\x1bMX", ["", "X", "a", "b"]),
    "one line up above the rows that scroll": ("\x1b[3;5r\x1b[1;1Ha\x1bMX", ["aX"]),
    "inserting a line below the rows that scroll": ("\x1b[2;3r\x1b[5;1Ha\x1b[LX", ["", "", "", "", " X", "a"]),
    "scrolling up": ("1\n2\n3\x1b[2SX", ["1", "2", "3", "", " X"]),
    "scrolling down": ("1\n2\n3\x1b[2TX", ["", "", "1X", "2", "3"]),
    "scrolling down some rows": ("\x1b[2;4r\x1b[1;1H1\n2\n3\n4\x1b[TX", ["1", "", "2", "3X"]),
    # a program can ask that a full line does not go on at the next one
    "no wrap": ("\x1b[?7labcdefghijklmn\x1b[?7h", ["abcdefghin"]),
    "no wrap, then wrap again": ("\x1b[?7labcdefghijkl\x1b[?7hXY", ["abcdefghiX", "Y"]),
    "no wrap, wide character that has no room": (f"\x1b[?7labcdefghi{ZHONG}X", ["abcdefghiX"]),
    "no wrap, tab": ("\x1b[?7labcdefgh\tX\tY", ["abcdefgh Y"]),
    "sequence cut short by another one": ("a\x1b[12\x1b[1mb", ["ab"]),
}


@pytest.mark.parametrize(("raw", "expected"), LIKE_A_TERMINAL.values(), ids=LIKE_A_TERMINAL.keys())
def test_screen_shows_what_a_terminal_shows(raw, expected):
    assert small(raw) == expected


@pytest.mark.parametrize("name", sorted(path.stem for path in CAPTURES.glob("*.ansi")))
def test_recorded_outputs_show_their_last_state(name):
    # each .txt is the screen of tmux once the .ansi, recorded from the real program, was written to it
    raw = (CAPTURES / f"{name}.ansi").read_bytes().decode()
    assert plain(raw) == (CAPTURES / f"{name}.txt").read_text(encoding="utf-8").splitlines()


def test_a_line_that_is_drawn_again_keeps_its_last_colors():
    lines = output_lines((CAPTURES / "uv-run.ansi").read_bytes().decode(), 120)
    assert lines[0] == [("      ", None, False), ("Built", GREEN, True), (" demo", None, False), (" @ file:///home/user/demo", DIM, False)]
    assert lines[1] == [("Uninstalled ", DIM, False), ("1 package", DIM, True), (" ", None, False), ("in 0.48ms", DIM, False)]


def test_clearing_the_screen_leaves_what_comes_after():
    assert small("before\n\x1b[H\x1b[2Jafter") == ["after"]
    assert small("before\n\x1b[H\x1b[Jafter") == ["after"]  # from the top, erasing to the end is erasing all
    assert small("before\n\x1bcafter") == ["after"]  # full reset
    # a picture has no scrollback: the lines that left the screen go too, with or without the sequence that erases them
    assert small("1\n2\n3\n4\n5\n6\n7\n8\n\x1b[H\x1b[2Jafter") == ["after"]
    assert small("1\n2\n3\n4\n5\n6\n7\n8\n\x1b[H\x1b[2J\x1b[3Jafter") == ["after"]
    assert small("1\n2\n3\n4\n5\n6\n7\n8\x1b[3J") == ["3", "4", "5", "6", "7", "8"]
    assert small("ab\x1b[2Jc") == ["  c"]  # the cursor does not move


def test_a_string_that_is_never_ended_stops_with_its_line():
    # a terminal waits for the end of the string, and shows nothing until then: a picture of a capture that was cut would lose its end
    assert small("a\x1b]0;title\nb\x1b[1mc") == ["a", "bc"]
    assert small("a\x1bPq\nb") == ["a", "b"]


def test_concealed_text_takes_its_place_and_is_not_shown():
    # a password that a program echoes this way: tmux 3.2a hides it on the screen too, and gives it in the text that it copies
    assert small("\x1b[8mpw\x1b[28m|\x1b[8mx\N{CJK UNIFIED IDEOGRAPH-4E2D}\x1b[0m|y") == ["  |   |y"]


def test_lines_that_leave_rows_that_scroll_under_the_top_are_lost():
    # the picture shows the screen: tmux 3.2a keeps these lines too, above the first row, which never held them
    assert small("\x1b[2;4ra\nb\nc\nd\ne\nf") == ["a", "d", "e", "f"]
    assert small("\x1b[2;4r\x1b[1;1H1\n2\n3\n4\n5\x1b[3;1H\x1b[LX") == ["1", "3", "X", "4"]  # a line is inserted
    assert small("\x1b[2;4r\x1b[1;1H1\n2\n3\n4\n5\x1b[2;1H\x1b[MX") == ["1", "X", "5"]  # a line is deleted
    assert small("\x1b[2;4r\x1b[1;1H1\n2\n3\n4\x1b[SX") == ["1", "3", "4", " X"]


def test_a_progress_bar_under_the_output_stays_under_it():
    # what apt writes around dpkg, recorded from apt 2.4.8: the last row of the screen is kept for the bar
    lines = "".join(f"line {i}\n" for i in range(1, 48))
    start, end = "\n\x1b7\x1b[0;49r\x1b8\x1b[1A", "\n\x1b7\x1b[0;50r\x1b8\x1b[1A\x1b[J"
    steps = "".join(
        f"\x1b7\x1b[50;0f\x1b[42m\x1b[30mProgress: [ {i}0%]\x1b[49m\x1b[39m [#####.....] \x1b8Unpacking package{i} (1.0) ...\n" for i in range(1, 7)
    )
    assert plain(lines + start + steps + end)[45:] == ["line 46", "line 47", *(f"Unpacking package{i} (1.0) ..." for i in range(1, 7))]
    assert plain(lines + start + steps)[-3:] == ["Unpacking package6 (1.0) ...", "", "Progress: [ 60%] [#####.....]"]  # while it runs, the bar is there


def test_box_drawing_character_set():
    assert small("\x1b(0lqqk\x1b(B x q") == ["┌──┐ x q"]
    assert small("\x1b)0a\x0eqx\x0fq") == ["a─│q"]  # the second set, used between two shifts
    assert [ord(char) for char in small("\x1b(0`afgjklmnopqrstuvwxyz{|}~")[0][:6]] == [0x25C6, 0x2592, 0xB0, 0xB1, 0x2518, 0x2510]


def test_erasing_to_the_end_of_the_screen_keeps_the_lines_that_left_it():
    # a program that draws its lines again goes up, then erases: the cursor was not sent to the corner, nothing is cleared
    assert small("1\n2\n3\n4\n5\n6\n7\n8\x1b[5A\r\x1b[Jafter") == ["1", "2", "after"]
    assert small("1\n2\n3\n4\n5\n6\n7\n8\n\x1b[H\x1b[0m\x1b[?25l\x1b[Jafter") == ["after"]  # a color or a mode between the two changes nothing
    assert small("1\n2\n3\n4\n5\n6\n7\n8\x1b[HX\r\x1b[Jafter") == ["1", "2", "after"]  # something was written since


def test_inserting_characters_up_to_the_end_of_the_line_erases_it():
    assert small("abcdef\x1b[2G\x1b[99@Z") == ["aZ"]  # as xterm does (tmux 3.2a leaves the line as it is)


def test_what_a_terminal_would_answer_or_set_up_is_dropped():
    assert small("a\x1b[5nb\x1b[cc\x1b[!pd") == ["abcd"]  # status report, device attributes, soft reset
    assert small("a\x1b[>4;2mb\x1b=c\x1b>d") == ["abcd"]  # ends with m but is not a color; keypad modes
    assert small("a\x1b") == ["a"]  # stray escape character
    assert plain("\x00usage: nxc") == ["usage: nxc"]  # NUL


def test_the_screen_is_as_high_as_the_terminal_of_a_command():
    raw = "\n".join(str(i) for i in range(60)) + "\x1b[100AX"  # 60 lines: the first 10 left the screen
    assert plain(raw)[9:12] == ["9", "10X", "11"]
    assert ROWS == 50


def test_carriage_return_writes_over_the_line():
    assert plain("10%\r50%\r100% done\nnext") == ["100% done", "next"]
    assert plain("hello\rhi\nnext") == ["hillo", "next"]


def test_crlf_line_endings():
    assert plain("one\r\ntwo\r\n\r\n") == ["one", "two"]


def test_blank_lines_are_kept_except_at_the_end():
    assert plain("\none\n\ntwo\n\n\n") == ["", "one", "", "two"]
    assert plain("one\n\x1b[0m\n") == ["one"]
    assert plain("") == []


def test_blanks_at_the_end_of_a_line_are_dropped():
    assert output_lines("a  \n   \nb\x1b[1m   \x1b[0m\n   \n", 120) == [[("a", None, False)], [], [("b", None, False)]]
    assert plain("progress 50%\r            \rdone\n") == ["done"]  # a line erased with spaces


def test_tabs_go_to_the_next_multiple_of_8():
    assert plain("a\tb\n\tmodified:   x.py\n12345678\tc") == ["a       b", "        modified:   x.py", "12345678        c"]


def test_docker_layers_show_their_last_status_once():
    raw = "latest: Pulling from x\n32aac0379a42: Pulling fs layer\n72e76822273a: Pulling fs layer\n32aac0379a42: Download complete\n32aac0379a42: Pull complete\n72e76822273a: Pull complete\nDigest: sha256:fd72"
    assert plain(raw) == ["latest: Pulling from x", "32aac0379a42: Pull complete", "72e76822273a: Pull complete", "Digest: sha256:fd72"]
    # a second pull shows its own layers, the ones of the first pull too
    assert plain(raw + "\n" + raw.replace("Pull complete", "Already exists")) == [
        "latest: Pulling from x", "32aac0379a42: Pull complete", "72e76822273a: Pull complete", "Digest: sha256:fd72",
        "latest: Pulling from x", "32aac0379a42: Already exists", "72e76822273a: Already exists", "Digest: sha256:fd72",
    ]  # fmt: skip
    push = "The push refers to repository [x/y]\n5f70bf18a086: Preparing\n5f70bf18a086: Pushing\n5f70bf18a086: Pushed\nlatest: digest: sha256:ab size: 1"
    assert plain(push) == ["The push refers to repository [x/y]", "5f70bf18a086: Pushed", "latest: digest: sha256:ab size: 1"]


def test_lines_that_only_look_like_docker_layers_are_all_kept():
    log = ["202612051310: backup started", "202612051310: 4212 files copied", "202612051310: backup done", "cafe0123beef: Pull request merged"]
    assert plain("\n".join(log * 2)) == log * 2


@pytest.mark.parametrize(
    ("code", "color"),
    [
        ("30", DIM), ("31", RED), ("32", GREEN), ("33", YELLOW), ("34", BLUE), ("35", PURPLE), ("36", CYAN), ("37", FG),
        ("90", DIM), ("91", RED), ("92", GREEN), ("93", YELLOW), ("94", BLUE), ("95", PURPLE), ("96", CYAN), ("97", WHITE),
        ("38;5;1", RED), ("38;5;15", WHITE),  # 256 colors: the first 16 are the ANSI ones, with the colors of the theme
        ("38;5;16", "#000000"), ("38;5;21", "#0000ff"), ("38;5;46", "#00ff00"), ("38;5;196", "#ff0000"), ("38;5;231", "#ffffff"),  # then a color cube
        ("38;5;203", "#ff5f5f"), ("38;5;183", "#d7afff"), ("38;5;111", "#87afff"),
        ("38;5;232", "#080808"), ("38;5;244", "#808080"), ("38;5;255", "#eeeeee"),  # then grays
        ("38;2;255;0;0", "#ff0000"), ("38;2;88;166;255", "#58a6ff"), ("38;2;1;2;3", "#010203"), ("38;2;300;0;0", "#ff0000"),  # red, green, blue
        ("38:5:203", "#ff5f5f"), ("38:2:1:2:3", "#010203"), ("38:2::1:2:3", "#010203"),  # the same, written with colons
        ("2", DIM), ("2;37", DIM), ("2;90", DIM), ("2;33;39", DIM),  # a dim text is gray when it has no color, the one of the foreground or gray
        ("2;33", DIMMED + YELLOW), ("33;2", DIMMED + YELLOW), ("2;97", DIMMED + WHITE), ("2;38;5;203", DIMMED + "#ff5f5f"),  # and it keeps another color
        ("2;33;22", YELLOW),  # no longer dim
        ("38;5;203;39", None), ("31;0", None), ("31;", None),  # back to the default
        ("38", None), ("38;5", None), ("38;5;256", None), ("38;2;1;2", None), ("38;7", None), ("38;5;", None), ("38:5", None),  # not well formed
    ],
)  # fmt: skip
def test_colors(code, color):
    assert output_lines(f"\x1b[{code}mtext\x1b[0m", 120) == [[("text", color, False)]]


def test_bold_and_reset():
    assert output_lines("a \x1b[1;31mb\x1b[0m c \x1b[1md\x1b[m", 120) == [[("a ", None, False), ("b", RED, True), (" c ", None, False), ("d", None, True)]]
    assert output_lines("\x1b[1;2mx\x1b[22my", 120) == [[("x", DIM, True), ("y", None, False)]]


def test_a_dim_text_keeps_its_color_and_its_weight_until_it_is_no_longer_dim():
    # as rich writes the time of a log line: dim and cyan, then a path that is dim only
    log = "\x1b[2;36m[12:04:11]\x1b[0m \x1b[32mINFO\x1b[0m done \x1b[2mrun.py:7\x1b[0m"
    time, level, path = (DIMMED + CYAN, False), (GREEN, False), (DIM, False)
    assert output_lines(log, 120) == [[("[12:04:11]", *time), (" ", None, False), ("INFO", *level), (" done ", None, False), ("run.py:7", *path)]]
    # each of dim, bold and the color is set and taken away alone
    steps = "\x1b[1;2;31ma\x1b[22mb\x1b[2mc\x1b[39md\x1b[34me\x1b[me"
    assert output_lines(steps, 120) == [
        [("a", DIMMED + RED, True), ("b", RED, False), ("c", DIMMED + RED, False), ("d", DIM, False), ("e", DIMMED + BLUE, False), ("e", None, False)]
    ]
    # the cursor is saved and put back with the dim text that it wrote
    assert output_lines("\x1b[2;31m\x1b7\x1b[0mA\x1b8B", 120) == [[("B", DIMMED + RED, False)]]


def test_codes_after_a_color_are_read():
    assert output_lines("\x1b[38;5;203;1mtext", 120) == [[("text", "#ff5f5f", True)]]
    assert output_lines("\x1b[38;2;1;2;3;1mtext", 120) == [[("text", "#010203", True)]]
    assert output_lines("\x1b[48;5;22;31mtext", 120) == [[("text", on_ground("1", "#005f00"), False)]]
    assert output_lines("\x1b[48;2;1;2;3;1mtext", 120) == [[("text", on_ground(None, "#010203"), True)]]
    assert output_lines("\x1b[58:5:9;4:3;32mtext", 120) == [[("text", GREEN, False)]]  # underline color and style


def test_default_foreground_code_gives_the_default_color():
    assert output_lines("\x1b[31mred\x1b[39m plain", 120) == [[("red", RED, False), (" plain", None, False)]]


def test_italic_underline_and_strike_are_ignored():
    assert output_lines("\x1b[3;4;9mtext\x1b[0m", 120) == [[("text", None, False)]]
    assert output_lines("\x1b[4:3;53;58;5;9mtext\x1b[23;24;29;55;59m", 120) == [[("text", None, False)]]


def test_a_text_keeps_the_background_that_a_program_gives_it():
    red, green = on_ground(None, "1"), on_ground("0", "2")
    assert output_lines("\x1b[41mtext\x1b[0m plain", 120) == [[("text", red, False), (" plain", None, False)]]
    assert output_lines("\x1b[42;30m PASS \x1b[49m 12 tests\x1b[39m done", 120) == [
        [(" PASS ", green, False), (" 12 tests", DIM, False), (" done", None, False)]
    ]
    assert on_ground("0", "2") == "on 2 0" and on_ground(None, "1") == "on 1 default"  # what the color of such a text says
    # a color of the text that comes after the background, and one that comes before it
    assert output_lines("\x1b[41m\x1b[32mtext", 120) == output_lines("\x1b[32m\x1b[41mtext", 120) == [[("text", on_ground("2", "1"), False)]]


def test_a_text_on_a_background_has_one_of_the_16_colors_and_not_its_shade():
    # with no background, black and bright black are the same gray, and white is the color of the text: these shades are read on the window
    assert output_lines("\x1b[30ma\x1b[90mb\x1b[37mc\x1b[97md", 120) == [[("ab", DIM, False), ("c", FG, False), ("d", WHITE, False)]]
    line = output_lines("\x1b[44m\x1b[30ma\x1b[90mb\x1b[37mc\x1b[97md\x1b[39me", 120)[0]
    assert line == [(char, on_ground(text, "4"), False) for char, text in zip("abcde", ("0", "8", "7", "15", None), strict=True)]
    # the 16 backgrounds too: the bright ones are not the plain ones
    line = output_lines("\x1b[40ma\x1b[100mb\x1b[47mc\x1b[107md\x1b[41me\x1b[101mf", 120)[0]
    assert line == [(char, on_ground(None, ground), False) for char, ground in zip("abcdef", ("0", "8", "7", "15", "1", "9"), strict=True)]
    # a color among 256 or more takes the place of the one of the 16, and one of the 16 takes its place again
    line = output_lines("\x1b[41;31ma\x1b[38;5;196mb\x1b[31mc\x1b[38;2;1;2;3md", 120)[0]
    assert line == [(char, on_ground(text, "1"), False) for char, text in zip("abcd", ("1", "#ff0000", "1", "#010203"), strict=True)]


def test_one_of_the_256_colors_under_16_is_the_color_of_that_number():
    assert output_lines("\x1b[48;5;9;38;5;15mtext", 120) == output_lines("\x1b[101;97mtext", 120) == [[("text", on_ground("15", "9"), False)]]
    assert output_lines("\x1b[48:5:9mtext", 120) == output_lines("\x1b[48;5;009mtext", 120) == [[("text", on_ground(None, "9"), False)]]
    # the others are drawn as they are, and so is a color that gives its red, its green and its blue
    assert output_lines("\x1b[48;5;16;38;5;231mtext", 120) == [[("text", on_ground("#ffffff", "#000000"), False)]]
    assert output_lines("\x1b[48:2::1:2:3mtext", 120) == output_lines("\x1b[48;2;1;2;3mtext", 120) == [[("text", on_ground(None, "#010203"), False)]]
    assert output_lines("\x1b[48;5;300mtext", 120) == output_lines("\x1b[48;2;1;2mtext", 120) == [[("text", None, False)]]  # not a color


def test_reverse_video_is_kept_with_the_colors_that_it_swaps():
    assert output_lines("\x1b[7m top \x1b[27m after", 120) == [[(" top ", on_ground(None, None, reverse=True), False), (" after", None, False)]]
    assert output_lines("\x1b[1;31;7m FAIL \x1b[0m test", 120) == [[(" FAIL ", on_ground("1", None, reverse=True), True), (" test", None, False)]]
    assert output_lines("\x1b[7;30;42mtext", 120) == [[("text", on_ground("0", "2", reverse=True), False)]]
    assert on_ground("1", None, reverse=True) == "on default reversed 1"


def test_a_blank_that_has_a_background_is_kept_at_the_end_of_a_line():
    red, reverse = on_ground(None, "1"), on_ground(None, None, reverse=True)
    assert output_lines("+new\x1b[41m   \x1b[m", 120) == [[("+new", None, False), ("   ", red, False)]]  # what git shows of blanks that end a line
    assert output_lines("\x1b[7mtop - 12:00  \x1b[m", 120) == [[("top - 12:00  ", reverse, False)]]  # a title that a program pads to the edge
    assert output_lines("\x1b[41m a \x1b[m   \n\x1b[41m\x1b[m  ", 120) == [[(" a ", red, False)]]  # the other blanks are still dropped
    assert output_lines("a\x1b[41m  \x1b[m  \x1b[41m \x1b[m ", 120) == [[("a", None, False), ("  ", red, False), ("  ", None, False), (" ", red, False)]]


def test_a_dim_or_concealed_text_keeps_its_background():
    assert output_lines("\x1b[2;37;44mdim\x1b[22mplain", 120) == [[("dim", on_ground("7", "4", dim=True), False), ("plain", on_ground("7", "4"), False)]]
    assert on_ground("7", "4", dim=True) == "on 4 dim 7"
    assert output_lines("\x1b[41;8msecret\x1b[28m shown", 120) == [[("       shown", on_ground(None, "1"), False)]]


def test_an_accent_goes_with_its_letter_on_the_background_of_the_letter():
    red = on_ground(None, "1")
    assert output_lines("\x1b[41me\u0301\x1b[m", 120) == [[("e\u0301", red, False)]]
    assert output_lines("\x1b[41me\x1b[m\u0301x", 120) == [[("e\u0301", red, False), ("x", None, False)]]
    assert output_lines("e\x1b[41m\u0301x", 120) == [[("e\u0301", None, False), ("x", red, False)]]
    assert output_lines("\x1b[41m日本\x1b[m語", 120) == [[("日本", red, False), ("語", None, False)]]


def test_a_link_on_a_background_keeps_the_color_that_the_program_gave_it():
    blue = on_ground(None, "4")
    assert output_lines("\x1b[44m https://a.example \x1b[m https://b.example @you", 120) == [
        [(" https://a.example ", blue, False), (" ", None, False), ("https://b.example", BLUE, False), (" ", None, False), ("@you", PURPLE, False)]
    ]


def test_the_background_is_saved_and_put_back_with_the_cursor():
    red, green = on_ground(None, "1"), on_ground("0", "2", reverse=True)
    assert output_lines("\x1b[41m\x1b7\x1b[0mab\x1b8c", 120) == [[("c", red, False), ("b", None, False)]]
    assert output_lines("\x1b[7;30;42m\x1b[s\x1b[0mab\x1b[uc", 120) == [[("c", green, False), ("b", None, False)]]
    # a full-screen program gives the first screen back with its cursor and what it wrote with
    assert output_lines("\x1b[41m\x1b[?1049h\x1b[0;42mfull\x1b[?1049lback\x1b[0m end", 120) == [[("back", red, False), (" end", None, False)]]
    with_all = on_ground("1", None, reverse=True)  # the color that a text has on a background, and reverse video, come back too
    assert output_lines("\x1b[7;31m\x1b[?1049h\x1b[0mfull\x1b[?1049lback", 120) == [[("back", with_all, False)]]
    assert output_lines("\x1b[41m\x1bcafter", 120) == [[("after", None, False)]]  # a full reset
    assert output_lines("\x1b[7m\x1bcafter", 120) == [[("after", None, False)]]


def test_a_screen_with_the_colors_of_a_terminal_keeps_the_numbers_on_a_background():
    colors = [f"#0000{n:02x}" for n in range(16)]
    assert output_lines("\x1b[31mtext", 120, palette=colors) == [[("text", "#000001", False)]]
    assert output_lines("\x1b[31;42mtext", 120, palette=colors) == [[("text", on_ground("1", "2"), False)]]  # the theme has these colors too
    assert output_lines("\x1b[38;5;1;48;5;2mtext", 120, palette=colors) == [[("text", on_ground("1", "2"), False)]]


def test_the_lines_that_are_kept_of_an_output_keep_their_backgrounds():
    red = on_ground(None, "1")
    raw = "\x1b[41mone\x1b[m\ntwo\nthree\n\x1b[41mfour\x1b[m\n"
    assert window([("show", raw)], head=1, tail=1)[1:] == [[("one", red, False)], [("…", DIM, False)], [("four", red, False)]]


def test_a_color_stays_on_across_lines_until_reset():
    assert output_lines("\x1b[31mred\nstill red\x1b[0m\nplain", 120) == [[("red", RED, False)], [("still red", RED, False)], [("plain", None, False)]]


def test_text_of_the_same_style_makes_one_run():
    assert output_lines("\x1b[31ma\x1b[0m\x1b[31mb\x1b[0m \x1b[1mc\x1b[0m\x1b[1md", 120) == [[("ab", RED, False), (" ", None, False), ("cd", None, True)]]


def test_colors_follow_the_characters_that_move():
    assert output_lines("\x1b[31mabc\x1b[0mdef\x1b[1G\x1b[2P", 120) == [[("c", RED, False), ("def", None, False)]]
    assert output_lines("\x1b[31mred\x1b[0m\rX", 120) == [[("X", None, False), ("ed", RED, False)]]
    assert output_lines("\x1b[31ma\x1b7\x1b[0mb\x1b8c", 120) == [[("ac", RED, False)]]  # the saved cursor keeps its color
    assert output_lines("\x1b[31mmain\x1b[?1049h\x1b[0malt\x1b[?1049lX", 120) == [[("mainX", RED, False)]]  # and so does the main screen


def test_urls_and_handles_are_colored_in_uncolored_text_only():
    assert output_lines("by @mpgn_x64, see https://example.com/doc now", 120) == [
        [("by ", None, False), ("@mpgn_x64", PURPLE, False), (", see ", None, False), ("https://example.com/doc", BLUE, False), (" now", None, False)]
    ]
    assert output_lines("\x1b[32m@green https://example.com\x1b[0m", 120) == [[("@green https://example.com", GREEN, False)]]


def test_the_at_sign_of_an_address_is_not_a_handle():
    assert output_lines("origin  git@github.com:mpgn/pyclishot.git, mail me@example.com", 120) == [
        [("origin  git@github.com:mpgn/pyclishot.git, mail me@example.com", None, False)]
    ]
    assert output_lines("(@handle)", 120) == [[("(", None, False), ("@handle", PURPLE, False), (")", None, False)]]


def test_bold_text_stays_bold_around_a_highlight():
    assert output_lines("\x1b[1msee https://example.com\x1b[0m", 120) == [[("see ", None, True), ("https://example.com", BLUE, True)]]


def test_lone_ellipsis_is_dim():
    assert output_lines("text\n    …", 120) == [[("text", None, False)], [("    …", DIM, False)]]
    assert output_lines("wait…", 120) == [[("wait…", None, False)]]


def test_long_lines_wrap_and_keep_their_colors():
    assert plain("abcdefghij", cols=4) == ["abcd", "efgh", "ij"]
    assert plain("abcd", cols=4) == ["abcd"]
    assert output_lines("ab\x1b[31mcdef\x1b[0mgh", 4) == [[("ab", None, False), ("cd", RED, False)], [("ef", RED, False), ("gh", None, False)]]


def widened(raw, cols, widest):
    return ["".join(text for text, _, _ in line) for line in output_lines(raw, cols, widest)]


def test_with_a_widest_width_a_long_line_is_kept_whole():
    raw = "ab\x1b[31mcdef\x1b[0mgh\nij\n"
    assert widened(raw, 4, None) == ["abcd", "efgh", "ij"]
    assert widened(raw, 4, 10) == ["abcdefgh", "ij"]
    assert output_lines(raw, 4, 10)[0] == [("ab", None, False), ("cdef", RED, False), ("gh", None, False)]  # with its colors
    assert widened(raw, 4, 6) == ["abcdef", "gh", "ij"]  # no wider than asked: the line goes on at the next one from there
    assert widened(raw, 4, 4) == widened(raw, 4, 3) == ["abcd", "efgh", "ij"]  # a width that is not wider changes nothing
    assert widened(ZHONG * 3, 5, 10) == [ZHONG * 3]  # a wide character that had half its room
    assert widened("abc\x1b[5bd", 4, 10) == ["ab" + "c" * 6 + "d"]  # a character that is written five times more


def test_an_output_that_fits_is_shown_as_the_terminal_of_the_command_shows_it():
    at_the_edge = "ab\x1b[999CX\n"  # the cursor goes to the last column: a program places a text from the right edge
    assert widened(at_the_edge, 10, None) == widened(at_the_edge, 10, 20) == ["ab       X"]
    # a program that turned the line wrap off wants its long line cut: nothing went on at the next line, nothing is widened
    assert widened("\x1b[?7labcdefgh\n", 4, 10) == ["abch"]
    # the limit: with a line that is too long, all the output is shown as the wider terminal shows it
    assert widened(at_the_edge + "y" * 12 + "\n", 10, 20) == ["ab" + " " * 17 + "X", "y" * 12]


def test_with_a_widest_width_a_long_command_stays_on_one_line_and_each_output_is_taken_alone():
    command = "echo " + "x" * 30 + " host"
    assert window([(command, "ok\n")], ["host"], cols=20, widest=50) == [
        [("❯ ", GREEN, True), ("echo " + "x" * 30 + " ", WHITE, True), ("host", CYAN, True)],
        [("ok", None, False)],
    ]
    lines = window([("a", "y" * 30 + "\n"), ("b", "ab\x1b[999CX\n"), ("z" * 60, "")], cols=20, widest=50)
    assert ["".join(text for text, _, _ in line) for line in lines] == [
        "❯ a",
        "y" * 30,  # too long for 20 columns: kept whole
        "",
        "❯ b",
        "ab" + " " * 17 + "X",  # this output fits in 20 columns: its last column is the 20th
        "",
        "❯ " + "z" * 28,  # a command longer than the widest width cannot be whole: it is cut where the longest of the other lines ends
        "z" * 30,
        "z" * 2,
    ]


def test_a_command_too_long_for_the_widest_width_is_cut_at_the_width_that_the_other_lines_need():
    def texts(*args, **kwargs):
        return ["".join(text for text, _, _ in line) for line in window(*args, **kwargs)]

    long = "z" * 60  # 62 columns with its prompt: more than the widest width, which is 50 here
    # the output has a line that is longer than the terminal: the command is cut at the width of that line, not at the widest width
    assert texts([(long, "y" * 30 + "\n")], cols=20, widest=50) == ["❯ " + "z" * 28, "z" * 30, "z" * 2, "y" * 30]
    # every other line fits in the terminal: the command is cut at the width of the terminal
    assert texts([(long, "ok\n")], cols=20, widest=50) == ["❯ " + "z" * 18, "z" * 20, "z" * 20, "z" * 2, "ok"]
    # a line of the output takes the widest width: so does the command
    assert texts([(long, "y" * 50 + "\n")], cols=20, widest=50) == ["❯ " + "z" * 48, "z" * 12, "y" * 50]
    # the command of another block, which is whole, is a line like the others: here the longest one
    assert texts([("a" * 33, ""), (long, "")], cols=20, widest=50) == ["❯ " + "a" * 33, "", "❯ " + "z" * 33, "z" * 27]
    # two commands that are too long: neither one sets the width
    twice = texts([(long, ""), (long, "y" * 30 + "\n")], cols=20, widest=50)
    assert twice == ["❯ " + "z" * 28, "z" * 30, "z" * 2, "", "❯ " + "z" * 28, "z" * 30, "z" * 2, "y" * 30]
    # a line of the output that is not shown does not count
    assert texts([(long, "y" * 40 + "\nshort\n")], cols=20, widest=50, tail=1) == ["❯ " + "z" * 18, "z" * 20, "z" * 20, "z" * 2, "…", "short"]
    # the limit: a command that takes the widest width exactly is whole, and one more column cuts it
    assert texts([("z" * 48, "ok\n")], cols=20, widest=50) == ["❯ " + "z" * 48, "ok"]
    assert texts([("z" * 49, "ok\n")], cols=20, widest=50) == ["❯ " + "z" * 18, "z" * 20, "z" * 11, "ok"]
    # the command keeps its colors and its highlight in the lines that it is cut into
    assert window([("echo " + "x" * 50 + " host", "y" * 30 + "\n")], ["host"], cols=20, widest=50) == [
        [("❯ ", GREEN, True), ("echo " + "x" * 23, WHITE, True)],
        [("x" * 27 + " ", WHITE, True), ("ho", CYAN, True)],
        [("st", CYAN, True)],
        [("y" * 30, None, False)],
    ]
    # in the window of another terminal, the lines of the prompt that come before the command are left as they are
    assert texts([(long, "y" * 30 + "\n")], cols=20, widest=50, theme=KALI) == ["┌──(kali㉿kali)-[~]", "└─$ " + "z" * 26, "z" * 30, "z" * 4, "y" * 30]


def test_huge_counts_are_harmless():
    # as many lines as the screen has are inserted: the first one leaves it
    assert small("ab\x1b[99999999999999999999L\x1b[99999999999999999999@X\x1b[99999999999999999999b") == ["  XXXXXXXX"]
    digits = "7" * 5000  # more than Python agrees to read as a number
    assert small(f"a\x1b[{digits}mb\x1b[38;5;{digits}mc\x1b[38;2;{digits};1;1md\x1b[{digits}Ce") == ["abcd     e"]


def test_many_accents_on_one_character_take_no_time():
    assert len(output_lines("e" + ACUTE * 200_000 + "x", 120)[0][0][0]) < 50  # the cell keeps the first ones


def test_prompt_line():
    assert prompt_line("git log -8") == [("❯ ", GREEN, True), ("git log -8", WHITE, True)]
    assert prompt_line("docker pull ghcr.io/x/y", ["ghcr.io/x/y"]) == [("❯ ", GREEN, True), ("docker pull ", WHITE, True), ("ghcr.io/x/y", CYAN, True)]
    assert prompt_line("a.b a+b", ["a.b", "+", ""]) == [("❯ ", GREEN, True), ("a.b", CYAN, True), (" a", WHITE, True), ("+", CYAN, True), ("b", WHITE, True)]


def test_a_command_longer_than_the_terminal_goes_on_at_the_next_line():
    lines = window([("echo " + "x" * 30 + " host", "ok\n")], ["host"], cols=20)
    assert lines == [
        [("❯ ", GREEN, True), ("echo " + "x" * 13, WHITE, True)],
        [("x" * 17 + " ", WHITE, True), ("ho", CYAN, True)],
        [("st", CYAN, True)],
        [("ok", None, False)],
    ]
    wide = window([(ZHONG * 12, "")], cols=20)  # a wide character does not sit astride two lines
    assert ["".join(text for text, _, _ in line) for line in wide] == ["❯ " + ZHONG * 9, ZHONG * 3]


def test_the_parts_of_a_command_that_a_shell_colors_are_told_apart():
    def parts(command):
        found = typed(command)
        assert "".join(text for text, _ in found) == command  # nothing of the command is lost
        return [(text, kind) for text, kind in found if not text.isspace()]

    assert parts("git log --oneline -8 3 -") == [("git", NAME), ("log", None), ("--oneline", OPTION), ("-8", NUMBER), ("3", NUMBER), ("-", None)]
    # a text in quotes, also where it ends a word that started without them, and where its last quote is missing
    assert parts("""nxc smb -u 'a b' --format="%h %s" 'open""") == [
        ("nxc", NAME), ("smb", None), ("-u", OPTION), ("'a b'", QUOTED), ("--format=", OPTION), ('"%h %s"', QUOTED), ("'open", QUOTED),
    ]  # fmt: skip
    # after what joins two commands comes the name of a program, with or without spaces; after what sends an output elsewhere, a file
    assert parts("cat x|grep -v y 2>&1 >out &>> log; echo a && ls") == [
        ("cat", NAME), ("x", None), ("|", JOINT), ("grep", NAME), ("-v", OPTION), ("y", None), ("2>&1", JOINT), (">", JOINT), ("out", None),
        ("&>>", JOINT), ("log", None), (";", JOINT), ("echo", NAME), ("a", None), ("&&", JOINT), ("ls", NAME),
    ]  # fmt: skip
    # a variable before a command is not its name, and the program that sudo runs has one too
    assert parts('LANG=C NAME="a b" sudo -E nmap -sV host') == [
        ("LANG=C", None), ("NAME=", None), ('"a b"', QUOTED), ("sudo", NAME), ("-E", OPTION), ("nmap", NAME), ("-sV", OPTION), ("host", None),
    ]  # fmt: skip
    assert parts("") == [] and parts("  ls  ") == [("ls", NAME)]
    # whatever is typed, each character is in one part
    dice = random.Random(7)
    for _ in range(2000):
        parts("".join(dice.choice("ab8-='\"|;&<>\\ \t\n$") for _ in range(dice.randrange(12))))


def test_a_command_has_the_colors_that_the_terminal_of_the_theme_gives_it_while_it_is_typed():
    command = "sudo nxc smb 10.0.0.1 -u 'admin' -8 2>&1 | tee 3"
    space = (" ", None, False)
    # Kali: the names of the programs and the options in green, the text in quotes in yellow, what joins the commands in bold blue
    assert prompt_line(command, style=KALI.style) == [
        ("└─", GREEN, False), ("$", BLUE, True), space,
        ("sudo", GREEN, False), space, ("nxc", GREEN, False), (" smb 10.0.0.1 ", None, False), ("-u", GREEN, False), space, ("'admin'", YELLOW, False), space,
        ("-8", GREEN, False), space, ("2>&1", BLUE, True), space, ("|", BLUE, True), space, ("tee", GREEN, False), (" 3", None, False),
    ]  # fmt: skip
    # PowerShell: the names in yellow, the options in gray, the numbers in white, the text in quotes in cyan
    assert prompt_line(command, style=POWERSHELL.style) == [
        ("PS C:\\> ", None, False),
        ("sudo", YELLOW, False), space, ("nxc", YELLOW, False), (" smb 10.0.0.1 ", None, False), ("-u", DIM, False), space, ("'admin'", CYAN, False), space,
        ("-8", WHITE, False), (" 2>&1 | ", None, False), ("tee", YELLOW, False), space, ("3", WHITE, False),
    ]  # fmt: skip
    # bash colors nothing, and the window of pyclishot writes the whole command in bold white
    assert prompt_line(command, style=BASH.style) == [
        ("user@ubuntu", GREEN, True), (":", None, False), ("~", BLUE, True), ("$ ", None, False), (command, None, False),
    ]  # fmt: skip
    assert prompt_line(command) == prompt_line(command, style=DARK.style) == [("❯ ", GREEN, True), (command, WHITE, True)]
    # the brown window of a Mac: the prompt of a plain shell, and the command in bold, in the color of the text
    assert prompt_line(command, style=MAC_BROWN.style) == [("$ ", GREEN, True), (command, None, True)]
    # Exegol: the names of the programs in green and the text in quotes in yellow; its zsh leaves the options and the rest as they are
    assert prompt_line(command, style=EXEGOL.style, when=MORNING)[6:] == [
        ("sudo", GREEN, False), space, ("nxc", GREEN, False), (" smb 10.0.0.1 -u ", None, False), ("'admin'", YELLOW, False),
        (" -8 2>&1 | ", None, False), ("tee", GREEN, False), (" 3", None, False),
    ]  # fmt: skip


def test_a_highlight_is_shown_over_the_colors_of_a_command():
    # it starts in a word of one color and ends in a word of another one
    assert prompt_line("git log --oneline -8", ["log --one", "-8"], KALI.style)[3:] == [
        ("git", GREEN, False), (" ", None, False), ("log --one", CYAN, False), ("line", GREEN, False), (" ", None, False), ("-8", CYAN, False),
    ]  # fmt: skip


def test_the_prompt_of_the_theme_comes_before_each_command():
    def shown(theme, cols=120):
        return ["".join(text for text, _, _ in line) for line in window([("ls", "a\n"), ("echo " + "x" * 30, "")], cols=cols, theme=theme)]

    assert shown(DARK) == ["❯ ls", "a", "", "❯ echo " + "x" * 30]
    assert shown(MAC_BROWN) == ["$ ls", "a", "", "$ echo " + "x" * 30]
    assert shown(BASH) == ["user@ubuntu:~$ ls", "a", "", "user@ubuntu:~$ echo " + "x" * 30]
    assert shown(POWERSHELL) == ["PS C:\\> ls", "a", "", "PS C:\\> echo " + "x" * 30]
    # the prompt of Kali takes two lines: the command is typed on the second one
    assert shown(KALI) == ["┌──(kali㉿kali)-[~]", "└─$ ls", "a", "", "┌──(kali㉿kali)-[~]", "└─$ echo " + "x" * 30]
    # in a narrow terminal, a long command goes on at the start of the next line, after the prompt of any theme
    assert shown(KALI, 24)[-3:] == ["┌──(kali㉿kali)-[~]", "└─$ echo " + "x" * 15, "x" * 15]
    assert shown(BASH, 24)[-3:] == ["user@ubuntu:~$ echo " + "x" * 4, "x" * 24, "xx"]
    lines = window([("git log", "")], ["log"], theme=KALI)
    assert lines == [
        [("┌──(", GREEN, False), ("kali㉿kali", BLUE, True), (")-[", GREEN, False), ("~", None, True), ("]", GREEN, False)],
        [("└─", GREEN, False), ("$", BLUE, True), (" ", None, False), ("git", GREEN, False), (" ", None, False), ("log", CYAN, False)],
    ]


def test_the_prompt_of_exegol_writes_when_each_command_was_run():
    later = MORNING + timedelta(minutes=4, seconds=34)
    prompt = [("]", None, False), (" exegol-pentest ", PURPLE, True), ("workspace #", BLUE, True), (" ", None, False)]
    assert window([("nxc smb 10.0.0.1 -u 'admin'", "ok\n", MORNING), ("id", "", later)], ["smb"], theme=EXEGOL) == [
        [("[", None, False), ("Dec 10, 2026 - 09:26:28 (CET)", RED, False), *prompt]
        + [("nxc", GREEN, False), (" ", None, False), ("smb", CYAN, False), (" 10.0.0.1 -u ", None, False), ("'admin'", YELLOW, False)],
        [("ok", None, False)],
        [],
        [("[", None, False), ("Dec 10, 2026 - 09:31:02 (CET)", RED, False), *prompt, ("id", GREEN, False)],
    ]

    def shown(blocks, **options):
        return ["".join(text for text, _, _ in line) for line in window(blocks, theme=EXEGOL, **options)]

    # a long command goes on at the start of the next line, after this prompt too
    start = "[Dec 10, 2026 - 09:26:28 (CET)] exegol-pentest workspace # echo "
    assert shown([("echo " + "x" * 60, "short\n", MORNING)], cols=70) == [start + "x" * 6, "x" * 54, "short"]
    # and where the window could have been wider for it, but is not: the prompt is written again for that width, with the same time
    assert shown([("echo " + "x" * 60, "short\n", MORNING)], cols=80, widest=100) == [start + "x" * 16, "x" * 44, "short"]
    # a block that does not tell when its command was run was run now, by the clock of this machine
    before = datetime.now().replace(microsecond=0)
    written = shown([("id", "")])[0]
    assert written.endswith("] exegol-pentest workspace # id")
    assert before <= datetime.strptime(written[1 : written.index(" (")], "%b %d, %Y - %H:%M:%S") <= datetime.now()
    # the prompt of another theme writes no time: the picture is the same whenever the command was run
    assert window([("ls", "a\n", MORNING)], theme=KALI) == window([("ls", "a\n")], theme=KALI)


def test_a_prompt_shows_a_git_branch_where_the_shell_of_its_theme_shows_one():
    def shown(theme, *branch, **options):
        return ["".join(text for text, _, _ in line) for line in window([("ls", "a\n", MORNING, *branch)], theme=theme, **options)]

    assert shown(DARK, "main") == ["main ❯ ls", "a"]
    assert shown(MAC_BROWN, "main") == ["main $ ls", "a"]
    assert shown(KALI, "main") == ["┌──(kali㉿kali)-[~]-[main]", "└─$ ls", "a"]
    assert shown(EXEGOL, "main") == ["[Dec 10, 2026 - 09:26:28 (CET)] exegol-pentest workspace (main) # ls", "a"]
    assert shown(POWERSHELL, "main") == ["PS C:\\ [main]> ls", "a"]
    assert shown(BASH, "main") == ["user@ubuntu:~ (main)$ ls", "a"]
    # the name has the color that this shell gives it, and so has what goes around it
    assert prompt_line("ls", branch="fix/smb") == [("fix/smb", PURPLE, True), (" ", None, False), ("❯ ", GREEN, True), ("ls", WHITE, True)]
    # whatever the name is: a branch may have the name of what a prompt puts in the place of the time, or of the branch
    assert [prompt_of(EXEGOL.style, MORNING, name)[0][6] for name in (WHEN, "{branch}")] == [(WHEN, GREEN, True), ("{branch}", GREEN, True)]
    assert prompt_of(KALI.style, branch="main")[0][-4:] == [("]", GREEN, False), ("-[", GREEN, False), ("main", YELLOW, True), ("]", GREEN, False)]
    assert prompt_of(EXEGOL.style, MORNING, "main")[0][-6:] == [
        ("workspace ", BLUE, True), ("(", PURPLE, True), ("main", GREEN, True), (") ", PURPLE, True), ("#", BLUE, True), (" ", None, False),
    ]  # fmt: skip
    assert prompt_line("ls", style=POWERSHELL.style, branch="main") == [
        ("PS C:\\", None, False), (" [", YELLOW, False), ("main", CYAN, False), ("]", YELLOW, False), ("> ", None, False), ("ls", YELLOW, False),
    ]  # fmt: skip
    assert prompt_line("ls", style=BASH.style, branch="main")[2:] == [
        ("~", BLUE, True), (" (", None, False), ("main", None, False), (")", None, False), ("$ ", None, False), ("ls", None, False),
    ]  # fmt: skip
    for dark, light in THEMES.values():
        assert dark.style == light.style
        # a block that tells no branch, or an empty one, has the prompt of the theme: nothing is left of what goes around a name
        assert shown(dark) == shown(dark, "") != shown(dark, "main")
        assert prompt_of(dark.style, MORNING) == [
            [(dated(MORNING) if text == WHEN else text, color, bold) for text, color, bold in line] for line in dark.style.prompt
        ]
        # the place of the branch is counted from the start of the prompt: a number from its end would be read as another place
        row, part, cut = dark.style.branch[1]
        assert 0 <= row < len(dark.style.prompt) and 0 <= part < len(dark.style.prompt[row]) and 0 <= cut <= len(dark.style.prompt[row][part][0])
        # with a branch, the prompt is that one with the name and what goes around it written at one place
        plain, named = ("".join(text for line in prompt_of(dark.style, MORNING, branch) for text, _, _ in line) for branch in ("", "a-branch"))
        start = next(place for place, (one, other) in enumerate(zip(plain + "\0", named, strict=False)) if one != other)
        added = named[start : len(named) - (len(plain) - start)]
        assert named == plain[:start] + added + plain[start:] and added.count("a-branch") == 1 and len(added) <= len("a-branch") + 4
    # each command has its own branch, and a long name leaves less room for the command
    lines = [
        "".join(text for text, _, _ in line) for line in window([("ls", "", MORNING, "one"), ("echo " + "x" * 30, "", MORNING, "another/branch")], cols=40)
    ]
    assert lines == ["one ❯ ls", "", "another/branch ❯ echo " + "x" * 18, "x" * 12]
    # where the window could have been wider for the command and is not, the prompt is written again for its width, with the same branch
    long = window([("echo " + "x" * 60, "short\n", MORNING, "main")], cols=40, widest=50)
    assert ["".join(text for text, _, _ in line) for line in long] == ["main ❯ echo " + "x" * 28, "x" * 32, "short"]
    long = window([("echo " + "x" * 60, "short\n", MORNING, "main")], cols=40, widest=50, theme=KALI)  # and so is each line of a prompt of two lines
    assert ["".join(text for text, _, _ in line) for line in long] == ["┌──(kali㉿kali)-[~]-[main]", "└─$ echo " + "x" * 31, "x" * 29, "short"]
    # the first line of a prompt of two lines is cut as any line is, when the name is too long for it
    tall = window([("ls", "a\n", MORNING, "b" * 30)], cols=40, theme=KALI)
    assert ["".join(text for text, _, _ in line) for line in tall] == ["┌──(kali㉿kali)-[~]-[" + "b" * 19, "b" * 11 + "]", "└─$ ls", "a"]
    # in a picture of several windows, each window writes the branches of its own commands
    drawn = windows([[("a", "", MORNING, "one")], [("b", "", MORNING, "two"), ("c", "", MORNING)]])
    assert [["".join(text for text, _, _ in line) for line in lines] for lines in drawn] == [["one ❯ a"], ["two ❯ b", "", "❯ c"]]
    # a name with wide characters takes the columns that they take
    wide = window([("ls -la", "a\n", MORNING, ZHONG + WEN)], cols=10)
    assert ["".join(text for text, _, _ in line) for line in wide] == [f"{ZHONG}{WEN} ❯ ls", "-la", "a"]


def test_the_date_of_a_prompt_is_written_as_a_shell_writes_it_with_the_short_name_of_the_time_zone():
    assert dated(MORNING) == "Dec 10, 2026 - 09:26:28 (CET)"
    assert dated(datetime(2027, 1, 5, 0, 0, 7, tzinfo=UTC)) == "Jan 05, 2027 - 00:00:07 (UTC)"  # two digits for the day and for the hours
    months = [dated(datetime(2026, month, 1, tzinfo=UTC))[:3] for month in range(1, 13)]
    assert months == ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]  # in English, whatever the language of the system

    def zone(hours, name=None):
        return dated(datetime(2027, 1, 5, tzinfo=timezone(timedelta(hours=hours), *([name] if name else []))))[len("Jan 05, 2027 - 00:00:00 ") :]

    # the names that a Unix system gives: letters, or the distance from UTC for a zone that has no name
    assert [zone(9.5, "ACST"), zone(10, "ChST"), zone(3, "+03"), zone(5.75, "+0545")] == ["(ACST)", "(ChST)", "(+03)", "(+0545)"]
    # Windows gives a long name, in its language: the zone is then written as that distance
    assert [zone(1, "Romance Standard Time"), zone(-3.5, "Terre-Neuve (heure d’été)"), zone(-5)] == ["(+01)", "(-0330)", "(-05)"]
    assert zone(0, "Coordinated Universal Time") == "(+00)"
    # a time that has no zone is one of this machine
    local = dated(datetime(2026, 12, 10, 9, 26, 28))
    assert local.startswith("Dec 10, 2026 - 09:26:28 (") and local == dated(datetime(2026, 12, 10, 9, 26, 28).astimezone())


@pytest.mark.skipif(sys.platform == "win32", reason="Windows does not read its time zone from the environment")
@pytest.mark.parametrize(("zone", "written"), [("CET-1CEST", "(CET)"), ("<+0545>-5:45", "(+0545)"), ("UTC0", "(UTC)")])
def test_the_time_of_this_machine_has_the_name_of_its_time_zone(monkeypatch, zone, written):
    monkeypatch.setenv("TZ", zone)
    time.tzset()
    try:
        assert dated(datetime(2026, 12, 10, 9, 26, 28)) == f"Dec 10, 2026 - 09:26:28 {written}"
        assert f"{written}] exegol-pentest" in "".join(text for text, _, _ in window([("id", "")], theme=EXEGOL)[0])
    finally:
        monkeypatch.undo()
        time.tzset()


def test_only_the_first_lines_of_an_output_are_shown_when_asked():
    def texts(head):
        return ["".join(text for text, _, _ in line) for line in window([("one", "1\n2\n\n\n5\n6\n"), ("two", "a\nb\n")], head=head)]

    assert texts(2) == ["❯ one", "1", "2", "…", "", "❯ two", "a", "b"]  # each output has its own count
    assert texts(4) == ["❯ one", "1", "2", "…", "", "❯ two", "a", "b"]  # no blank line before the mark
    assert texts(5) == ["❯ one", "1", "2", "", "", "5", "…", "", "❯ two", "a", "b"]
    assert texts(6) == texts(None) == ["❯ one", "1", "2", "", "", "5", "6", "", "❯ two", "a", "b"]
    assert texts(1) == ["❯ one", "1", "…", "", "❯ two", "a", "…"]
    assert window([("cmd", "1\n2\n")], head=1)[-1] == [("…", DIM, False)]
    # a line longer than the terminal counts for the lines that it takes, and an output that was cut there by hand keeps its own mark
    assert ["".join(text for text, _, _ in line) for line in window([("cmd", "x" * 25 + "\nend\n")], cols=10, head=2)] == ["❯ cmd", "x" * 10, "x" * 10, "…"]
    assert window([("cmd", "1\n  …\n3\n")], head=2)[1:] == [[("1", None, False)], [("  …", DIM, False)]]


def test_only_the_last_lines_of_an_output_or_both_ends_are_shown_when_asked():
    def texts(raw="1\n2\n3\n\n\n6\n7\n8\n", **ends):
        return ["".join(text for text, _, _ in line) for line in window([("cmd", raw)], **ends)][1:]

    assert texts(tail=2) == ["…", "7", "8"]
    assert texts(tail=4) == ["…", "6", "7", "8"]  # no blank line after the mark
    assert texts(tail=8) == texts(tail=20) == texts()
    assert texts(head=2, tail=2) == ["1", "2", "…", "7", "8"]
    assert texts(head=4, tail=1) == ["1", "2", "3", "…", "8"]
    assert texts(head=1, tail=4) == ["1", "…", "6", "7", "8"]
    assert texts(head=4, tail=4) == texts(head=3, tail=5) == texts(head=20, tail=20) == texts()  # the two ends meet: nothing is missing
    assert texts(head=3, tail=4) == ["1", "2", "3", "…", "6", "7", "8"]  # one blank line is missing
    assert texts("1\n2\n…\n4\n5\n", head=1, tail=2) == ["1", "…", "4", "5"]  # the mark of an output that was cut there by hand is not doubled
    assert window([("cmd", "1\n2\n3\n")], tail=1)[1] == [("…", DIM, False)]


def test_the_windows_of_a_picture_cut_a_long_command_where_the_longest_line_of_all_of_them_ends():
    def texts(lines):
        return ["".join(text for text, _, _ in line) for line in lines]

    long = "z" * 60  # 62 columns with its prompt: more than the widest width, which is 50 here
    one, two = windows([[(long, "ok\n")], [("b", "y" * 30 + "\n")]], cols=20, widest=50)
    # the other window has a line of 30 columns, and the two are as wide: the command goes on at the next line there
    assert texts(one) == ["❯ " + "z" * 28, "z" * 30, "z" * 2, "ok"] and texts(two) == ["❯ b", "y" * 30]
    assert texts(window([(long, "ok\n")], cols=20, widest=50)) == ["❯ " + "z" * 18, "z" * 20, "z" * 20, "z" * 2, "ok"]  # alone, after its 20 columns
    # the rest is what each window is alone: its blocks with a blank line between them, and the lines that are kept of each output
    groups = [[("a", "1\n2\n3\n"), ("b", "4\n")], [("c", "5\n6\n7\n")]]
    assert windows(groups, ["a"], head=1, theme=KALI) == [window(group, ["a"], head=1, theme=KALI) for group in groups]
    assert [texts(lines) for lines in windows(groups, tail=1)] == [["❯ a", "…", "3", "", "❯ b", "4"], ["❯ c", "…", "7"]]


def test_with_the_16_colors_of_a_terminal_a_program_gets_the_very_color_that_it_asks_for():
    palette = [f"#0000{number:02x}" for number in range(16)]

    def colors(raw):
        return [color for _, color, _ in output_lines(raw + "\n", 80, palette=palette)[0]]

    written = "\x1b[{}mx\x1b[0m"
    assert colors("".join(written.format(code) for code in range(30, 38))) == palette[:8]
    assert colors("".join(written.format(code) for code in range(90, 98))) == palette[8:]  # a bright color is not the normal one
    assert colors("".join(written.format(f"38;5;{number}") for number in range(16))) == palette
    assert colors(written.format("38;5;16") + written.format("38;5;255") + written.format("38;2;1;2;3")) == ["#000000", "#eeeeee", "#010203"]  # as they are
    # a dim text keeps the color that it has, the white of the terminal too; one that has no color is gray
    assert colors(written.format("2;31") + written.format("2;37") + written.format("2")) == [DIMMED + palette[1], DIMMED + palette[7], DIM]
    assert colors(written.format("31;39")) == [None]
    # a line too long for the terminal is written again on a wider one, which has the same colors
    assert output_lines("\x1b[91m" + "x" * 30 + "\n", 20, widest=50, palette=palette) == [[("x" * 30, palette[9], False)]]
    # without them, the 16 colors are the names that each theme has a shade of
    assert [color for _, color, _ in output_lines(written.format(31) + written.format(91) + "\n", 80)[0]] == [RED]
    # the theme of a window gives them to the screen of each output; what pyclishot colors itself keeps its name
    pale = [f"#ffff{number:02x}" for number in range(16)]
    theme = recolored(KALI, "#ffffff", "#000000", pale)
    one, two = windows([[("a", written.format(31) + " https://example.com\n")], [("b", written.format(92) + "\n")]], theme=theme)
    assert one[-1] == [("x", pale[1], False), (" ", None, False), ("https://example.com", BLUE, False)] and two[-1] == [("x", pale[10], False)]


def test_a_url_or_a_handle_keeps_the_color_of_the_text_where_the_one_of_the_terminal_is_hard_to_read():
    said = [[("echo", "see https://example.com and @me\n")]]
    colored = [("see ", None, False), ("https://example.com", BLUE, False), (" and ", None, False), ("@me", PURPLE, False)]
    # the colors of xterm: on its black window, its blue has a contrast of 2.2 and its purple one of 4.5
    xterm = ["#000000", "#cd0000", "#00cd00", "#cdcd00", "#0000ee", "#cd00cd", "#00cdcd", "#e5e5e5"]
    xterm += ["#7f7f7f", "#ff0000", "#00ff00", "#ffff00", "#5c5cff", "#ff00ff", "#00ffff", "#ffffff"]
    assert windows(said, theme=recolored(DARK, "#ffffff", "#000000", xterm))[0][-1] == [("see https://example.com and ", None, False), ("@me", PURPLE, False)]
    assert windows(said, theme=recolored(LIGHT, "#000000", "#ffffff", xterm))[0][-1] == colored  # on white, this blue is read well
    dark_purple = [*xterm[:5], "#330033", *xterm[6:]]
    assert windows(said, theme=recolored(DARK, "#ffffff", "#000000", dark_purple))[0][-1] == [("see https://example.com and @me", None, False)]
    for theme in (DARK, LIGHT, KALI):  # the colors of a theme are made for its window
        assert windows(said, theme=theme)[0][-1] == colored


def test_window_separates_blocks_with_a_blank_line():
    lines = window([("first", "1\n"), ("second", "2\n")])
    assert ["".join(text for text, _, _ in line) for line in lines] == ["❯ first", "1", "", "❯ second", "2"]


def drew(raw, cols=40):
    """The prompt that a shell draws when it writes `raw` on a screen `cols` columns wide: what it shows, and where it leaves the cursor."""
    screen = Screen(cols)
    screen.feed(raw)
    return Prompt([list(line) for line in screen.lines], screen.y, screen.x)


def texts(lines):
    return ["".join(text for text, _, _ in line) for line in lines]


A_DAY = datetime(2026, 12, 10, 9, 26, 28, tzinfo=UTC)
CLOCK = "$ \x1b[1;33H12:00:00\x1b[1;3H"  # a prompt with the time at the right end of a screen of 40 columns, and the cursor back after the "$ "


def test_a_command_is_typed_at_the_cursor_of_the_prompt_that_a_shell_drew():
    shell = drew("\x1b[32mme\x1b[0m in \x1b[44m dir \x1b[0m\r\n$ ")
    lines = window([("ls -l", "file\n", A_DAY, "", shell)], ["-l"], cols=40)
    first = [("me", GREEN, False), (" in ", None, False), (" dir ", on_ground(None, "4"), False)]
    assert lines == [first, [("$ ", None, False), ("ls ", WHITE, True), ("-l", CYAN, True)], [("file", None, False)]]
    # the command is written as the terminal of the theme writes one: here the shell of Kali colors the name of a program
    assert window([("ls -l", "", A_DAY, "", shell)], cols=40, theme=KALI)[1] == [
        ("$ ", None, False),
        ("ls", GREEN, False),
        (" ", None, False),
        ("-l", GREEN, False),
    ]
    # a block that brings no prompt of a shell has the one of the theme, and one that is told none is such a block
    assert window([("ls", "", A_DAY, "", None)]) == window([("ls", "")]) == [[("❯ ", GREEN, True), ("ls", WHITE, True)]]
    assert texts(window([("a", "1\n", A_DAY, "", shell), ("b", "2\n")], cols=40)) == ["me in  dir ", "$ a", "1", "", "❯ b", "2"]


def test_what_a_prompt_writes_last_does_not_reach_the_command():
    # a prompt that ends dim, on a red background: a terminal would write the command so, and pyclishot writes the command itself
    assert window([("ls", "", A_DAY, "", drew("\x1b[2;41m$ "))], cols=40) == [[("$ ", on_ground(None, "1", dim=True), False), ("ls", WHITE, True)]]
    assert window([("ls", "", A_DAY, "", drew("\x1b[7;1m>\x1b[8m "))], cols=40)[0][-1] == ("ls", WHITE, True)  # reverse video, then concealed


def test_a_command_is_typed_where_the_cursor_is_and_not_where_the_text_ends():
    assert texts(window([("ls", "", A_DAY, "", drew("日本 $ "))], cols=40)) == ["日本 $ ls"]  # after two wide characters
    assert texts(window([("ls", "", A_DAY, "", drew("status line\r\n"))], cols=40)) == ["status line", "ls"]  # on a line of its own
    assert texts(window([("ls", "", A_DAY, "", drew("\r\n\r\n> "))], cols=40)) == ["", "", "> ls"]  # the lines are drawn as they are given
    assert texts(window([("ls", "", A_DAY, "", drew("one\r\n$ \r\nunder\x1b[2;3H"))], cols=40)) == ["one", "$ ls", "under"]  # a line under the cursor


def test_what_a_prompt_shows_at_the_right_stays_until_the_command_reaches_it():
    shell = drew(CLOCK)

    def typed_as(command):
        return texts(window([(command, "", A_DAY, "", shell)], cols=40))

    assert typed_as("ls") == ["$ ls" + " " * 28 + "12:00:00"]
    assert typed_as("c" * 29) == ["$ " + "c" * 29 + " 12:00:00"]  # one blank is left between the two
    assert typed_as("c" * 30) == ["$ " + "c" * 30]  # the command touches it: a shell takes it away
    assert typed_as("c" * 50) == ["$ " + "c" * 38, "c" * 12]  # and a command that has no room goes on at the next line
    # what is under the line of the command is not moved by it
    frame = drew("╭─ dir \x1b[1;39H─╮\r\n╰─ \x1b[2;39H─╯\x1b[2;4H")
    assert texts(window([("ls", "", A_DAY, "", frame)], cols=40)) == ["╭─ dir" + " " * 32 + "─╮", "╰─ ls" + " " * 33 + "─╯"]
    assert texts(window([("c" * 36, "", A_DAY, "", frame)], cols=40)) == ["╭─ dir" + " " * 32 + "─╮", "╰─ " + "c" * 36]


def test_a_prompt_with_a_part_at_the_right_of_its_screen_keeps_the_windows_as_wide_as_that_screen():
    long = "x" * 60 + "\n"
    # with a prompt that has nothing there, a long line widens the window as it does with the prompt of a theme
    assert texts(window([("cmd", long, A_DAY, "", drew("$ "))], cols=40, widest=80)) == ["$ cmd", "x" * 60]
    assert texts(window([("c" * 50, "", A_DAY, "", drew("$ "))], cols=40, widest=80)) == ["$ " + "c" * 50]
    # the time is at the right of 40 columns: at 60 it would be in the middle of the line. The window stays 40 wide, and the long line is cut
    assert texts(window([("cmd", long, A_DAY, "", drew(CLOCK))], cols=40, widest=80)) == ["$ cmd" + " " * 27 + "12:00:00", "x" * 40, "x" * 20]
    assert texts(window([("c" * 50, "", A_DAY, "", drew(CLOCK))], cols=40, widest=80)) == ["$ " + "c" * 38, "c" * 12]
    # one such prompt fixes the width of every window of the picture, and of the blocks that have another prompt
    two = windows([[("a", "", A_DAY, "", drew(CLOCK))], [("b", long), ("c", long, A_DAY, "", drew("$ "))]], cols=40, widest=80)[1]
    assert texts(two) == ["❯ b", "x" * 40, "x" * 20, "", "$ c", "x" * 40, "x" * 20]
    # a prompt has such a part when it shows something after the cursor on its line, or in one of the last two columns of a line
    assert reaches_the_edge(drew(CLOCK), 40) and not reaches_the_edge(drew("$ "), 40) and not reaches_the_edge(drew("line one\r\n$ "), 40)
    assert reaches_the_edge(drew("$ \x1b[1;32H12:00:00\x1b[1;3H"), 40)  # a shell that leaves the last column free
    assert reaches_the_edge(drew("$ \x1b[1;20H12:00\x1b[1;3H"), 40)  # a part that is put after the cursor, wherever it ends
    assert reaches_the_edge(drew("╭─ dir \x1b[1;39H─╮\r\n╰─ "), 40)  # a line that goes to the right edge, above the one of the cursor
    assert reaches_the_edge(drew("w" * 39 + "\r\n$ "), 40) and not reaches_the_edge(drew("w" * 38 + "\r\n$ "), 40)
    assert reaches_the_edge(drew("$ \x1b[1;39H\x1b[44m \x1b[0m\x1b[1;3H"), 40)  # a blank that has a background is a part too
    assert not reaches_the_edge(drew("status\r\n"), 40)  # a cursor that is under the last line


def test_a_command_too_long_for_the_widest_window_is_cut_after_the_prompt_of_a_shell_as_after_the_one_of_a_theme():
    long = "z" * 60  # 62 columns with its prompt: more than the widest width, which is 50 here
    one, two = windows([[(long, "ok\n", A_DAY, "", drew("$ ", 20))], [("b", "y" * 30 + "\n")]], cols=20, widest=50)
    assert texts(one) == ["$ " + "z" * 28, "z" * 30, "z" * 2, "ok"] and texts(two) == ["❯ b", "y" * 30]
