"""The rules for NetExec. Each one reads one shape of line, taken from its code: a line that it changes, or that a new module prints, needs its rule."""

import re
from collections.abc import Iterator

from .base import ATTRIBUTE, HASH, HEXADECIMAL, HOME, IN_HOME, IN_SENTENCE, LAPS, PASSWORD, TICKET, Place, Tool, Word, options, secret

OF_MODULE = re.compile(r"\w*(?:PASS|PASSWORD)=", re.IGNORECASE)  # what the option -o of a module takes: NEWPASS=...

LINE = r"^[\w.+-]{2,14} +\S+ +\d+ +\S+ ++"  # what each line of nxc starts with: the protocol or the module, the address, the port and the name
STATUS = r"\[[*+!-]\]"  # the sign that a line of nxc may have after that
# what nxc writes after the password of a login: what is not known here is hidden with the password
AFTER = (
    r"(?: +(?:\((?:Pwn3d!|Guest|keyfile: |Response:)|(?:STATUS|KDC_ERR|KRB|LDAP|USER_ACCOUNT)_|- Anonymous Login!|Error[: ]|Could not |Connection timed out"
    r"|Key type rejected|Incompatible SSH peer)[^\n]*|  [^\n]*(?:Linux|Windows|Network Devices)[^\n]*)? *$"
)
# a line of a dump that tells a hash or a key, and says which one: the rule of the hashes leaves that name readable
KEYED = r"(?!aes\d+-cts|des-cbc|rc4_hmac|plain_password_hex:|CLEARTEXT:|\$DCC2\$|(?:\d+:|0x)?[0-9a-fA-F]{32,}(?!\w))"
RULES = tuple(
    (kind, re.compile(rule, re.MULTILINE))
    for kind, rule in (
        (HASH, r"des-cbc-md5:([0-9a-fA-F]{16})(?!\w)"),
        (TICKET, r"\$(?:krb5\w+|sntp-ms)[^\n]*?[$:*]([0-9a-fA-F]{24,}\S*)"),  # the account before it stays
        # [+] DOMAIN\user:password (Pwn3d!), and user:password alone for ssh, ftp and others
        (PASSWORD, LINE + r"\[[+-]\] +(?:[^\\:\n]*\\[^\\:\n]+|[^\s\\:]+):(?!//|\\)(\S[^\n]*?)" + AFTER),
        # DOMAIN\user:password, in the dump of a memory (procdump, nanodump) or of the LSA secrets
        (PASSWORD, LINE + r"(?!\[)(?:[^\\:\n]*\\[^\\:\n]+|\(Unknown User\)|ASPNET(?=: )|[^\s:]+:CLEARTEXT): ?" + KEYED + r"(\S[^\n]*?) *$"),
        # user:password, for a service of a local account. Others print the name of a column or of a machine that way
        (PASSWORD, "(?!MSSQL|PSQL|LAPS|MREMOTENG)" + LINE + r"(?!\[|\d+:)[^\s\\:]+:(?!//|\\)" + KEYED + r"(\S[^\n]*?) *$"),
        (PASSWORD, r"\|--> Answer: +(\S[^\n]*?) *$"),  # the security questions, in the LSA secrets then in the lines of their module
        (PASSWORD, r"^SECURITY\.\.\. +\S+ +\d+ +\S+ +(?!\[)[^\n]*?: +(\S[^\n]*?) *$"),
        (PASSWORD, r"^LSASSY +\S+ +\d+ +\S+ +(?!\[)[^\\\n]*\\\S+ +(\S[^\n]*?) *$"),
        (PASSWORD, r"^VEEAM +\S+ +\d+ +\S+ +(?!\[|Username|-----)\S[^\n]*? {2,}(\S[^\n]*?)(?: {2,}|$)"),
        # [user][KIND] target - account:password, and [user] address account:password: DPAPI, the browsers, wifi
        (PASSWORD, LINE + "(?!" + STATUS + r")\[[^\n]*?\] [^\n]*? - [^\n:]*: ?(\S[^\n]*?) *$"),
        (PASSWORD, LINE + "(?!" + STATUS + r")\[[^\]\n]+\] (?:\S+ )?[^\s:]+: ?(\S[^\n]*?) *$"),
        (PASSWORD, LINE + r"[^\s:]+:\S+ - [^\\:\n]*\\[^\\:\n]+:(\S[^\n]*?) *$"),  # mRemoteNG
        # Password: ..., up to the end of the line: a password may hold blanks. The rules of a password, "password length: 7", are not one
        (PASSWORD, r"(?i)(?:(?<!read)passwords?|(?<!\w)(?:pass|passwd|pwd|passphrase))['\"]? *: *(\S[^\n]*?) *$"),
        (PASSWORD, r"(?i)passw(?:or)?d=(\S+)"),
        # the description of a user: in the table of --users, after a date and a count, and in the lines of the modules get-desc-users and user-desc
        (PASSWORD, LINE + r"(?!\[)\S[^\n]*?(?:\d{4}-\d\d-\d\d \d\d:\d\d:\d\d|<never>) +\d+ +" + IN_SENTENCE),
        (PASSWORD, LINE + r"User: [^\n]*?(?i:description): " + IN_SENTENCE),
        (PASSWORD, LINE + rf"(?i:{ATTRIBUTE}) +(\S[^\n]*?) *$"),  # an attribute that --query asks for, and its value
        (PASSWORD, LAPS),
        (PASSWORD, r"Password of service [^\n:]+: (\S[^\n]*?) *$"),
        (PASSWORD, r"(?:with password|password of [^\n]+ to) ['\"]([^\n]+?)['\"](?=\s|$)"),
        (PASSWORD, r"cleartext password for: [^\n:]+:([^\n]+?)\. Adding"),
    )
)


def given(words: list[Word]) -> Iterator[Place]:
    """The passwords of a command: -p takes several of them, and the option -o of a module takes PASSWORD=...

    A hash and a key are found by their shape: -H and --aesKey are not here, and the name of a file that is given to them stays.
    """
    yield from options(words, "-p", "--password", "--pfx-pass", several=True)
    for word in words:
        if name := OF_MODULE.match(word.text):
            yield from secret(word, name.end())


NXC = Tool(
    "nxc",
    re.compile(r"(?<![\w.-])(?:nxc|netexec|crackmapexec|cme)(?:\.py|\.exe)?(?=\s)", re.IGNORECASE),
    given,
    ((HASH, HEXADECIMAL), *RULES),
    saved=(
        re.compile(HOME + r"([^/\\\n'\"]+)[/\\]\.nxc\b"),  # the folder where it keeps what it found
        re.compile(
            LINE + r"[^\n]*?(?i:sav|writ|dump|download|transfer|copi|copy|back|mov|stor|retain)[^\n]*? (?:to|in|at):? ['\"]?" + IN_HOME,
            re.MULTILINE,
        ),
    ),
    domain=re.compile(r"\(domain:([^)\s]+)\)"),  # in the first line that it prints for a machine
)
