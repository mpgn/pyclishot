"""Replay raw terminal captures on a screen, to get the colored lines a terminal would end up showing."""

import re
from collections.abc import Iterable, Sequence
from datetime import datetime
from itertools import pairwise
from typing import NamedTuple

from .blur import Blur
from .glyphs import columns, width
from .svg import Line
from .theme import (
    ANSI,
    BLUE,
    BRANCH,
    CYAN,
    DARK,
    DIM,
    JOINT,
    NAME,
    NUMBER,
    OPTION,
    PURPLE,
    QUOTED,
    READABLE,
    WHEN,
    Style,
    Theme,
    contrast,
    dimmed,
    grounded,
    on_ground,
)

ROWS = 50  # height of the screen: the one a command is given, and the one a capture is replayed on
TAB_SIZE = 8
MARKS = 32  # the most code points that one cell holds: a character, then the accents and joiners that go with it

# what a capture is made of: escape sequences, control characters and text
TOKEN = re.compile(
    r"\x1b\[(?P<params>[0-?]*)(?P<intermediate>[ -/]*)(?P<final>[@-~])?"  # control sequence: one that is cut short does nothing
    # operating system command, ended by BEL or ST: window title, hyperlink. One that is never ended stops with its line.
    r"|\x1b\](?:[^\x07\x1b]*(?:\x07|\x1b\\)|[^\x07\x1b\n]*)"
    r"|\x1b[PX^_](?:[^\x1b]*\x1b\\|[^\x1b\n]*)"  # other strings: DCS, SOS, PM, APC
    r"|\x1b(?P<short>[ -/]*[0-~]?)"  # short escape sequence, stray ESC
    r"|(?P<control>[\x00-\x1f\x7f-\x9f])"
    r"|(?P<text>[^\x00-\x1f\x7f-\x9f]+)"
)
ALTERNATE_SCREEN = ("47", "1047", "1049")  # the private modes that switch to the screen of full-screen programs
# The character set that programs switch to for drawing boxes: the letters j to x are corners, lines and crossings.
GRAPHICS = str.maketrans("`abcdefghijklmnopqrstuvwxyz{|}~", "◆▒␉␌␍␊°±␤␋┘┐┌└┼⎺⎻─⎼⎽├┤┴┬│≤≥π≠£·")
# a line of a docker pull or push that is not shown on a terminal: the identifier of a layer, then one of its statuses
LAYER = re.compile(
    r"([0-9a-f]{12}): (?:Pulling fs layer|Waiting|Downloading|Verifying Checksum|Download complete|Extracting|Pull complete"
    r"|Already exists|Retrying in |Preparing|Pushing|Pushed|Layer already exists|Mounted from )"
)
PULL_OR_PUSH = re.compile(r"Pulling from |The push refers to ")  # the line that starts one
URL = re.compile(r"https?://\S+")
HANDLE = re.compile(r"(?<!\w)@\w+")  # not the @ of an e-mail address or of user@host
LINKS = ((URL, BLUE), (HANDLE, PURPLE))  # what gets a color in a text that has none
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")  # as a prompt writes them, in any language of the system
ZONE = re.compile(r"[A-Za-z]{3,6}|[+-]\d\d(?:\d\d)?")  # the name of a time zone on a Unix system: CET, UTC, or +03 and +0545 for one that has no name
# what a command is made of, as far as a shell colors it while it is typed
TYPED = re.compile(
    r"""(?P<space>\s+)|(?P<quoted>'[^']*'?|"(?:[^"\\]|\\.)*"?)"""
    r"""|(?P<to>\d*(?:>>|>\||>|<<?)(?:&\d+)?|&>>?)"""  # after it comes the name of a file
    r"""|(?P<next>\|\||&&|\|&?|;|&)"""  # after it comes another command
    r"""|(?P<word>[^\s'"|;&<>]+)"""
)
VARIABLE = re.compile(r"[A-Za-z_]\w*=")  # NAME=value before a command
NUMERIC = re.compile(r"-?\d+(?:\.\d+)?")
BEFORE_A_COMMAND = ("sudo", "doas", "pkexec", "command", "builtin", "exec", "noglob", "nocorrect")  # the name of the program comes after it

# Character, color (None: default foreground), bold; no character: the second half of a wide one. The color of a character that has
# a background of its own, or that is in reverse video, says both: `on_ground` makes it.
Cell = tuple[str, str | None, bool]
BLANK: Cell = (" ", None, False)


class Prompt(NamedTuple):
    """What a shell drew on its screen before a command is typed: the cells of each line, then the row and the column of the cursor, from 0."""

    lines: list[list[Cell | None]]
    row: int
    column: int


# A command, what it showed, when it was run, the git branch on which it was run, and the prompt that a shell drew for it: a block
# that does not tell when was run now, one that tells no branch shows none, and one that has no prompt of a shell has the one of the theme.
Block = tuple[str, str] | tuple[str, str, datetime] | tuple[str, str, datetime, str] | tuple[str, str, datetime, str, Prompt | None]


def number(text: str) -> int:
    """The value of a parameter, 0 when it has none. Past nine digits, a number is as large as any other."""
    return int(text[:9]) if text.isdigit() else 0


def palette_color(kind: str, values: Sequence[str], palette: Sequence[str] = ANSI) -> str | None:
    """The color that follows 38 in a color sequence: `5;N` is one of 256 colors, `2;R;G;B` gives red, green and blue.

    The first 16 colors are the ones of `palette`: by default the names that each theme has a shade of. The others are
    drawn as they are. None if it is not well formed.
    """
    if not all(value.isdigit() for value in values):
        return None
    numbers = [number(value) for value in values]
    if kind == "2" and len(numbers) == 3:
        return "#{:02x}{:02x}{:02x}".format(*(min(n, 255) for n in numbers))
    if kind != "5" or len(numbers) != 1 or numbers[0] > 255:
        return None
    n = numbers[0]
    if n < 16:
        return palette[n]
    if n < 232:  # a 6x6x6 color cube
        return "#{:02x}{:02x}{:02x}".format(*(level and 55 + 40 * level for level in ((n - 16) // 36, (n - 16) // 6 % 6, (n - 16) % 6)))
    return "#" + f"{8 + 10 * (n - 232):02x}" * 3  # 24 grays


def runs(cells: Iterable[Cell | None]) -> Line:
    """Group the cells of a line into (text, color, bold) runs, without the blanks that end the line.

    A blank that has a background of its own, or that is in reverse video, is drawn: it is kept, at the end of the line too.
    A wide character takes two cells. When something was written over one of them, the other one shows a blank.
    """
    out: list[tuple[list[str], str | None, bool]] = []
    half = False  # this cell is the second half of the wide character before it
    for cell, after in pairwise([*cells, None]):
        if half:
            half = False
            continue
        char, color, bold = cell or BLANK
        if not char:
            char = " "
        elif width(char[0]) == 2:
            half = after is None or not after[0]  # an erased cell too: the character is still there
            if not half:
                char = " "
        if out and out[-1][1] == color and out[-1][2] == bold:
            out[-1][0].append(char)
        else:
            out.append(([char], color, bold))
    line = [("".join(chars), color, bold) for chars, color, bold in out]
    while line and not line[-1][0].strip() and not grounded(line[-1][1]):
        line.pop()
    if line and not grounded(line[-1][1]):
        text, color, bold = line[-1]
        line[-1] = (text.rstrip(), color, bold)
    return line


class Screen:
    """The screen of a terminal `cols` columns wide and `rows` lines high, with the lines that scrolled off its top.

    What moves the cursor, erases or colors is obeyed, so a line that a program writes several times shows its last
    state. The rest of what a terminal knows is dropped. `palette` gives the 16 colors that a program asks for by their
    number: by default the names that each theme has a shade of, or 16 colors "#rrggbb" that are drawn as they are.
    """

    def __init__(self, cols: int, rows: int = ROWS, palette: Sequence[str] = ANSI) -> None:
        self.cols, self.rows, self.palette = cols, rows, palette
        self.wrapped = False  # a line had no room for a character, which started the next line: a wider screen would show that line whole
        self.reset()

    def reset(self) -> None:
        self.lines: list[list[Cell | None]] = []  # a cell that was never written, or that was erased, is None
        self.top = 0  # index of the first line still on screen: the cursor cannot go above it
        self.x = self.y = 0  # the cursor; x == cols when the line is full: the next character starts a new line
        self.last = ""  # the character written just before, for the sequence that repeats it
        self.color: str | None = None
        # Which of the 16 colors the text has, if it has one of them. A text on a background has the color itself, and not its
        # name: the names are shades that are read on the window, and two of the 16 have the same one.
        self.number: int | None = None
        self.ground: str | None = None  # the background of the text: the number of one of the 16 colors, or "#rrggbb"
        self.reverse = False  # reverse video: the text has the color of its background, and the background the one of the text
        self.bold = self.dim = False
        self.concealed = False  # what is written takes its place and is not shown: a password that a program echoes
        self.saved = (0, 0, *self.look())
        self.main: tuple | None = None  # the main screen, while the alternate one is shown
        self.kept: tuple | None = None  # the cursor of the main screen, for the mode that puts it back
        self.region = (0, self.rows - 1)  # the first and the last of the rows that scroll: a program can keep the others still
        self.wrap = True  # a character that has no room left on its line starts the next one
        self.graphics = [False, False]  # for each of the two character sets that a program can choose: it draws boxes
        self.shifted = 0  # the character set in use
        self.home = False  # the cursor was just sent to the top left corner: erasing from there clears the screen

    def shown(self) -> list[Line]:
        """The lines above the screen and on it, without the blank ones at the end."""
        lines = [runs(line) for line in self.lines]
        while lines and not lines[-1]:
            lines.pop()
        return lines

    def feed(self, raw: str) -> None:
        """Write a capture to the screen."""
        for token in TOKEN.finditer(raw):
            home, self.home = self.home, False
            if token["text"]:
                self.write(token["text"])
                continue
            if token["control"]:
                self.control(token["control"])
            elif token["final"]:
                self.sequence(token["params"], token["intermediate"], token["final"], home)
            elif token["short"]:
                self.escape(token["short"])
            self.last = ""

    def line(self) -> list[Cell | None]:
        """The line of the cursor."""
        while len(self.lines) <= self.y:
            self.lines.append([])
        return self.lines[self.y]

    def column(self) -> int:
        """The column of the cursor: the last one when the line is full."""
        return min(self.x, self.cols - 1)

    def row(self, y: int) -> None:
        """Move to another line, without leaving the screen."""
        self.y = min(max(y, self.top), self.top + self.rows - 1)

    def move(self, n: int) -> None:
        """Move n lines down, or up when n is negative, and scroll nothing.

        The cursor stops at the edge of the rows that scroll when it starts among them, and at the edge of the screen if not.
        """
        first, last = self.region
        row = self.y - self.top
        if n < 0:
            row = max(row + n, first if row >= first else 0)
        else:
            row = min(row + n, last if row <= last else self.rows - 1)
        self.y = self.top + row

    def down(self) -> None:
        """Move to the next line: from the last of the rows that scroll, they scroll."""
        row = self.y - self.top
        if row == self.region[1]:
            self.scroll_up(1)
        elif row < self.rows - 1:
            self.y += 1

    def pad(self, y: int) -> None:
        """Make sure that the lines exist up to line y."""
        while len(self.lines) <= y:
            self.lines.append([])

    def scroll_up(self, n: int) -> None:
        """The rows that scroll go up by n lines, and the cursor stays on its row.

        The lines that leave the screen by its top stay in the picture. When the first rows do not scroll, the lines
        that reach them are lost.
        """
        first, last = self.region
        n = min(n, last - first + 1)
        end = self.top + last + 1
        self.pad(end - 1)
        if first == 0:
            self.lines[end:end] = [[] for _ in range(n)]
            self.top += n
            self.y += n
        else:
            del self.lines[self.top + first : self.top + first + n]
            self.lines[end - n : end - n] = [[] for _ in range(n)]

    def scroll_down(self, n: int) -> None:
        """The rows that scroll go down by n lines: the ones that reach the end of these rows are lost."""
        first, last = self.region
        self.shift_lines(self.top + first, min(n, last - first + 1), last)

    def shift_lines(self, y: int, n: int, last: int) -> None:
        """Put n empty lines at line y: the lines from there to the row `last` go down, and n of them are lost.

        With a negative n, the lines come up instead: the first ones are lost, and empty ones come at the end.
        """
        end = self.top + last + 1
        self.pad(end - 1)
        if n > 0:
            del self.lines[end - n : end]
            self.lines[y:y] = [[] for _ in range(n)]
        else:
            del self.lines[y : y - n]
            self.lines[end + n : end + n] = [[] for _ in range(-n)]

    def look(self) -> tuple:
        """How a text is written now: what a program saves with the cursor, and gets back with it."""
        return (self.color, self.bold, self.dim, self.number, self.ground, self.reverse)

    def write(self, text: str) -> None:
        color, bold = dimmed(self.color) if self.dim else self.color, self.bold
        if self.ground is not None or self.reverse:
            color = on_ground(self.color if self.number is None else str(self.number), self.ground, self.reverse, self.dim)
        if self.concealed:
            text = " " * columns(text)
        elif self.graphics[self.shifted]:
            text = text.translate(GRAPHICS)
        for char in text:
            size = width(char)
            if not size:  # it goes with the character before it
                line = self.line()
                x = self.x - 1 if 0 < self.x <= len(line) else -1
                if x > 0 and line[x] and not line[x][0]:  # the second half of a wide character
                    x -= 1
                if x >= 0 and (before := line[x]) and len(before[0]) < MARKS:
                    line[x] = (before[0] + char, before[1], before[2])
                continue
            if self.x + size > self.cols:  # no room left on the line
                if self.wrap:
                    self.wrapped = True
                    self.x = 0
                    self.down()
                elif size == 1:
                    self.x = self.cols - 1  # it takes the place of the last character
                else:
                    continue
            line = self.line()
            line.extend([None] * (self.x - len(line)))  # the cells that a cursor move went over
            line[self.x : self.x + size] = [(char, color, bold), ("", color, bold)][:size]
            self.x = self.x + size if self.wrap else min(self.x + size, self.cols - 1)
            self.last = char

    def control(self, char: str) -> None:
        if char == "\n":  # also back to the first column: the terminal driver adds this for a program, and a saved output expects it
            self.x = 0
            self.down()
        elif char in "\v\f":
            self.down()
        elif char == "\r":
            self.x = 0
        elif char == "\b":
            self.x = max(0, self.x - 1)
        elif char == "\t" and self.x < self.cols:
            self.x = min(self.cols - 1, self.x - self.x % TAB_SIZE + TAB_SIZE)
        elif char in "\x0e\x0f":  # the other character set, and back to the first one
            self.shifted = int(char == "\x0e")

    def escape(self, code: str) -> None:
        if code == "7":
            self.save()
        elif code == "8":
            self.restore()
        elif code == "D":
            self.down()
        elif code == "E":
            self.control("\n")
        elif code == "M":  # one line up: from the first of the rows that scroll, they scroll the other way
            if self.y - self.top == self.region[0]:
                self.scroll_down(1)
            elif self.y > self.top:
                self.y -= 1
        elif code == "c":
            self.reset()
        elif len(code) == 2 and code[0] in "()":  # what one of the two character sets is: "0" is the one that draws boxes
            self.graphics[code[0] == ")"] = code[1] == "0"

    def sequence(self, params: str, intermediate: str, final: str, home: bool = False) -> None:
        """Obey a control sequence. `home` tells that the cursor was sent to the top left corner just before it."""
        self.home = home  # kept by what neither writes nor moves the cursor
        if params[:1] == "?" and final in "hl" and not intermediate:
            for mode in params[1:].split(";"):
                if mode in ALTERNATE_SCREEN:
                    self.alternate(final == "h", mode == "1049")
                elif mode == "7":
                    self.wrap = final == "h"
            return
        if intermediate or params[:1] in ("?", "<", "=", ">"):
            return
        if final == "m":
            self.style(params)
            return
        self.home = False
        numbers = [number(p) for p in params.split(";")]
        mode = numbers[0]
        n = min(max(mode, 1), max(self.cols, self.rows))  # how many columns or lines: at least one, and no more than the screen has
        match final:
            case "A":
                self.x = self.column()
                self.move(-n)
            case "B" | "e":
                self.x = self.column()
                self.move(n)
            case "C" | "a":
                self.x = min(self.cols - 1, self.x + n)
            case "D":
                self.x = max(0, self.x - n)
            case "E":
                self.x = 0
                self.move(n)
            case "F":
                self.x = 0
                self.move(-n)
            case "G" | "`":
                self.x = min(self.cols, n) - 1
            case "d":
                self.row(self.top + n - 1)
            case "H" | "f":
                self.x = min(self.cols, max(numbers[1:2] + [1])) - 1
                self.row(self.top + n - 1)
                self.home = (self.x, self.y) == (0, self.top)
            case "J":
                self.erase_screen(mode, home)
            case "K":
                self.erase_line(mode)
            case "@":  # make room for characters
                line = self.line()
                if self.x < len(line):
                    line[self.x : self.x] = [None] * n
                    del line[self.cols :]
            case "P":  # delete characters: the end of the line comes closer
                del self.line()[self.x : self.x + n]
            case "b":  # write the last character again, up to the end of the line
                self.write(self.last * min(n, self.cols - self.x))
            case "X":  # erase characters
                line = self.line()
                line[self.x : self.x + n] = [None] * len(line[self.x : self.x + n])
            case "L" | "M":  # insert lines, delete lines: among the rows that scroll, the other rows are left alone
                first, last = self.region
                row = self.y - self.top
                end = last if first <= row <= last else self.rows - 1
                n = min(n, end - row + 1)
                self.shift_lines(self.y, n if final == "L" else -n, end)
            case "S":
                self.scroll_up(n)
            case "T" if len(numbers) == 1:
                self.scroll_down(n)
            case "r":  # the rows that scroll, from the first one to the last one: all of them when none is given
                first = min(mode or 1, self.rows) - 1
                last = min(sum(numbers[1:2]) or self.rows, self.rows) - 1
                if first < last:
                    self.region = (first, last)
                    self.x, self.y = 0, self.top
            case "s":
                self.save()
            case "u":
                self.restore()

    def erase_line(self, mode: int) -> None:
        line = self.line()
        if mode == 0:  # from the cursor
            del line[self.x :]
        elif mode == 1:  # up to the cursor
            line[: self.x + 1] = [None] * len(line[: self.x + 1])
        elif mode == 2:
            line.clear()

    def erase_screen(self, mode: int, home: bool = False) -> None:
        if mode == 0 and not home:  # from the cursor
            self.erase_line(0)
            del self.lines[self.y + 1 :]
        elif mode == 1:  # up to the cursor
            for line in self.lines[self.top : self.y]:
                line.clear()
            self.erase_line(1)
        elif mode in (0, 2):  # all of it; the lines above it go too: a picture has no scrollback to hide them in
            self.lines, self.top, self.y = [], 0, self.y - self.top
        elif mode == 3:  # the lines above it
            del self.lines[: self.top]
            self.top, self.y = 0, self.y - self.top

    def save(self) -> None:
        self.saved = (self.column(), self.y - self.top, *self.look())

    def restore(self) -> None:
        self.x, row, self.color, self.bold, self.dim, self.number, self.ground, self.reverse = self.saved
        self.y = self.top + row

    def alternate(self, on: bool, with_cursor: bool) -> None:
        """Full-screen programs draw on a second screen, and give the first one back when they quit.

        The cursor stays where it is on the screen, unless the mode is the one that also puts it back, with its colors:
        a program that leaves twice has it put back twice.
        """
        row = self.y - self.top
        if on and self.main is None:
            if with_cursor:
                self.kept = (self.x, row, *self.look())
            self.main = (self.lines, self.top)
            self.lines, self.top, self.y = [], 0, row
        elif not on:
            if self.main is not None:
                self.lines, self.top = self.main
                self.main = None
            if with_cursor and self.kept:
                self.x, row, self.color, self.bold, self.dim, self.number, self.ground, self.reverse = self.kept
            self.y = self.top + row

    def style(self, params: str) -> None:
        """The color of a text and the one of its background, bold, dim and concealed text, reverse video.

        Italic, underline and strike are read and not drawn.
        """
        codes = params.split(";")
        i = 0
        while i < len(codes):
            code, _, inner = codes[i].partition(":")
            i += 1
            n = number(code)
            if n == 0:
                self.color, self.bold, self.dim, self.concealed = None, False, False, False
                self.number, self.ground, self.reverse = None, None, False
            elif n in (7, 27):
                self.reverse = n == 7
            elif 40 <= n <= 47 or 100 <= n <= 107:  # the 16 are kept apart: on a background, a bright color is not the plain one
                self.ground = str(n - 40 if n < 100 else n - 92)
            elif n == 49:
                self.ground = None
            elif n in (8, 28):
                self.concealed = n == 8
            elif n == 1:
                self.bold = True
            elif n == 2:
                self.dim = True
            elif n == 22:
                self.bold = self.dim = False
            elif 30 <= n <= 37 or 90 <= n <= 97:
                self.number = n - 30 if n < 90 else n - 82
                self.color = self.palette[self.number]
            elif n == 39:
                self.color = self.number = None
            elif n in (38, 48, 58):  # a color of the text, of the background or of the underline, with the values that say which
                if inner:  # 38:5:N, 38:2:R:G:B or 38:2:colorspace:R:G:B
                    kind, *values = inner.split(":")
                    values = values[-3:] if kind == "2" else values
                else:  # 38;5;N or 38;2;R;G;B
                    kind = codes[i].lstrip("0") if i < len(codes) else ""
                    size = {"5": 1, "2": 3}.get(kind, 0)
                    values = codes[i + 1 : i + 1 + size]
                    i += 1 + size
                color = palette_color(kind, values, self.palette)
                one_of_16 = number(values[0]) if color and kind == "5" and number(values[0]) < 16 else None
                if n == 38 and color:
                    self.color, self.number = color, one_of_16
                elif n == 48 and color:
                    self.ground = color if one_of_16 is None else str(one_of_16)


def collapse_layers(lines: list[Line]) -> list[Line]:
    """Keep one line per layer of a docker pull or push, with its last status, as a terminal shows it."""
    out: list[Line] = []
    place: dict[str, int] = {}  # where the line of each layer of the pull or push under way is
    for line in lines:
        text = "".join(text for text, _, _ in line)
        if PULL_OR_PUSH.search(text):
            place = {}
        layer = LAYER.match(text)
        if layer and layer[1] in place:
            out[place[layer[1]]] = line
        else:
            if layer:
                place[layer[1]] = len(out)
            out.append(line)
    return out


def recolor(segs: Line, rules: Iterable[tuple[re.Pattern[str], str]]) -> Line:
    """Color the matches of each (regex, color) rule, inside uncolored runs only: a run that has a background of its own is not one."""
    for rx, color in rules:
        new: Line = []
        for t, c, b in segs:
            if c is not None:
                new.append((t, c, b))
                continue
            last = 0
            for m in rx.finditer(t):
                new += [(t[last : m.start()], None, b), (m.group(), color, b)]
                last = m.end()
            new.append((t[last:], None, b))
        segs = [s for s in new if s[0]]
    return segs


def output_lines(
    raw: str, cols: int, widest: int | None = None, palette: Sequence[str] = ANSI, links: Sequence[tuple[re.Pattern[str], str]] = LINKS
) -> list[Line]:
    """The lines that a terminal `cols` columns wide shows once the captured output `raw` is written to it.

    With `widest`, a line that is too long for this terminal is not cut in two: the lines are then the ones that a terminal
    `widest` columns wide shows. An output that fits in `cols` columns is shown as the terminal of the command shows it.
    `palette` gives the 16 colors of that terminal, as a screen takes them. `links` gives what is colored in a text that has
    no color of its own, and in which color: the URLs and the handles, unless another list is given.
    """
    screen = Screen(cols, palette=palette)
    screen.feed(raw)
    if widest is not None and widest > cols and screen.wrapped:
        screen = Screen(widest, palette=palette)
        screen.feed(raw)
    lines = []
    for line in collapse_layers(screen.shown()):
        if is_cut_mark(line):  # where a saved output was cut by hand
            line = [("".join(text for text, _, _ in line), DIM, False)]
        lines.append(recolor(line, links))
    return lines


def typed(command: str) -> list[tuple[str, str | None]]:
    """The parts of a command, each with what it is for a shell that colors a command while it is typed (None: a text like any other).

    A shell knows more than this: which programs exist, which words are files. Here the first word of each command is
    taken for the name of a program, as it is in a command that works.
    """
    parts: list[tuple[str, str | None]] = []
    name = True  # the next word is the name of a program
    glued = False  # the part before this one was a word or a text in quotes: this one goes on with the same word
    for match in TYPED.finditer(command):
        text, kind = match.group(), None
        if match.lastgroup == "quoted":
            kind, name = QUOTED, name and glued  # FOO="a b" does not take the place of the name
        elif match.lastgroup == "next":
            kind, name = JOINT, True
        elif match.lastgroup == "to":
            kind = JOINT
        elif match.lastgroup == "word" and not glued:
            if NUMERIC.fullmatch(text):
                kind, name = NUMBER, False
            elif text.startswith("-") and text != "-":
                kind = OPTION  # after sudo, the options are the ones of sudo: the name still comes
            elif name and not VARIABLE.match(text):
                kind, name = NAME, text in BEFORE_A_COMMAND
        glued = match.lastgroup in ("quoted", "word")
        parts.append((text, kind))
    return parts


def dated(when: datetime) -> str:
    """The date and the time of `when` as the prompt of a shell writes them, with the name of the time zone: Dec 10, 2026 - 09:26:28 (CET).

    A time that has no zone is one of this machine. Windows has long names only for its time zones: there the zone is written as
    its distance from UTC, +01, as a Unix system writes a zone that has no name.
    """
    if when.utcoffset() is None:
        when = when.astimezone()
    zone = when.tzname() or ""
    if not ZONE.fullmatch(zone):
        minutes = round(when.utcoffset().total_seconds() / 60)
        zone = "{}{:02d}{}".format("-" if minutes < 0 else "+", abs(minutes) // 60, f"{abs(minutes) % 60:02d}" if minutes % 60 else "")
    return f"{MONTHS[when.month - 1]} {when.day:02d}, {when.year} - {when.hour:02d}:{when.minute:02d}:{when.second:02d} ({zone})"


def stamped(line: Iterable[tuple[str, str | None, bool]], when: datetime | None) -> Line:
    """A line of a prompt, with the date and the time of `when` where the prompt writes them: the ones of now when `when` is None."""
    return [(dated(when or datetime.now().astimezone()) if text == WHEN else text, color, bold) for text, color, bold in line]


def prompt_of(style: Style, when: datetime | None = None, branch: str = "") -> list[Line]:
    """The lines of the prompt of `style`: a prompt that writes the date and the time writes the ones of `when`, or the ones of now.

    With `branch`, the name of a git branch, the prompt shows it where the shell of `style` shows the branch of a folder.
    Without one it shows nothing of it, as that shell does in a folder that git does not follow.
    """
    lines = [stamped(line, when) for line in style.prompt]  # before the branch is written: its name is not read as a part of the prompt
    if branch:
        parts, (row, part, cut) = style.branch
        around, color, bold = lines[row][part]  # the part of the prompt in which the branch comes: its text is written around the branch
        named = [(branch if text == BRANCH else text, *look) for text, *look in parts]
        lines[row][part : part + 1] = [piece for piece in ((around[:cut], color, bold), *named, (around[cut:], color, bold)) if piece[0]]
    return lines


def written(command: str, highlights: Sequence[str] = (), style: Style = DARK.style) -> Line:
    """A command as the terminal of `style` shows it while it is typed, with each of the texts to highlight in cyan."""
    pieces = [(command, False)]  # the command cut where a highlight starts and where it ends
    for highlight in filter(None, highlights):
        pieces = [(x, hit or x == highlight) for text, hit in pieces for x in re.split(f"({re.escape(highlight)})", text) if x]
    marked = [hit for text, hit in pieces for _ in text]
    colors = dict(style.typed)
    parts: Line = []
    at = 0
    for text, kind in typed(command):
        written = colors.get(kind)
        if written is None and kind == NUMBER and text.startswith("-"):
            written = colors.get(OPTION)  # for a shell that has no color for numbers, -8 is an option
        color, bold = written or style.plain
        for char in text:
            look = (CYAN if marked[at] else color, bold)
            if parts and parts[-1][1:] == look:
                parts[-1] = (parts[-1][0] + char, *look)
            else:
                parts.append((char, *look))
            at += 1
    return parts


def prompt_line(command: str, highlights: Sequence[str] = (), style: Style = DARK.style, when: datetime | None = None, branch: str = "") -> Line:
    """The last line of the prompt of `style`, then the command as that terminal shows it, with each of the texts to highlight in cyan.

    A prompt that writes the date and the time writes the ones of `when`, at which the command was run. With `branch`, the prompt
    shows this git branch: `prompt_of` tells where.
    """
    return [*prompt_of(style, when, branch)[-1], *written(command, highlights, style)]


def prompt_rows(command: str, highlights: Sequence[str], cols: int, style: Style, when: datetime | None = None, branch: str = "") -> tuple[list[Line], bool]:
    """The lines of the prompt of `style` as a terminal `cols` columns wide shows them, and whether one of them had no room there.

    A command that has no room goes on at the start of the next line. `when` and `branch` are what `prompt_line` takes.
    """
    lines: list[Line] = []
    cut = False
    for line in (*prompt_of(style, when, branch)[:-1], prompt_line(command, highlights, style, when, branch)):
        screen = Screen(cols)
        for text, color, bold in line:
            screen.color, screen.bold = color, bold
            screen.write(text)
        lines += screen.shown()
        cut = cut or screen.wrapped
    return lines, cut


def shows(cell: Cell | None) -> bool:
    """Whether a cell shows something: a character, or a background of its own."""
    return cell is not None and (bool(cell[0].strip()) or grounded(cell[1]))


def reaches_the_edge(prompt: Prompt, cols: int) -> bool:
    """Whether a prompt that a shell drew on a screen `cols` columns wide has a part that the shell put at the right of that screen.

    Such a part is where it is because the screen ends there: a date at the right end of the line, a line that goes from one edge
    to the other. A shell leaves the last column free for it, or does not. What the line of the cursor shows after the cursor
    was put there too: a shell writes what is at the left of a command, then the cursor.
    """
    after = prompt.lines[prompt.row][prompt.column :] if prompt.row < len(prompt.lines) else []
    return any(shows(cell) for cell in after) or any(any(shows(cell) for cell in line[cols - 2 :]) for line in prompt.lines)


def shell_rows(prompt: Prompt, command: str, highlights: Sequence[str], cols: int, style: Style) -> tuple[list[Line], bool]:
    """The lines of a prompt that a shell drew, with the command typed at its cursor, on a screen `cols` columns wide.

    The second value tells whether the command had no room on its line: it goes on at the start of the next one, as in a
    terminal. What the prompt shows at the right of the cursor stays there, unless the command reaches it: a shell then takes it
    away. The command is written as the terminal of `style` shows one, whatever the prompt wrote last: its colors end with it.
    """
    screen = Screen(cols)
    screen.lines = [list(line) for line in prompt.lines]
    screen.y, screen.x = prompt.row, prompt.column
    line = screen.line()
    at_the_right = next((column for column in range(screen.x, len(line)) if shows(line[column])), None)
    if at_the_right is not None and screen.x + columns(command) >= at_the_right:
        del line[screen.x :]
    for text, color, bold in written(command, highlights, style):
        screen.color, screen.bold = color, bold
        screen.write(text)
    return screen.shown(), screen.wrapped


def prompt_lines(command: str, highlights: Sequence[str] = (), cols: int = 120, style: Style = DARK.style) -> list[Line]:
    """The lines of the prompt of `style` as a terminal `cols` columns wide shows them: a long command goes on at the start of the next line."""
    return prompt_rows(command, highlights, cols, style)[0]


def is_cut_mark(line: Line) -> bool:
    return "".join(text for text, _, _ in line).strip() == "…"


def ends_only(lines: list[Line], head: int | None, tail: int | None) -> list[Line]:
    """The first `head` lines and the last `tail` lines, with a mark where lines are missing between them.

    None stands for no line of that end, and all the lines are kept when none is given, or when the two ends meet.
    """
    if (head is None and tail is None) or len(lines) <= (head or 0) + (tail or 0):
        return lines
    first, last = lines[: head or 0], lines[len(lines) - (tail or 0) :]
    while first and not first[-1]:  # no blank line next to the mark
        first.pop()
    while last and not last[0]:
        del last[0]
    if (first and is_cut_mark(first[-1])) or (last and is_cut_mark(last[0])):  # the output was already cut here
        return first + last
    return [*first, [("…", DIM, False)], *last]


def window(
    blocks: Iterable[Block],
    highlights: Sequence[str] = (),
    cols: int = 120,
    head: int | None = None,
    tail: int | None = None,
    widest: int | None = None,
    theme: Theme = DARK,
) -> list[Line]:
    """All the lines of the window: for each (command, raw output) block the prompt with the command, then the output.

    A block may tell, as a third value, when its command was run: a prompt that writes the date and the time writes these ones,
    and the ones of now for a block that does not tell. A fourth value is the name of the git branch on which the command was
    run: the prompt of this block shows it, and a block that has none shows no branch. A fifth value is the prompt that a shell
    drew for this command, on a screen `cols` columns wide: it is drawn in place of the one of the theme, with the command
    typed at its cursor, and `windows` tells what it changes to the width of the windows.

    With `head` or `tail`, only that many lines of the start or of the end of each output are shown. The terminal is `cols`
    columns wide, and a longer line goes on at the start of the next one. With `widest`, such a line is kept whole instead,
    up to that many columns: this goes for a command, and for the output that has the line. A command that is too long
    even for `widest` columns cannot be kept whole, so it does not widen the window: it goes on at the next line where the
    longest of the other lines ends, and after `cols` columns when they are all shorter. The prompt is the one of the
    terminal that `theme` looks like, and a command has the colors that this terminal gives it while it is typed.
    When `theme` has the 16 colors of a terminal, a text that a program writes in one of them keeps that very color.
    """
    return windows([blocks], highlights, cols, head, tail, widest, theme)[0]


def windows(
    groups: Iterable[Iterable[Block]],
    highlights: Sequence[str] = (),
    cols: int = 120,
    head: int | None = None,
    tail: int | None = None,
    widest: int | None = None,
    theme: Theme = DARK,
    blur: Blur | None = None,
) -> list[list[Line]]:
    """The lines of each window of a picture: `groups` gives the blocks of each one, and the rest is what `window` takes.

    The windows of a picture have the same width. So a command that is too long for `widest` columns goes on at the next
    line where the longest of the other lines of all the windows ends, not only of its own window.

    When `theme` has the colors of a terminal, a URL keeps the color of the text where the blue of that terminal is hard to read
    on its window, and a handle where its purple is: the terminal does not color them, so it shows them in a color that can be read.

    A block may bring the prompt that a shell drew for it. When one of these prompts has a part at the right of its screen, the
    windows are `cols` columns wide and `widest` is not obeyed: wider, that part would be in the middle of a line.

    The texts of `blur` are hidden in the prompts, the commands and the outputs: the lines are cut where they are without it.
    """
    blur = blur or Blur()
    groups = [[(*block, *(None, "", None)[len(block) - 2 :]) for block in blocks] for blocks in groups]  # with what a block does not tell
    if any(shell and reaches_the_edge(shell, cols) for blocks in groups for *_, shell in blocks):
        widest = None
    room = max(cols, widest or 0)  # the columns that a command may take to stay on one line
    palette = theme.palette or ANSI
    # the blue and the purple of each theme can be read on its window: the ones of a terminal are what they are
    links = [link for link in LINKS if contrast(theme.shade(link[1]), theme.window) >= READABLE]
    now = datetime.now().astimezone()  # one time for all the blocks that do not tell when their command was run

    def rows(width: int, command: str, when: datetime | None, branch: str, shell: Prompt | None) -> tuple[list[Line], bool]:
        """The lines of the prompt of a block with its command, on a screen that wide, and whether the command had no room on its line."""
        if shell:
            lines, cut = shell_rows(shell, command, highlights, width, theme.style)
        else:
            lines, cut = prompt_rows(command, highlights, width, theme.style, when or now, branch)
        # each line of a command written on one line goes on at the next, one that ends before the edge too: it was cut in its blanks
        return blur.lines(lines, cols if "\n" in command else 0, command), cut

    def output(command: str, raw: str) -> list[Line]:
        """The lines of what a command printed that are drawn. A text is hidden before lines are left out: the cut may be in the middle of it."""
        lines = output_lines(raw, cols, widest, palette, links)
        # one line above `cols` columns tells that the screen was `widest` columns wide: a line that ends before that is whole
        wide = widest is not None and any(sum(columns(text) for text, _, _ in line) > cols for line in lines)
        return ends_only(blur.lines(lines, widest if wide and widest else cols, command), head, tail)

    drawn = [[((command, *about), *rows(room, command, *about), output(command, raw)) for command, raw, *about in blocks] for blocks in groups]
    # the width of the windows without the commands that have no room: these are then cut at that width, not at the widest one
    whole = [line for group in drawn for _, prompt, cut, shown in group for line in ([] if cut else prompt) + shown]
    needed = max([cols, *(sum(columns(text) for text, _, _ in line) for line in whole)])
    pictured: list[list[Line]] = []
    for group in drawn:
        lines: list[Line] = []
        for (command, *about), prompt, cut, shown in group:
            if lines:
                lines.append([])
            lines += rows(needed, command, *about)[0] if cut and needed < room else prompt
            lines += shown
        pictured.append(lines)
    return pictured
