"""What --blur-auto hides with Betterleaks, in the commands of any tool. Every secret here is made up.

pyclishot runs in a process of its own here: the engine of Betterleaks keeps threads once it is loaded, and the tests of the other
files start commands from the process that runs them, which is not safe beside threads.
"""

import base64
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image, ImageChops, ImageStat
from test_blur import rows

from pyclishot import leaks
from pyclishot.cli import main

betterleaks = pytest.mark.skipif(find_spec("betterleaks_sdk") is None, reason="Betterleaks is an extra, and has no Python package for Windows")
PASSWORD = "vK7-tRq2_mXw9pLz"
KEY = "q4Zt8LmXw2Rk7VbN9sHd3JfPc6YgTa5E"
LINES = [f"{number}k9Xw2LmQ7vT4bN8cR1pH5zJ3yD6fGaE0sUiOoXtYq8Zr2LmV7xT4bN9cK1pH5wJ3yD6fG" for number in range(4)]
PRIVATE_KEY = "\n".join(["-----BEGIN PRIVATE KEY-----", *LINES, "-----END PRIVATE KEY-----"])
LOOK = "look at the picture before you post it"
ENV = Path(__file__).parent.parent / "examples" / "env"


def draw(folder, output, *options, name="shot.svg"):
    """The SVG of a saved output, and what pyclishot says beside its name."""
    (folder / "saved.txt").write_text(output, encoding="utf-8", newline="")
    command = [sys.executable, "-m", "pyclishot", "-o", str(folder / name), *options, f"@{folder / 'saved.txt'}"]
    said = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True).stderr.decode()
    return (folder / name).with_suffix(".svg"), said


@betterleaks
@pytest.mark.parametrize("window", [[], ["--light"]])
def test_a_secret_is_hidden_wherever_the_picture_writes_it(tmp_path, window):
    output = f"DB_HOST=10.0.0.4\nDB_PASSWORD=\x1b[31m{PASSWORD}\x1b[0m\nlogged in as me@example.com with {PASSWORD}\n"
    svg, said = draw(tmp_path, output, *window, "--blur-auto", "-t", f"login {PASSWORD}", f"login {PASSWORD}")
    hidden = "#" * len(PASSWORD)
    assert rows(svg) == [
        "login " + "•" * len(PASSWORD),
        f"❯ login {hidden}",
        "DB_HOST=10.0.0.4",
        f"DB_PASSWORD={hidden}",
        f"logged in as me@example.com with {hidden}",
    ]
    assert PASSWORD not in svg.read_text(encoding="utf-8")
    assert said.splitlines() == [f"pyclishot: --blur-auto (betterleaks) found 1 x generic-password: {LOOK}"]


@betterleaks
def test_a_secret_is_found_in_a_command_and_in_a_title(tmp_path):
    svg, _ = draw(tmp_path, "ok\n", "--blur-auto", "-t", f"DB_PASSWORD={PASSWORD}", f'curl -H "Authorization: Bearer {KEY}" https://api.example.com')
    assert rows(svg)[:2] == ["DB_PASSWORD=" + "•" * len(PASSWORD), f'❯ curl -H "Authorization: Bearer {"#" * len(KEY)}" https://api.example.com']


@betterleaks
@pytest.mark.parametrize("name", ["user: app", "email: me@example.com"])
def test_the_name_beside_a_password_is_no_secret_and_stays(tmp_path, name):
    # the letters before the password take several bytes, and its place is given in bytes
    output = f"réglages 日本語:\n  {name}\n  password: {PASSWORD}\nmy application\n"
    svg, _ = draw(tmp_path, output, "--blur-auto", "show")
    assert rows(svg)[2:] == ["réglages 日本語:", f"  {name}", f"  password: {'#' * len(PASSWORD)}", "my application"]


@betterleaks
def test_a_part_of_a_secret_that_is_written_alone_is_hidden(tmp_path):
    svg, _ = draw(tmp_path, f"the password of admin is {PASSWORD}\n", "--blur-auto", f"curl -u 'admin:{PASSWORD}' https://api.example.com")
    hidden = "#" * len(PASSWORD)
    assert rows(svg)[1:] == [f"❯ curl -u 'admin:{hidden}# https://api.example.com", f"the password of admin is {hidden}"]
    svg, _ = draw(tmp_path, f"{PRIVATE_KEY}\n$ tail -2 key\n{LINES[-1]}\n", "--blur-auto", "cat key")
    assert not any(line in svg.read_text(encoding="utf-8") for line in LINES) and rows(svg)[-1] == "#" * len(LINES[-1])
    # a key in a JSON file is one line, then the program that reads it writes several
    escaped = PRIVATE_KEY.replace("\n", "\\n")
    svg, _ = draw(tmp_path, f'{{"private_key": "{escaped}"}}\n{LINES[1]}\n', "--blur-auto", "cat key.json")
    assert not any(line in svg.read_text(encoding="utf-8") for line in LINES)


@betterleaks
def test_a_secret_that_a_rule_finds_beside_another_one_is_hidden_wherever_it_is_written(tmp_path):
    identifier, secret = "AKIA" + "Q3EGUYR5KLM7WXZT", "q8Zr2LmV7xT4bN9cK1pH5wJ3" + "yD6fGaE0sUiOoXtY"  # in two parts: a scan of this file would find them
    svg, _ = draw(tmp_path, f"aws_access_key_id = {identifier}\naws_secret_access_key = {secret}\nusing {secret}\n", "--blur-auto", "show")
    assert rows(svg)[2:] == [f"aws_access_key_id = {'#' * 20}", f"aws_secret_access_key = {'#' * 40}", f"using {'#' * 40}"]


@betterleaks
def test_a_password_that_is_the_name_too_is_hidden(tmp_path):
    svg, _ = draw(tmp_path, "user: hunter22x\npassword: hunter22x\n", "--blur-auto", "show")
    assert rows(svg)[2:] == ["user: #########", "password: #########"]


@betterleaks
def test_what_a_rule_takes_with_a_secret_is_not_looked_for_with_it(tmp_path):
    svg, _ = draw(tmp_path, f"(password: {PASSWORD}).\nthe other one is not {PASSWORD}\n", "--blur-auto", "show")
    assert rows(svg)[-1] == f"the other one is not {'#' * len(PASSWORD)}"
    # the mark of a line that a program cut stays: it tells --tail that the output is cut there, and no second mark is drawn
    output = f"password: {PASSWORD}…\nstarted\n"
    svg, _ = draw(tmp_path, output, "--blur-auto", "--cols", str(len(f"password: {PASSWORD}")), "--tail", "2", "show")
    assert rows(svg)[-2:] == ["…", "started"]


@betterleaks
@pytest.mark.parametrize("cut", [[], ["--head", "1"], ["--tail", "1"]])
def test_a_secret_that_the_window_cuts_in_two_is_hidden(tmp_path, cut):
    svg, _ = draw(tmp_path, f"API_KEY={KEY}\n", "--blur-auto", "--cols", "24", *cut, "show")
    read = "".join(rows(svg)[2:])
    assert not any(KEY[at : at + 4] in read for at in range(len(KEY) - 3))
    assert read.count("#") == len(KEY) if not cut else 0 < read.count("#") < len(KEY)


@betterleaks
@pytest.mark.parametrize(
    "output",
    [
        f"password:\t\t\t{KEY}",  # a rule allows a few blanks: the screen shows a dozen
        f"API_KEY={KEY[:9]}\x1b[1m{KEY[9:]}\x1b[0m",
        f"progress 10%\rAPI_KEY={KEY}",
        f"voilà, 日本語 API_KEY={KEY}",
        f"API_KEY={KEY} # betterleaks:allow",
        f"API_KEY={KEY} # gitleaks:allow",
        "data: " + base64.b64encode(f"API_KEY={KEY}\n".encode()).decode(),
    ],
)
def test_a_secret_is_found_however_the_output_writes_it(tmp_path, output):
    encoded = output.partition("data: ")[2]
    svg, _ = draw(tmp_path, output + "\n", "--blur-auto", "show")
    assert (encoded or KEY) not in "".join(rows(svg)) and "#" * 32 in rows(svg)[-1]


@betterleaks
@pytest.mark.skipif(sys.platform == "darwin", reason="macOS may refuse a command line that is not UTF-8")
def test_half_a_character_in_a_command_does_not_part_a_secret(tmp_path):
    # the command line has bytes that are not UTF-8: the picture draws nothing for them
    svg, _ = draw(tmp_path, "ok\n", "--blur-auto", "-t", "x", f"é\udce9 API_KEY={KEY[:9]}\udce9{KEY[9:]} ok")
    assert rows(svg)[1] == f"❯ é API_KEY={'#' * len(KEY)} ok"


@betterleaks
def test_what_is_no_secret_stays_and_the_picture_is_the_one_of_no_option(tmp_path):
    output = "inet 192.168.1.20\ncommit 3ee6ccbd03cb003891f99f34f5232a477a1cc58d\nmail me@example.com\n"
    plain, _ = draw(tmp_path, output, "show", name="plain.svg")
    svg, said = draw(tmp_path, output, "--blur-auto", "show")
    assert svg.read_bytes() == plain.read_bytes() and said.splitlines() == [f"pyclishot: --blur-auto (betterleaks) found no secret: {LOOK}"]


@betterleaks
def test_a_text_that_no_rule_knows_is_hidden_with_blur_beside_blur_auto(tmp_path):
    svg, said = draw(tmp_path, f"API_KEY={KEY}\nhost: corp\n", "--blur-auto", "--blur", "corp", "--blur", "nowhere", "ssh -p corp")
    assert rows(svg)[1:] == ["❯ ssh -p ####", f"API_KEY={'#' * len(KEY)}", "host: ####"]
    assert said.splitlines()[1:] == ["pyclishot: --blur hides nothing: its text number 2 is written nowhere in the picture"]


@betterleaks
def test_the_example_is_reproduced(tmp_path):
    svg, _ = draw(tmp_path, (ENV / "env.ansi").read_text(encoding="utf-8"), "--blur-auto", "cat .env", name="shot.png")
    assert svg.read_bytes() == (ENV / "env.svg").read_bytes()
    with Image.open(tmp_path / "shot.png") as png, Image.open(ENV / "env.png") as expected:
        assert png.size == expected.size
        assert max(ImageStat.Stat(ImageChops.difference(png.convert("RGBA"), expected.convert("RGBA"))).mean) < 1


@betterleaks
def test_a_command_of_a_known_tool_is_read_with_its_rules_and_with_the_ones_of_betterleaks(tmp_path):
    svg, said = draw(tmp_path, f"API_KEY={KEY}\n", "--blur-auto", "-t", "x", "nxc smb h -p Winter-26 -x 'type .env'")
    assert rows(svg)[1:] == ["❯ nxc smb h -p ######### -x 'type .env'", f"API_KEY={'#' * len(KEY)}"]
    assert said.splitlines() == [f"pyclishot: --blur-auto (nxc, betterleaks) found 1 x generic-api-key, 1 x password: {LOOK}"]


@betterleaks
def test_the_example_of_a_known_tool_is_the_same_with_betterleaks_and_without_it(tmp_path):
    folder = ENV.parent / "nxc"  # test_nxc.py draws it without
    command = "nxc smb 10.0.0.4 -u alice -p Winter-2026 -M gpp_password -M spider_plus"
    svg, _ = draw(tmp_path, (folder / "nxc.ansi").read_text(encoding="utf-8"), "--blur-auto", command)
    assert svg.read_bytes() == (folder / "nxc.svg").read_bytes()


def test_no_picture_is_drawn_when_the_secrets_cannot_be_looked_for(tmp_path, monkeypatch):
    class BetterleaksError(Exception):
        pass

    def create_scanner(**_):
        raise BetterleaksError("the library cannot be loaded")

    monkeypatch.setitem(sys.modules, "betterleaks_sdk", SimpleNamespace(create_scanner=create_scanner, BetterleaksError=BetterleaksError))
    monkeypatch.setattr(leaks, "sys", SimpleNamespace(platform="linux"))
    with pytest.raises(SystemExit) as end:
        main(["-o", str(tmp_path / "shot.png"), "--blur-auto", "echo hello"])
    assert end.value.code == "pyclishot: error: --blur-auto: Betterleaks cannot look for secrets: the library cannot be loaded"
    assert not list(tmp_path.iterdir())


def test_without_betterleaks_the_option_says_what_to_do_instead_before_a_command_runs(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "betterleaks_sdk", None)
    monkeypatch.setattr(leaks, "sys", SimpleNamespace(platform="linux"))
    with pytest.raises(SystemExit) as end:
        main(["-o", str(tmp_path / "shot.png"), "--blur-auto", f"echo ran > {tmp_path / 'ran'}"])
    assert end.value.code == "pyclishot: error: --blur-auto needs Betterleaks, which is not installed here: give each text to hide with --blur TEXT"
    assert not list(tmp_path.iterdir())


def test_on_windows_the_option_names_the_one_that_works_there(monkeypatch):
    monkeypatch.setattr(leaks, "sys", SimpleNamespace(platform="win32"))
    with pytest.raises(leaks.Refused, match="no Python package for Windows: give each text to hide with --blur TEXT"):
        leaks.package()
