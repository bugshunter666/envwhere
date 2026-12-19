"""Turn the scanned files into one chain and one verdict."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional

from .scan import (
    Assignment,
    Source,
    chain_for,
    container_hint,
    detect_shell,
    scan_chain,
    systemd_user_value,
)


@dataclass
class Link:
    kind: str                 # file | systemd | container | parent | blind
    where: str
    line: Optional[int] = None
    raw: str = ""
    exported: bool = False
    note: str = ""


@dataclass
class Trace:
    name: str
    shell: str
    value: Optional[str]
    links: List[Link] = field(default_factory=list)
    verdict: str = ""
    cause: str = ""
    fix: List[str] = field(default_factory=list)
    container: Optional[str] = None
    scanned: List[Source] = field(default_factory=list)


def trace(name: str, env: Optional[Mapping[str, str]] = None,
          sources: Optional[List[Source]] = None, shell: Optional[str] = None,
          check_systemd: bool = True) -> Trace:
    env = os.environ if env is None else env
    shell = shell or detect_shell()
    sources = sources if sources is not None else chain_for(shell, os.path.expanduser("~"))

    value = env.get(name)
    assignments: List[Assignment] = scan_chain(sources, name)
    container = container_hint()
    systemd_value = systemd_user_value(name) if check_systemd else None

    result = Trace(name=name, shell=shell, value=value, container=container, scanned=sources)

    for assignment in assignments:
        result.links.append(Link(
            kind="file", where=assignment.path, line=assignment.line,
            raw=assignment.raw, exported=assignment.exported,
        ))
    if systemd_value is not None:
        result.links.append(Link(kind="systemd", where="systemctl --user show-environment",
                                 raw=f"{name}={systemd_value}", exported=True))
    if container:
        result.links.append(Link(kind="container", where=container,
                                 note="the environment was set by the container runtime, "
                                      "outside any file in the image"))

    result.verdict, result.cause, result.fix = _verdict(result, assignments, systemd_value)
    return result


def _verdict(result: Trace, assignments: List[Assignment],
             systemd_value: Optional[str]) -> tuple:
    name = result.name
    value = result.value

    if value is None and not assignments:
        return (
            "not-set",
            f"{name} is not set in this process and no startup file sets it.",
            [f"Set it where the program runs: export {name}=... in the shell that starts it, "
             f"or Environment={name}=... in its systemd unit, or -e {name}=... in docker run."],
        )

    if value is None and assignments:
        last = assignments[-1]
        if not any(a.exported for a in assignments):
            return (
                "set-not-exported",
                f"{name} is set in {last.path} line {last.line} but never exported, so child "
                "processes never see it.",
                [f"Change that line to: export {name}=...",
                 f"Or add export {name} after it in {last.path}."],
            )
        return (
            "set-but-not-loaded",
            f"{name} is exported in {last.path} line {last.line}, but this process does not "
            "have it, so that file did not run for this shell.",
            ["Non-interactive shells do not read .bashrc; put it in the file your shell does "
             "read, or set it in the program's own environment (systemd, docker, cron).",
             f"Check with: bash -lc 'echo ${name}' and bash -c 'echo ${name}' to see which one loads it."],
        )

    if value is not None and not assignments:
        if systemd_value is not None:
            return (
                "from-systemd",
                f"{name} is not in any startup file, but the systemd user manager has it.",
                [f"Change it with: systemctl --user set-environment {name}=...",
                 "Or remove it with: systemctl --user unset-environment " + name],
            )
        where = result.container or "the parent process"
        return (
            "from-outside",
            f"{name} is not set in any startup file this tool can read. It came from {where}, "
            "which is outside the shell's own configuration.",
            ["Look at the process that started this one: a wrapper script, a supervisor, "
             "docker run -e, a systemd unit's Environment=, or the container image itself.",
             "From inside the process, /proc/self/environ shows what was inherited, not where it came from."],
        )

    last = assignments[-1]
    if "$" in last.literal or "`" in last.literal:
        return (
            "expansion",
            f"The last assignment is {last.path} line {last.line}, which expands other variables, "
            "so the final value cannot be checked without running your shell.",
            ["Run the shell with tracing to see the result: bash -x -l -i -c 'echo " + name + "'",
             "The value this process has is shown above; compare it with what that line should produce."],
        )

    if last.literal == value:
        exported_note = "" if last.exported else " (it is not exported, so a child process would not see it)"
        return (
            "matches-file",
            f"The value matches {last.path} line {last.line}{exported_note}.",
            [] if last.exported else [f"Add export in {last.path} line {last.line} if child processes need it."],
        )

    return (
        "changed-after",
        f"Every startup file that sets {name} ends at {last.path} line {last.line}, but the value "
        "this process has is different, so something after those files changed it.",
        ["Check the parent process, a wrapper script, or a manual export in this session.",
         "Startup files that ran in a different order can also explain it: compare "
         "bash -lc 'echo $" + name + "' with bash -c 'echo $" + name + "'."],
    )
