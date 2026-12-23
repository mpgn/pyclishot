"""The secrets that --blur-auto hides: Betterleaks finds them in the commands and in what they print.

The rules are the ones of its Python package, and nothing is added to them: an address, a name or a hash is no secret for them, and
neither is a password that nothing around it tells. The package runs in this process, and sends nothing to anybody. It is not installed
with pyclishot, for which it is large, and it does not exist on Windows: the extra `auto` brings it.
"""

import re
import sys
from collections import Counter
from collections.abc import Iterable
from types import ModuleType

from .terminal import TAB_SIZE, output_lines

LARGEST = 64 << 20  # the bytes of the largest text that the package reads: it refuses one above 8 MiB unless it is told
DECODED = 5  # how many times a text is decoded, a secret in Base64 for example: as many as the command of Betterleaks that hides secrets
AROUND = "'\"`()[]{}<>.,;:"  # what a rule may take with a value, and that is not there where the value is written again
CUT = "\u2026 \n"  # the mark that ends a line which a program cut: a rule takes it with the value, and --tail looks for it
SHORTEST, SHORTEST_LINE = 4, 16  # a part of a value is looked for when it has that many characters: a shorter one is written everywhere
NAME = "generic-username"  # the rule of the names that are written beside a password
USER_AND_PASSWORD = "curl-auth-user"  # the rule of curl -u, which takes the two as one secret


class Refused(Exception):
    """Why the secrets cannot be looked for."""


def package() -> ModuleType:
    """The Python package of Betterleaks. Its engine is loaded by the first search and not here: no command is started beside its threads."""
    if sys.platform == "win32":
        raise Refused("--blur-auto needs Betterleaks, which has no Python package for Windows: give each text to hide with --blur TEXT")
    try:
        import betterleaks_sdk
    except ImportError as e:
        raise Refused('--blur-auto needs Betterleaks, which is installed apart: pip install "pyclishot[auto]"') from e
    return betterleaks_sdk


def printed(raw: str, cols: int) -> str:
    """What a command printed, as the rules read it: each line is whole, however narrow the window is.

    Several blanks are one: a tab is a run of blanks on a screen, and a rule allows a few of them between a name and its value.
    """
    widest = max(cols, TAB_SIZE * max(map(len, raw.split("\n"))))  # a character takes no more columns than a tab
    return "\n".join(re.sub(" +", " ", "".join(text for text, _, _ in line)) for line in output_lines(raw, widest, links=()))


def parts(value: str) -> Iterable[str]:
    """What is written again of a secret without the rest of it: a line of a key, or a password without its quotes."""
    lines = re.split(r"\n|\\n", value)  # a key in a JSON file is one line, with the two characters \n
    if len(lines) > 1:
        yield from (line.strip() for line in lines if len(line.strip()) >= SHORTEST_LINE and " " not in line.strip())
    elif len(bare := value.strip(AROUND)) >= SHORTEST:
        yield bare


def secrets(texts: Iterable[str]) -> tuple[list[str], Counter[str]]:
    """What Betterleaks finds in the texts, each one read alone as a file is, and how many secrets each of its rules found.

    A rule that finds a password looks for a name beside it: a user, an e-mail address. It is no secret, and is not given.
    """
    sdk = package()
    found: dict[str, None] = {}
    rules: dict[str, str] = {}  # the rule that found each secret: one that is written twice counts once
    names: set[str] = set()
    try:
        # A comment in the text, betterleaks:allow, tells Betterleaks to leave the secret of a line: the picture would show it.
        with sdk.create_scanner(allow_signatures=[], max_decode_depth=DECODED, max_input_bytes=LARGEST) as scanner:
            for text in dict.fromkeys(texts):
                data = text.encode(errors="ignore")  # half a character, as a command line may have, is not drawn, and is not looked for
                for finding in scanner.scan_string(data.decode()):
                    secret = finding.secret.rstrip(CUT)
                    rules.setdefault(secret, finding.rule_id)
                    if finding.rule_id == USER_AND_PASSWORD and len(password := secret.partition(":")[2]) >= SHORTEST:
                        names.add(secret)
                        secret = password
                    found.update(dict.fromkeys([secret, *parts(secret)]))
                    beside = [part for several in finding.component_sets for part in several["components"]]
                    names.update(part["match"].get("value", "") for part in beside if part["rule_id"] == NAME)
                # The places tell more than the findings: the text of a secret that is written in Base64, and all that a rule finds beside
                # a secret. Only the names are no secret there: the secret key of AWS is found beside its identifier.
                for span in scanner.scan_spans(data.decode()):
                    value = data[span.start : span.end].decode().rstrip(CUT)
                    if value not in names:
                        found[value] = None
    except sdk.BetterleaksError as e:
        raise Refused(f"--blur-auto: Betterleaks cannot look for secrets: {e}") from e
    return list(found), Counter(rules.values())
