# Contributing to pyclishot

Bug reports, ideas and pull requests are welcome. Everyone who takes part follows the [code of conduct](CODE_OF_CONDUCT.md).

## Report a bug or suggest an idea

Open an [issue](https://github.com/mpgn/pyclishot/issues). For a bug, give:

- the command that you ran, and the picture or the error that you got;
- what you expected to see;
- your system, your terminal, and the versions of Python and of `pyclishot`.

A picture shows what your terminal printed: check that it holds no password, token or private name before you post it.

For a new option or a large change, open an issue before you write the code, so that we agree on what it does. A small fix can go straight to a pull request.

## Set up the project

You need [git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/). Fork the repository, then:

```bash
git clone https://github.com/YOUR-NAME/pyclishot && cd pyclishot
uv sync
uv run pyclishot -o shot.png "echo it works"
```

## Make a change

1. Create a branch.
2. Change the code, and add a test for what the user gets.
3. Run the checks:

   ```bash
   uv run ruff format
   uv run ruff check
   uv run pytest
   ```

4. Open a pull request against `main`. Say what it changes and which checks you ran.

CI runs the same checks on Linux, macOS and Windows, with Python 3.11 to 3.15.

[AGENTS.md](AGENTS.md) has the details, for people as well as for coding agents: what each module does, what a new option must bring with it, and the style of the code. Two rules to know first:

- The tests compare the pictures of `examples/` with what the code draws. If one fails and you did not mean to change the drawing, fix the code, not the example.
- `pyclishot` has one runtime dependency. Open an issue before you add another.

## License

Your contribution is published under the [BSD 2-Clause license](LICENSE) of the project.
