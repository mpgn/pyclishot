"""The texts that a picture hides: where its lines and its titles write them."""

from collections.abc import Callable, Iterable, Sequence
from itertools import islice
from unicodedata import normalize

from .glyphs import columns, width
from .svg import HIDDEN, UNDRAWABLE, Line
from .theme import grounded

FULL = "\r"  # what joins a line with the next one when the first may have been cut at the width of the terminal: no line holds that character
# The characters that no picture shows, and that a text may have in the middle of a word: a joiner, a zero width space, a control character.
# A text is looked for without them: it reads the same.
UNSHOWN = frozenset(
    chr(code)
    for first, last in (
        *((0x00, 0x08), (0x0B, 0x1F), (0x7F, 0x9F), (0xAD, 0xAD), (0x061C, 0x061C), (0x200B, 0x200F), (0x2028, 0x202E), (0x2060, 0x206F)),
        *((0xD800, 0xDFFF), (0xFE00, 0xFE0F), (0xFEFF, 0xFEFF), (0xFFFE, 0xFFFF)),
    )
    for code in range(first, last + 1)
)


def words(text: str) -> list[str]:
    """The words of a text, without the characters that no picture shows."""
    return "".join(char for char in text if char not in UNSHOWN).split()


def covered(char: str, sign: str) -> str:
    """What is drawn in the place of a hidden character: as many signs as it takes columns, and none for one that is not drawn at all."""
    return "" if ord(char) in UNDRAWABLE else sign * width(char)


class Blur:
    """The texts to hide in a picture. `unseen` holds the number of each one of `texts` that was found nowhere yet: the first one is 1.

    A text is looked for in what the terminal shows, once the cursor has moved and the colors are set: it is found in a prompt, in a
    command and in an output alike. It is taken out of the lines there, before one of them is left out of the picture or drawn, so
    that nothing of it is in the SVG.

    `found` gives more texts, that nobody named: they have no number. `places` tells where a text holds more to hide, from one character
    to another, once it is given a command and that text, which is the command or what it prints: what is too short to be looked for
    everywhere, a password of one letter for example, is hidden where it is written as one.
    """

    def __init__(self, texts: Sequence[str] = (), found: Iterable[str] = (), places: Callable[[str, str], Iterable[tuple[int, int]]] | None = None) -> None:
        self.places = places
        self.unseen = set(range(1, len(texts) + 1))
        self.wanted: list[tuple[int, list[str]]] = []  # a number, and what is looked for, word by word
        for number, text in enumerate([*texts, *found], 1):
            # a letter with an accent is one character or two, the letter then its accent: a keyboard gives the one, a file name of macOS has the two
            for form in dict.fromkeys((text, normalize("NFC", text), normalize("NFD", text))):
                if words(form):
                    self.wanted.append((number, words(form)))

    def marks(self, text: str, command: str) -> list[bool]:
        """For each character of a text, whether it is hidden. An accent goes with its letter.

        A text that the terminal cut at its width is found on its two lines. Between two words, the blanks and the ends of line may be
        others: a program that cuts its lines at a blank wrote the same text. A copy may start inside the one before it: "la la" is
        written twice in "la la la". `command` is the one that the text shows, or that printed it.

        `places` reads such a line in three ways: a line that fills the terminal may go on in the middle of a word, or after a blank, or be
        whole. An address at its end is no more one when the word that starts the next line is read with it.
        """
        marks = [False] * len(text)
        where = [at for at, char in enumerate(text) if char not in UNSHOWN]  # where each character of `read` is in the text
        read = "".join(text[at] for at in where)
        for number, (head, *others) in self.wanted:
            start = read.find(head)
            while start >= 0:
                end = start + len(head)
                for word in others:
                    at = end
                    while read[at : at + 1].isspace():
                        at += 1
                    # a blank is between the two words, or the end of a line that was cut at its last column
                    if not read.startswith(word, at) or where[at] == where[end - 1] + 1:
                        break
                    end = at + len(word)
                else:
                    first, last = where[start], where[end - 1] + 1
                    marks[first:last] = [True] * (last - first)
                    self.unseen.discard(number)
                start = read.find(head, start + 1)
        joints = ("", " ", "\n") if FULL in text else ("",)
        for joint in joints if self.places else ():
            where = [at for at, char in enumerate(text) if char not in UNSHOWN or (joint and char == FULL)]
            for start, end in self.places(command, "".join(joint if text[at] == FULL else text[at] for at in where)):
                first, last = where[start], where[end - 1] + 1
                marks[first:last] = [True] * (last - first)
        for at in range(1, len(text)):
            marks[at] = marks[at] or (marks[at - 1] and not width(text[at]))
        return marks

    def lines(self, lines: list[Line], cols: int, command: str = "") -> list[Line]:
        """The lines that a terminal `cols` columns wide or wider shows, with HIDDEN in each column of a text to hide. `command` is what `marks` takes.

        Each line keeps its width. A hidden text has the color of a plain one, or the color that it had where that color gives it a
        background: a number, a handle or a sign of the shell has a color of its own, which would tell where a password has an @.
        """
        if not self.wanted and not self.places:
            return lines
        rows = ["".join(text for text, _, _ in line) for line in lines]
        # a line that was cut before a wide character has one column left
        marks = iter(self.marks("".join(row + (FULL if columns(row) >= cols - 1 else "\n") for row in rows), command))
        out: list[Line] = []
        for line, row in zip(lines, rows, strict=True):
            hide = list(islice(marks, len(row) + 1))  # with the character that joins the line with the next one
            if not any(hide):
                out.append(line)
                continue
            kept: Line = []
            cells = ((char, color, bold) for text, color, bold in line for char in text)
            for (char, color, bold), gone in zip(cells, hide, strict=False):
                if gone:
                    char, color, bold = covered(char, HIDDEN), color if grounded(color) else None, False
                if kept and kept[-1][1:] == (color, bold):
                    kept[-1] = (kept[-1][0] + char, color, bold)
                else:
                    kept.append((char, color, bold))
            out.append(kept)
        return out

    def title(self, text: str) -> str:
        """A text of the title bar, with a dot in each column of what it has to hide."""
        return "".join(covered(char, "•") if hide else char for char, hide in zip(text, self.marks(text, text), strict=True))
