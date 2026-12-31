# envwhere

Tells you where an environment variable actually comes from, in the order your shell applies it.

```
pipx install envwhere
```

- Reads the startup files a login or interactive shell runs, in order, and shows the line that set it.
- Prints the final value, and says so plainly when the last assignment expands other variables and cannot be resolved without running your shell.
- Useful when PATH differs between your terminal and a script, or a variable is set somewhere you cannot find.

The same problem, explained end to end with the commands that show it on your own machine:
https://bugshunter666.github.io/path-different-in-script/

## Example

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

MIT. Source and issues: https://github.com/bugshunter666/envwhere
