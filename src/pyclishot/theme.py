"""Colors and geometry of the rendered terminal window."""

import colorsys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

# The colors that a text can have. A screen keeps their names, and each theme has its own shade of them.
# MUTED is the color of what the title bar writes. It is a little grayer than the text, so that the title does not draw the eye
# before the output does, and no more than that: a title must be easy to read in a picture that is shown small.
FG, WHITE, MUTED, DIM = "fg", "white", "muted", "dim"  # WHITE is the strongest one: nearly black in the light theme
GREEN, BLUE, PURPLE, YELLOW, RED, CYAN = "green", "blue", "purple", "yellow", "red", "cyan"

# ANSI colors 0-15 -> theme colors (bright variants share the hue, bright white is WHITE)
ANSI = [DIM, RED, GREEN, YELLOW, BLUE, PURPLE, CYAN, FG, DIM, RED, GREEN, YELLOW, BLUE, PURPLE, CYAN, WHITE]

BUTTONS = ("#f85149", "#e3b341", "#56d364")  # the three dots of the title bar

# What a command is made of, for the shells that color it while it is typed: the name of a program, an option, a number,
# a text in quotes, and what joins two commands or sends the output of one elsewhere.
NAME, OPTION, NUMBER, QUOTED, JOINT = "name", "option", "number", "quoted", "joint"
Written = tuple[str | None, bool]  # how a text is written: its color (None: the default foreground), and whether it is bold

# In a prompt, the place of the date and of the time at which the command was run, for a shell that writes them there.
WHEN = "{when}"

# A text of a prompt: what it says, its color (None: the default foreground), and whether it is bold.
Part = tuple[str, str | None, bool]

# Among the parts that a prompt adds for a git branch, the place of its name.
BRANCH = "{branch}"

# A program can make a text dim and give it a color. The screen then puts DIMMED before the name of the color, and each theme draws
# the color nearer to the one of its window: FADE of the way there, or less far, so that the text keeps a contrast of READABLE with the window.
DIMMED = "dim "
FADE = 1 / 3
# A program can give a text a background of its own, and swap the two in reverse video. The color of such a text is one value that
# says both: "on <background>[ reversed][ dim] <text>". Each of the two is DEFAULT, the number of one of the 16 colors of a terminal,
# or "#rrggbb". The value starts with the background, so that what takes it for a plain color fails: one that would start with the
# text could be read as that color alone, and drawn black without a word.
ON = "on "
DEFAULT, REVERSED = "default", "reversed"
# On a background, the black and the white of a terminal are what their names say, and its two grays are between them. On the window
# they are the shades of a theme: there a black text is drawn in gray, so that it can be read.
BLACK, SILVER, GRAY, PURE_WHITE = "#000000", "#c0c0c0", "#808080", "#ffffff"
READABLE = 3
EASY = 7  # the contrast of a text that is easy to read, as the title of each theme is in its bar


def luminance(red: float, green: float, blue: float) -> float:
    """How bright the eye finds a color, from 0 for black to 1 for white."""
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (red, green, blue)]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def brightness(color: str) -> float:
    """How bright the eye finds a color "#rrggbb", from 0 for black to 1 for white."""
    return luminance(*(int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)))


def contrast(color: str, other: str) -> float:
    """How well a color "#rrggbb" is told from another one: 1 for the same color, 21 for black and white."""
    dark, bright = sorted(brightness(c) for c in (color, other))
    return (bright + 0.05) / (dark + 0.05)


def mixed(color: str, other: str, part: float) -> str:
    """The color "#rrggbb" that is `part` of the way from a color to another one."""
    here, there = ([int(c[i : i + 2], 16) for i in (1, 3, 5)] for c in (color, other))
    return "#{:02x}{:02x}{:02x}".format(*(round(a + (b - a) * part) for a, b in zip(here, there, strict=True)))


def dimmed(color: str | None) -> str:
    """The color of a dim text that had that color. A dim text of the default foreground is gray, as one that had no color."""
    return DIM if color in (None, FG, DIM) else DIMMED + color


def grounded(color: str | None) -> bool:
    """Whether a color says the background of its text too, or that the two are swapped: a blank of that color is not an empty one."""
    return color is not None and color.startswith(ON)


def on_ground(text: str | None, ground: str | None, reverse: bool = False, dim: bool = False) -> str:
    """The color of a text that has a background of its own: None for one of the two is the default color.

    The text and the background are numbers of the 16 colors, or "#rrggbb". With `reverse` the two are swapped when they are drawn,
    and a `dim` text is drawn nearer to its background.
    """
    return " ".join([ON.strip(), ground or DEFAULT, *[REVERSED] * reverse, *[DIMMED.strip()] * dim, text or DEFAULT])


def faded(color: str, window: str) -> str:
    """The color "#rrggbb" of a dim text on a window: FADE of the way from its color to the one of the window.

    It stops before that if the text would be hard to read there, and a color that is already hard to read is kept as it is.
    """
    if contrast(mixed(color, window, FADE), window) >= READABLE:
        return mixed(color, window, FADE)
    near, far = 0.0, FADE  # the text can be read at `near`, or has its own color there, and cannot be read at `far`
    for _ in range(8):  # each step halves the range where the farthest color that can be read is
        part = (near + far) / 2
        if contrast(mixed(color, window, part), window) >= READABLE:
            near = part
        else:
            far = part
    return mixed(color, window, near)


def darkened(color: str, most: float) -> str:
    """The color "#rrggbb", made darker if it is brighter than `most`: it keeps its hue and gets that luminance."""
    hue, lightness, saturation = colorsys.rgb_to_hls(*(int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)))
    if luminance(*colorsys.hls_to_rgb(hue, lightness, saturation)) <= most:
        return color
    dark, bright = 0.0, lightness
    for _ in range(12):  # each step halves the range where the lightness that gives this luminance is
        lightness = (dark + bright) / 2
        if luminance(*colorsys.hls_to_rgb(hue, lightness, saturation)) > most:
            bright = lightness
        else:
            dark = lightness
    return "#{:02x}{:02x}{:02x}".format(*(round(255 * c) for c in colorsys.hls_to_rgb(hue, dark, saturation)))


@dataclass(frozen=True)
class Style:
    """What a terminal looks like, its colors apart: the title bar of its window, its prompt, and how its shell writes a command that is typed."""

    # "dots": three colored dots at the left end of the title bar.
    # "flat" and "round": minimize, maximize and close at its right end, as thin shapes or in round buttons.
    buttons: str = "dots"
    spacing: int = 20  # from the middle of a button to the middle of the next one
    centered: bool = False  # the title is in the middle of the bar, and not at its left end
    bold_title: bool = False
    title: str | None = None  # of a window that is given no title: None is the first command
    # The lines of the prompt: a command is typed after the last one. A part that is WHEN is where the prompt writes the date and the time.
    prompt: tuple[tuple[Part, ...], ...] = ((("❯ ", GREEN, True),),)
    # What the prompt shows of a git branch, when it is given one: the parts that it adds, the one that is BRANCH being the name,
    # then where they go: the number of the line of the prompt and the number of the part of that line in which they come, both
    # counted from 0, and how many characters of that part are written before them. By default the name comes first, in the bold
    # purple that Starship gives it.
    branch: tuple[tuple[Part, ...], tuple[int, int, int]] = (((BRANCH, PURPLE, True), (" ", None, False)), (0, 0, 0))
    plain: Written = (WHITE, True)  # how a command is written
    typed: tuple[tuple[str, Written], ...] = ()  # the parts of a command that are written in another way, and how


@dataclass(frozen=True)
class Theme:
    """The colors of a window, and the terminal that it looks like."""

    shades: dict[str, str]  # the shade of each color that a text can have
    canvas: tuple[str, str]  # diagonal gradient behind the window
    shadow: str  # the glow around the window
    window: str
    border: str
    title_bar: str
    separator: str  # the line under the title bar
    brightest: float = 1  # the most luminance of a color that a program chose: on a light window, a pale one cannot be read
    buttons: tuple[str, str, str] = BUTTONS  # of the title bar, from left to right; thin shapes have no color of their own
    style: Style = Style()  # the window of pyclishot; a style cannot be changed, so the themes may share one
    # The 16 colors of a terminal, "#rrggbb" each, when the window has them: a program that asks for one of the 16 gets that one,
    # as it is. None: the 16 are the names of ANSI, and each has the shade of the theme.
    palette: tuple[str, ...] | None = None
    # The 16 colors of a terminal for the background of a text and for a text that has one, when a terminal gave them. None: the
    # ones that `sixteen` makes from the shades.
    grounds: tuple[str, ...] | None = None
    # Which of the 16 colors the terminal did not give, when a terminal gave the others: these are the ones of the theme
    lent: frozenset[int] = frozenset()

    @property
    def sixteen(self) -> tuple[str, ...]:
        """The 16 colors for the background of a text, and for a text that has one: there black is black, and white is white.

        The shades are made to be read on the window, where a black text would not be. The six colors keep their shade, so that a
        red background has the red of the theme, and bright or not they have one shade, as the texts have.
        """
        six = tuple(self.shades[name] for name in ANSI[1:7])
        return self.grounds or (BLACK, *six, SILVER, GRAY, *six, PURE_WHITE)

    def both(self, color: str, readable: bool = True) -> tuple[str, str]:
        """What a text that has a background of its own is drawn with, then what its background is drawn with.

        In reverse video the two are found as they are without it, then swapped: the default background is the window. In a theme,
        a text that is hard to read on its background is drawn in black or in white, the one that is easier to read there: a text
        that a theme draws light is made for its window, not for one of its colors. The colors of a terminal are drawn as they
        are, and so are those that a program chose among 256 or more: a picture shows what that terminal shows. A pair that has
        one of the colors that the terminal did not give is not one that it shows, and is made easy to read as in a theme.
        Without `readable`, the text has its color as it is in every case, easy to read or not.

        A dim text is drawn nearer to its background. In reverse video the dim color is still the one of the text, which is then
        behind: the text that is read there is not dim.
        """
        _, ground, *flags, text = color.split(" ")
        dim, reverse = DIMMED.strip() in flags, REVERSED in flags
        if ground == DEFAULT:  # reverse video alone: the text has the color that it has on the window
            plain = None if text == DEFAULT else (self.palette or ANSI)[int(text)] if text.isdigit() else text
            ink, behind = self.shade(dimmed(plain) if dim else plain), self.window
        else:
            behind = self.sixteen[int(ground)] if ground.isdigit() else ground
            ink = self.shades[FG] if text == DEFAULT else self.sixteen[int(text)] if text.isdigit() else text
            if dim and reverse:
                ink = faded(ink, behind)
        if reverse:
            ink, behind = behind, ink
        of_the_theme = self.palette is None or any(part.isdigit() and int(part) in self.lent for part in (text, ground))
        if readable and of_the_theme and not text.startswith("#") and not ground.startswith("#") and contrast(ink, behind) < READABLE:
            ink = max(BLACK, PURE_WHITE, key=lambda strong: contrast(strong, behind))
        if dim and not reverse and ground != DEFAULT:
            ink = faded(ink, behind)
        return ink, behind

    def ground(self, color: str | None) -> str | None:
        """What is drawn behind a text of that color: None for a text that has no background of its own, which shows the window."""
        return self.both(color)[1] if grounded(color) else None

    def solid(self, color: str | None, beside: str | None = None) -> str:
        """What a shape of that color is drawn with, when it goes on with the background of a text next to it: the color as it is.

        A text of that color may be drawn in another one, to be read on its own background: the shape would then be seen apart.
        `beside` is the color of the text that the shape touches. On the window, one of the 16 colors has a shade that is read
        there: black is a gray, and a bright color is the plain one. When the background beside is the one of the 16 that a
        text draws with the color of the shape, the shape has that background: its shade would not be the color of the block
        that it goes on with.
        """
        if grounded(color):
            return self.both(color, readable=False)[0]
        if grounded(beside):
            _, ground, *flags, text = beside.split(" ")
            behind = text if REVERSED in flags else ground  # what is drawn behind that text
            if behind.isdigit() and (self.palette or ANSI)[int(behind)] == color:
                return self.both(beside)[1]
        return self.shade(color)

    def shade(self, color: str | None) -> str:
        """What a text of that color is drawn with. None is the default foreground, and a color that a program chose is "#rrggbb".

        After DIMMED, the color is the one of a dim text: it is drawn nearer to the color of the window. A color that says the
        background of its text too is drawn as `both` tells.
        """
        if grounded(color):
            return self.both(color)[0]
        color = color or FG
        if color.startswith(DIMMED):
            return faded(self.shade(color[len(DIMMED) :]), self.window)
        return self.shades[color] if color in self.shades else darkened(color, self.brightest)


DARK = Theme(
    shades={
        FG: "#c9d1d9", WHITE: "#e6edf3", MUTED: "#aab2bc", DIM: "#6e7681",
        GREEN: "#56d364", BLUE: "#58a6ff", PURPLE: "#d2a8ff", YELLOW: "#e3b341", RED: "#f85149", CYAN: "#39c5cf",
    },
    canvas=("#05070b", "#120b24"),
    shadow="#8957e5",
    window="#0d1117",
    border="#30363d",
    title_bar="#161b22",
    separator="#21262d",
)  # fmt: skip
LIGHT = Theme(
    shades={
        FG: "#24292f", WHITE: "#0d1117", MUTED: "#3e444c", DIM: "#6e7781",
        GREEN: "#1a7f37", BLUE: "#0969da", PURPLE: "#8250df", YELLOW: "#9a6700", RED: "#cf222e", CYAN: "#1b7c83",
    },
    canvas=("#f4f6fb", "#e7e0fb"),
    shadow="#8957e5",
    window="#ffffff",
    border="#d0d7de",
    title_bar="#f6f8fa",
    separator="#d8dee4",
    brightest=0.183,  # a contrast of 4.5 to 1 with the window, as its own shades have
)  # fmt: skip

# The other terminals. Their colors are the ones of the terminal, but for those that could not be read on its window: these keep
# their hue, and are as far from the window as the shades of DARK and LIGHT are.

# Kali Linux: the Kali-Dark and Kali-Light color schemes of its terminal, the prompt on two lines and the colors of its zsh.
# The prompt of Kali shows no git branch. Several of those who add one to it write it at the end of the first line, between
# brackets and in yellow: so does this one, between brackets like the ones of the folder.
KALI = Theme(
    shades={
        FG: "#ffffff", WHITE: "#ffffff", MUTED: "#e2e4e8", DIM: "#878b98",
        GREEN: "#5ebdab", BLUE: "#3889ff", PURPLE: "#ac77c2", YELLOW: "#fea44c", RED: "#fe4646", CYAN: "#49aee6",
    },
    canvas=("#05070b", "#0c1326"),
    shadow="#367bf0",
    window="#23252e",
    border="#3b3f4a",
    title_bar="#1f2229",
    separator="#191b21",
    style=Style(
        buttons="flat",
        spacing=28,
        centered=True,
        title="kali@kali: ~",
        prompt=(
            (("┌──(", GREEN, False), ("kali㉿kali", BLUE, True), (")-[", GREEN, False), ("~", None, True), ("]", GREEN, False)),
            (("└─", GREEN, False), ("$", BLUE, True), (" ", None, False)),
        ),
        branch=((("-[", GREEN, False), (BRANCH, YELLOW, True), ("]", GREEN, False)), (0, 4, 1)),  # after the "]" that ends the first line
        plain=(None, False),
        typed=((NAME, (GREEN, False)), (OPTION, (GREEN, False)), (QUOTED, (YELLOW, False)), (JOINT, (BLUE, True))),
    ),
)  # fmt: skip
KALI_LIGHT = replace(
    KALI,
    shades={
        FG: "#23252e", WHITE: "#0f1014", MUTED: "#3c404a", DIM: "#6b707c",
        GREEN: "#368375", BLUE: "#2670ef", PURPLE: "#9755b3", YELLOW: "#bb5d01", RED: "#d41919", CYAN: "#1774a7",
    },
    canvas=("#f4f6fb", "#dde7fb"),
    window="#ffffff",
    border="#c9cdd6",
    title_bar="#eff0f2",
    separator="#dcdfe5",
    brightest=0.183,
)  # fmt: skip

# Exegol: the prompt of its zsh in the window of a Mac, since Exegol runs in the terminal of any system and has no window of its own.
# The prompt writes when the command was run, then the name of the container and the folder, as root sees them in the folder where
# Exegol starts. zsh colors the name of a program and a text in quotes there, and leaves the options as they are. The canvas and
# the glow have the violet of the documentation of Exegol, dark and light. The prompt of Exegol shows no git branch: the theme of
# oh-my-zsh that Exegol loads before it sets its own prompt, gentoo, writes one after the folder, in green between purple brackets.
EXEGOL = replace(
    DARK,
    canvas=("#0a0415", "#16092e"),
    shadow="#9275fa",
    style=Style(
        title="root@exegol-pentest:/workspace",
        prompt=(
            (
                ("[", None, False),
                (WHEN, RED, False),
                ("]", None, False),
                (" exegol-pentest ", PURPLE, True),
                ("workspace #", BLUE, True),
                (" ", None, False),
            ),
        ),
        branch=((("(", PURPLE, True), (BRANCH, GREEN, True), (") ", PURPLE, True)), (0, 4, len("workspace "))),  # between the folder and the "#"
        plain=(None, False),
        typed=((NAME, (GREEN, False)), (QUOTED, (YELLOW, False))),
    ),
)
EXEGOL_LIGHT = replace(LIGHT, canvas=("#f9fcff", "#efe7ff"), shadow="#9275fa", style=EXEGOL.style)

# PowerShell in Windows Terminal: the Campbell color scheme on black, One Half Light on white, and the colors of PSReadLine.
# A git branch is written as posh-git writes it, the module that shows one in this prompt: after the folder, in cyan between yellow
# brackets. posh-git leaves out the "PS" that starts the prompt: here it stays, so that the prompt is the same with a branch and without one.
POWERSHELL = Theme(
    shades={
        FG: "#cccccc", WHITE: "#f2f2f2", MUTED: "#bababa", DIM: "#797979",
        GREEN: "#16c60c", BLUE: "#3b78ff", PURPLE: "#dc00c2", YELLOW: "#f9f1a5", RED: "#e74856", CYAN: "#61d6d6",
    },
    canvas=("#050505", "#0d1420"),
    shadow="#3b78ff",
    window="#0c0c0c",
    border="#333333",
    title_bar="#1f1f1f",
    separator="#2b2b2b",
    style=Style(
        buttons="flat",
        spacing=44,
        title="Windows PowerShell",
        prompt=((("PS C:\\> ", None, False),),),
        branch=(((" [", YELLOW, False), (BRANCH, CYAN, False), ("]", YELLOW, False)), (0, 0, len("PS C:\\"))),  # between the folder and the ">"
        plain=(None, False),
        typed=((NAME, (YELLOW, False)), (OPTION, (DIM, False)), (NUMBER, (WHITE, False)), (QUOTED, (CYAN, False))),
    ),
)  # fmt: skip
POWERSHELL_LIGHT = replace(
    POWERSHELL,
    shades={
        FG: "#383a42", WHITE: "#16171a", MUTED: "#464950", DIM: "#696c77",
        GREEN: "#408240", BLUE: "#017bb0", PURPLE: "#a626a4", YELLOW: "#9b6a01", RED: "#db3021", CYAN: "#077388",
    },
    canvas=("#f5f6f8", "#dfe6f3"),
    window="#fafafa",
    border="#c8c8c8",
    title_bar="#e8e8e8",
    separator="#d6d6d6",
    brightest=0.174,
)  # fmt: skip

# bash in the terminal of Ubuntu: its aubergine window, the Tango colors, and the prompt that Debian and Ubuntu give to bash.
# A git branch is written as the prompt function of git writes its name there, __git_ps1: after the folder, between brackets, with no color.
BASH = Theme(
    shades={
        FG: "#ffffff", WHITE: "#ffffff", MUTED: "#f4f4f4", DIM: "#a59ca3",
        GREEN: "#8ae234", BLUE: "#729fcf", PURPLE: "#ad7fa8", YELLOW: "#e5c02a", RED: "#f03a3a", CYAN: "#34e2e2",
    },
    canvas=("#0a0510", "#2a0b26"),
    shadow="#e95420",
    window="#300a24",
    border="#262626",
    title_bar="#2e2e2e",
    separator="#1d1d1d",
    buttons=("#4b4b4b", "#4b4b4b", "#e95420"),
    style=Style(
        buttons="round",
        spacing=26,
        centered=True,
        bold_title=True,
        title="user@ubuntu: ~",
        prompt=((("user@ubuntu", GREEN, True), (":", None, False), ("~", BLUE, True), ("$ ", None, False)),),
        branch=(((" (", None, False), (BRANCH, None, False), (")", None, False)), (0, 3, 0)),  # between the folder and the "$"
        plain=(None, False),
    ),
)  # fmt: skip
BASH_LIGHT = replace(
    BASH,
    shades={
        FG: "#171421", WHITE: "#000000", MUTED: "#302f36", DIM: "#5e5c64",
        GREEN: "#208757", BLUE: "#12488b", PURPLE: "#a347ba", YELLOW: "#9a6d48", RED: "#c01c28", CYAN: "#1e7582",
    },
    canvas=("#fbf6f3", "#f6e2d9"),
    window="#ffffff",
    border="#c6c6c6",
    title_bar="#ebebeb",
    separator="#d6d6d6",
    buttons=("#d0d0d0", "#d0d0d0", "#e95420"),
    brightest=0.183,
)  # fmt: skip

# The window of a Mac in the colors that the SVG export of Rich gives a terminal: a charcoal window whose title bar has the
# same color, muted colors, and the `$` of a plain shell as its prompt. The title has the color of the text, as in that export.
# The canvas and the glow, which Rich does not draw, are brown.
MAC_BROWN = Theme(
    shades={
        FG: "#c5c8c6", WHITE: "#ffffff", MUTED: "#c5c8c6", DIM: "#9a9b99",
        GREEN: "#98a84b", BLUE: "#6d93b7", PURPLE: "#a584ac", YELLOW: "#d0b344", RED: "#d57276", CYAN: "#68a0b3",
    },
    canvas=("#0a0806", "#21170b"),
    shadow="#c98a2b",
    window="#292929",
    border="#747474",
    title_bar="#292929",
    separator="#292929",
    buttons=("#ff5f57", "#febc2e", "#28c840"),
    style=Style(prompt=((("$ ", GREEN, True),),), plain=(None, True)),
)  # fmt: skip
MAC_BROWN_LIGHT = replace(
    MAC_BROWN,
    shades={
        FG: "#2b2824", WHITE: "#14120f", MUTED: "#2b2824", DIM: "#756f67",
        GREEN: "#6d7836", BLUE: "#4d769d", PURPLE: "#8c6594", YELLOW: "#867122", RED: "#c7464b", CYAN: "#467a8b",
    },
    canvas=("#fbf6ec", "#f0dfc4"),
    window="#fdfbf7",
    border="#d5cdc0",
    title_bar="#fdfbf7",
    separator="#fdfbf7",
    brightest=0.176,
)  # fmt: skip

# The window of a Mac in the colors of Dracula, and of Alucard, the light scheme of Dracula. As in a terminal that has the scheme, what
# a program asks for in blue has the purple of Dracula, and what it asks for in purple has its pink. A dim text has the color that
# Dracula gives to comments: on the dark window, where a text of that color could not be read, it is made lighter. The title bar, the
# line under it, the border and the dots have colors of the scheme too.
DRACULA = Theme(
    shades={
        FG: "#f8f8f2", WHITE: "#ffffff", MUTED: "#bec4d4", DIM: "#8390b7",
        GREEN: "#50fa7b", BLUE: "#bd93f9", PURPLE: "#ff79c6", YELLOW: "#f1fa8c", RED: "#ff5555", CYAN: "#8be9fd",
    },
    canvas=("#0c0c11", "#1d1a33"),
    shadow="#bd93f9",
    window="#282a36",
    border="#44475a",
    title_bar="#21222c",
    separator="#191a21",
    buttons=("#ff5555", "#f1fa8c", "#50fa7b"),
)  # fmt: skip
DRACULA_LIGHT = replace(
    DRACULA,
    shades={
        FG: "#1f1f1f", WHITE: "#1f1f1f", MUTED: "#464235", DIM: "#6c664b",
        GREEN: "#14710a", BLUE: "#644ac9", PURPLE: "#a3144d", YELLOW: "#846e15", RED: "#cb3a2a", CYAN: "#036a96",
    },
    canvas=("#faf6e9", "#ebe4f3"),
    shadow="#644ac9",
    window="#fffbeb",
    border="#ceccc0",
    title_bar="#ece9df",
    separator="#dedccf",
    buttons=("#d74c3d", "#9e841a", "#198d0c"),
    brightest=0.175,
)  # fmt: skip

# The window of a Mac in the colors of Solarized, dark and light. Solarized has little contrast, and means to: its text is softer than
# the one of the other themes. The text has the tone that Solarized gives to what stands out, one step stronger than its body text,
# so that a dim text can be told from it. The title has the color of the text, in a bar of the color of the window, where it is read
# best. A color that has a contrast under 4 with the window, the least that a theme asks of a color, keeps its hue and is brought
# to 4, no further: it stays near the one of Solarized. So is the tone that Solarized gives to what matters less, which a dim text has
# on the dark window. On the light window that tone brought to 4 is its body text within a hair: a dim text has that one, and is
# hard to tell from the text. The dots have the red, the yellow and the green of Solarized as they are.
SOLARIZED = Theme(
    shades={
        FG: "#93a1a1", WHITE: "#fdf6e3", MUTED: "#93a1a1", DIM: "#6e8a92",
        GREEN: "#859900", BLUE: "#268bd2", PURPLE: "#da5494", YELLOW: "#b58900", RED: "#e25653", CYAN: "#2aa198",
    },
    canvas=("#00141a", "#062f43"),
    shadow="#268bd2",
    window="#002b36",
    border="#2a4a54",
    title_bar="#002b36",
    separator="#073642",
    buttons=("#dc322f", "#b58900", "#859900"),
)  # fmt: skip
SOLARIZED_LIGHT = replace(
    SOLARIZED,
    shades={
        FG: "#586e75", WHITE: "#002b36", MUTED: "#586e75", DIM: "#657b83",
        GREEN: "#708000", BLUE: "#227ebf", PURPLE: "#d33682", YELLOW: "#997300", RED: "#dc322f", CYAN: "#23867f",
    },
    canvas=("#faf4e2", "#e3e7df"),
    window="#fdf6e3",
    border="#d6cfba",
    title_bar="#fdf6e3",
    separator="#eee8d5",
    brightest=0.166,  # 4.5 to 1 with the window, as in the other themes: a color that a program chose is brought further than the shades above
)  # fmt: skip


def light(foreground: str, background: str) -> bool:
    """Whether a window of that background, with a text of that color, is a light one: its background is the brighter of the two."""
    return brightness(background) > brightness(foreground)


def recolored(theme: Theme, foreground: str, background: str, colors: Sequence[str], grounds: Sequence[str] | None = None, lent: Iterable[int] = ()) -> Theme:
    """The theme with the colors of a terminal: the color of its text, the one of its window, and its 16 colors, "#rrggbb" each.

    `grounds` gives the 16 colors for the background of a text and for a text that has one, when they are not `colors`: a color
    that the terminal did not give has the shade of a theme in `colors`, which is made for a text on the window. `lent` tells
    which of the 16 these are: a text on a background is made easy to read when one of the two is such a color.

    The title bar, the buttons and the prompt stay the ones of `theme`. The text is drawn with the colors of the terminal as they are,
    one that is hard to read there too: a picture shows what that terminal shows. A terminal has no color for what pyclishot draws
    around the text: the title bar, the border, the canvas and the glow get colors that go with its window, its text and its blue.
    """
    accent = colors[4]  # the blue: the glow around the window, and a hint of it in the canvas
    if light(foreground, background):  # the canvas keeps the color of the window, as the light windows of the themes do
        canvas = (mixed(background, accent, 0.04), mixed(background, accent, 0.14))
    else:  # a dark window: the canvas is darker still
        canvas = (mixed(background, "#000000", 0.55), mixed(mixed(background, "#000000", 0.3), accent, 0.12))
    # in most themes the title bar has a color of its own, and so has the line under it: Solarized has that line under a bar of the color of the window
    title_bar = mixed(background, foreground, 0.07) if theme.title_bar != theme.window else background
    separator = mixed(background, foreground, 0.13) if theme.separator != theme.window else background
    muted = mixed(foreground, background, 0.2)  # the title: a little grayer than the text, where it is then as easy to read as in the themes
    return replace(
        theme,
        shades={
            FG: foreground,
            # what pyclishot writes in the strongest color: the bright white of a terminal with a light window cannot be read there
            WHITE: max(colors[15], foreground, key=lambda color: contrast(color, background)),
            MUTED: muted if contrast(muted, title_bar) >= EASY else foreground,
            DIM: faded(foreground, background),
            RED: colors[1], GREEN: colors[2], YELLOW: colors[3], BLUE: colors[4], PURPLE: colors[5], CYAN: colors[6],
        },
        canvas=canvas,
        shadow=accent,
        window=background,
        border=mixed(background, foreground, 0.22),
        title_bar=title_bar,
        separator=separator,
        brightest=1,
        palette=tuple(colors),
        grounds=tuple(grounds or colors),
        lent=frozenset(lent),
    )  # fmt: skip


THEMES = {
    "mac": (DARK, LIGHT),
    "mac-brown": (MAC_BROWN, MAC_BROWN_LIGHT),
    "dracula": (DRACULA, DRACULA_LIGHT),
    "solarized": (SOLARIZED, SOLARIZED_LIGHT),
    "kali": (KALI, KALI_LIGHT),
    "exegol": (EXEGOL, EXEGOL_LIGHT),
    "powershell": (POWERSHELL, POWERSHELL_LIGHT),
    "bash": (BASH, BASH_LIGHT),
}  # name: dark window, light window

FONT_FAMILY = "DejaVu Sans Mono"
ADVANCE = 0.602  # width of one DejaVu Sans Mono character, in em
FONT_SIZE, LINE_HEIGHT = 14, 22
CHAR_WIDTH = FONT_SIZE * ADVANCE
TITLE_SIZE, TITLE_X = 12.5, 90  # font size of the title, and where it starts from the left edge of the window
PAD, OUTER, BAR = 30, 44, 34  # padding inside the window, margin around it, title bar height
MIN_COLS = 60
