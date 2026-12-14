# pyclishot

Clean screenshots of real terminal output, in one command.

`pyclishot` runs your command, records what it prints with its colors, and draws it in a terminal window, dark or light: a PNG ready to post, with an SVG next to it. There is no window to resize and nothing to crop, and every picture has the same look.

It is made mainly for social posts: the picture that you attach to a post on X, LinkedIn or Mastodon. It fits a README, a blog article or slides as well.

**Documentation: [pyclishot.wiki](https://www.pyclishot.wiki)**: each option with its pictures, how a command runs, how the output is drawn.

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

<p align="center">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git.png"
       width="70%" alt="The output of git log drawn by pyclishot">
</p>

The command runs in a terminal of its own, so it prints its colors as it does on your screen. You see its output while it runs. If it asks a question you can answer, and Ctrl-C stops the command, not `pyclishot`: the picture shows what was printed until then.

To put several commands in one window, give them one after the other:

```bash
pyclishot -o repo.png "git status --short" "git log --oneline -3"
```

### A light window, the window of another terminal

`--light` draws the same window with dark text on white, for a page or a slide with a light background. `--theme` draws the window in other colors, or the window of another terminal with its title bar, its prompt and its colors: `mac-brown`, `dracula`, `solarized`, `kali`, `exegol`, `powershell` or `bash`.

```bash
pyclishot -o git-light.png --light "git log --oneline --graph -8"
pyclishot -o git-kali.png --theme kali "git log --oneline --graph -8"
```

<p align="center">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-light.png"
       width="49%" alt="The same output of git log drawn by pyclishot in a light window">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-kali.png"
       width="49%" alt="The output of git log drawn by pyclishot in the window of the Kali Linux terminal, after its prompt on two lines">
</p>

A theme is a look, and nothing more: the command still runs in your own shell. More in the documentation: [a light window](https://www.pyclishot.wiki/the-window/light-window), [each theme with its picture](https://www.pyclishot.wiki/the-window/themes), [the colors of your own terminal](https://www.pyclishot.wiki/the-window/terminal-colors).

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

Use this for a command you cannot run again, for an output that comes from another machine, or to edit the output first. The documentation tells [how to save an output with its colors](https://www.pyclishot.wiki/the-commands/saved-output).

### Several windows in one picture

To show a before and an after, or the same command on two machines, give `-t` several times. Each `-t` after the first one opens a new window under the one before, with that title and the commands that follow it:

```bash
pyclishot -o windows.png \
    -t "pytest - before the fix" "pytest -q" @before.ansi \
    -t "pytest - after the fix" "pytest -q" @after.ansi
```

<img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/windows/windows.png"
     width="100%" alt="Two windows drawn by pyclishot in one picture, one under the other: a pytest run that fails, titled before the fix, then the run that passes, titled after the fix">

More in the documentation: [several windows in one picture](https://www.pyclishot.wiki/the-commands/several-windows).

### The git branch in the prompt, a command that is not drawn

`--git-branch` writes the git branch of the current folder in the prompt. `--hidden` takes the numbers of the commands that only prepare what the next one shows: they run in their turn, and the picture has no line of them. Here are four commands drawn in two windows, then the same four in one window of another theme:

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

Each picture draws the two `git log` only. The two `git checkout` ran and are not in it: the prompt of the second `git log` has the branch that the first `git checkout` went to. More in the documentation: [the git branch in the prompt](https://www.pyclishot.wiki/the-window/git-branch), [a command that runs and is not drawn](https://www.pyclishot.wiki/the-commands/hidden-commands).

## Documentation

[pyclishot.wiki](https://www.pyclishot.wiki) has a page for each of these:

| To | Read |
| --- | --- |
| Give the commands in a file, with `-f` | [Commands from a file](https://www.pyclishot.wiki/the-commands/commands-from-a-file) |
| Draw the first lines or the last ones of a long output | [A smaller picture](https://www.pyclishot.wiki/the-commands/smaller-picture) |
| Know how wide the window gets | [Long lines](https://www.pyclishot.wiki/the-commands/long-lines) |
| Draw with the colors of your terminal | [The colors of your terminal](https://www.pyclishot.wiki/the-window/terminal-colors) |
| Sign a picture with your handle | [Your handle in the title bar](https://www.pyclishot.wiki/the-window/social-handle) |
| Leave out the title bar or the background | [The title bar](https://www.pyclishot.wiki/the-window/title-bar), [The window alone](https://www.pyclishot.wiki/the-window/no-background) |
| Know which shell runs a command, what it reads, when it stops | [How a command runs](https://www.pyclishot.wiki/reference/how-a-command-runs) |
| Know what is drawn of progress bars, colors and wide characters | [How the output is drawn](https://www.pyclishot.wiki/reference/how-the-output-is-drawn) |
| Know what `pyclishot` does not draw, and what differs on Windows | [Limits](https://www.pyclishot.wiki/reference/limits) |

The files of all the pictures of this page are in [`examples/`](https://github.com/mpgn/pyclishot/tree/main/examples).

## Options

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
