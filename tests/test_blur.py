"""The texts that --blur hides: neither file of the picture holds them, and the rest of the picture stays as it is."""

import re
from html import unescape
from itertools import pairwise

import pytest
from PIL import Image, ImageChops

from pyclishot.blur import Blur
from pyclishot.cli import main
from pyclishot.svg import HIDDEN
from pyclishot.terminal import output_lines
from pyclishot.theme import on_ground

SECRET = "hunter2!pass"
ACUTE = "\N{COMBINING ACUTE ACCENT}"


def rows(svg_path):
    """What each line of the window says, the title first, with a # in each column that is blurred."""
    out = []
    for line in svg_path.read_text(encoding="utf-8").split("\n"):
        if line.startswith("<text"):
            out.append((unescape(re.sub(r"<[^>]+>", "", line)), re.search(r' y="([\d.]+)"', line)[1]))
        elif line.startswith("<filter"):
            x, y, text = re.search(r'<text x="([\d.]+)" y="([\d.]+)"[^>]*>(\w+)</text>', line).groups()
            shown, row = out[-1]
            assert row == y
            column = round((float(x) - 74) / 8.428)
            assert not shown[column : column + len(text)].strip()  # nothing is written under the blur
            out[-1] = (shown[:column] + "#" * len(text) + shown[column + len(text) :], row)
    return [text for text, _ in out]


def draw(folder, output, *options, name="shot.svg"):
    (folder / "saved.txt").write_text(output, encoding="utf-8", newline="")
    main(["-o", str(folder / name), *options, f"@{folder / 'saved.txt'}"])
    return folder / name


def hidden(raw, *texts, cols=40):
    """The lines of an output with the texts hidden, a # in each column that is."""
    return ["".join(text for text, _, _ in line).replace(HIDDEN, "#") for line in Blur(texts).lines(output_lines(raw, cols), cols)]


@pytest.mark.parametrize("window", [[], ["--light"]])
def test_a_text_is_hidden_wherever_the_picture_writes_it(tmp_path, capsys, window):
    options = [*window, "--blur", SECRET, "--blur", "corp", "--social", "@corp", "-t", f"login - {SECRET}", f"login -p {SECRET} corp"]
    svg = draw(tmp_path, f"welcome to corp\nthe password is \x1b[31m{SECRET}\x1b[0m\n", *options)
    assert rows(svg) == ["login - ••••••••••••", "@••••", "❯ login -p ############ ####", "welcome to ####", "the password is ############"]
    assert SECRET not in svg.read_text(encoding="utf-8") and "corp" not in svg.read_text(encoding="utf-8")
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("window", [[], ["--light"], ["--theme", "kali"], ["--theme", "powershell"]])
def test_the_picture_is_the_same_whatever_the_hidden_text_is(tmp_path, window):
    # as long as the other, with signs that have a color of their own in an output or in a command: a handle, a pipe, a number
    drawn = []
    for number, secret in enumerate([SECRET, "ab;|@you>123", "a @you 12345"]):
        out = draw(tmp_path, f"login\n{secret} ok\n\x1b[30;42m {secret} \x1b[0m\n", *window, "--blur", secret, f"login {secret} -v", name=f"{number}.png")
        drawn.append((out.read_bytes(), out.with_suffix(".svg").read_bytes()))
    # the end of the command is not compared with the third one: a blank in it starts a word
    assert drawn[0] == drawn[1]
    assert rows(tmp_path / "0.svg") == rows(tmp_path / "2.svg")


@pytest.mark.parametrize("window", [[], ["--light"]])
def test_a_hidden_text_is_a_blur_and_the_rest_of_the_picture_does_not_change(tmp_path, window):
    with (
        Image.open(draw(tmp_path, f"the password is {SECRET}  \nand more\n", *window, "show", name="sharp.png")) as sharp,
        Image.open(draw(tmp_path, f"the password is {SECRET}  \nand more\n", *window, "--blur", SECRET, "show", name="blurred.png")) as blurred,
    ):
        changed = ImageChops.difference(sharp.convert("RGB"), blurred.convert("RGB")).getbbox()
        left, right = (2 * (74 + column * 8.428) for column in (16, 28))  # at the default scale
        assert left - 2 * 9 - 1 <= changed[0] < changed[2] <= right + 2 * 9 + 1
        # across the letters, a blur goes little by little from one color to the next, and a sharp text goes at once
        row = [blurred.convert("L").getpixel((x, 2 * 128)) for x in range(int(left), int(right))]
        assert max(abs(a - b) for a, b in pairwise(row)) < 25 and max(row) - min(row) > 15
        sharp_row = [sharp.convert("L").getpixel((x, 2 * 128)) for x in range(int(left), int(right))]
        assert max(abs(a - b) for a, b in pairwise(sharp_row)) > 60


def test_a_text_is_hidden_in_the_prompt_of_the_theme_and_in_its_title(tmp_path):
    svg = draw(tmp_path, "ok\n", "--theme", "bash", "--blur", "user@ubuntu", "ls")
    assert rows(svg) == ["•••••••••••: ~", "###########:~$ ls", "ok"]


def test_a_text_is_hidden_in_the_prompt_of_the_shell_and_the_block_behind_it_stays(tmp_path, shell):
    shell.draws("\x1b[30;44m me@host \x1b[0;34m\x1b[0m ")
    out = tmp_path / "shot.png"
    main(["-o", str(out), "--theme", "terminal", "--blur", "me@host", "echo hello from me@host"])
    svg = out.with_suffix(".svg").read_text(encoding="utf-8")
    assert "me@host" not in svg and rows(out.with_suffix(".svg"))[1:] == [" #######   echo hello from #######", "hello from #######"]
    with Image.open(out) as png:  # above the letters, near the end of the block: its blue, and not the window
        blue = png.convert("RGB").getpixel((round(2 * (74 + 8.6 * 8.428)), 2 * 101))
    assert all(abs(a - b) < 6 for a, b in zip(blue, (0x58, 0xA6, 0xFF), strict=True))


def test_a_text_is_hidden_on_the_two_lines_where_the_window_cuts_it(tmp_path):
    output = f"0123456789 {SECRET} end\n"
    whole = ["show ####", "0123456789 #########", "### end"]
    assert rows(draw(tmp_path, output, "--cols", "20", "--blur", SECRET, "--blur", "abcd", "show abcd"))[1:] == ["❯ " + whole[0], *whole[1:]]
    # and where one of the two lines is not drawn: the other one does not show the half that it has
    assert rows(draw(tmp_path, output, "--cols", "20", "--head", "1", "--blur", SECRET, "show"))[2] == whole[1]
    assert rows(draw(tmp_path, output, "--cols", "20", "--tail", "1", "--blur", SECRET, "show"))[-1] == whole[2]
    assert rows(draw(tmp_path, "ok\n", "--cols", "20", "--blur", SECRET, f"0123456789 {SECRET}"))[1:3] == ["❯ 0123456789 #######", "#####"]


def test_the_default_title_does_not_show_the_start_of_a_hidden_text_that_it_has_no_room_for(tmp_path):
    title = rows(draw(tmp_path, "ok\n", "--cols", "60", "--blur", SECRET * 9, f"login {SECRET * 9}"))[0]
    assert title.startswith("login •••") and title.endswith("…") and not set(title) - set("login •…")


@pytest.mark.parametrize(
    ("raw", "texts", "expected"),
    [
        ("\x1b[31mhun\x1b[1mter2\x1b[0m!", ["hunter2"], ["#######!"]),  # a program gave it two colors
        ("xxxter2\rhun\n", ["hunter2"], ["#######"]),  # it was written in two parts, the end first
        ("John  Smith and John\nSmith\n", ["John Smith"], ["########### and ####", "#####"]),  # other blanks between the words
        ("la la la", ["la la"], ["########"]),  # one copy starts inside the other
        ("abcdef", ["abcd", "cdef"], ["######"]),
        ("Hunter2 hunter2", ["hunter2"], ["Hunter2 #######"]),  # another text for a shell too
        ("a.b axb", ["a.b"], ["### axb"]),  # no sign of the text is read as a pattern
        ("ho\nst\nhost\n", ["host"], ["ho", "st", "####"]),  # two short lines: nothing was cut there
        (f"\N{LATIN SMALL LETTER E WITH ACUTE}t e{ACUTE}t", ["e" + ACUTE + "t"], ["## ##"]),  # the letter with its accent, and the two apart
        (f"cafe{ACUTE}!", ["cafe"], ["####!"]),  # an accent does not stay alone where its letter was
        ("日本語 ok", ["本"], ["日##語 ok"]),  # two columns
        ("pass\u200bword \ufeffpassword", ["password"], ["######## \ufeff########"]),  # a character that nobody sees is in the middle of the word
        ("pass\u2028word", ["password"], ["########"]),  # and one that the picture does not draw
        ("password", ["pass\u200bword"], ["########"]),  # or in the text itself, copied from a page
        ("johnsmith", ["john smith"], ["johnsmith"]),  # a blank that is not there is another text
    ],
)
def test_a_text_is_found_as_the_terminal_shows_it(raw, texts, expected):
    assert hidden(raw, *texts) == expected


def test_a_wide_character_that_the_line_has_no_room_for_does_not_part_a_hidden_text():
    assert hidden("0123456789a日本", "a日本", cols=12) == ["0123456789#", "####"]


def test_a_hidden_text_keeps_the_background_that_it_is_written_on_and_no_other_color():
    line = output_lines("\x1b[32muser\x1b[0m \x1b[1;30;44mhost\x1b[0m @handle", 40)
    assert Blur(["user", "host", "@handle"]).lines(line, 40) == [
        [(HIDDEN * 4 + " ", None, False), (HIDDEN * 4, on_ground("0", "4"), False), (" " + HIDDEN * 7, None, False)]
    ]


def test_a_text_that_is_written_nowhere_is_told_by_its_number_and_the_picture_is_the_one_of_no_option(tmp_path, capsys):
    plain = draw(tmp_path, "hunter2\n", "show").read_bytes()
    assert draw(tmp_path, "hunter2\n", "--blur", "hunter3", "show").read_bytes() == plain
    # not the text itself: it may be a password, and what a program says may go to a log
    assert capsys.readouterr().err == "pyclishot: --blur hides nothing: its text is written nowhere in the picture\n"
    draw(tmp_path, "hunter2\n", "--blur", "hunter2", "--blur", "hunter3", "show")
    assert capsys.readouterr().err == "pyclishot: --blur hides nothing: its text number 2 is written nowhere in the picture\n"


@pytest.mark.parametrize("text", ["", " "])
def test_a_blur_with_no_text_is_refused(tmp_path, capsys, text):
    with pytest.raises(SystemExit):
        main(["-o", str(tmp_path / "shot.svg"), "--blur", text, "echo hi"])
    assert capsys.readouterr().err.endswith("pyclishot: error: --blur takes the text to hide: it is empty\n") and not list(tmp_path.iterdir())


@pytest.mark.parametrize("text", ["--rm", "--"])
def test_a_text_that_starts_with_a_dash_is_given_after_an_equals_sign(tmp_path, text):
    assert rows(draw(tmp_path, "ok\n", f"--blur={text}", f"run {text}"))[1] == "❯ run " + "#" * len(text)
