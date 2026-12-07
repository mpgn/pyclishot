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

# git in the window of another terminal: Kali, PowerShell, then bash in the terminal of Ubuntu
pyclishot -o git-kali.png --theme kali "git log --oneline --graph -8" @git.ansi
pyclishot -o git-powershell.png --theme powershell "git log --oneline --graph -8" @git.ansi
pyclishot -o git-bash.png --theme bash "git log --oneline --graph -8" @git.ansi

# unicode: its emoji and its Asian characters are drawn with fonts of your system
pyclishot -o unicode.png -t "Unicode support - emoji, accents, 日本語, 한국어" "./build-docs.sh" @docs.ansi
pyclishot -o unicode-light.png --light -t "Unicode support - emoji, accents, 日本語, 한국어" "./build-docs.sh" @docs.ansi

# pytest
pyclishot -o pytest.png --cols 110 --head 6 --tail 3 "pytest --no-header -v tests/test_svg.py" @pytest.ansi

# grep: two lines are longer than the 120 columns of the terminal, and the window is as wide as the longest one
pyclishot -o grep.png 'git grep -n "^def " src/pyclishot/cli.py' @grep.ansi

# docker
pyclishot -o docker.png -t "docker - ghcr.io/pennyw0rth/netexec:latest" \
    --highlight ghcr.io/pennyw0rth/netexec \
    "docker pull ghcr.io/pennyw0rth/netexec" @pull.txt \
    "docker run --rm -it -v nxc:/root/.nxc ghcr.io/pennyw0rth/netexec" @run.ansi
```
