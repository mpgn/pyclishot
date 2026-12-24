"""What the tools that --blur-auto knows have in common: how a command line is read, and what looks the same in the lines of all of them."""

import re
import shlex
from collections.abc import Callable, Iterable, Iterator, Sequence
from ipaddress import ip_address
from typing import NamedTuple

PASSWORD, HASH, TICKET = "password", "hash or key", "Kerberos hash"

WORD = re.compile(r"""(?:'[^'\n]*'|"(?:\\.|[^"\\\n])*"|\\[^\n]|\S)+""")
JOINED = frozenset(("|", "||", "&", "&&", ";", ">", ">>"))  # what ends a command of the shell: the next one may have a -p of its own

# The account of the user, in the paths of the machine that runs the tool: the files that it saves, and the ones that its command names.
# A path of the target is a result, and stays: C:\Users\alice\notes.txt
HOME = r"(?:/home/|/Users/|[A-Za-z]:\\Users\\)"
IN_HOME = r"/(?:home|Users)/([^\s'\"/]+)"
IN_COMMAND = re.compile(HOME + r"([^/\\\s'\"]+)")
CACHE = re.compile(r"\bKRB5\w+=['\"]?" + IN_HOME)  # the command that a tool advises, to use the ticket that it saved
WHOLE = re.compile(r"(?:[^\n]*\\\n)*[^\n]*")  # a command, with the lines where it goes on

HEXADECIMAL = re.compile(r"(?<!\w)(?:0x)?([0-9a-fA-F]{32,})(?!\w)")  # LM, NT, AES, SHA1, the password of a machine
# A password in a sentence, as in the description of an account: "temp password Winter-26". It is the first word after the name of a password
# that has a digit or a sign in it, and that is no date and no time: a password made of letters alone looks like the other words, and stays.
IN_SENTENCE = (
    r"[^\n]*?(?<![^\W_])(?i:passwords?|passwd|pass|pwd|mdp|mot de passe)(?![^\W_])(?:[^\n]*?[\s:=(])"
    r"(?!\d{1,4}(?:[-/:.]\d{1,4}){1,2}[,;.)]?(?!\S))((?=\S*[\d!@#$%&*+=?])\S{4,})"
)
# The attributes of the directory that hold a password or a hash: what each tool writes after the name of one is hidden
ATTRIBUTE = (
    r"(?:unicodePwd|userPassword|unixUserPassword|sambaNTPassword|sambaLMPassword|supplementalCredentials|ms-Mcs-AdmPwd"
    r"|msLAPS-Encrypted(?:DSRM)?Password(?:History)?|msDS-ManagedPassword)"
)
LAPS = r'"p\\?": ?\\?"([^\n]+)"\}'  # the value of msLAPS-Password: {"n":"Administrator","t":"1dc...","p":"the password"}
IN_DIRECTORY = re.compile(r"\bDC=([\w-]+(?:,DC=[\w-]+)+)", re.IGNORECASE)  # a domain, as LDAP writes it
ADDRESSES = (
    re.compile(r"(?<![A-Za-z\d.])\d{1,3}(?:\.\d{1,3}){3}(?![A-Za-z\d]|\.\d)"),  # DC01_192.0.2.10_2026-12-23 is the name of a file of nxc
    re.compile(r"(?<![\w.:])[0-9a-fA-F]*:[0-9a-fA-F:]*:[0-9a-fA-F:.]*(?![\w:])"),  # IPv6: what ip_address() does not read is left
)


class Word(NamedTuple):
    """A word of a command line, as it is written, and where."""

    text: str
    start: int


class Place(NamedTuple):
    """Where a text holds a secret."""

    start: int
    end: int
    kind: str
    value: str  # the same, as the tool reads it: without the quotes of the shell


class Tool(NamedTuple):
    """A tool that --blur-auto knows: what its commands are given, and what its lines tell."""

    name: str
    command: re.Pattern[str]  # its name in a command line, up to its first option
    given: Callable[[list[Word]], Iterator[Place]]  # the secrets in the words of a command, the ones after its name
    rules: Sequence[tuple[str, re.Pattern[str]]]  # the secrets in its lines: the kind of each one, and a pattern whose group is the secret
    saved: Sequence[re.Pattern[str]] = ()  # the lines that tell where it saves a file: the group is the account of the user in the path
    domain: re.Pattern[str] | None = None  # the line that names a domain, when it is not written as LDAP does


def commands(text: str, name: re.Pattern[str]) -> Iterator[list[Word]]:
    """The words of each command of a tool in a text, without the name of the tool. A command that ends with a backslash goes on at the next line."""
    for match in name.finditer(text):
        words, end, on = [], match.end(), False
        for word in WORD.finditer(text, end):
            if ("\n" in text[end : word.start()] and not on) or word[0] in JOINED:
                break
            end, on = word.end(), word[0] == "\\"
            if not on:
                words.append(Word(word[0].removesuffix(";"), word.start()))
            if word[0].endswith(";"):
                break
        yield words


def secret(word: Word, after: int = 0) -> Iterator[Place]:
    """The password that a word holds, from its character `after`. The quotes around it stay."""
    text, start = word.text[after:], word.start + after
    try:
        value = "".join(shlex.split(text))
    except ValueError:  # a quote that is not closed
        value = text
    if len(text) > 1 and text[0] in "'\"" and text.find(text[0], 1) == len(text) - 1:
        text, start = text[1:-1], start + 1
    if text:
        yield Place(start, start + len(text), PASSWORD, value)


def options(words: Iterable[Word], *names: str, several: bool = False) -> Iterator[Place]:
    """What the options `names` of a command are given: the next word, or all the words up to the next option with `several`."""
    taking = False
    for word in words:
        name, equals, _ = word.text.partition("=")
        if word.text.startswith("--"):  # --pass is --password
            taking = len(name) > 2 and any(option.startswith(name) for option in names)
            after = len(name) + 1 if equals else 0
        elif word.text.startswith("-") and len(word.text) > 1:
            taking = word.text[:2] in names
            after = (3 if word.text[2:3] == "=" else 2) if len(word.text) > 2 else 0  # -pSECRET and -p=SECRET
        else:
            if taking:
                yield from secret(word)
            taking = taking and several
            continue
        if taking and after:
            yield from secret(word, after)
            taking = False


def secrets(tool: Tool, text: str) -> Iterator[Place]:
    """Where a text holds a secret of a tool: one may be told by several rules."""
    for words in commands(text, tool.command):
        yield from tool.given(words)
    for kind, rule in tool.rules:
        for match in rule.finditer(text):
            yield Place(*match.span(1), kind, match[1])


def accounts(tool: Tool, text: str) -> set[str]:
    """The names of account that the paths of the user tell in a text: in the commands of a tool, and in the lines that say where it saves a file."""
    lines = (WHOLE.match(text, text.rfind("\n", 0, name.start()) + 1) for name in tool.command.finditer(text))
    return {name for rule in (*tool.saved, CACHE) for name in rule.findall(text)} | {name for line in lines if line for name in IN_COMMAND.findall(line[0])}


def domains(tool: Tool, text: str) -> set[str]:
    """The domains that a tool names in a text, or is given."""
    given = {place.value for words in commands(text, tool.command) for place in options(words, "-d", "--domain")}
    told = set(tool.domain.findall(text)) if tool.domain else set()
    return given | told | {re.sub("(?i),DC=", ".", name) for name in IN_DIRECTORY.findall(text)}


def named(domains: Iterable[str]) -> re.Pattern[str] | None:
    """What finds the names of some domains: corp.example is written CORP and DC=corp,DC=example too, and has the name of its parent in it."""
    forms: set[str] = set()
    for domain in domains:
        labels = domain.strip(".").split(".")
        for first in range(max(1, len(labels) - 1)):
            forms |= {".".join(labels[first:]), ",".join(f"DC={label}" for label in labels[first:]), labels[first]}
    if not (written := "|".join(map(re.escape, sorted(filter(None, forms), key=len, reverse=True)))):
        return None
    return re.compile(rf"(?<![\w-])(?:{written})(?![\w-])", re.IGNORECASE)


def addresses(text: str) -> Iterator[re.Match[str]]:
    """The IP addresses in a text. The time 10:00:00 is none, and neither is the version 10.0.17763.1. 127.0.0.1 tells nothing, and is left."""
    for match in (match for pattern in ADDRESSES for match in pattern.finditer(text)):
        try:
            address = ip_address(match[0])
        except ValueError:
            continue
        if not address.is_loopback and not address.is_unspecified:
            yield match
