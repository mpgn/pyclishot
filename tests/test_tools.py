"""What --blur-auto and --blur-target do with the tools that have rules of their own, whatever the tool: each one has its own file of tests."""

import re

import pytest
from test_blur import draw, rows

from pyclishot import leaks
from pyclishot.blur import Blur
from pyclishot.cli import main
from pyclishot.svg import HIDDEN
from pyclishot.terminal import windows
from pyclishot.tools import Rules, known

pytestmark = pytest.mark.usefixtures("no_betterleaks")

COMMIT = "5f3c9a1e" * 5
LOOK = "look at the picture before you post it"


def places(command, text, target=False):
    """The text, a command or what it prints, with a # for each character that the rules of its tool hide at its place."""
    out = list(text)
    for start, end in Rules([(command, "" if text == command else text)], target=target).places(command, text):
        out[start:end] = "#" * (end - start)
    return "".join(out)


def braced(text):
    """The text with a # for each character between braces: what a test expects of the same text without them."""
    return re.sub(r"\{([^{}]*)\}", lambda value: "#" * len(value[1]), text)


def saved(folder, *outputs):
    """Outputs that are saved in files, as pyclishot takes them after a command."""
    for number, output in enumerate(outputs):
        (folder / str(number)).write_text(output, encoding="utf-8")
    return [f"@{folder / str(number)}" for number in range(len(outputs))]


@pytest.fixture
def betterleaks_finds_nothing(monkeypatch, no_betterleaks):
    """Betterleaks for the commands that no other rule knows, without its engine."""
    monkeypatch.setattr(leaks, "package", lambda: None)
    monkeypatch.setattr(leaks, "secrets", lambda texts: ([], {}))


@pytest.mark.usefixtures("betterleaks_finds_nothing")
def test_each_command_of_a_picture_is_read_with_the_rules_of_its_own_tool(tmp_path):
    first, second = saved(tmp_path, f"bob:{COMMIT}\n", f"commit {COMMIT[::-1]}\nPassword: none\n")
    main(["-o", str(tmp_path / "shot.svg"), "--blur-auto", "-t", "x", "nxc smb h -p abc", first, "git log -p abc", second])
    assert [row for row in rows(tmp_path / "shot.svg")[1:] if row] == [
        "❯ nxc smb h -p ###",
        f"bob:{'#' * 40}",
        "❯ git log -p abc",
        f"commit {COMMIT[::-1]}",
        "Password: none",
    ]


@pytest.mark.usefixtures("betterleaks_finds_nothing")
def test_a_secret_that_a_tool_tells_is_hidden_in_the_other_commands_too(tmp_path):
    first, second = saved(tmp_path, "ok\n", "Winter-26 is old\n")
    main(["-o", str(tmp_path / "shot.svg"), "--blur-auto", "-t", "x", "nxc smb h -p Winter-26", first, "cat notes.txt", second])
    assert [row for row in rows(tmp_path / "shot.svg")[1:] if row] == ["❯ nxc smb h -p #########", "ok", "❯ cat notes.txt", "######### is old"]


@pytest.mark.usefixtures("betterleaks_finds_nothing")
def test_a_title_that_names_a_tool_is_read_with_its_rules(tmp_path, capsys):
    svg = draw(tmp_path, "Winter-26 is old\n", "--blur-auto", "-t", "nxc smb h -p Winter-26", "./scan.sh")
    assert rows(svg) == ["nxc smb h -p •••••••••", "❯ ./scan.sh", "######### is old"]
    assert capsys.readouterr().err == f"pyclishot: --blur-auto (nxc, betterleaks) found 1 x password: {LOOK}\n"


@pytest.mark.parametrize(
    ("command", "names"),
    [
        ("nxc smb h", ["nxc"]),
        ("NetExec smb h", ["nxc"]),
        ("cd lab && sudo /opt/nxc.exe smb h", ["nxc"]),
        ("ls ~/.nxc -l", []),
        ("my-nxc smb h", []),
        ("bloodyAD -k get object bob", ["bloodyAD"]),
        ("cd bloodyAD && ls", ["bloodyAD"]),  # more is hidden than needed, and pyclishot says which rules it used
        ("my-bloodyad -k get object bob", []),
        ("nxc smb h; python3 bloodyAD.py -k get object bob", ["nxc", "bloodyAD"]),
        ("nxcdb -h", []),
        ("git log", []),
    ],
)
def test_a_tool_is_known_by_its_name_in_the_command(command, names):
    assert [tool.name for tool in known(command)] == names


def test_without_betterleaks_a_command_that_no_rule_knows_is_refused_before_it_runs(tmp_path):
    with pytest.raises(SystemExit) as end:
        main(["-o", str(tmp_path / "shot.svg"), "--blur-auto", "nxc smb h", f"echo ran > {tmp_path / 'ran'}"])
    assert end.value.code == "pyclishot: error: Betterleaks is missing" and not (tmp_path / "ran").exists()


def test_a_hidden_command_that_no_rule_knows_does_not_need_betterleaks(tmp_path, capsys):
    main(["-o", str(tmp_path / "shot.svg"), "--blur-auto", "--hidden", "1", "cd .", "nxc smb h -p Winter-26", *saved(tmp_path, "ok\n")])
    assert capsys.readouterr().err == f"pyclishot: --blur-auto (nxc) found 1 x password: {LOOK}\n"


@pytest.mark.parametrize("window", [[], ["--light"]])
def test_the_target_is_hidden_for_any_command_and_the_secrets_stay(tmp_path, capsys, window):
    svg = draw(tmp_path, "PING 192.0.2.7 from 127.0.0.1, not 0.0.0.0\n", *window, "--blur-target", "-t", "to 192.0.2.7", "ping -p ff 192.0.2.7")
    assert rows(svg) == ["to •••••••••", "❯ ping -p ff #########", "PING ######### from 127.0.0.1, not 0.0.0.0"]
    assert "192.0.2.7" not in svg.read_text(encoding="utf-8")
    assert capsys.readouterr().err == f"pyclishot: --blur-target found 1 x address: {LOOK}\n"


@pytest.mark.parametrize("address", ["192.0.2.7", "fe80::1ff:fe23"])
@pytest.mark.parametrize("window", [[], ["--light"]])
def test_an_address_at_the_edge_of_the_window_is_hidden_whatever_the_next_line_starts_with(tmp_path, window, address):
    signs = "#" * len(address)
    for size in range(17, 23):  # the line before the address, around the 20 columns of the window
        after = rows(draw(tmp_path, f"{'a' * size}\n{address} up\n", *window, "--cols", "20", "--blur-target", "-t", "x", "show"))[2:]
        assert after[-1] == f"{signs} up" and "".join(after) == f"{'a' * size}{signs} up", size
        before = rows(draw(tmp_path, f"{'a' * (size - len(address))} {address}\nhost up\n", *window, "--cols", "20", "--blur-target", "-t", "x", "show"))[2:]
        assert "".join(before).replace(" ", "") == f"{'a' * (size - len(address))}{signs}hostup", size
    # and one that goes on at the next line
    assert rows(draw(tmp_path, f"{'a' * 14} {address} up\n", *window, "--cols", "20", "--blur-target", "-t", "x", "show"))[2:] == [
        f"{'a' * 14} #####",
        f"{signs[5:]} up",
    ]


@pytest.mark.parametrize("blank", [" ", "  "])
def test_a_command_that_the_window_cuts_anywhere_hides_its_target_and_its_password(blank):
    command = "nxc ldap 192.0.2.7 -d corp.example -u bob -p zq --shares".replace(" ", blank)
    expected = f"❯nxcldap{'#' * 9}-d{'#' * 12}-ubob-p##"
    blur = Blur(places=Rules([(command, "ok")], target=True).places)
    for cols in range(20, 90):
        (lines,) = windows([[(command, "ok")]], cols=cols, blur=blur)
        shown = "".join(text for line in lines[:-1] for text, _, _ in line).replace(HIDDEN, "#").replace(" ", "")
        assert shown.startswith(expected), cols  # --shares is hidden too where the password before it ends at the edge


def test_an_address_that_the_title_alone_holds_is_hidden_and_counted(tmp_path, capsys):
    assert rows(draw(tmp_path, "ok\n", "--blur-target", "--social", "192.0.2.7", "date"))[1] == "•••••••••"
    assert capsys.readouterr().err == f"pyclishot: --blur-target found 1 x address: {LOOK}\n"


def test_a_domain_that_no_option_gives_is_found_as_ldap_writes_it():
    text = "CN=bob,DC=north,DC=corp,DC=example is NORTH\\bob, bob@corp.example"
    assert places("nxc ldap h", text, target=True) == braced("CN=bob,{DC=north,DC=corp,DC=example} is {NORTH}\\bob, bob@{corp.example}")
    assert places("ldapsearch", text, target=True) == text


def test_the_target_of_a_known_tool_is_its_domain_too(tmp_path, capsys):
    svg = draw(tmp_path, "CN=bob,DC=corp,DC=example\n", "--blur-target", "-t", "x", "nxc ldap 192.0.2.7 -d corp.example -p Winter-26")
    assert rows(svg)[1:] == ["❯ nxc ldap ######### -d ############ -p Winter-26", "CN=bob,##################"]
    assert capsys.readouterr().err == f"pyclishot: --blur-target found 1 x address, 1 x domain: {LOOK}\n"


def test_a_picture_with_no_target_is_the_one_of_no_option(tmp_path, capsys):
    plain, blurred = (draw(tmp_path, "at 10:00:00, version 10.0.17763.1\n", *option, "date", name=f"{len(option)}.svg") for option in ([], ["--blur-target"]))
    assert plain.read_bytes() == blurred.read_bytes()
    assert capsys.readouterr().err == f"pyclishot: --blur-target found no address and no domain: {LOOK}\n"
