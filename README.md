<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/mpgn/pyclishot/main/assets/logo-title-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/mpgn/pyclishot/main/assets/logo-title-light.png">
    <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/assets/logo-title-light.png"
         width="420" alt="pyclishot, with its logo: an instant photo of a terminal prompt">
  </picture>
</p>

<p align="center">Clean screenshots of real terminal output, in one command.</p>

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
- **Light.** Two dependencies: the [resvg](https://pypi.org/project/resvg-py/) renderer, and [Betterleaks](https://github.com/betterleaks/betterleaks), which finds the secrets for `--blur-auto` and is not installed on Windows. No browser, no image library and no font to install: about 4,300 lines of Python, in a wheel under 2 MB.
- **Tested.** More than 600 tests, and a screen emulation that was checked case by case against tmux: the picture shows what a terminal shows, progress bars and cursor moves included.
- **Reviewed.** The code went through several rounds of adversarial review by Claude Fable 5.2, the Mythos-class model of Anthropic. Each finding was reproduced before it was fixed.

## Install

With Python 3.11 or later:

```bash
pipx install pyclishot
# or
uv tool install pyclishot
```

This installs the command under two names, `pyclishot` and the shorter `pshot`: `pshot -o git.png "git log"` does the same as `pyclishot -o git.png "git log"`. With `uvx`, which runs a package without installing it, write the full name: `uvx pyclishot`.

There is nothing else to install. `pyclishot` does not use a browser, and its fonts ship with the package: DejaVu Sans Mono for the text, Symbols Nerd Font for the icons of a prompt.

One option, `--blur-auto`, uses a second package for most commands, [Betterleaks](https://github.com/betterleaks/betterleaks) (about 10 MB). `pip install pyclishot` brings it on Linux and macOS; Windows has no wheel for it, and there `--blur-auto` reads a command of NetExec or of bloodyAD alone.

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

These themes are looks, and nothing more: the command still runs in your own shell. More in the documentation: [a light window](https://www.pyclishot.wiki/the-window/light-window), [each theme with its picture](https://www.pyclishot.wiki/the-window/themes), [the colors of your own terminal](https://www.pyclishot.wiki/the-window/terminal-colors).

`--theme terminal` is your own terminal instead: the default window, with the colors of the terminal that `pyclishot` runs in and the prompt that your shell draws before a command. Below, the same command in two terminals whose shell draws its prompt with starship: its default prompt, and one made of blocks.

```bash
pyclishot -o status.png --theme terminal "git status"
```

<p align="center">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/assets/terminal-starship.png"
       width="49%" alt="The output of git status drawn by pyclishot after the prompt that the shell draws: the default prompt of starship, on two lines, with the folder, the git branch and the versions of the package and of Python">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/assets/terminal-starship-blocks.png"
       width="49%" alt="The same output after another prompt of starship: colored blocks joined by arrows, with the user, the folder, the git branch, the version of Python and the time">
</p>

The picture shows what your prompt shows, such as the name of your machine or a cloud account. `--blur TEXT` hides a text wherever the picture writes it:

```bash
pyclishot -o git-blur.png --theme bash --blur user@ubuntu --blur archidote "git log --oneline --graph -8"
```

<p align="center">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/git/git-blur.png"
       width="70%" alt="The output of git log in the terminal of Ubuntu, where two names are blurred: the one of the user and the machine in the prompt, and the one of an account in the output">
</p>

### Hide the secrets

`--blur-auto` looks for keys, tokens and passwords in the commands and in what they print, and hides them the same way. You do not have to name them:

```bash
pyclishot -o env.png --blur-auto "cat .env"
```

<p align="center">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/env/env.png"
       width="70%" alt="The output of cat .env, where the password and the key are blurred, and the rest is not">
</p>

The secrets are found by the 500 rules of [Betterleaks](https://github.com/betterleaks/betterleaks), on your machine: nothing is sent anywhere. They know the tokens of many services, private keys, and a password that is written after `password=` or `password:`. **They do not find every secret.** A password after an option such as `-p`, after `pwd=`, in an address, or alone in a line, looks like any other word: give it to `--blur`, and look at the picture before you post it.

```bash
pyclishot -o login.png --blur-auto --blur 'Winter-2026' "sshpass -p 'Winter-2026' ssh admin@10.0.0.4 uptime"
```

Some tools have rules of their own, that `--blur-auto` adds when it sees their name in the command. For [NetExec](https://github.com/Pennyw0rth/NetExec), they find the password after `-p`, the passwords and the hashes that `nxc` prints, and the name of your account in the paths where it saves its results:

```bash
pyclishot -o nxc.png --blur-auto "nxc smb 10.0.0.4 -u alice -p Winter-2026 -M gpp_password -M spider_plus"
```

<p align="center">
  <img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/nxc/nxc.png"
       width="100%" alt="The output of nxc with two modules, where the two passwords are blurred, in the command and in the output, and the name of the account in the path of a saved file">
</p>

For [bloodyAD](https://github.com/CravateRouge/bloodyAD), they find the password after `-p`, the new one of `set password` or `add user`, and the attributes that hold a password or a hash.

`pyclishot` says which rules it used, `--blur-auto (nxc, betterleaks)` for example: the ones of a tool are not used when an alias or a script runs it. They need no other package, and work on Windows too.

An IP address is no secret for `--blur-auto`. `--blur-target` hides the addresses, whatever the command, and the domain that a tool with rules of its own names:

```bash
pyclishot -o ping.png --blur-target "ping -c 3 10.0.0.4"
```

**Only the picture is blurred.** Your terminal still shows the whole output of the command while it runs, with its secrets: keep this in mind when you share your screen or keep a log.

### Several windows in one picture

To show a before and an after, or the same command on two machines, give `-t` several times. Each `-t` after the first one opens a new window under the one before, with that title and the commands that follow it:

```bash
pyclishot -o windows.png \
    -t "pytest - before the fix" "pytest -q" @before.ansi \
    -t "pytest - after the fix" "pytest -q" @after.ansi
```

<img src="https://raw.githubusercontent.com/mpgn/pyclishot/main/examples/windows/windows.png"
     width="100%" alt="Two windows drawn by pyclishot in one picture, one under the other: a pytest run that fails, titled before the fix, then the run that passes, titled after the fix">

`@before.ansi` is a saved output: the command before it is drawn with what the file holds, and does not run. More in the documentation: [several windows in one picture](https://www.pyclishot.wiki/the-commands/several-windows), [draw an output you saved](https://www.pyclishot.wiki/the-commands/saved-output).

### In your own Python program

A Python program can make the picture of itself. Give it an option such as `--screen`, and call `pyclishot.screen()` when the user asks for it:

```python
import argparse
import pyclishot

parser = argparse.ArgumentParser()
parser.add_argument("target")
parser.add_argument("--screen", action="store_true", help="make a picture of the output")
args = parser.parse_args()
if args.screen:
    pyclishot.screen()

print("scan of", args.target)
```

`python scan.py 10.0.0.4 --screen` then works as usual, and writes `scan.png` and `scan.svg` when it ends. The picture shows `python scan.py 10.0.0.4`, without `--screen`, and all that is printed after the call, by the programs that yours starts too. **Your program runs once**: a scan is not done a second time for the picture. It is drawn also when the program fails or is stopped with Ctrl-C, but not when it is ended from outside, by `kill` or `timeout`: `timeout -s INT 60 ...` stops it as Ctrl-C does.

- Call it right after the options are read, before your program opens a connection or starts a thread. A program of `asyncio` calls it before `asyncio.run()`.
- The arguments have the names of the options of the command line, and none is needed:

```python
pyclishot.screen(
    "report.png",  # the picture, scan.png if you do not name it: it replaces the one before
    blur=[args.password, args.target],  # texts to hide: what is None or empty is left out
    blur_auto=True,  # look for secrets, as --blur-auto does
    blur_target=True,  # hide the IP addresses, as --blur-target does
    theme="dracula",
    light=True,
    cols=100,  # the width of the terminal: a longer line goes on at the next line
)
```

- **Nothing is hidden unless you ask for it**: a password that is in the command or in the output can be read in the picture. Your program knows its own secrets: give them to `blur`. `blur_auto` finds others, not all of them. It uses its rules for `nxc` and `bloodyAD` when the command is one of these tools, not when your program starts them: the passwords and the hashes that they print there may stay readable.
- `--screen report.png` works too, with `add_argument("--screen", nargs="?", const="scan.png")` and `pyclishot.screen(args.screen)`: the command is drawn without the option and without that name.
- `command="..."` gives the command to draw, when it was typed in a way that Python does not know: with an alias, a pipe or `uv run`. `option="--shot"` tells the name of your option, when it is not `--screen`.
- It needs Linux or macOS. On Windows the program stops at the call and says why.

While your program is recorded, a few things are not as usual:

- It writes in a terminal of pyclishot. In a pipe or a file, `python scan.py 10.0.0.4 --screen | tee log` for example, its errors come with its output, and each line ends as in a terminal.
- In such a pipe the picture may have no colors, when the program chose to write none before the call. `FORCE_COLOR=1 python scan.py ...` gives them back with most tools.
- Ctrl-Z does not suspend it, and a program that it leaves in the background is ended with it, unless it is started with `start_new_session=True`.
- An output that is too long for a PNG, about a thousand lines, is written in the SVG alone.

## Documentation

[pyclishot.wiki](https://www.pyclishot.wiki) has a page for each of these:

| To | Read |
| --- | --- |
| Draw an output without running its command, with `@FILE` | [Draw an output you saved](https://www.pyclishot.wiki/the-commands/saved-output) |
| Run a command and leave it out of the picture, with `--hidden` | [A command that runs and is not drawn](https://www.pyclishot.wiki/the-commands/hidden-commands) |
| Write the git branch in the prompt, with `--git-branch` | [The git branch in the prompt](https://www.pyclishot.wiki/the-window/git-branch) |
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
| `--theme NAME` | Draw another window in place of `mac`, the default: `mac-brown`, `dracula` or `solarized`, the same window in other colors, `exegol`, the same window with the prompt of Exegol, or the window of another terminal, `kali`, `powershell` or `bash`. The title bar with its buttons, the prompt before each command, the colors of the text and the colors of a command as it is typed are the ones of that terminal. The command still runs in your own shell. `terminal` is your own terminal: the default window with the colors of the terminal that `pyclishot` runs in, as `--colors terminal` takes them, and before each command the prompt that your shell draws, with its colors, its backgrounds and what it shows of the folder or of git. To read that prompt, `pyclishot` starts the shell that `$SHELL` names, bash, zsh or fish for example: once before the commands run, and again after each command that ran. What the shell prints when it starts is not drawn. A prompt that writes at the right end of the line keeps the window as wide as the terminal, 120 columns unless `--cols` gives another width. Where the terminal does not tell its colors, the window has the default ones, and `pyclishot` says so. The icons of a prompt are drawn with the font Symbols Nerd Font, which comes with `pyclishot`: they are the same on a machine that does not have that font. Not with `--light`, `--git-branch` or `--git-branch-custom`, and not on Windows. |
| `--light` | Draw a light window: dark text on white, or on cream in `dracula` and `solarized`. Each theme has one. Not with `--colors` or `--theme terminal`: the window is then light when the background of the colors of the terminal is lighter than their text. |
| `--colors terminal` | Draw the window with the colors of the terminal that `pyclishot` runs in, in place of the ones of the theme: the color of its text, the color of its background and its 16 colors, as you see them there. The title bar, the buttons and the prompt stay the ones of `--theme`: for the prompt of your shell too, give `--theme terminal`. Where there is no terminal, or one that does not tell its colors, `pyclishot` says so and draws nothing. |
| `--colors FILE` | The same, with the colors that `FILE` holds: a file that `--save-colors` wrote, or one that you wrote in the same way. For a script, for CI, and for a terminal that does not tell its colors. |
| `--save-colors FILE` | With `--colors`, write the colors of the picture in `FILE`, for `--colors FILE`. |
| `--git-branch` | Write the git branch of the current folder in the prompt, where the shell of the theme shows one: `main ❯` in the default window, `user@ubuntu:~ (main)$` in `bash`. `pyclishot` asks git for it before each command: after a command that changes the branch, the prompt has the new one. Where no branch is checked out, the prompt has the short hash of the commit. Outside a git repository, `pyclishot` says so and draws nothing. Not with `--theme terminal`: its prompt is the one of your shell, which shows a branch or not. |
| `--git-branch-custom NAME` | The same, with `NAME` as the branch: git is not asked. For an output that was saved on another branch, or for a folder that is not a git repository. Not with `--git-branch`. |
| `--social HANDLE` | Write `HANDLE`, your name on a social network for example, at the right end of the title bar, in the color of the title: before the buttons, in a theme that has them there. It is kept whole: a title given with `-t` widens the window when the two do not fit, and the title by default is cut shorter. In a picture of several windows, it is on the first one. |
| `--blur TEXT` | Hide `TEXT` wherever the picture writes it: in a prompt, in a command, in what a command prints and in the title bar. For the name of your machine, a cloud account or a password. It is drawn blurred, as wide as it is, or as dots in the title bar, and neither the PNG nor the SVG holds it: the letters under the blur are others. `TEXT` is found as you write it, with its capitals and its small letters, and also where the edge of the window cuts it in two. When it is written nowhere, `pyclishot` says so. What a program cut itself, in a table or as `my-ser…`, is not found: look at the picture before you post it. Repeat the option to hide several texts. Write a text that starts with a dash as `--blur=-secret`. |
| `--blur-auto` | Hide the keys, the tokens and the passwords that Betterleaks finds in the commands, in what they print and in the titles, as `--blur` does. A command of NetExec or of bloodyAD is read with rules of its own too: they hide the password of `-p`, NT hashes, AES keys, Kerberos hashes, the passwords that the tool prints, and the name of your account in the paths of its files. A secret is hidden wherever the picture writes it whole. A user name or an e-mail address is no secret, and stays: hide it with `--blur`. `pyclishot` says which rules it used, how many secrets they found, and of which kind. They do not find all of them: a password in a sentence, one after the `-p` of another tool, or a second copy that a program cut short. Look at the picture before you post it. Betterleaks comes with `pyclishot` on Linux and macOS; on Windows, where it has no wheel, `--blur-auto` reads a command of NetExec or of bloodyAD alone. |
| `--blur-target` | Hide the IP addresses, in any command and in what it prints. For NetExec and bloodyAD, hide the domain that they name too, also when it is written `CORP` or `DC=corp,DC=example`. The name of a machine stays: hide it with `--blur`. The secrets stay too: add `--blur-auto` to hide them. |
| `--no-topbar` | Draw the window with no title bar: no buttons and no title, the window starts with the first command. The picture is that much lower. Not with `-t` or `--social`, which write in the title bar. |
| `--no-background` | Draw the window alone, with no gradient and no glow around it. The picture is as small as the window, and the PNG is transparent around its round corners, and between two windows: a site that does not keep the transparency fills them with a color of its own. |

## Development

Contributions are welcome: [CONTRIBUTING.md](https://github.com/mpgn/pyclishot/blob/main/CONTRIBUTING.md) says how to report a bug and how to send a change. The project has a [code of conduct](https://github.com/mpgn/pyclishot/blob/main/CODE_OF_CONDUCT.md).

```bash
git clone https://github.com/mpgn/pyclishot && cd pyclishot
uv sync
uv run pytest
uv run ruff check
```

The tests draw the saved outputs of `examples/` and compare the result with the SVG and PNG stored there. After a change to the drawing, draw them again with the commands of [`examples/README.md`](https://github.com/mpgn/pyclishot/blob/main/examples/README.md), look at the new pictures, then commit them.

## License

BSD 2-Clause: see [LICENSE](https://github.com/mpgn/pyclishot/blob/main/LICENSE). The fonts in `src/pyclishot/fonts/` keep their own licenses: [the one of DejaVu Sans Mono](https://github.com/mpgn/pyclishot/blob/main/src/pyclishot/fonts/LICENSE), and [those of Symbols Nerd Font](https://github.com/mpgn/pyclishot/blob/main/src/pyclishot/fonts/LICENSE-SymbolsNerdFont), the icon font of Nerd Fonts.
