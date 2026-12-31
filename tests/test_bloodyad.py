"""What --blur-auto and --blur-target hide in the commands and the lines of bloodyAD. The lines have the shapes of its code, and invented values."""

import re
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageStat
from test_blur import draw, rows
from test_tools import braced, places

from pyclishot.cli import main

pytestmark = pytest.mark.usefixtures("no_betterleaks")

NT = "5f3c9a1e" * 4
ASK = "bloodyAD --host dc01.corp.example -d corp.example -u alice"


@pytest.mark.parametrize(
    "command",
    [
        f"{ASK} -p {{Winter-26}} get object bob",  # one word, and not the ones after it as nxc takes them
        f"{ASK} --password={{Winter-26}} get object bob",
        f"{ASK} -p '{{two words}}' set password bob '{{new one}}'",
        f"{ASK} -p :{{{NT}}} get object bob".replace(":{", "{:"),
        f"{ASK} -p {{x}} set password bob {{y}}",
        f"{ASK} -k set password bob {{Spring-27}} --oldpass {{Winter-26}}",
        f"{ASK} -k set password --oldpass {{Winter-26}} --stealth bob {{Spring-27}}",
        f"{ASK} -k set password bob --oldp={{Winter-26}} {{Spring-27}}",
        f"{ASK} -k add computer PC1 {{Spring-27}} --ou OU=Lab",
        f"{ASK} -k add user --ou OU=Lab carol {{Spring-27}}",
        f"{ASK} -k add user carol -H dc01 {{Spring-27}}",
        "bloodyad.py -H 192.0.2.10 -k add groupMember admins bob",  # -H is the machine, and no hash
        f"{ASK} -k set object bob description -v password",
        f"{ASK} -k set object bob servicePrincipalName -v HOST/srv01 -v HOST/srv02",
        f"{ASK} -k set object bob userPassword -v {{Spring-27}}",
        f"{ASK} -k set object -v '{{two words}}' bob 'unicodepwd' --raw",
        f"{ASK} -v DEBUG -k set object bob userPassword -v{{one}} -v {{two}}",  # the first -v is the one of bloodyAD
        f"{ASK} -k set object bob ms-Mcs-AdmPwdExpirationTime -v 0",
        f"{ASK} -k set password bob",
        f"{ASK} -k set Password bob {{Spring-27}}",
        f"{ASK} -k set password bob -- {{Spring-27}}",
        f"{ASK} -k set password bob {{new}} {{one}}",  # a password with a blank, and no quotes around it
    ],
)
def test_a_password_that_a_command_is_given_is_hidden_and_the_other_words_stay(command):
    plain = re.sub(r"[{}]", "", command)
    assert places(plain, plain) == braced(command)


@pytest.mark.parametrize(
    "line",
    [
        "ms-Mcs-AdmPwd: {two words}",
        "unicodePwd.0: {Winter-26}",
        "msDS-ManagedPassword.NT: {" + NT + "}",
        "msDS-ManagedPassword.B64ENCODED: {a2/9+x8Kq==}",
        "NT: {" + NT + "}",
        "description: temp password {Winter-26}",
        "info: pwd {Winter26} until friday",
        "AES256: {" + NT * 2 + "}",
        '  "ms-Mcs-AdmPwd": "{Winter-26}",',
        '    "B64ENCODED": "{a2/9+x8Kq==}"',
        # what is no secret
        "distinguishedName: CN=bob,CN=Users,DC=corp,DC=example",
        "msDS-ManagedPasswordInterval: 30",
        "description: password changed on 2026-12-01 10:11:12",
        "description: Backup of srv-2026",
        "msLAPS-PasswordExpirationTime: 2026-12-23 10:11:12+00:00",
        "ms-Mcs-AdmPwdExpirationTime: 134109554721234567",
        "pwdLastSet: 2026-12-01 10:11:12+00:00",
        "[+] Password changed successfully!",
        "[+] PC1$ created",
        "[-] New password should have at least 8 characters",
    ],
)
def test_a_secret_attribute_is_hidden_and_the_others_stay(line):
    assert places(f"{ASK} -k get object bob", re.sub(r"[{}]", "", line)) == braced(line)


@pytest.mark.parametrize(
    ("line", "hidden"),
    [
        ('msLAPS-Password: {"n":"Administrator","t":"1dc3f0a2b4c5d6e","p":"a,\\"b\\\\}c"}', 'a,\\"b\\\\}c'),
        ('  "msLAPS-Password": "{\\"n\\":\\"Administrator\\",\\"p\\":\\"Winter-26\\"}"', "Winter-26\\"),
        ("[+] e.g. badS4U2proxy 'kerberos+password://corp.example\\alice:Win%40ter@192.0.2.10/?timeout=9' 'HOST/bob@corp.example'", "Win%40ter"),
        ("[+] TGT stored in ccache file /home/user/bob.ccache", "user"),
        ("[+] PKINIT PFX certificate saved at: /home/user/bob.pfx", "user"),
    ],
)
def test_only_the_secret_of_a_longer_value_is_hidden(line, hidden):
    assert line.count(hidden) == 1
    assert places(f"{ASK} -k get object bob", line) == line.replace(hidden, "#" * len(hidden))


def test_the_domain_is_the_one_of_the_server_too():
    command = "bloodyAD --host dc01.corp.example -k get object bob"
    assert places(command, command, target=True) == "bloodyAD --host dc01.############ -k get object bob"
    command = command.replace("example", "lab2")
    assert places(command, command, target=True) == "bloodyAD --host dc01.######### -k get object bob"
    assert places("bloodyAD --host 192.0.2.10 -k get object bob", "0.2.10 is no domain", target=True) == "0.2.10 is no domain"


def test_a_password_is_hidden_in_the_picture_wherever_it_is_written(tmp_path, capsys):
    svg = draw(tmp_path, "\nms-Mcs-AdmPwd: Spring-27\ndescription: Spring-27, bob\n", "--blur-auto", "-t", "x", "bloodyAD -p bob get object PC1")
    assert rows(svg)[1:] == ["❯ bloodyAD -p ### get object PC1", "ms-Mcs-AdmPwd: #########", "description: #########, bob"]
    assert capsys.readouterr().err == "pyclishot: --blur-auto (bloodyAD) found 2 x password: look at the picture before you post it\n"


@pytest.mark.parametrize(("name", "options"), [("bloodyad", ["--blur-auto"]), ("bloodyad-target", ["--blur-auto", "--blur-target"])])
def test_the_example_is_reproduced(tmp_path, name, options):
    folder = Path(__file__).parent.parent / "examples" / "bloodyad"
    start = "bloodyAD --host 10.0.0.4 -d corp.example -u alice -p Winter-2026"
    get = [f"{start} get object 'SRV01$' --attr distinguishedName,dNSHostName,ms-Mcs-AdmPwd", f"@{folder / 'get.ansi'}"]
    main(["-o", str(tmp_path / "shot.png"), *options, "-t", "bloodyAD", *get, f"{start} set password bob Summer-2027", f"@{folder / 'set.ansi'}"])
    assert (tmp_path / "shot.svg").read_bytes() == (folder / f"{name}.svg").read_bytes()
    with Image.open(tmp_path / "shot.png") as png, Image.open(folder / f"{name}.png") as expected:
        assert png.size == expected.size and max(ImageStat.Stat(ImageChops.difference(png.convert("RGBA"), expected.convert("RGBA"))).mean) < 1
