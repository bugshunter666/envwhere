# envwhere

[![test](https://github.com/bugshunter666/envwhere/actions/workflows/test.yml/badge.svg)](https://github.com/bugshunter666/envwhere/actions/workflows/test.yml)

Show where an environment variable comes from, in the order your shell applies it.

If you were searching for it: **where is my environment variable actually set**, or **why is
PATH different inside a script than in my terminal**.

```
pipx install git+https://github.com/bugshunter666/envwhere
```

There is no PyPI package. The repository and its release are the only source; the name is
unclaimed on PyPI, not ours.

```
envwhere 0.1.1
  PATH  shell bash  set

VERDICT
  The last assignment is /home/sandbox/.profile line 26, which expands other variables, so the final value cannot be checked without running your shell.

CHAIN (order a bash shell applies it)
  1. /etc/environment:1
       PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:/usr/local/games:/snap/bin"
       applied at login by PAM, exported to every session
  2. /home/sandbox/.profile:21
       PATH="$HOME/bin:$PATH"
       no export keyword on this line (it stays exported if it already was)
  3. /home/sandbox/.profile:26
       PATH="$HOME/.local/bin:$PATH"
       no export keyword on this line (it stays exported if it already was)

FINAL VALUE
  /tmp/venv/bin:/opt/instinct/workspace-bin:/usr/local/go/bin:/root/.cargo/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/opt/instinct/media/bin:/usr/bin:/sbin:/bin:/opt/instinct/compat-bin

FIX
  1. Run the shell with tracing to see the result: bash -x -l -i -c 'echo PATH'
  2. The value this process has is shown above; compare it with what that line should produce.

SCANNED
  8 files existed and were read, 2 did not exist
  read     /etc/environment  (system, applied at login)
  read     /etc/profile  (system login shell)
  read     /etc/profile.d/01-locale-fix.sh  (system login shell, sorted)
  read     /etc/profile.d/gawk.sh  (system login shell, sorted)
  read     /etc/profile.d/vte-2.91.sh  (system login shell, sorted)
  read     /etc/bash.bashrc  (system, interactive shells)
  read     /home/sandbox/.profile  (user login shell)
  read     /home/sandbox/.bashrc  (user, interactive shells)
  absent   /home/sandbox/.bash_profile
  absent   /home/sandbox/.bash_login
```

_Captured from `envwhere PATH` on a Linux machine; the CHAIN block lists the startup files it read._


## Why this exists

An environment variable can arrive from `/etc/environment`, `/etc/profile`, a file in
`/etc/profile.d`, `~/.profile`, `~/.bashrc`, a systemd unit, a container image, or the process
that started yours. The value you see is the last one that applied, and when it is wrong there
is nothing to ask: `env` shows the value, `grep` shows every place it might be set, and neither
tells you the order or which one won.

`envwhere` reads the startup files in the order your shell reads them, prints every assignment
with its file and line, and then says what it can and cannot conclude.

## What it tells apart

| Situation | Verdict |
|---|---|
| the value matches a line in a startup file | `matches-file`, with file and line |
| the variable is set in a file but never exported | `set-not-exported`, which is why child processes do not see it |
| a file exports it, but this process does not have it | `set-but-not-loaded`: that file did not run for this shell |
| nothing in any file sets it, but the process has it | `from-outside`: a parent process, a wrapper, docker `-e`, or the container image |
| the systemd user manager has it | `from-systemd`, with the `systemctl --user` command to change it |
| the last assignment expands other variables | `expansion`: the tool says it cannot check the result rather than guessing |
| every file agrees but the value is different | `changed-after`: something after the files changed it |

## What it cannot see, and says so

- **The parent process.** If a variable arrives from whatever started your shell, there is no
  file to point at. The tool prints `cannot see: the parent process` in the chain rather than
  leaving a gap that reads as if the value came from nowhere.
- **A container's environment.** Inside a container the values come from the image and the
  runtime, not from files you can read here. It names the container instead of pretending.
- **Expansions.** It does not run your shell, so `PATH="$HOME/bin:$PATH"` is reported as text.
  The verdict says the final value cannot be checked from that line.
- **System service units.** Only the systemd user manager's environment is read. `Environment=`
  lines in `/etc/systemd/system/*.service` are not, because that needs root and belongs to a
  different question.
- **Files that did not exist.** The `SCANNED` section lists both the files it read and the ones
  that were absent, so an empty chain is never ambiguous.

## Use it

```
envwhere PATH
envwhere JAVA_HOME --shell zsh
envwhere PATH --json
envwhere PATH --no-systemd
```

Exit codes: `0` something was found, `1` nothing sets the variable and this process does not
have it, `3` invalid variable name.

Code 2 is not used by this tool. A usage error exits 3, because the parser's default of 2 would otherwise be indistinguishable from a real result.

## Install

```
pipx install git+https://github.com/bugshunter666/envwhere
```

No dependencies outside the standard library. Written for Python 3.8 or newer; run here on
3.10. No root needed.

## Limits, honestly

- It reads files, it does not execute them. A value produced by a script that is sourced at
  login (`eval "$(direnv hook bash)"`, `nvm`, `pyenv`) is invisible; the chain will show
  `from-outside` and the fix says to check the parent process.
- Order is the standard order for the chosen shell, not what actually happened in your session.
  A file that returns early, or a shell that skips `.bashrc` because it is non-interactive, can
  differ; the verdict `set-but-not-loaded` exists for exactly that case.
- Values with command substitution, conditionals or loops are not evaluated.
- It does not change anything: no file is edited and no variable is set.

## Development

```
git clone https://github.com/bugshunter666/envwhere
cd envwhere
python3 -m unittest discover -s tests
```

The tests build a fake home directory with startup files and never read your real shell
configuration, so they run the same on any machine.

## License

MIT
