![donegate](docs/banner.gif)

# donegate

A Claude Code Stop hook. It sends the agent back when it edited files and ran no test or check afterwards.

The picture: an agent says it is done and ran no test, as in the first example below.

Python 3.10+. Apache-2.0.

## Try it

```console
$ git clone https://github.com/decentralizeallengineering/donegate && cd donegate
$ echo '{"transcript_path":"tests/fixtures/no_test.jsonl","last_assistant_message":"Fixed. The bug is done."}' | python3 donegate.py
{"decision": "block", "reason": "Completion claimed but files were edited but no test or check command ran after the last edit. Run the test or check and read its output, or add a line 'UNVERIFIED: <what> <why>'."}
$ echo '{"transcript_path":"tests/fixtures/tested.jsonl","last_assistant_message":"Fixed, all 3 tests pass."}' | python3 donegate.py
$                      # no output: a test ran after the last edit, so the stop is allowed
```

## Why

- An agent can edit a file, never run anything, and still end its turn with "Fixed, all tests pass."
- A test can be started in the background or with its output thrown away, so nothing was actually read, yet the final message sounds verified.

## Hook setup

One file, standard library only, Python 3.10 or newer. Install the `donegate` command with `pipx install git+https://github.com/decentralizeallengineering/donegate`, or run `donegate.py` from a checkout. Then add a Stop hook to `.claude/settings.json` (project) or `~/.claude/settings.json` (user). With the installed command the hook command is `donegate`; from a checkout it is `python3` plus the real path to `donegate.py`:

```json
{
  "hooks": {
    "Stop": [
      {
        "hooks": [
          { "type": "command", "command": "python3 /path/to/donegate.py" }
        ]
      }
    ]
  }
}
```

The hook reads one JSON object on stdin and uses three fields: `transcript_path` (the session JSONL), `last_assistant_message` (the final message; if it is absent the last assistant text in the transcript is used) and `stop_hook_active`. To block, it prints `{"decision": "block", "reason": "..."}` on stdout; to allow, it prints nothing. It always exits 0.

Settings, first file found wins: `$DONEGATE_CONFIG`, `./.claude/donegate.json`, `$XDG_CONFIG_HOME/donegate/config.json` (default `~/.config/donegate/config.json`), then the `donegate.json` next to the script, which this repo ships. Keys in the file replace the built-in key of the same name as a whole (lists are not merged); keys you leave out keep the built-in default. Set `DONEGATE_OFF=1` to switch the hook off.

## How it decides

1. If `stop_hook_active` is true the hook allows the stop. It blocks at most once per stop, so it cannot loop the session.
2. If the final message matches a claim pattern (done, fixed, finished, completed, resolved, implemented, shipped, verified, works, working, passes, passed, passing, all green, good to go) and has no line of the form `UNVERIFIED: <what> <why>`, it looks at the transcript. If there is no edit (`Edit`, `Write`, `MultiEdit`, `NotebookEdit`), the claim is fine. Otherwise it needs a `Bash` command after the last edit that matches a test or check pattern (pytest, `python -m unittest|mypy|ruff|flake8`, ruff, eslint, tsc, shellcheck, `npm|pnpm|yarn test|lint|build`, `cargo test|check|clippy|build`, `go test|vet|build`, `make test|check|lint|verify`, and in the shipped `donegate.json` also `bash -n`, `npx vitest|jest|playwright`, and scripts named `test*.py`, `check*.sh` and similar) and does not match an ignore pattern (`--help`, `--version`, `--collect-only`). That command's output must have come back, be non-empty, not be a background run and not be redirected to `/dev/null`.
3. Any error, such as unreadable input or a bad config file, allows the stop.

## Limits

- It does not look at the length of a reply. For that, take `brevity_stop.py` from [turnthrift](https://github.com/decentralizeallengineering/pacekeeper/tree/main/turnthrift). A `word_limit` you had set here still works for one release and says so.
- It matches words and command text, not meaning. A claim phrased in words the patterns do not contain passes, and a message that merely contains "works" or "done" can be blocked.
- It checks that a test or check command ran and produced output, not that it passed. A failing test run that was read still satisfies it.
- It only sees edits made with the edit tools. A file changed by a `Bash` command such as `sed -i` does not count as an edit.
- The command patterns decide what counts as a test. A project with its own test runner needs its pattern added to the config.
- It looks at the whole transcript for the last edit, not only the current turn, and it counts a matching command whatever it was run against.
- The `UNVERIFIED:` line is an honor-system exit: the hook checks only that the line has a subject and a reason.
- Failing open is deliberate, so a hook bug never wedges a session, but it means a broken setup looks the same as a passing one. The commands under Try it are the way to check yours.
- Proven in Claude Code 2.1.357 on Linux: the real program ran three scripted sessions with this hook, and it blocked and allowed as it should. The model's replies were scripted, so how often a real model claims too much was not measured. Repeat it, without a login or a model: `DONEGATE_CMD="python3 $PWD/donegate.py" python3 tests/fake_api.py python3 tests/live.py /tmp/donegate-live`. The recorded hook inputs are in `tests/fixtures/claude-code-2.1.357`.

## License

Apache-2.0. See `LICENSE`.
