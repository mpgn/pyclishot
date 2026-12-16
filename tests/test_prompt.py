"""The prompt that the shell of the user draws, read from a terminal that the shell is started in."""

import os
import shutil
import sys
import time

import pytest

from pyclishot import prompt, run
from pyclishot.terminal import ROWS, runs
from pyclishot.theme import DIM, GREEN, on_ground

needs_a_terminal = pytest.mark.skipif(run.pty is None, reason="no pseudo-terminal on Windows")


def written(found):
    """The text of each line of a prompt."""
    return ["".join(text for text, _, _ in runs(line)) for line in found.lines]


def test_the_prompt_is_what_the_shell_draws_again_and_not_what_its_startup_files_printed(shell):
    shell.draws("\x1b[1;32mme\x1b[0m in \x1b[44m dir \x1b[0m\r\n$ ")
    found, whole = prompt.asked(120)
    assert whole and written(found) == ["me in  dir ", "$"]  # no "Welcome to the shell of the tests"
    assert (found.row, found.column) == (1, 2)  # where a command is typed: after the blank that ends the prompt
    assert runs(found.lines[0]) == [("me", "green", True), (" in ", None, False), (" dir ", on_ground(None, "4"), False)]
    assert shell.started() == 1


def test_the_prompt_has_the_16_colors_of_the_terminal_that_is_given(shell):
    shell.draws("\x1b[92mbright\x1b[0m \x1b[30mblack\x1b[0m \x1b[30;44m dir \x1b[0m$ ")
    found, _ = prompt.asked(120)  # with no colors, the names that each theme has a shade of: the bright green is the green
    assert [run for run in runs(found.lines[0]) if run[0].strip()] == [
        ("bright", GREEN, False),
        ("black", DIM, False),
        (" dir ", on_ground("0", "4"), False),
        ("$", None, False),
    ]
    palette = [f"#0000{number:02x}" for number in range(16)]
    found, _ = prompt.asked(120, palette)
    # on a background the number is kept in both cases: the theme has the color for it
    assert [color for text, color, _ in runs(found.lines[0]) if text.strip()] == ["#00000a", "#000000", on_ground("0", "4"), None]


@pytest.mark.parametrize("ways", [("logo",), ("logo", "slow")])
def test_a_screen_that_a_startup_file_clears_is_not_taken_for_the_one_that_the_shell_draws_again(shell, ways):
    # The logo stays longer than a prompt takes to be whole: only the key tells the two apart, which the shell has not read yet.
    # And a shell that has read the key may take as long to erase the screen: the logo is still what was drawn before the key.
    shell.draws("fake$ ", *ways)
    found, whole = prompt.asked(120)
    assert whole and written(found) == ["fake$"]


def test_a_screen_that_the_shell_erased_is_no_prompt_until_something_is_drawn_on_it(shell):
    shell.draws("fake$ ", "halting")  # nothing is written for longer than a prompt takes to be whole, on an empty screen
    found, whole = prompt.asked(120)
    assert whole and written(found) == ["fake$"] and found.column == 6


@pytest.mark.parametrize("way", ["vi", "deaf"])
def test_a_shell_that_does_not_erase_its_screen_for_the_key_gets_the_keys_that_ask_again(shell, way):
    # in a vi mode the first key is written as a character, which is taken away; a key that a startup file took is typed again
    shell.draws("fake$ ", way)
    start = time.monotonic()
    found, whole = prompt.asked(120, again=0.5)
    assert whole and written(found) == ["fake$"] and found.column == 6
    assert time.monotonic() - start >= 0.5  # the other keys are not typed to a shell that may still answer the first one


def test_a_shell_that_never_draws_its_prompt_again_is_refused_with_what_it_wrote_and_the_way_out(shell):
    shell.draws("fake$ ", "mute")
    start = time.monotonic()
    with pytest.raises(prompt.Refused) as refused:
        prompt.asked(120, limit=2.5)
    assert 2.5 <= time.monotonic() - start < 6
    message = str(refused.value)
    assert message.startswith(f"{shell.path} did not draw its prompt again in 2.5 seconds when Ctrl-L was typed to it (it wrote ")
    assert "fake$ ^L" in message and message.endswith("write SHELL=/path/to/that/shell before pyclishot")


def test_a_shell_that_ends_is_refused_at_once_with_its_last_words(shell):
    shell.draws("fake$ ", "gone")
    start = time.monotonic()
    with pytest.raises(prompt.Refused) as refused:
        prompt.asked(120)
    assert time.monotonic() - start < prompt.LIMIT / 2
    assert str(refused.value).startswith(f"{shell.path} ended before it drew a prompt (it wrote ") and "this shell has no home" in str(refused.value)


@needs_a_terminal
def test_a_shell_that_cannot_be_started_is_refused_with_the_reason(monkeypatch, tmp_path):
    broken = tmp_path / "shell"
    broken.write_text("#!/nowhere/at/all\n", encoding="utf-8")
    broken.chmod(0o755)
    monkeypatch.setenv("SHELL", str(broken))
    with pytest.raises(prompt.Refused, match="ended before it drew a prompt .*cannot run .*shell: "):
        prompt.asked(120)


def test_a_prompt_whose_shell_never_stops_writing_is_taken_at_the_limit_and_told_as_not_whole(shell):
    shell.draws("fake$ ", "busy")
    start = time.monotonic()
    # the shell writes 30 times in each second: a machine that stops it for a moment between two writes does not make it quiet
    found, whole = prompt.asked(120, limit=2.5, quiet=1)
    assert not whole and written(found) == ["fake$"] and time.monotonic() - start >= 2.5


def test_the_part_of_a_prompt_that_waits_for_git_is_waited_for(shell):
    # The shell is quiet for longer than a prompt takes to be whole while the program runs, and then draws the part that is late:
    # a prompt that is taken before has no "late". The program still runs for a while: the prompt is not taken when it ends, by chance
    shell.draws("{late}fake$ ", "git")
    if shutil.which("ps") is None:
        pytest.skip("the programs cannot be listed here")
    found, whole = prompt.asked(120)
    assert whole and written(found) == ["late fake$"]


def test_git_is_found_under_the_shell_in_what_the_system_lists():
    linux = "    1     0 systemd\n  900     1 bash\n  950   900 git\n  951   950 git\n  990     1 git\n"
    assert prompt.git_runs(linux, 900) and not prompt.git_runs(linux, 990) and not prompt.git_runs(linux, 1234)
    assert not prompt.git_runs("  900     1 bash\n  950   900 gitstatusd\n  951   900 sleep\n", 900)  # another program whose name starts so
    deep = "  900     1 zsh\n  910   900 zsh\n  920   910 sh\n  930   920 git\n"
    assert prompt.git_runs(deep, 900)  # started by a program that the shell started
    macos = "  900     1 -zsh\n  950   900 /Library/Developer/CommandLineTools/usr/bin/git\n  960     1 /Applications/Git Tower.app/git\n"
    assert prompt.git_runs(macos, 900) and not prompt.git_runs(macos, 960)  # there a name is a whole path, with blanks or not
    # what cannot be read tells nothing: a list of another shape, a process that is its own parent
    assert not prompt.git_runs("PID   USER     TIME  COMMAND\n    1 root      0:00 git\n", 1)
    assert not prompt.git_runs("  5 5 git\n", 900) and not prompt.git_runs("", 900)


def test_the_questions_of_a_shell_to_its_terminal_are_answered_also_when_one_comes_in_two_parts(shell):
    # a shell that is not told what its terminal is, or where the cursor is, waits for the answer before it draws
    shell.draws("{late}fake$ ", "asks")
    found, whole = prompt.asked(120)
    assert whole and written(found) == ["answered fake$"]


def test_a_shell_is_as_deep_as_the_one_in_which_pyclishot_was_typed(shell, monkeypatch):
    # a shell adds one to the depth that it is given: the prompt then shows the depth of the shell of the user
    shell.draws("{depth} fake$ ")
    monkeypatch.setenv("SHLVL", "3")
    assert written(prompt.asked(120)[0]) == ["2 fake$"]


@pytest.mark.parametrize(("depth", "given"), [("3", "2"), ("1", "0"), ("0", "0"), ("many", "many"), ("", "")])
def test_the_shell_is_given_a_depth_that_is_one_lower_and_what_is_no_depth_as_it_is(monkeypatch, depth, given):
    # What the shell is given, and not what it shows: the sh of macOS, which starts the shell of the tests, writes a depth of its own
    # over one that is no number.
    started = []
    monkeypatch.setattr(prompt, "settled", lambda cols: {"SHLVL": depth, "COLUMNS": str(cols)})
    monkeypatch.setattr(prompt.os, "execvpe", lambda program, arguments, environment: started.append((program, environment)))
    prompt.start("/bin/sh", 120)
    assert started == [("/bin/sh", {"SHLVL": given, "COLUMNS": "120"})]


def test_the_shell_draws_its_prompt_in_a_terminal_of_the_width_that_is_asked(shell):
    shell.draws("{cols} columns\x1b[1;36Hright\x1b[1;12H")  # a part that the shell puts at the right of what it sees
    found, _ = prompt.asked(40)
    assert written(found) == ["40 columns" + " " * 25 + "right"] and (found.row, found.column) == (0, 11)


def test_the_blank_lines_that_start_a_prompt_are_left_out(shell):
    shell.draws("\r\n\r\nfake\r\n$ ")
    found, _ = prompt.asked(120)
    assert written(found) == ["fake", "$"] and (found.row, found.column) == (1, 2)


def test_an_escape_sequence_that_ends_what_was_read_waits_for_its_end():
    for cut in ("\x1b", "\x1b[", "\x1b[38;5", "\x1b[?25", "\x1b]0;a title", "\x1b]133;A\x1b", "\x1bPq", "\x1b("):
        assert prompt.CUT.search("text" + cut).group() == cut
    for whole in ("text", "\x1b[0m", "\x1b[38;5;12mtext", "\x1b]0;title\x07", "\x1b]133;A\x1b\\", "\x1b(B", "\x1b]0;lost\n$ "):
        assert prompt.CUT.search(whole) is None


def test_the_screen_of_a_shell_tells_when_it_is_erased_whole_whatever_the_way():
    screen = prompt.Display(40)
    cleared = 0
    for clear in ("\x1b[H\x1b[2J", "\x1b[H\x1b[J", "\x1b[1;1H\x1b[J", "\x1b[2J", "\x1bc", "\x1b[H\x1b[0J"):  # as the types of terminals have it
        screen.feed("some text\r\nmore" + clear)
        cleared += 1
        assert screen.erased == cleared and not screen.shown()
    for partial in ("\x1b[3J", "\x1b[J", "\x1b[1J", "\x1b[K", "\x1b[2;1H\x1b[J"):  # the lines above the screen, or a part of the screen
        screen.feed("some text\r\nmore" + partial)
        assert screen.erased == cleared


def test_a_shell_that_ends_is_refused_though_a_program_that_it_left_writes_without_end(shell):
    shell.draws("fake$ ", "orphan")
    start = time.monotonic()
    with pytest.raises(prompt.Refused) as refused:
        prompt.asked(120)
    assert time.monotonic() - start < 4  # its last words are read for half a second, and not for as long as they come
    assert str(refused.value).startswith(f"{shell.path} ended before it drew a prompt (it wrote ")
    # macOS takes the terminal away from what a shell leaves when it ends: that program writes nothing there
    assert str(refused.value).endswith("xxxx')") or sys.platform == "darwin"


def test_a_shell_that_asks_its_terminal_without_end_and_reads_no_answer_is_refused_at_the_limit(shell):
    shell.draws("fake$ ", "floods")
    start = time.monotonic()
    with pytest.raises(prompt.Refused) as refused:
        prompt.asked(120, limit=2.5)
    # an answer that the shell has no room for is dropped: waiting for that room would last for ever
    assert 2.5 <= time.monotonic() - start < 6 and "did not draw its prompt again in 2.5 seconds" in str(refused.value)


def test_the_lines_that_left_the_screen_by_its_top_are_no_part_of_the_prompt():
    screen = prompt.Display(20)
    screen.feed("\x1b[H\x1b[2J" + "".join(f"line {number}\r\n" for number in range(200)) + "$ ")
    found = prompt.taken(screen)
    assert len(found.lines) == ROWS and written(found)[-2:] == ["line 199", "$"] and (found.row, found.column) == (ROWS - 1, 2)


@pytest.mark.skipif(run.pty is None or shutil.which("bash") is None, reason="bash is not installed")
def test_bash_draws_its_prompt(monkeypatch, tmp_path):
    # the file that bash reads when a terminal of this system starts it: on macOS a terminal starts a login shell
    startup = ".bash_profile" if sys.platform == "darwin" else ".bashrc"
    (tmp_path / startup).write_text("echo 'a line of the startup file'\nPS1='\\[\\e[44m\\] level $SHLVL \\[\\e[0m\\] \\$ '\n", encoding="utf-8")
    for name, value in (("SHELL", shutil.which("bash")), ("HOME", str(tmp_path)), ("SHLVL", "3"), ("TERM", "xterm-256color")):
        monkeypatch.setenv(name, value)
    for name in ("PROMPT_COMMAND", "ENV", "BASH_ENV", "INPUTRC"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    found, whole = prompt.asked(80)
    assert whole and written(found) == [" level 3  $"] and (found.row, found.column) == (0, 12)
    assert runs(found.lines[0])[0] == (" level 3 ", on_ground(None, "4"), False)
    history = tmp_path / ".bash_history"
    assert not history.exists() or not history.read_text()  # the key is no command


@pytest.mark.skipif(run.pty is None or shutil.which("bash") is None, reason="bash is not installed")
@pytest.mark.parametrize(("login", "drawn"), [(True, "login$"), (False, "plain$")])
def test_the_shell_is_a_login_shell_where_a_terminal_starts_one(monkeypatch, tmp_path, login, drawn):
    (tmp_path / ".bash_profile").write_text("PS1='login$ '\n", encoding="utf-8")
    (tmp_path / ".bashrc").write_text("PS1='plain$ '\n", encoding="utf-8")
    for name, value in (("SHELL", shutil.which("bash")), ("HOME", str(tmp_path)), ("TERM", "xterm-256color")):
        monkeypatch.setenv(name, value)
    for name in ("PROMPT_COMMAND", "ENV", "BASH_ENV", "INPUTRC"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(prompt, "LOGIN", login)
    found, whole = prompt.asked(80)
    assert whole and written(found) == [drawn]


@pytest.mark.skipif(run.pty is None or shutil.which("zsh") is None, reason="zsh is not installed")
def test_zsh_draws_its_prompt_with_what_it_puts_at_the_right(monkeypatch, tmp_path):
    (tmp_path / ".zshrc").write_text("echo 'a line of the startup file'\nPROMPT='%F{green}zsh%f > '\nRPROMPT='at the right'\n", encoding="utf-8")
    for name, value in (("SHELL", shutil.which("zsh")), ("HOME", str(tmp_path)), ("ZDOTDIR", str(tmp_path)), ("TERM", "xterm-256color")):
        monkeypatch.setenv(name, value)
    monkeypatch.chdir(tmp_path)
    found, whole = prompt.asked(80)
    line = written(found)[0]
    assert whole and len(written(found)) == 1 and line.startswith("zsh > ") and line.endswith("at the right")
    assert 78 <= len(line) <= 80 and (found.row, found.column) == (0, 6)  # zsh leaves a column free at the right, or does not
    assert runs(found.lines[0])[0] == ("zsh", "green", False)


@pytest.mark.skipif(run.pty is None or shutil.which("fish") is None, reason="fish is not installed")
def test_fish_draws_its_prompt(monkeypatch, tmp_path):
    # a home of its own: fish writes files there when it starts
    (tmp_path / "fish").mkdir()
    (tmp_path / "fish/config.fish").write_text("function fish_greeting; echo a greeting; end\nfunction fish_prompt; echo -n 'fish> '; end\n", encoding="utf-8")
    for name in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setenv("SHELL", shutil.which("fish"))
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.chdir(tmp_path)
    found, whole = prompt.asked(80)
    assert whole and written(found) == ["fish>"] and (found.row, found.column) == (0, 6)


def test_on_a_system_with_no_pseudo_terminal_the_prompt_is_refused(monkeypatch):
    monkeypatch.setattr(prompt, "termios", None)
    with pytest.raises(prompt.Refused, match="this system has no pseudo-terminal"):
        prompt.asked(120)


def test_the_shell_is_ended_once_its_prompt_is_read(shell):
    shell.draws("fake$ ")
    prompt.asked(120)
    (started,) = shell.pids()
    with pytest.raises(ProcessLookupError):  # it is gone, and it was waited for
        os.kill(started, 0)
