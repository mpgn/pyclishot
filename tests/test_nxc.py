"""What --blur-auto and --blur-target hide in the commands and the lines of NetExec. The lines have the shapes of its code, and invented values."""

import re
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageStat
from test_blur import draw, rows
from test_tools import braced, places

from pyclishot.cli import main

pytestmark = pytest.mark.usefixtures("no_betterleaks")

NT, LM = "5f3c9a1e" * 4, "0b7d42c6" * 4
AES = NT + LM
START = "SMB         192.0.2.10      445    DC01             "


def shown(text, target=False):
    """The text with a # for each character that is hidden at its place: a command of nxc, or what one prints."""
    return places(text if re.search(r"(?i)\b(nxc|netexec)(\.exe)? ", text) else "nxc smb h", text, target)


@pytest.mark.parametrize("window", [[], ["--light"]])
def test_the_password_of_a_command_is_hidden_there_and_in_what_nxc_prints(tmp_path, capsys, window):
    output = f"{START}[*] Windows Server 2022 (name:DC01) (domain:corp.example)\n{START}[+] corp.example\\alice:Winter-26 (Pwn3d!)\n"
    svg = draw(tmp_path, output, *window, "--blur-auto", "nxc smb 192.0.2.10 -u alice -p Winter-26 --shares")
    assert rows(svg) == [
        "nxc smb 192.0.2.10 -u alice -p ••••••••• --shares",
        "❯ nxc smb 192.0.2.10 -u alice -p ######### --shares",
        f"{START}[*] Windows Server 2022 (name:DC01) (domain:corp.example)",
        f"{START}[+] corp.example\\alice:######### (Pwn3d!)",
    ]
    assert "Winter-26" not in svg.read_text(encoding="utf-8")
    assert capsys.readouterr().err == "pyclishot: --blur-auto (nxc) found 1 x password: look at the picture before you post it\n"


def test_the_target_is_hidden_with_the_secrets_when_it_is_asked_for(tmp_path):
    output = f"{START}[*] Windows Server 2022 (name:DC01) (domain:corp.example)\n{START}[+] corp.example\\alice:Winter-26 (Pwn3d!)\n"
    svg = draw(tmp_path, output, "--blur-auto", "--blur-target", "-t", "corp", "nxc smb 192.0.2.10 -u alice -p Winter-26")
    start = START.replace("192.0.2.10", "##########")
    assert rows(svg) == [
        "••••",
        "❯ nxc smb ########## -u alice -p #########",
        f"{start}[*] Windows Server 2022 (name:DC01) (domain:############)",
        f"{start}[+] ############\\alice:######### (Pwn3d!)",
    ]


@pytest.mark.parametrize(
    "command",
    [
        "nxc smb h -u a -p {Winter-26} --shares",
        "nxc smb h -u a -p '{two words}' --shares",
        'netexec smb h -u a -p {"say \\"x\\""}',  # with quotes of the shell in it, all that is written is hidden
        "nxc smb h -u a -p {first} {second} --continue-on-success",
        "nxc smb h -u a -p{Winter-26}",
        "nxc smb h -u a -p={Winter-26}",
        "nxc smb -u a -p{Winter-26} h",  # -p takes nothing more once a password is written against it
        "nxc smb -u a -- h",
        "nxc smb h -u a --password={Winter-26} -k",
        "nxc smb h -u a --pass {Winter-26} --pass-pol",
        "nxc smb h -u a -p {x}",  # one letter: it is hidden here, and not in every word
        "nxc smb h -u a -p ''",
        "nxc smb h -u a -H {" + LM + "}:{" + NT + "} -H hashes.txt",
        "nxc smb h -u a -M change-password -o USER=bob NEWNTHASH={" + NT + "}",
        "nxc ldap h -u a --aesKey {" + AES + "} -k",
        "nxc smb h -u a --pfx-cert a.pfx --pfx-pass {Winter-26}",
        "nxc smb h -u a -M change-password -o USER=bob NEWPASS={Winter-26}",
        "nxc smb h \\\n  -u a \\\n  -p {Winter-26} \\\n  --shares\nssh -p 22 h",
        "nxc smb h -u a -p {Winter-26}; ssh -p 22 h",
        "nxc smb h -u a -p {Winter-26} | tee -p out",
        "uv run nxc smb h -u a -p {Winter-26}",
        "/opt/nxc.exe smb h -u a -p {Winter-26}",
        "nxc smb h -u a -p {it's} --shares",
        "mkdir -p out && ssh -p 22 h && docker run -p 80:80 nginx",
        "nxc-tool -p 22",
        "cat nxc.log -H x",
        "nxc smb h -u a --pass-pol --password-not-required x",
    ],
)
def test_what_an_option_of_nxc_takes_is_hidden_and_the_other_words_stay(command):
    # a value to hide is written between braces
    expected = braced(command)
    assert shown(re.sub(r"[{}]", "", command)) == expected


@pytest.mark.parametrize(
    "line",
    [
        "[+] corp.example\\alice:{Winter-26} (Pwn3d!)",
        "[+] corp.example\\alice:{two words} (Guest)",
        "[+] corp.example\\john doe:{Winter-26}",
        "[-] corp.example\\alice:{x} STATUS_LOGON_FAILURE ",
        "[-] corp.example\\alice: STATUS_LOGON_FAILURE ",
        "[+] corp.example\\alice from ccache (Pwn3d!)",
        "[+] root:{Winter-26} (Pwn3d!) Linux - Shell access!",
        "[+] root:{Winter-26}  Linux - Shell access!",
        "Administrator:500:{" + LM + "}:{" + NT + "}:::",
        "corp.example\\bob:1103:{" + LM + "}:{" + NT + "}:::",
        "krbtgt:aes256-cts-hmac-sha1-96:{" + AES + "}",
        "krbtgt:des-cbc-md5:{" + NT[:16] + "}",
        "CORP\\DC01$:plain_password_hex:{" + AES * 8 + "}",
        "CORP.EXAMPLE/alice:$DCC2$10240#alice#{" + NT + "}: (2026-12-01 10:00:00)",
        "dpapi_machinekey:0x{" + NT + "abcdef01}",
        "CORP\\svc_sql:{Winter-26}",
        "CORP\\svc_sql:{destiny 26}",
        "(Unknown User):{Winter-26}",
        "ASPNET: {Winter-26}",
        "svc_backup:{two words}",
        "svc@corp.example:{Winter-26}",
        "bob:CLEARTEXT:{Winter-26}",
        " | |--> Answer: {two words}",
        "CORP\\DC01$:{" + LM + "}:{" + NT + "}:::",
        "NL$KM:{" + AES * 2 + "}",
        "bob_history0:1103:{" + LM + "}:{" + NT + "}:::",
        "partner.example (Incoming):rc4_hmac:{" + NT + "}",
        "$krb5tgs$23$*svc$CORP.EXAMPLE$corp.example/svc*${" + NT + "$" + AES * 4 + "}",
        "$krb5tgs$18$svc$CORP.EXAMPLE$*corp.example/svc*${" + NT[:24] + "$" + AES * 4 + "}",
        "$krb5asrep$23$dave@CORP.EXAMPLE:{" + NT + "$" + AES * 4 + "}",
        "Password: {two words}",
        "Passwords: {['Winter-26']}",
        "Password of service 0B3F0C3E-6B0A-4F0E-9C1A-1B2C3D4E5F60: {Winter-26}",
        "Username: CORP\\pool, Password: {Winter-26}",
        "User: bob userPassword: {Winter-26}",
        "Successfully added 'NEW$' with password '{Winter-26}'",
        "Found a cleartext password for: bob:{Winter-26}. Adding to the DB and marking user as owned in BH.",
        "net use /user:bob password={Winter-26} /persistent",
        "[SYSTEM][CREDENTIAL] Domain:batch=TaskScheduler - CORP\\task:{Winter-26}",
        "[bob][GOOGLE CHROME] https://intranet.example/login - bob:{Winter-26}",
        "[bob] https://intranet.example bob:{Winter-26}",
        "[WPA2-PSK] my network - Passphrase: {Winter-26}",
        # an attribute, in the answer to --query
        "ms-Mcs-AdmPwd        {Winter-26}",
        "ms-MCS-AdmPwd        {two words}",
        "userPassword         {b'Winter-26'}",
        "msLAPS-EncryptedPassword {b'\\x01\\x02'}",  # a name that is longer than its column
        # what is no secret
        "[*] Windows 10 / Server 2019 Build 17763 x64 (name:DC01) (domain:corp.example) (signing:True) (SMBv1:False)",
        "[+] Found credentials in \\\\DC01\\SYSVOL\\groups.xml",
        "[+] https://dc01.corp.example/certsrv",
        "[+] Dumped 6 SAM hashes to the database",
        "Minimum password length: 7",
        "[+] Response for object: CN=SRV01,OU=Servers,DC=corp,DC=example",
        "sAMAccountName       SRV01$",
        "ms-Mcs-AdmPwdExpirationTime 134109554721234567",
        "msDS-ManagedPasswordInterval 30",
        "msLAPS-PasswordExpirationTime 134109554721234567",
        "Password Complexity Flags: 000001",
        "Password Last Set: 2026-11-05 10:00:00",
        "Account: gmsa$ NTLM: {" + NT + "}     PrincipalsAllowedToReadPassword: alice",
        "500: CORP\\Administrator (SidTypeUser)",
        " | Question: What was the name of your first pet?",
        "C:\\Windows\\Temp\\notes.txt",
        "1000       rw-      12             /home/bob/notes.txt",  # a file of the target
        "S-1-5-21-1004336348-1177238915-682003330-500",
        "C:\\Users\\alice\\Desktop\\notes.txt",
    ],
)
def test_a_secret_that_a_line_of_nxc_tells_is_hidden_and_the_rest_of_the_line_stays(line):
    expected = braced(line)
    assert shown(START + re.sub(r"[{}]", "", line)) == START + expected


def test_the_password_of_laps_is_hidden_and_the_account_beside_it_stays():
    line = f'{START}msLAPS-Password      {{"n":"Administrator","t":"1dc5a7e2b9c0d14","p":"Winter-26"}}'
    assert shown(line) == line.replace("Winter-26", "#########")


def test_the_modules_that_write_a_password_their_own_way_have_their_own_rule():
    laps = START.replace("SMB ", "LAPS")
    assert shown(f"{laps}Computer:SRV01$ User:                Password:Winter-26") == f"{laps}Computer:SRV01$ User:                Password:#########"
    remote = START.replace("SMB      ", "MREMOTENG")
    assert shown(f"{remote}srv:192.0.2.9 - CORP\\bob:Winter-26") == f"{remote}srv:192.0.2.9 - CORP\\bob:#########"
    veeam = START.replace("SMB  ", "VEEAM")
    assert shown(f"{veeam}{'Username':<40} {'Password':<40} Description") == f"{veeam}{'Username':<40} {'Password':<40} Description"
    assert shown(f"{veeam}{'CORP/backup':<40} {'Winter-26':<40} main") == f"{veeam}{'CORP/backup':<40} {'#########':<40} main"
    questions = START.replace("SMB        ", "SECURITY...")
    assert shown(f"{questions}bob - What was your first pet?: Rex the dog") == f"{questions}bob - What was your first pet?: ###########"
    lsassy = START.replace("SMB   ", "LSASSY")
    assert shown(f"{lsassy}CORP\\frank Winter-26") == f"{lsassy}CORP\\frank #########"


@pytest.mark.parametrize(
    "text",
    [
        "nxc smb {192.0.2.0}/24 -d {corp.example}",
        "(domain:{north.corp.example}) {NORTH}\\a {corp.example} {CORP}\\b dc1.{north.corp.example} {DC=north,DC=corp,DC=example} corporate north-wind",
        "http://{192.0.2.7}:8080 srv:{192.0.2.9} {192.0.2.1}-20 {fe80::1} {2001:db8::1}",
        "/tmp/DC01_{192.0.2.10}_2026-12-23_101112.txt",
        "at 10:00:00, version 10.0.17763.1, 1.2.3.4.5, a:::",
    ],
)
def test_the_addresses_and_the_names_of_the_domain_are_hidden_as_the_target(text):
    plain = re.sub(r"[{}]", "", text)
    assert shown(plain, target=True) == braced(text)
    assert shown(plain) == plain


def test_a_password_of_one_letter_is_hidden_at_its_place_in_the_title_the_command_and_the_output(tmp_path):
    svg = draw(tmp_path, f"{START}[-] corp\\box:x STATUS_LOGON_FAILURE\n", "--blur-auto", "nxc smb h -u box -p x")
    assert rows(svg) == ["nxc smb h -u box -p •", "❯ nxc smb h -u box -p #", f"{START}[-] corp\\box:# STATUS_LOGON_FAILURE"]


def test_a_password_is_hidden_without_the_brackets_that_a_line_writes_around_it(tmp_path):
    svg = draw(tmp_path, f"{START}Passwords: ['Winter-26']\n{START}net user bob Winter-26\n", "--blur-auto", "nxc smb h")
    assert rows(svg)[2:] == [f"{START}Passwords: #############", f"{START}net user bob #########"]


def test_a_password_is_hidden_wherever_it_is_written_unless_it_is_too_short_for_that(tmp_path):
    for number, (password, line) in enumerate([("Winter-26", "net user bob #########"), ("bob", "net user bob bob")]):
        svg = draw(tmp_path, f"net user bob {password}\n", "--blur-auto", f"nxc smb h -u a -p {password}", name=f"{number}.svg")
        assert rows(svg)[1:] == [f"❯ nxc smb h -u a -p {'#' * len(password)}", line]


def test_a_line_as_wide_as_the_terminal_or_wider_is_not_read_with_the_next_one(tmp_path):
    # 119 columns and more: one that was cut at the width of the window goes on at the next line, and these do not
    lines = [f"{START}{'x' * columns} - CORP\\bob:Winter-26" for columns in (40, 45, 46, 47, 60)]
    svg = draw(tmp_path, "\n".join(f"{line}\n{START}[*] done" for line in lines) + "\n", "--blur-auto", "nxc smb h")
    assert [row.rstrip() for row in rows(svg)[2:]] == [row for line in lines for row in (line.replace("Winter-26", "#########"), f"{START}[*] done")]


@pytest.mark.parametrize("cut", [["--cols", "80"], ["--cols", "100"], ["--cols", "130"], []])
def test_a_hash_that_the_window_cuts_is_hidden_on_all_its_lines(tmp_path, cut):
    svg = draw(tmp_path, f"{START}$krb5asrep$23$dave@CORP.EXAMPLE:{NT}${AES * 5}\n", *cut, "--blur-auto", "nxc ldap h --asreproast out")
    told = "".join(rows(svg)[2:])
    assert told.replace("#", "") == f"{START}$krb5asrep$23$dave@CORP.EXAMPLE:" and told.count("#") == len(NT) + 1 + len(AES) * 5


def test_the_hidden_lines_of_head_and_tail_do_not_part_a_secret(tmp_path):
    svg = draw(tmp_path, f"{START}[*] one\n{START}Password: Winter-26\n{START}[*] three\n", "--blur-auto", "--tail", "2", "nxc smb h")
    assert rows(svg)[-2:] == [f"{START}Password: #########", f"{START}[*] three"]


def test_a_picture_with_no_secret_is_the_one_of_no_option(tmp_path, capsys):
    output = f"{START}[*] Windows Server 2022 (name:DC01) (domain:corp.example)\n"
    plain, blurred = (draw(tmp_path, output, *option, "nxc smb h", name=f"{len(option)}.svg") for option in ([], ["--blur-auto"]))
    assert plain.read_bytes() == blurred.read_bytes()
    assert capsys.readouterr().err == "pyclishot: --blur-auto (nxc) found no secret: look at the picture before you post it\n"


@pytest.mark.parametrize(
    "text",
    [
        START + "[+] Dumped 6 hashes to /home/{user}/.nxc/logs/DC01.out of which 5 were added to the database",
        START + "[+] Dumped 9 secrets to /home/{user}/.nxc/logs/DC01.secrets and /home/{user}/.nxc/logs/DC01.cached",
        START + "[+] Dumped 9 secrets to /home/{user}/loot/DC01.secrets and /home/{user}/loot/DC01.cached",  # NXC_PATH gives another folder
        START + "[*] grep -iv disabled /home/{user}/.nxc/logs/DC01.out | cut -d ':' -f1",
        START + '[+] Saved share-file metadata to "/Users/{user}/.nxc/modules/nxc_spider_plus/DC01.json".',
        START + "[*] Saved raw output to C:\\Users\\{John Doe}\\.nxc\\logs\\DC01.log",
        START + "[+] File 'win.ini' was downloaded to '/home/{user}/win.ini'",
        START + "[+] Run the following command to use the TGT: export KRB5CCNAME=/home/{user}/alice.ccache",
        START + "[+] Results saved to /home/{user}",
        "nxc smb h -u users.txt \\\n  --log /home/{user}/scan.txt",
        "/home/{user}/.local/bin/nxc smb h -u user",
        "nxc smb h --log /home/{user}/a.txt\nuser of /home/{user}/b.txt, not /home/users/c.txt",
        # what is no path of the user
        START + "[+] Results saved to /tmp/user.json",
        START + "[*] Saved raw output to /root/.nxc/logs/DC01.log",
        START + "C:\\Users\\alice\\Desktop\\notes.txt",
        START + "1000       rw-      12             /home/bob/notes.txt",
        "ls /home/bob",
    ],
)
def test_the_name_of_the_account_is_hidden_in_the_paths_of_the_user_and_only_there(text):
    assert shown(re.sub(r"[{}]", "", text)) == braced(text)


def test_the_name_of_the_account_is_hidden_in_the_picture_and_the_same_word_stays_elsewhere(tmp_path, capsys):
    output = f"{START}[*] every user\n{START}[+] Results saved to /home/user/.nxc/logs/DC01.json\n"
    svg = draw(tmp_path, output, "--blur-auto", "nxc smb h -u user")
    assert rows(svg)[1:] == ["❯ nxc smb h -u user", f"{START}[*] every user", f"{START}[+] Results saved to /home/####/.nxc/logs/DC01.json"]
    assert capsys.readouterr().err.startswith("pyclishot: --blur-auto (nxc) found 1 x account in a path: ")


def test_the_columns_of_a_database_are_not_read_as_accounts():
    assert shown(START.replace("SMB  ", "MSSQL") + "name:master") == START.replace("SMB  ", "MSSQL") + "name:master"


@pytest.mark.parametrize(("name", "options"), [("nxc", ["--blur-auto"]), ("nxc-target", ["--blur-auto", "--blur-target"])])
def test_the_example_is_reproduced(tmp_path, name, options):
    folder = Path(__file__).parent.parent / "examples" / "nxc"
    main(["-o", str(tmp_path / "shot.png"), *options, "nxc smb 10.0.0.4 -u alice -p Winter-2026 -M gpp_password -M spider_plus", f"@{folder / 'nxc.ansi'}"])
    assert (tmp_path / "shot.svg").read_bytes() == (folder / f"{name}.svg").read_bytes()
    with Image.open(tmp_path / "shot.png") as png, Image.open(folder / f"{name}.png") as expected:
        assert png.size == expected.size and max(ImageStat.Stat(ImageChops.difference(png.convert("RGBA"), expected.convert("RGBA"))).mean) < 1


@pytest.mark.parametrize(
    "description",
    [
        "temp password {Winter-26}",
        "Password is {Winter!} for now",
        "pwd {Winter26,} ask bob",
        "initial pass = {Winter@home}",
        "mot de passe {Hiver-26}",
        "password for the kiosk is {48151623}",
        "password changed 2026-12-01 10:11:12 to {Winter-26}",
        # what is no secret
        "Built-in account for administering the computer/domain",
        "Password never expires",
        "password changed on 2026-12-01 10:11:12",
        "password changed on 01/12/2026.",
        "password of 12 characters",
        "Passwordless kiosk, room B-204",
        "Backup of srv-2026",
    ],
)
@pytest.mark.parametrize(
    "line",
    [
        f"{START}{'bob':<30}{'2026-12-01 10:11:12':<20}{'0':<8}%s ",  # --users of smb
        f"{START.replace('SMB ', 'LDAP')}{'bob':<30}{'<never>':<20}{'0':<9}%s",  # --users of ldap
        f"{START.replace('SMB        ', 'GET-DESC...')}User: {'bob':<20} description: %s",
        f"{START.replace('SMB         ', 'USER-DESC   ')}User: bob - Description: %s",
    ],
)
def test_a_password_in_the_description_of_a_user_is_hidden_and_the_rest_of_it_stays(line, description):
    assert shown(line % re.sub(r"[{}]", "", description)) == line % braced(description)


def test_the_rules_of_the_passwords_of_a_domain_stay_readable():
    for line in ("Password Complexity Flags: 000001", "Maximum password age: 41 days 23 hours 53 minutes", "Minimum password length: 8"):
        assert shown(START + line) == START + line
