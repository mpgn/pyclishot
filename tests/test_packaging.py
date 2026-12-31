"""What the installed distribution must carry: its version, its license files and its fonts."""

from importlib.metadata import distribution, metadata, version
from importlib.resources import files

import pyclishot


def test_version_matches_the_metadata():
    assert pyclishot.__version__ == version("pyclishot")


def test_pshot_is_the_same_command_as_pyclishot():
    commands = {entry.name: entry.value for entry in distribution("pyclishot").entry_points if entry.group == "console_scripts"}
    assert commands == {"pyclishot": "pyclishot.cli:main", "pshot": "pyclishot.cli:main"}


def test_license_files_are_declared():
    # the build backend says nothing when one of the declared files does not exist
    assert metadata("pyclishot").get_all("License-File") == ["LICENSE", "src/pyclishot/fonts/LICENSE", "src/pyclishot/fonts/LICENSE-SymbolsNerdFont"]


def test_fonts_are_packaged():
    names = {entry.name for entry in (files("pyclishot") / "fonts").iterdir()}
    assert {"DejaVuSansMono.ttf", "DejaVuSansMono-Bold.ttf", "LICENSE", "SymbolsNerdFont-Regular.ttf", "LICENSE-SymbolsNerdFont"} <= names
