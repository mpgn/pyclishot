"""A shell for the tests of the prompt that a shell draws: it does what the line editor of a shell does, and what a test asks it to do wrong.

`-c COMMAND` runs the command with sh. `-i` writes what a startup file prints and draws its prompt, then reads each key when it is
typed: for Ctrl-L it erases the screen and draws the prompt again. The environment says the rest:

FAKE_PROMPT  the prompt. {state} is what the file `state` of the current folder holds, {depth} is SHLVL, {cols} is the width of the
             terminal, and {late} is nothing.
FAKE_SHELL   what the shell does in another way, as words with commas between them:
    logo     a startup file clears the screen, draws a logo and takes its time
    deaf     what was typed before the line editor starts is lost, as when a startup file waits for a key and takes it
    mute     Ctrl-L is written as ^L, as where no line editor reads the keys
    vi       Ctrl-L is a character of the line that is typed, written as ^L, until Escape is typed; Ctrl-U empties that line
    slow     the shell takes its time between the key and the screen that it erases for it
    halting  the shell takes its time between the screen that it erases and the prompt that it draws there
    busy     once the prompt is drawn again, the shell writes without end
    git      the program that FAKE_GIT names runs while the prompt is drawn again, and for a while after: {late} is "late " once the
             shell has been quiet for some time, and the program still runs then
    asks     the terminal is asked what it is and where its cursor is, the second question in two parts: {late} is then "answered " or "silent "
    gone     the shell ends before it draws a prompt
    orphan   the shell ends before it draws a prompt, and a program that it leaves writes without end once the end of the shell is seen
    floods   the terminal is asked where its cursor is, without end, and no answer is read
    once     only the first shell that starts draws its prompt again: the others are mute
FAKE_LOG     a file that gets a line each time a shell starts with -i: the number of its process
"""

import os
import re
import signal
import subprocess
import sys
import time

ANSWERS = (rb"\x1b\[\?[\d;]*c", rb"\x1b\[\d+;\d+R")  # what a terminal is, where its cursor is


def main() -> None:
    if sys.argv[1:2] == ["-c"]:
        os.execv("/bin/sh", ["sh", "-c", sys.argv[2]])
    import select  # not where there is no pseudo-terminal: no test starts this shell there
    import termios
    import tty

    ways = set(os.environ.get("FAKE_SHELL", "").split(","))
    log = os.environ.get("FAKE_LOG")
    if log:
        with open(log, "a+", encoding="utf-8") as file:
            file.seek(0)
            if "once" in ways and file.read():
                ways.add("mute")
            file.write(f"{os.getpid()}\n")
    late = ""

    def write(text: str) -> None:
        os.write(1, text.encode())

    def prompt() -> str:
        try:
            with open("state", encoding="utf-8") as file:
                state = file.read().strip()
        except OSError:
            state = ""
        told = {"{state}": state, "{depth}": os.environ.get("SHLVL", ""), "{cols}": str(os.get_terminal_size().columns), "{late}": late}
        drawn = os.environ.get("FAKE_PROMPT", "fake$ ")
        for name, value in told.items():
            drawn = drawn.replace(name, value)
        return drawn

    write("Welcome to the shell of the tests\n")
    if "gone" in ways:
        write("this shell has no home\n")
        return
    if "orphan" in ways:
        signal.signal(signal.SIGHUP, signal.SIG_IGN)  # sent to what a shell leaves when it ends: this program stays
        shell = os.getpid()
        if os.fork():
            return
        try:
            while True:  # until the one that started the shell has seen that it ended
                os.kill(shell, 0)
                time.sleep(0.001)
        except ProcessLookupError:
            while True:
                write("x" * 1024)
    if "logo" in ways:
        write("\x1b[H\x1b[2J=== LOGO ===\n")
        time.sleep(0.6)
    # the line editor starts: from now on a key is read when it is typed, and the keys that were typed before are kept for it
    tty.setraw(0, termios.TCSAFLUSH if "deaf" in ways else termios.TCSADRAIN)
    while "floods" in ways:
        write("\x1b[6n" * 256)
        time.sleep(0.01)
    typed = b""  # what was read with the answers of the terminal
    if "asks" in ways:
        write("\x1b[c\x1b[6")
        time.sleep(0.1)
        write("n")
        while not all(re.search(answer, typed) for answer in ANSWERS) and select.select([0], [], [], 2)[0]:
            typed += os.read(0, 64)
        late = "answered " if all(re.search(answer, typed) for answer in ANSWERS) else "silent "
        for answer in ANSWERS:
            typed = re.sub(answer, b"", typed)
    write(prompt())
    escaped = False
    line = ""  # what was typed after the prompt
    while True:
        key, typed = (typed[:1], typed[1:]) if typed else (os.read(0, 1), b"")
        if not key:
            return
        if key == b"\x1b":
            escaped = True
            continue
        if key == b"\x15":
            line = ""
            write("\r\x1b[K" + prompt())
        elif key == b"\x0c" and "mute" not in ways and ("vi" not in ways or escaped):
            git = None
            if "git" in ways and sys.platform == "darwin":  # the program is sleep there: the system lists it once it is started
                git = subprocess.Popen([os.environ["FAKE_GIT"], "1.2"])
            elif "git" in ways:  # the program is Python: it says when it runs, and from then on the system lists it under its name
                waits = "import sys, time; sys.stdout.write('.'); sys.stdout.flush(); time.sleep(1.2)"
                git = subprocess.Popen([os.environ["FAKE_GIT"], "-c", waits], stdout=subprocess.PIPE)
                git.stdout.read(1)
            time.sleep(0.5 * ("slow" in ways))
            write("\x1b[H\x1b[2J")
            time.sleep(0.5 * ("halting" in ways))
            write(prompt() + line)
            if git:
                time.sleep(0.5)
                late = "late "
                write("\r\x1b[K" + prompt())
                git.wait()
            while "busy" in ways:
                write("\x1b[m")
                time.sleep(0.03)
        elif key == b"\x0c":
            line += "^L"
            write("^L")
        escaped = False


if __name__ == "__main__":
    try:
        main()
    except OSError:  # the terminal is gone
        pass
