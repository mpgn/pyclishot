# Notes for coding agents

Read this before you change the code or open a pull request. It says how the project is checked and what a change must bring with it.

## The project

`pyclishot` runs a command, records what it prints, and draws it in a terminal window: an SVG, then a PNG. The steps are one module each, in `src/pyclishot/`:

| Module | What it does |
| --- | --- |
| `cli.py` | The command line: options, saved outputs (`@FILE`), files of commands (`-f FILE`), the windows of a picture (`-t`), the files that are written. |
| `run.py` | Runs a command in a pseudo-terminal (a pipe on Windows) and records its output. |
| `library.py` | `pyclishot.screen()`, the one function for other Python programs: the program that calls it goes on in a pseudo-terminal, in a new process, and the first process records it and draws it. |
| `terminal.py` | Replays the recorded bytes on an emulated screen and gives the colored lines. |
| `svg.py` | Draws the window as an SVG document. |
| `theme.py` | Colors and geometry: the themes of `--theme`, each with a dark window and a light one, and a theme with the colors of a terminal. |
| `colors.py` | The colors of a terminal for `--colors`: asks the terminal for them, reads and writes the file that keeps them. |
| `prompt.py` | The prompt of the user's shell for `--theme terminal`: starts the shell in a pseudo-terminal of its own, and reads the prompt that it draws there. |
| `blur.py` | The texts that `--blur`, `--blur-auto` and `--blur-target` hide: finds them in the lines and in the titles, and takes them out. |
| `leaks.py` | The secrets for `--blur-auto`: asks Betterleaks for them, a package absent on Windows, and says what to hide. |
| `tools/` | The tools that `--blur-auto` has rules for, one file each: `nxc.py` for NetExec, `bloodyad.py` for bloodyAD. `base.py` is what they have in common, and `__init__.py` lists them and reads each command with the rules of its tool. |
| `glyphs.py` | How many columns a character takes, and whether DejaVu Sans Mono, the bundled font of the text, draws it. |
| `render.py` | Turns the SVG into a PNG with resvg and the bundled fonts: DejaVu Sans Mono for the text, Symbols Nerd Font for the icons of a prompt. |

## Check your change

CI runs these on Linux, macOS and Windows, with Python 3.11 to 3.15. Run them before you push:

```bash
uv sync
uv run ruff format        # CI fails on a file that this command would change
uv run ruff check
uv run pytest
```

- Lines are up to 160 characters long, and every file ends with a newline. `ruff format` does both.
- The code must run on Python 3.11: no syntax or library feature that came later.
- Each Python is supported at its latest release. A defect of an older release that Python has fixed is not worked around here, and gets no test.
- Windows has no pseudo-terminal, no `termios`, and lacks signals such as `SIGHUP` and `SIGCONT`. Look at how `run.py`, `colors.py`, `prompt.py` and their tests guard what only POSIX has: a test file must still be collected on Windows.
- The tests set `SHELL=/bin/sh`: write the commands of a test for `sh`.

## The pictures must not move by accident

Each folder of `examples/` holds a saved output and the picture drawn from it. `test_examples_are_reproduced` draws them again: the SVG must be the same byte for byte, the PNG the same within a tolerance.

- A change that is not meant to alter the drawing leaves `examples/` as it is. If a test of the examples fails, the default output changed: fix the code, not the example.
- When the drawing is meant to change, draw the examples again with the commands of `examples/README.md`, look at each new picture, and commit them with the change.
- `examples/cover` is the picture at the top of the README: four of these windows on one canvas, put there by `examples/cover/cover.py`. When the drawing changes, run the script again: `test_the_cover_of_the_readme_is_reproduced` fails until the cover is the new one.
- Draw `examples/unicode` and the cover again only on a machine that has fonts for emoji, Japanese and Korean: each machine draws these characters with its own fonts.
- The `.ansi` files are raw captures. Do not edit them or change their line endings.

## What a new option brings with it

An option is done when all of this is in the same pull request:

1. The argument in `build_parser`, with a help text, and the option in `USAGE`.
2. A row in the options table of `README.md` that says what the user will see, not only the name of the feature.
3. A sentence in the docstring of each function that gets a new parameter, if the parameter changes what the function returns.
4. Tests of what the user gets: the files written, the pixels, the text shown. If the option changes the drawing, test it with `--light` too and at the default scale.
5. If the option changes the drawing, an example: the picture in `examples/`, its command in `examples/README.md`, and its entry in `test_examples_are_reproduced`.

`--theme terminal` is the one exception to the last point: what it draws depends on the machine, on its shell and on its terminal, so it has no picture in `examples/`. Its tests draw the prompt of `tests/shell.py`, a shell that draws the same prompt on every machine, with the colors of a file. The two pictures of it in the README are in `assets/`: they were drawn once, with the prompt of starship, and no test draws them again.

The example of `--blur-auto`, `examples/env`, is checked in `tests/test_leaks.py`, in a process of its own: the engine of Betterleaks keeps threads once it is loaded, and the other tests start commands from their process, which is not safe beside threads. For the same reason, `leaks.py` loads it after the last command has run. The tests of the tools run without it, with the fixture `no_betterleaks`, and check their own examples.

## What other programs call

`pyclishot.screen()` is the only function that is promised to other programs: its name, its parameters and what they do stay the same from one version to the next. The rest of the package may change. The program that calls it must run once: in the process that records, no line of that program may run after the call.

## Style

- Comments and docstrings are in plain English and say why, not what the next line does.
- A test is named after the behavior it checks, as a sentence: `test_light_draws_the_same_window_with_dark_text_on_white`.
- A test that compares two outputs must fail when they differ: try it once with the wrong value.
- Functions of `src/` have type hints.

## Limits

- On Linux and macOS `pyclishot` has two runtime dependencies, `resvg-py` and `betterleaks-sdk` (for `--blur-auto`); on Windows it has `resvg-py` alone, because Betterleaks has no wheel there. Do not add another dependency without the agreement of the maintainer: open an issue first.
- `--blur-auto` hides what the rules of Betterleaks find, and what the rules of a tool find in its own commands. A rule for any command is not added here: it is for Betterleaks.
- A tool is added with a file in `tools/`, its name in `KNOWN`, its file of tests and its example. A rule reads one shape of line, taken from the code of the tool, and comes with that line in the tests, and with one that looks like it and must stay readable. No real password, hash, address or name goes into a test or an example: invent them.
- Do not change the version, the tags or the workflows in a pull request. The maintainer makes the releases.
- In the description of a pull request, say what the diff contains and which checks you ran. Do not announce a change that is not in the diff.
