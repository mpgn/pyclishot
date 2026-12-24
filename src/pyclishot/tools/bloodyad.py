"""The rules for bloodyAD: it prints the attributes of an object of the directory, one per line, and says what it did after a sign, [+] for example."""

import re
from collections.abc import Iterator
from itertools import pairwise

from .base import ATTRIBUTE, HASH, HEXADECIMAL, IN_HOME, IN_SENTENCE, LAPS, PASSWORD, Place, Tool, Word, options, secret

NEW = frozenset((("set", "password"), ("add", "computer"), ("add", "user")))  # what takes a name, then a new password with no option before it
VALUED = ("--oldpass", "--ou", "--lifetime", "--host")  # the options that may be between them, and that take a word
SECRETS = rf"(?:{ATTRIBUTE}|B64ENCODED)"
SECRET = re.compile(rf"['\"]?{ATTRIBUTE}['\"]?", re.IGNORECASE)  # a word of a command that names such an attribute


def given(words: list[Word]) -> Iterator[Place]:
    """The passwords of a command: the one of the user, and the one that it gives to an account.

    That one is a word of `set password bob NEW`, and the value of -v in `set object bob userPassword -v NEW`: with an attribute that holds
    no password, a value stays.
    """
    yield from options(words, "-p", "--password", "--oldpass")
    for at, (first, second) in enumerate(pairwise(words), 2):
        if (first.text.lower(), second.text.lower()) in NEW:
            named = []
            for before, word in pairwise(words[at - 1 :]):
                taken = before.text == "-H" or (len(before.text) > 2 and any(option.startswith(before.text) for option in VALUED))
                if not taken and not word.text.startswith("-"):
                    named.append(word)
            yield from (place for word in named[1:] for place in secret(word))
        elif (first.text.lower(), second.text.lower()) == ("set", "object") and any(SECRET.fullmatch(word.text) for word in words[at:]):
            yield from options(words[at:], "-v")


BLOODYAD = Tool(
    "bloodyAD",
    re.compile(r"(?<![\w.-])bloodyad(?:\.py|\.exe)?(?=\s)", re.IGNORECASE),
    given,
    (
        (HASH, HEXADECIMAL),
        (PASSWORD, re.compile(rf"^{SECRETS}(?:\.\w+)*: (\S[^\n]*?) *$", re.IGNORECASE | re.MULTILINE)),
        (PASSWORD, re.compile(r"^(?:description|info|comment|adminDescription): " + IN_SENTENCE, re.MULTILINE)),  # what people write about an account
        (PASSWORD, re.compile(rf'"{SECRETS}": "((?:\\.|[^"\\\n])+)"', re.IGNORECASE)),  # with --json
        (PASSWORD, re.compile(LAPS)),
        (PASSWORD, re.compile(r"\w://[^\s:/@]*:(\S+)@")),  # the command that it advises, with an address like kerberos+password://user:password@host
    ),
    saved=(re.compile(r"(?:ccache file |saved at: |certdata=)" + IN_HOME),),
    domain=re.compile(r"(?:-H|--host)[ =]+[\w-]+\.((?:[\w-]+\.)+[A-Za-z][\w-]*)"),  # the one of the server, when it is given by its name
)
