"""What a character takes: columns on the screen of a terminal, and a glyph of the font that draws the picture."""

import struct
import unicodedata
from functools import cache
from importlib.resources import files

FONTS = ("DejaVuSansMono.ttf", "DejaVuSansMono-Bold.ttf")  # regular, bold
ICON_FONT = "SymbolsNerdFont-Regular.ttf"  # Symbols Nerd Font: the icons of the private use areas, which svg.py names it for
NO_WIDTH = ("Mn", "Me", "Cf")  # accents, joiners, variation selectors: they go with the character before them


def width(char: str) -> int:
    """How many columns a character takes: none if it goes with the one before it, two if it is a wide one.

    The wide ones are the Chinese, Japanese and Korean characters, and most emoji.
    """
    code = ord(char)
    if code < 0x300:
        return 1
    # the vowels and the last consonants of a Korean syllable that is written in parts go with its first consonant
    if unicodedata.category(char) in NO_WIDTH or 0x1160 <= code <= 0x11FF or 0xD7B0 <= code <= 0xD7FF:
        return 0
    return 2 if unicodedata.east_asian_width(char) in "WF" else 1


def columns(text: str) -> int:
    return len(text) if text.isascii() else sum(map(width, text))


def shortened(text: str, room: int) -> str:
    """The text if it takes `room` columns at most, else its start with a mark that tells that the end is missing."""
    if columns(text) <= room:
        return text
    kept, size = "", 1  # the column of the mark
    for char in text:
        size += width(char)
        if size > room:
            break
        kept += char
    return kept.rstrip() + "…"


@cache
def font_characters(bold: bool = False) -> frozenset[int]:
    """The code points that the bundled font has a glyph for, read from the character map of its file."""
    data = (files(__package__) / "fonts" / FONTS[bold]).read_bytes()
    # a TrueType file starts with the list of its tables: (tag, checksum, offset, length)
    tables = {tag: offset for tag, _, offset, _ in struct.iter_unpack(">4sIII", data[12 : 12 + 16 * struct.unpack_from(">H", data, 4)[0]])}
    cmap = tables[b"cmap"]
    for platform, encoding, offset in struct.iter_unpack(">HHI", data[cmap + 4 : cmap + 4 + 8 * struct.unpack_from(">H", data, cmap + 2)[0]]):
        start = cmap + offset
        if (platform, encoding, struct.unpack_from(">H", data, start)[0]) == (3, 10, 12):  # all of Unicode, as (first, last, glyph) groups
            groups = data[start + 16 : start + 16 + 12 * struct.unpack_from(">I", data, start + 12)[0]]
            return frozenset(code for first, last, _ in struct.iter_unpack(">III", groups) for code in range(first, last + 1))
    raise ValueError(f"{FONTS[bold]} has no character map that pyclishot can read")


def pieces(text: str, bold: bool = False) -> list[tuple[str, int, bool]]:
    """Cut a text into (piece, columns, plain) parts for drawing.

    A plain piece is made of characters that the font draws, each one column wide. Any other character is a piece
    of its own, with the accents and joiners that follow it: it is wide, or another font has to draw it, with a
    width that is not known. Drawn apart and put on its column, it does not move the text that comes after it.
    """
    if text.isascii():
        return [(text, len(text), True)] if text else []
    font = font_characters(bold)
    cells: list[str] = []  # each character with the ones that go with it
    for char in text:
        if cells and not width(char):
            cells[-1] += char
        else:
            cells.append(char)
    out: list[tuple[str, int, bool]] = []
    for cell in cells:
        size = width(cell[0])
        plain = size == 1 and all(ord(char) in font for char in cell)
        if plain and out and out[-1][2]:
            out[-1] = (out[-1][0] + cell, out[-1][1] + 1, True)
        else:
            out.append((cell, size, plain))
    return out
