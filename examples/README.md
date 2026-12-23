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

# git in the shell of Exegol: its prompt writes when the command was run, and SOURCE_DATE_EPOCH gives the date of the picture
SOURCE_DATE_EPOCH=43168340017 pyclishot -o git-exegol.png --theme exegol "git log --oneline --graph -8" @git.ansi

# git with two texts hidden: the name of the user and the machine in the prompt and in the title, and the name of an account in the output
pyclishot -o git-blur.png --theme bash --blur user@ubuntu --blur archidote "git log --oneline --graph -8" @git.ansi

# env: the secrets that Betterleaks finds are hidden. It needs the extra: pip install "pyclishot[auto]"
pyclishot -o env.png --blur-auto "cat .env" @env.ansi

# nxc: the rules for NetExec find its secrets, without the extra. Then the target is hidden too. The lines have its shapes, and invented values
pyclishot -o nxc.png --blur-auto "nxc smb 10.0.0.4 -u alice -p Winter-2026 -M gpp_password -M spider_plus" @nxc.ansi
pyclishot -o nxc-target.png --blur-auto --blur-target "nxc smb 10.0.0.4 -u alice -p Winter-2026 -M gpp_password -M spider_plus" @nxc.ansi

# bloodyad: the same with the rules for bloodyAD, which find a new password that no option introduces. The values are invented
pyclishot -o bloodyad.png --blur-auto -t bloodyAD \
    "bloodyAD --host 10.0.0.4 -d corp.example -u alice -p Winter-2026 get object 'SRV01\$' --attr distinguishedName,dNSHostName,ms-Mcs-AdmPwd" @get.ansi \
    "bloodyAD --host 10.0.0.4 -d corp.example -u alice -p Winter-2026 set password bob Summer-2027" @set.ansi
pyclishot -o bloodyad-target.png --blur-auto --blur-target -t bloodyAD \
    "bloodyAD --host 10.0.0.4 -d corp.example -u alice -p Winter-2026 get object 'SRV01\$' --attr distinguishedName,dNSHostName,ms-Mcs-AdmPwd" @get.ansi \
    "bloodyAD --host 10.0.0.4 -d corp.example -u alice -p Winter-2026 set password bob Summer-2027" @set.ansi

# git with a name in the place of the branch: git is not asked, so that the picture is the same on any branch
pyclishot -o git-branch-custom.png --git-branch-custom main "git log --oneline --graph -8" @git.ansi

# git-branch.png, the picture of --git-branch in the documentation, is not drawn from a saved output: git tells the branch before
# each command, and two of its commands change it. It was drawn once, in a repository that has these two branches: the tests do not draw it again
pyclishot -o git-branch.png --git-branch "git log --oneline -2" "git checkout -q fix/smb-kerberos" "git log --oneline -2" "git checkout -q main"

# git-hidden.png and git-hidden-solarized-light.png, the pictures of --hidden in the documentation, are the same four commands with the two
# git checkout hidden, in two windows then in one. A hidden command has to run: they were drawn once in that repository, and the tests do not draw them again
pyclishot -o git-hidden.png --git-branch --hidden 2,4 \
    -t "before the fix" "git log --oneline -2" "git checkout -q fix/smb-kerberos" \
    -t "after the fix" "git log --oneline -2" "git checkout -q main"
pyclishot -o git-hidden-solarized-light.png --theme solarized --light --git-branch --hidden 2,4 \
    "git log --oneline -2" "git checkout -q fix/smb-kerberos" "git log --oneline -2" "git checkout -q main"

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

# diff: git writes the blanks that end a line on a red background, so that they are seen. A text keeps the background that a program gives it
pyclishot -o diff.png "git diff" @diff.ansi
pyclishot -o diff-light.png --light "git diff" @diff.ansi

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
