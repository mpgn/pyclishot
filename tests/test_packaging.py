"""What the installed distribution must carry: its version, its license files and its fonts."""

from importlib.metadata import metadata, version
from importlib.resources import files

import pyclishot


def test_version_matches_the_metadata():
    assert pyclishot.__version__ == version("pyclishot")


def test_license_files_are_declared():
    # the build backend says nothing when one of the declared files does not exist
    assert metadata("pyclishot").get_all("License-File") == ["LICENSE", "src/pyclishot/fonts/LICENSE", "src/pyclishot/fonts/LICENSE-SymbolsNerdFont"]


def test_fonts_are_packaged():
    names = {entry.name for entry in (files("pyclishot") / "fonts").iterdir()}
    assert {"DejaVuSansMono.ttf", "DejaVuSansMono-Bold.ttf", "LICENSE", "SymbolsNerdFont-Regular.ttf", "LICENSE-SymbolsNerdFont"} <= names
