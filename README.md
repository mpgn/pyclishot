# pyclishot

Clean screenshots of real terminal output, in one command.

`pyclishot` runs your command, records what it prints with its colors, and draws it in a terminal window, dark or light: a PNG ready to post, with an SVG next to it. There is no window to resize and nothing to crop, and every picture has the same look.

It is made mainly for social posts: the picture that you attach to a post on X, LinkedIn or Mastodon. It fits a README, a blog article or slides as well.

<p align="center">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/cover/cover.png"
       width="100%" alt="Four terminal windows drawn by pyclishot, one over the other: git grep in the terminal of Ubuntu, a build log with emoji in a light Kali window, pytest in PowerShell and, at the front, git log in the window that pyclishot draws by default">
</p>
<p align="center">
  <sub>Each window is a picture of <code>pyclishot</code>. A <a href="https://github.com/mpgn/pyclishot/blob/main/examples/cover/cover.py">script of the examples</a> puts the four on one canvas.</sub>
</p>

## Why pyclishot

- **Simple.** One command runs your program and makes the picture. There is no configuration file, no color scheme to tune and no terminal window to resize.
- **Light.** One dependency, the [resvg](https://pypi.org/project/resvg-py/) renderer. No browser, no image library and no font to install: about 2,700 lines of Python, in a wheel under 500 kB.
- **Tested.** More than 600 tests, and a screen emulation that was checked case by case against tmux: the picture shows what a terminal shows, progress bars and cursor moves included.
- **Reviewed.** The code went through several rounds of adversarial review by Claude Fable 5.2, the Mythos-class model of Anthropic. Each finding was reproduced before it was fixed.

## Install

With Python 3.11 or later:

```bash
pipx install pyclishot
# or
uv tool install pyclishot
```

There is nothing else to install. `pyclishot` does not use a browser, and its font (DejaVu Sans Mono) ships with the package.

## Use it

```bash
pyclishot -o git.png "git log --oneline --graph -8"
```

This runs `git log` and writes two files: `git.png`, the picture below, and `git.svg`.

<img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git.png"
     width="70%" alt="The output of git log drawn by pyclishot">

The command runs in a terminal of its own, so it prints its colors as it does on your screen. You see its output while it runs. If it asks a question you can answer, and Ctrl-C stops the command, not `pyclishot`: the picture shows what was printed until then.

To put several commands in one window, give them one after the other:

```bash
pyclishot -o repo.png "git status --short" "git log --oneline -3"
```

### Commands from a file

When the commands are many or long, write them in a file, one per line, and give the file with `-f`:

```text
# commands.txt
git status --short
git log --oneline -3

docker pull ghcr.io/pennyw0rth/netexec
@pull.txt
```

```bash
pyclishot -o repo.png -f commands.txt
```

This draws the same picture as `pyclishot -o repo.png "git status --short" "git log --oneline -3" "docker pull ghcr.io/pennyw0rth/netexec" @pull.txt`:

- A line is a command as you type it at your prompt, with no quotes around it. The spaces at its start and at its end are dropped. A command takes one line: it cannot go on at the next one.
- A line that starts with `@` names the file that holds the output of the command above it, which is a command of the same file. Like a name on the command line, it is looked for from the current directory. “Draw an output you saved”, below, tells what such a file is for.
- Blank lines and lines that start with `#` are skipped.
- Give the commands in files or on the command line, not in both: `pyclishot` refuses a command, or an `@FILE`, that is written on the command line next to `-f`. In a picture of several windows, this goes window by window: one window may have its commands in files, and the next one on the command line.
- To read several files one after the other, give `-f` several times.
- The file is a text in UTF-8, or in UTF-16 with its byte order mark, as Windows PowerShell 5 writes it. A file in another encoding is refused, and none of its commands runs.
- A file with control characters, such as the escape sequences of colors, is refused too: it is a saved output, which goes after its command as `@FILE`. With `-f`, each of its lines would be run as a command.

### A smaller picture

The picture shows all that the command printed, so a long output makes a tall picture. To get a smaller one:

- draw the first lines only: `pyclishot -o help.png --head 20 "mytool --help"` stops after 20 lines of output and marks the cut with a dimmed `…`. The command still runs to its end, with its colors: there is no pipe to `head` to take them away;
- or the last ones with `--tail 20`, or both ends: `--head 5 --tail 10` draws the first 5 lines, a `…`, then the last 10;
- make the terminal narrower with `--cols 90`: programs that fit their output to the terminal print shorter lines, and a line that is longer still goes on at the next one;
- to cut somewhere else, save the output, delete lines from the file, and draw it with `@FILE`: see “Draw an output you saved”, below.

```bash
pyclishot -o pytest.png --cols 110 --head 6 --tail 3 "pytest --no-header -v tests/test_svg.py"
```

<img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/pytest/pytest.png"
     width="100%" alt="The start and the end of a pytest run drawn by pyclishot, with a mark where lines are missing">

### Long lines

A line that is longer than the terminal is not cut in two: the window gets wider for it, up to 210 columns. This goes for the command too.

```bash
pyclishot -o grep.png 'git grep -n "^def " src/pyclishot/cli.py'
```

<img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/grep/grep.png"
     width="100%" alt="The output of git grep drawn by pyclishot: two lines longer than 120 columns are whole, in a window as wide as the longest one">

The command still runs in a terminal of 120 columns. A program that fits its output to the terminal, as `pytest` does with its rules and `ls` with its columns, prints it 120 columns wide, however wide the window gets.

A command that is too long for 210 columns cannot be kept whole, so it does not widen the window. It goes on at the next line where the longest line of the output ends, or after 120 columns when the output is narrower.

To fix the width, give `--cols N`: the command sees a terminal of `N` columns, the window is no wider, and a longer line goes on at the start of the next one.

### A light window

For a page or a slide with a light background, `--light` draws the same window with dark text on white:

```bash
pyclishot -o git-light.png --light "git log --oneline --graph -8"
```

<img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-light.png"
     width="70%" alt="The same output of git log drawn by pyclishot in a light window">

Programs choose their colors for a dark screen. In a light window, a color that is too pale to be read on white is drawn darker, with the same hue. Here is one build log in a dark window, then in a light one:

<p align="center">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/unicode/unicode.png"
       width="49%" alt="A build log with emoji, accents, Japanese and Korean drawn by pyclishot">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/unicode/unicode-light.png"
       width="49%" alt="The same build log drawn by pyclishot in a light window">
</p>

### The window of another terminal

By default, `pyclishot` draws the window of the pictures above, with the three dots of a Mac. `--theme` draws the same window in other colors or with the prompt of another shell, or the window of another terminal, with its title bar, its prompt and its colors:

```bash
pyclishot -o git-mac-brown.png --theme mac-brown "git log --oneline --graph -8"
pyclishot -o git-dracula.png --theme dracula "git log --oneline --graph -8"
pyclishot -o git-solarized-light.png --theme solarized --light "git log --oneline --graph -8"
pyclishot -o git-kali.png --theme kali "git log --oneline --graph -8"
pyclishot -o git-exegol.png --theme exegol "git log --oneline --graph -8"
pyclishot -o git-powershell.png --theme powershell "git log --oneline --graph -8"
pyclishot -o git-bash.png --theme bash "git log --oneline --graph -8"
```

<p align="center">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-mac-brown.png"
       width="70%" alt="The output of git log drawn by pyclishot in a charcoal window with the three dots of a Mac, on a brown background, after a dollar prompt">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-dracula.png"
       width="70%" alt="The same output drawn by pyclishot in the colors of the Dracula color scheme: a dark blue-gray window, pale yellow hashes, green and cyan names">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-solarized-light.png"
       width="70%" alt="The same output drawn by pyclishot in the colors of Solarized Light: a cream window, gray-blue text, mustard hashes">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-kali.png"
       width="70%" alt="The output of git log drawn by pyclishot in the window of the Kali Linux terminal, after its prompt on two lines">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-exegol.png"
       width="70%" alt="The same output drawn by pyclishot after the prompt of Exegol: the date and the time in red between brackets, then exegol-pentest and the folder">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-powershell.png"
       width="70%" alt="The same output drawn by pyclishot in a black PowerShell window, after the PS prompt">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-bash.png"
       width="70%" alt="The same output drawn by pyclishot in the aubergine window of the Ubuntu terminal, after the prompt of bash">
</p>

| Theme | The window that it draws |
| --- | --- |
| `mac` | The default: three colored dots, the first command as the title, and a green `❯` before each command. |
| `mac-brown` | The window of `mac` in other colors: a charcoal window on a brown background, with a title bar of the same color and softer colors for the text. The title is as bright as the text, and a green `$` comes before each command. |
| `dracula` | The window of `mac` in the colors of the [Dracula](https://draculatheme.com) color scheme: a dark blue-gray window, with its pink, its purple, its green and its pale yellow. What a program writes in blue is purple there, and what it writes in purple is pink, as in a terminal that has the scheme. With `--light`, the colors of Alucard, the light scheme of Dracula, on a cream window. |
| `solarized` | The window of `mac` in the colors of the [Solarized](https://ethanschoonover.com/solarized/) color scheme: a dark teal window, or a cream one with `--light`. Solarized is soft on purpose: its text and its title have less contrast than in the other themes. A few of its colors would be too faint in a picture: they are a little lighter on the dark window, a little darker on the light one. |
| `kali` | The terminal of Kali Linux. The prompt takes two lines, `┌──(kali㉿kali)-[~]` then `└─$`, and the command has the colors that zsh gives it there: the names of the programs and the options in green, a text in quotes in yellow. |
| `exegol` | The shell of [Exegol](https://exegol.com) in the window of `mac`, on a violet background: Exegol runs in the terminal of your system, and has no window of its own. The prompt is the one of its zsh, `[Dec 10, 2026 - 09:26:28 (CET)] exegol-pentest workspace #`: the date and the time at which the command was run, in red, then the name of the container and the folder. The names of the programs are green and a text in quotes is yellow. |
| `powershell` | PowerShell in Windows Terminal, on black. The prompt is `PS C:\>`, the names of the programs are yellow and the options gray. |
| `bash` | bash in the terminal of Ubuntu: its aubergine window, and the prompt `user@ubuntu:~$` in green and blue. |

- A theme is a look, and nothing more. The command still runs in your own shell, on your machine: `--theme powershell` does not run PowerShell.
- The prompt is the one of a new install: the names `kali`, `user` and `exegol-pentest`, the folders `~` and `workspace`. Nothing in it comes from your machine, but the date and the time of `exegol`, and the git branch that `--git-branch` adds.
- `exegol` writes when each command was run: the date and the time of your machine when the command starts, with the short name of its time zone, or its distance from UTC, `+01`, on Windows, which has no short name. A saved output has the date and the time at which the picture is drawn. To draw the same picture each time, give a date in `SOURCE_DATE_EPOCH`, in seconds since 1970, as for a build that can be done again: `SOURCE_DATE_EPOCH=43168340017 pyclishot --theme exegol ...` writes `[Dec 13, 3337 - 13:33:37 (UTC)]` before each command.
- The title is the one that the terminal gives its window, `kali@kali: ~` for example. In `mac-brown`, `dracula` and `solarized` it is the first command, as in `mac`. `-t` writes another one.
- The other options do what they do in the default window. `--light` draws the light window of the theme, and `--social` writes your handle before the buttons.
- In a terminal, Dracula and Solarized have colors that cannot be read on their own window: the bright black of Solarized is the color of its dark background. `dracula` and `solarized` are made for a picture: each of the 16 colors can be read there. A bright color is drawn as the plain one, bright white apart: it is the strongest color of the window. To draw the colors of a scheme exactly as a terminal has them, give them in a file with `--colors`, below.

### The colors of your terminal

A theme has colors of its own. To draw the window with the colors of your terminal, the color scheme that you chose for it, give `--colors terminal`:

```bash
pyclishot -o git-colors.png --colors terminal "git log --oneline --graph -8"
```

`pyclishot` asks the terminal that it runs in for the color of its text, the color of its background and its 16 colors, then draws with them. Here is the picture in a terminal that has the Dracula color scheme:

<img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-colors.png"
     width="70%" alt="The output of git log drawn by pyclishot with the colors of a terminal: the window, the text and the colors of the Dracula color scheme">

- The window is still the one of `--theme`, with its title bar, its buttons and its prompt: `--theme kali --colors terminal` draws the window of Kali in your colors.
- The window is light when the background of your terminal is lighter than its text. `--light` has nothing to choose here: `pyclishot` refuses it with `--colors`.
- The colors are drawn as your terminal has them, one that is hard to read there too: the picture shows what your terminal shows.
- A terminal has no color for what `pyclishot` draws around the text. The title bar, the border, the background of the picture and the glow get colors that go with yours.

Where there is no terminal to ask, in a script or in CI, give a file of colors in place of `terminal`. `--save-colors` writes that file:

```bash
pyclishot -o git.png --colors terminal --save-colors mine.json "git log --oneline --graph -8"   # once, in your terminal
pyclishot -o git.png --colors mine.json "git log --oneline --graph -8"                         # then anywhere
```

The file is short, and you can write one by hand. `colors` lists the 16 colors of a terminal in their order: black, red, green, yellow, blue, magenta, cyan and white, then the bright ones.

```json
{
  "foreground": "#f8f8f2",
  "background": "#282a36",
  "colors": ["#21222c", "#ff5555", "#50fa7b", "#f1fa8c", "#bd93f9", "#ff79c6", "#8be9fd", "#f8f8f2",
             "#6272a4", "#ff6e6e", "#69ff94", "#ffffa5", "#d6acff", "#ff92df", "#a4ffff", "#ffffff"]
}
```

- Some terminals do not tell their colors, and tmux or screen may not pass the question on. `pyclishot` then says so and draws nothing: run it once outside of them with `--save-colors`, then give the file.
- The terminal has one second to answer. Over a link that is slower than that, `pyclishot` gives up, and the answer that comes too late shows as odd characters at your prompt: give a file of colors there.
- A terminal may tell the color of its text and of its background, and not all of its 16 colors. The ones of the theme are drawn in place of those that are missing, and `pyclishot` says which.
- On Windows, `pyclishot` cannot ask the terminal. `--colors FILE` works there.
- A file whose name is `terminal` is given as `./terminal`.
- `--save-colors` takes a file of its own: `pyclishot` refuses the name of the picture, and the name of the SVG that it writes next to a PNG.

### The git branch in the prompt

A shell can show the git branch of the folder in its prompt. To draw it, give `--git-branch`:

```bash
pyclishot -o git-branch.png --git-branch \
    "git log --oneline -2" \
    "git checkout -q fix/smb-kerberos" \
    "git log --oneline -2" \
    "git checkout -q main"
```

<img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-branch.png"
     width="70%" alt="Four git commands drawn by pyclishot: the prompt of the first two has the branch main in purple, and after git checkout the prompt of the last two has the branch fix/smb-kerberos">

`pyclishot` asks git for the branch of the current folder before each command, and writes it where the shell of the theme shows a branch:

| Theme | The prompt on the branch `main` |
| --- | --- |
| `mac`, `dracula`, `solarized` | `main ❯` |
| `mac-brown` | `main $` |
| `kali` | `┌──(kali㉿kali)-[~]-[main]`, then `└─$` on the next line |
| `exegol` | `[Dec 10, 2026 - 09:26:28 (CET)] exegol-pentest workspace (main) #` |
| `powershell` | `PS C:\ [main]>` |
| `bash` | `user@ubuntu:~ (main)$` |

- git is asked before each command. A command that changes the branch is drawn on the branch where you typed it, and the next command on the new one.
- Where no branch is checked out, only a commit, the prompt has the short hash of that commit.
- Outside a git repository, and on a machine that has no git 2.22 or later, `pyclishot` says so and draws nothing.
- If a command takes the repository away, by deleting `.git` for example, the picture is still drawn: the prompts of the commands that follow show no branch, and `pyclishot` says so.
- To write a name without asking git, give `--git-branch-custom main`. Use it with a saved output: `--git-branch` gives it the branch of the moment the picture is drawn, which may not be the one where the output was saved. It also draws a branch outside a git repository.
- The two options do not go together: the prompt shows the branch that git tells, or the name that you give.
- Each option goes for all the windows of a picture: with a name, each prompt has that name.
- The prompt has the name of the branch, and none of the marks that a shell may add to it for the files that changed.
- The prompts of Kali and of Exegol show no branch. For `kali` the place is a choice of `pyclishot`: at the end of the first line, in yellow, between brackets like the ones of the folder, close to what several of those who add a branch to that prompt do. `exegol` writes it as `gentoo` does, the theme of oh-my-zsh that Exegol starts from.

### Your handle in the title bar

To sign a picture that you post, `--social` writes your handle at the right end of the title bar:

```bash
pyclishot -o git-social.png --social @mpgn_x64 "git log --oneline --graph -8"
```

<img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-social.png"
     width="70%" alt="The output of git log drawn by pyclishot, with a handle at the right end of the title bar">

The handle is always whole. When it does not fit next to a title that you gave with `-t`, the window gets wider. The title by default, which is the command, is cut shorter.

### A window with no title bar

For a picture that shows the lines and nothing else, `--no-topbar` leaves out the title bar, with its three dots and its title:

```bash
pyclishot -o git-no-topbar.png --no-topbar "git log --oneline --graph -8"
```

<img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-no-topbar.png"
     width="70%" alt="The output of git log drawn by pyclishot in a window that has no title bar">

`-t` and `--social` write in the title bar: `pyclishot` refuses them with `--no-topbar`.

### Draw an output you saved

To draw an output without running its command, put `@` and the name of the file that holds the output after the command:

```bash
pyclishot -o docker.png -t "docker - ghcr.io/pennyw0rth/netexec:latest" \
    --highlight ghcr.io/pennyw0rth/netexec \
    "docker pull ghcr.io/pennyw0rth/netexec" @pull.txt \
    "docker run --rm -it -v nxc:/root/.nxc ghcr.io/pennyw0rth/netexec" @run.ansi
```

<img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/docker/docker.png"
     width="100%" alt="A docker pull and a docker run drawn in one window by pyclishot">

Each command is drawn on a line of its own, after a green `❯`. `--highlight` shows a part of these lines in cyan: here, the name of the image in both.

Use this for a command you cannot run again, for an output that comes from another machine, or to edit the output first. One window can mix commands that run and commands with a saved output. The files of all the pictures of this page are in [`examples/`](https://github.com/mpgn/pyclishot/tree/main/examples).

Most programs turn their colors off when their output goes to a file. To save an output with its colors, use one of these:

- the program's own option, such as `--color=always` for git, ls and grep;
- the `FORCE_COLOR` variable, which many tools read: `FORCE_COLOR=1 mytool > out.ansi 2>&1`;
- a pseudo-terminal: `script -qc 'mytool' /dev/null > out.ansi` on Linux, `script -q out.ansi mytool` on macOS.

To shorten a long output, delete lines from the file and leave a line that holds only `…` where you cut: it is drawn dimmed.

### Several windows in one picture

To show a before and an after, or the same command on two machines, give `-t` several times. The first `-t` is the title of the first window. Each `-t` after it opens a new window under the one before, with that title and the commands that follow it:

```bash
pyclishot -o windows.png \
    -t "pytest - before the fix" "pytest -q" @before.ansi \
    -t "pytest - after the fix" "pytest -q" @after.ansi
```

<img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/windows/windows.png"
     width="100%" alt="Two windows drawn by pyclishot in one picture, one under the other: a pytest run that fails, titled before the fix, then the run that passes, titled after the fix">

- The windows are on one background, one under the other, and all as wide as the widest of them.
- The first `-t` may be written anywhere before the second one, as in a picture of one window. From the second one on, the place of a `-t` matters: the commands that follow it, their `@FILE` and the files of `-f` go in its window, up to the next `-t`.
- Each window has commands: `pyclishot` refuses a `-t` that no command follows.
- The other options go for all the windows: one theme, one width, the same `--head` and `--tail`. `--social` writes your handle on the first window only.
- The commands run in the order of the command line, window after window.
- With `--no-background`, the picture is transparent between two windows.
- Each window has a title bar: `--no-topbar` is not for these pictures. For a window with nothing written in its bar, give `-t ""`.

### A command that runs and is not drawn

Some commands only prepare what the next one shows: a `git checkout` between the run of the tests before a fix and the run after it. Give the numbers of these commands with `--hidden`: they run in their turn, and the picture has no line of them. Here are four commands drawn in two windows, then the same four in one window of another theme:

```bash
pyclishot -o git-hidden.png --git-branch --hidden 2,4 \
    -t "before the fix" "git log --oneline -2" "git checkout -q fix/smb-kerberos" \
    -t "after the fix" "git log --oneline -2" "git checkout -q main"

pyclishot -o git-hidden-solarized-light.png --theme solarized --light --git-branch --hidden 2,4 \
    "git log --oneline -2" "git checkout -q fix/smb-kerberos" \
    "git log --oneline -2" "git checkout -q main"
```

<p align="center">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-hidden.png"
       width="49%" alt="Two windows drawn by pyclishot in one picture, titled before the fix and after the fix: git log on the branch main, then git log on the branch fix/smb-kerberos, with no line of git checkout">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-hidden-solarized-light.png"
       width="49%" alt="The same two git log commands drawn by pyclishot in one light window of the Solarized theme: the prompt of the first one has the branch main, the prompt of the second one the branch fix/smb-kerberos">
</p>

Each picture draws the two `git log` only. The second command and the fourth one, the two `git checkout`, ran and are not in it: the prompt of the second `git log` has the branch that the first `git checkout` went to. “The git branch in the prompt”, above, has the picture of these four commands with none of them hidden.

- The commands are counted from 1 in the order in which you write them, over all the windows, wherever you write `--hidden`. In a file of `-f` too: the numbers count its commands, not its lines. A blank line, a comment and an `@FILE` are not commands.
- A hidden command runs like the others, and you see what it prints while it runs. If it fails, `pyclishot` says so and still makes the picture: nothing in the picture shows that it failed.
- Each command runs in a shell of its own: a `cd`, or a variable that a hidden command sets, is gone when the next command starts. Hide a command for what it leaves behind: a branch, files.
- A program that a hidden command leaves running in the background ends when the terminal of that command closes, as “How a command runs” tells below. The file of an `@FILE` is read before the first command runs: a hidden command cannot write it.
- By default the title of the window is the first command that is drawn.
- `pyclishot` refuses a number that no command has, a window whose commands are all hidden, and a hidden command that has an `@FILE`: it would not run, and would not be drawn.
- Several numbers go in one value, with commas between them, or in the option given again: `--hidden 2,4` or `--hidden 2 --hidden 4`. In `--hidden 2 4`, the `4` is a command, not a number of the option.

### Options

| Option | Effect |
| --- | --- |
| `-o FILE`, `--out FILE` | The PNG to write. An SVG with the same name is written next to it. If `FILE` ends in `.svg`, only the SVG is written. |
| `-f FILE`, `--file FILE` | Read the commands from `FILE`, one per line, as if each line were given in quotes on the command line. A line may be the `@FILE` of the command above it. Blank lines and lines that start with `#` are skipped. Repeat the option to read several files. In a picture of several windows, the commands of `FILE` go in the window of the `-t` before it. Not with commands on the command line for the same window. |
| `-t TITLE`, `--title TITLE` | The window title. The part after ` - ` (a dash between two spaces) is shown in cyan. By default the title is the first command, in one color, cut short when the title bar has no room for all of it. With the theme of another terminal, it is the title that this terminal gives its window. Give `-t` again to open another window under the first one, in the same picture: it has that title and shows the commands that follow it. |
| `-H TEXT`, `--highlight TEXT` | Show `TEXT` in cyan where a command contains it: the name of an image or of a host, for example. Only the lines of the commands change, not what they print. Repeat the option to give several texts. Write a text that starts with a dash as `--highlight=--rm`. |
| `--head N` | Draw the first `N` lines only of what each command prints. A dimmed `…` marks the cut. |
| `--tail N` | Draw the last `N` lines only. With `--head`, the first lines and the last ones are drawn, with the `…` between them. |
| `--hidden N[,N...]` | Run the commands that have these numbers, but do not draw them: neither the command nor what it prints. `--hidden 2,4` hides the second command and the fourth one. The commands are counted from 1, in the order in which you give them, over all the windows. For a command that only prepares what the next one shows: a `git checkout` between two runs of the tests, for example. Repeat the option to give more numbers. |
| `--cols N` | Fix the width of the terminal at `N` columns: the commands see it, and a longer line goes on at the start of the next one, be it a line of the output or the command itself. Without this option, the commands see 120 columns and a longer line is kept whole: the window gets wider for it, up to 210 columns. A command that is longer still is cut at the width of the output, 120 columns at least. |
| `--scale N` | Size of the PNG. `1` is the natural size. `2`, the default, has twice as many pixels in each direction and stays sharp on high-density screens. |
| `--theme NAME` | Draw another window in place of `mac`, the default: `mac-brown`, `dracula` or `solarized`, the same window in other colors, `exegol`, the same window with the prompt of Exegol, or the window of another terminal, `kali`, `powershell` or `bash`. The title bar with its buttons, the prompt before each command, the colors of the text and the colors of a command as it is typed are the ones of that terminal. The command still runs in your own shell. |
| `--light` | Draw a light window: dark text on white, or on cream in `dracula` and `solarized`. Each theme has one. Not with `--colors`: the window is then light when the background of these colors is lighter than their text. |
| `--colors terminal` | Draw the window with the colors of the terminal that `pyclishot` runs in, in place of the ones of the theme: the color of its text, the color of its background and its 16 colors, as you see them there. The title bar, the buttons and the prompt stay the ones of `--theme`. Where there is no terminal, or one that does not tell its colors, `pyclishot` says so and draws nothing. |
| `--colors FILE` | The same, with the colors that `FILE` holds: a file that `--save-colors` wrote, or one that you wrote in the same way. For a script, for CI, and for a terminal that does not tell its colors. |
| `--save-colors FILE` | With `--colors`, write the colors of the picture in `FILE`, for `--colors FILE`. |
| `--git-branch` | Write the git branch of the current folder in the prompt, where the shell of the theme shows one: `main ❯` in the default window, `user@ubuntu:~ (main)$` in `bash`. `pyclishot` asks git for it before each command: after a command that changes the branch, the prompt has the new one. Where no branch is checked out, the prompt has the short hash of the commit. Outside a git repository, `pyclishot` says so and draws nothing. |
| `--git-branch-custom NAME` | The same, with `NAME` as the branch: git is not asked. For an output that was saved on another branch, or for a folder that is not a git repository. Not with `--git-branch`. |
| `--social HANDLE` | Write `HANDLE`, your name on a social network for example, at the right end of the title bar, in the color of the title: before the buttons, in a theme that has them there. It is kept whole: a title given with `-t` widens the window when the two do not fit, and the title by default is cut shorter. In a picture of several windows, it is on the first one. |
| `--no-topbar` | Draw the window with no title bar: no buttons and no title, the window starts with the first command. The picture is that much lower. Not with `-t` or `--social`, which write in the title bar. |
| `--no-background` | Draw the window alone, with no gradient and no glow around it. The picture is as small as the window, and the PNG is transparent around its round corners, and between two windows: a site that does not keep the transparency fills them with a color of its own. |

### How a command runs

- It is run from the current directory by your shell, the one that `$SHELL` names (`sh` if there is none). Write it as you type it at your prompt, with its pipes and its `&&`.
- That shell is not an interactive one: the aliases that yours loads for interactive use only are not there.
- Its terminal is 120 columns wide, or as wide as `--cols` says, and 50 lines high. Both what it prints normally and its error messages are recorded.
- It reads what you type. Where nobody types (in a script, in a pipeline, in CI), it reads the input of `pyclishot` instead: `echo y | pyclishot ...` answers a question, and at the end of that input a question gets no answer and does not block the script. A program that asks on the terminal and not on its input, as `ssh` and `sudo` do for a password, has no terminal to ask on there: it fails at once, as in any script that no terminal started. Its output still goes to a terminal, but a program that wants one for its input too refuses to start: `docker run -it` says `the input device is not a TTY`. Write `docker run -t` there.
- Pagers are off (`PAGER`, `GIT_PAGER` and `MANPAGER` are set to `cat`), and `TERM` is set to `xterm-256color` when it is unset or `dumb`.
- The recording stops when the command ends. A program that it left running in the background has one more second for what it still prints. Its terminal then closes, as when you close a terminal window: this ends the program, unless it was started to outlive its terminal (`nohup`, `setsid`).
- An interrupt signal sent to `pyclishot` is passed on to the command as Ctrl-C, and the picture is still made. In a script, this draws a command that never ends: `timeout -s INT 5 pyclishot -o ping.png "ping localhost"`.
- If it fails, `pyclishot` says so and still makes the picture.

## How the output is drawn

The output is written to a screen as a terminal does it, and the picture shows the lines that this screen ends up with.

- **Progress bars and spinners.** A program that goes back to write over a line, or over the lines above it, shows its last state only: carriage returns, cursor moves and erasures are obeyed, and so are the rows that a program keeps still while the others scroll, as `apt` does for the bar at the bottom of the screen.
- **Colors.** The 16 ANSI colors use the palette of the theme, dark or light. 256-color and 24-bit colors are drawn as they are. In a light window, the ones that are too pale to be read on white are darkened. With `--colors`, the 16 colors are the ones of your terminal, and no color is darkened. Bold is kept. Dim text is gray, and a dim text that has a color keeps it: the color is drawn nearer to the one of the window, as far as it can still be read. Concealed text is left blank. Background colors, italic, underline and reverse video are not drawn.
- **Wide characters.** A Chinese, Japanese or Korean character takes two columns, and so do most emoji, as in a terminal.
- **Links and handles.** In text that has no color of its own, URLs have the blue of the theme and `@handles` its purple. With `--colors`, a URL keeps the color of the text when the blue of your terminal is hard to read on its background, and a handle when its purple is.
- **The sign of Kali.** The `㉿` of the Kali prompt is not in the font of `pyclishot`. It is drawn as a shape, a K in a circle: the prompt is the same on every machine, with no font to install.
- **Clearing.** When a command clears the screen, the picture shows what was printed after that.
- **Boxes and trees.** The line-drawing character set that `pstree -G` and older programs switch to is drawn with the box characters of Unicode.
- **Other escape sequences.** Window titles, hyperlinks and the rest are dropped.
- **Docker layers.** In a saved output of `docker pull` or `docker push`, each layer keeps one line with its last status.
- **Size.** The window is as wide as its longest line: at least 60 columns, and at most 210 unless `--cols` gives a wider terminal. The windows of one picture are as wide as the widest of them. It is as tall as the output is long: “A smaller picture”, above, tells how to shorten it.

## Limits

- Full-screen programs (htop, vim, less, fzf) do not make a picture. Most of them give the screen back when they quit, so nothing of them is left to draw, and the others lose their background colors.
- The font of `pyclishot` has no emoji, no Chinese, Japanese or Korean characters, and none of the Braille patterns that many spinners are made of. Such a character is drawn in its place with a font of your system that has it, and as an empty box when no font has it: the same output can give another picture on another machine.
- An emoji that is made of several characters (a flag, a family, a skin tone) is drawn as its parts, one after the other.
- On Windows there is no pseudo-terminal. Commands are run by `cmd.exe` with their output in a pipe, and `FORCE_COLOR` and `CLICOLOR_FORCE` are set to ask them for colors. For a program that ignores both, save the output with its colors and use `@FILE`. In PowerShell, write it in quotes, `'@pull.txt'`: an `@` that starts a word has a meaning of its own there. The output is read as UTF-8: text that a program writes in another encoding is not drawn right. `--colors terminal` is not for Windows: give a file of colors there.
- The SVG names its font and does not embed it. It looks right only where DejaVu Sans Mono is installed. The PNG has no such limit.

## Development

```bash
git clone https://github.com/mpgn/pyclishot && cd pyclishot
uv sync
uv run pytest
uv run ruff check
```

The tests draw the saved outputs of `examples/` and compare the result with the SVG and PNG stored there. After a change to the drawing, draw them again with the commands of [`examples/README.md`](https://github.com/mpgn/pyclishot/blob/main/examples/README.md), look at the new pictures, then commit them.

## License

BSD 2-Clause: see [LICENSE](https://github.com/mpgn/pyclishot/blob/main/LICENSE). The DejaVu Sans Mono fonts in `src/pyclishot/fonts/` keep [their own license](https://github.com/mpgn/pyclishot/blob/main/src/pyclishot/fonts/LICENSE).
