"""The tools that --blur-auto knows: each one has its rules in a file of this folder, and is added to KNOWN.

A tool is known by its name in the command. Its rules read that command and what it prints, and nothing else in the picture: `-p` is a
password for one tool and a port for another one.
"""

import re
from collections.abc import Iterable, Iterator, Sequence

from ..leaks import SHORTEST, parts
from .base import HOME, Tool, accounts, addresses, domains, named, secrets
from .bloodyad import BLOODYAD
from .nxc import NXC

KNOWN = (NXC, BLOODYAD)


def known(command: str) -> list[Tool]:
    """The tools that a command runs, among the ones that have rules here."""
    return [tool for tool in KNOWN if tool.command.search(command)]


class Rules:
    """What the rules of the tools hide in a picture.

    `blocks` gives each command with what it prints, and `others` the texts of the title bar. With `auto`, the secrets are hidden, and the
    name of the account of the user in the paths of its files. With `target`, the IP addresses are, and the domains that a known tool names.
    """

    def __init__(self, blocks: Sequence[tuple[str, str]], others: Iterable[str] = (), auto: bool = True, target: bool = False) -> None:
        self.auto, self.target = auto, target
        read = [(tool, text) for command, output in blocks for tool in known(command) for text in (command, output)]
        read += [(tool, text) for text in others for tool in known(text)]
        self.names = list(dict.fromkeys(tool.name for tool, _ in read))
        self.secrets = {place.value: place.kind for tool, text in reversed(read) for place in secrets(tool, text)} if auto else {}
        self.accounts = {name for tool, text in read for name in accounts(tool, text)} if auto else set()
        self.domains = {name for tool, text in read for name in domains(tool, text)} if target else set()
        self.addresses = {match[0] for text in (*(text for block in blocks for text in block), *others) for match in addresses(text)} if target else set()
        self.domain = named(self.domains)
        # only in a path: the name of an account may be a word that the picture writes elsewhere
        paths = "|".join(map(re.escape, sorted(self.accounts, key=len, reverse=True)))
        self.account = re.compile(HOME + rf"({paths})(?![^/\\\s'\"])") if paths else None

    def everywhere(self) -> list[str]:
        """The secrets to hide wherever they are written. A shorter one is hidden at its place only: it is written everywhere."""
        return list(dict.fromkeys(part for value in self.secrets for part in (value, *parts(value)) if len(part) >= SHORTEST))

    def places(self, command: str, text: str) -> Iterator[tuple[int, int]]:
        """From which character to which one a text is hidden: a command, or what it prints."""
        if self.auto:
            yield from ((place.start, place.end) for tool in known(command) for place in secrets(tool, text))
        if self.account:
            yield from (match.span(1) for match in self.account.finditer(text))
        if self.target:
            yield from (match.span() for match in addresses(text))
        if self.domain:
            yield from (match.span() for match in self.domain.finditer(text))
