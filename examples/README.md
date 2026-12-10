# Examples

Each folder holds a saved output, and the picture that `pyclishot` draws from it. The tests draw them again and compare.

Run each command in its folder. In a checkout, write `uv run pyclishot` in place of `pyclishot`: the pictures are then drawn by the code of the checkout.

```bash
# git, in a dark window then in a light one, then the window alone, with a handle in the title bar, with no title bar
pyclishot -o git.png "git log --oneline --graph -8" @git.ansi
pyclishot -o git-light.png --light "git log --oneline --graph -8" @git.ansi
pyclishot -o git-no-background.png --no-background "git log --oneline --graph -8" @git.ansi
pyclishot -o git-social.png --social @mpgn_x64 "git log --oneline --graph -8" @git.ansi
pyclishot -o git-no-topbar.png --no-topbar "git log --oneline --graph -8" @git.ansi

# git in the brown window of a Mac
pyclishot -o git-mac-brown.png --theme mac-brown "git log --oneline --graph -8" @git.ansi

# git in the colors of a color scheme: Dracula and Alucard, its light one, then Solarized, dark and light
pyclishot -o git-dracula.png --theme dracula "git log --oneline --graph -8" @git.ansi
pyclishot -o git-dracula-light.png --theme dracula --light "git log --oneline --graph -8" @git.ansi
pyclishot -o git-solarized.png --theme solarized "git log --oneline --graph -8" @git.ansi
pyclishot -o git-solarized-light.png --theme solarized --light "git log --oneline --graph -8" @git.ansi

# git with the colors of a terminal: dracula.json holds those of a terminal with the Dracula color scheme, as --save-colors writes them
pyclishot -o git-colors.png --colors dracula.json "git log --oneline --graph -8" @git.ansi

# git in the window of another terminal: Kali, PowerShell, then bash in the terminal of Ubuntu
pyclishot -o git-kali.png --theme kali "git log --oneline --graph -8" @git.ansi
pyclishot -o git-powershell.png --theme powershell "git log --oneline --graph -8" @git.ansi
pyclishot -o git-bash.png --theme bash "git log --oneline --graph -8" @git.ansi

# nxc in the shell of Exegol: the prompt writes when the command was run, and SOURCE_DATE_EPOCH gives the date of the picture
SOURCE_DATE_EPOCH=43168340017 pyclishot -o nxc-exegol.png --theme exegol "nxc smb 10.10.14.7 -u administrator -p 'Passw0rd!2026' --sam" @nxc.ansi
SOURCE_DATE_EPOCH=43168340017 pyclishot -o nxc-exegol-light.png --theme exegol --light "nxc smb 10.10.14.7 -u administrator -p 'Passw0rd!2026' --sam" @nxc.ansi

# unicode: its emoji and its Asian characters are drawn with fonts of your system
pyclishot -o unicode.png -t "Unicode support - emoji, accents, 日本語, 한국어" "./build-docs.sh" @docs.ansi
pyclishot -o unicode-light.png --light -t "Unicode support - emoji, accents, 日本語, 한국어" "./build-docs.sh" @docs.ansi

# pytest
pyclishot -o pytest.png --cols 110 --head 6 --tail 3 "pytest --no-header -v tests/test_svg.py" @pytest.ansi

# windows: two windows in one picture, a test run before a fix and after it. Each -t after the first one opens a window
pyclishot -o windows.png \
    -t "pytest - before the fix" "pytest -q" @before.ansi \
    -t "pytest - after the fix" "pytest -q" @after.ansi

# grep: two lines are longer than the 120 columns of the terminal, and the window is as wide as the longest one
pyclishot -o grep.png 'git grep -n "^def " src/pyclishot/cli.py' @grep.ansi

# docker
pyclishot -o docker.png -t "docker - ghcr.io/pennyw0rth/netexec:latest" \
    --highlight ghcr.io/pennyw0rth/netexec \
    "docker pull ghcr.io/pennyw0rth/netexec" @pull.txt \
    "docker run --rm -it -v nxc:/root/.nxc ghcr.io/pennyw0rth/netexec" @run.ansi
```

## The cover

`cover/cover.png` is the picture at the top of the main README: four of these outputs one over the other, each in the window of another terminal, and the name of the tool next to them. In a picture of `pyclishot`, the windows are one under the other and have the same theme. Here each window has its own theme and covers a part of the one before it: a script draws the four with `pyclishot`, one at a time, then puts them on one canvas. Run it from the root of the checkout:

```bash
uv run python examples/cover/cover.py
```

It writes `cover.svg` and `cover.png` in its folder. The options of each window are at the top of the script. Like the pictures of `unicode`, the cover has emoji and Asian characters that are drawn with fonts of your system.
