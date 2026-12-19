"""Find where an environment variable is set, in the order a shell applies it."""

from __future__ import annotations

import glob
import os
import re
import subprocess
from dataclasses import dataclass
from typing import Dict, List, Optional

ASSIGNMENT = re.compile(
    r"^\s*(?P<export>export\s+|declare\s+-x\s+)?(?P<name>[A-Za-z_][A-Za-z0-9_]*)=(?P<value>.*)$"
)

BASH_CHAIN = [
    ("/etc/environment", "system, applied at login"),
    ("/etc/profile", "system login shell"),
    ("/etc/profile.d/*.sh", "system login shell, sorted"),
    ("/etc/bash.bashrc", "system, interactive shells"),
    ("~/.bash_profile", "user login shell"),
    ("~/.bash_login", "user login shell"),
    ("~/.profile", "user login shell"),
    ("~/.bashrc", "user, interactive shells"),
]

ZSH_CHAIN = [
    ("/etc/environment", "system, applied at login"),
    ("/etc/zshenv", "system, every zsh"),
    ("/etc/zprofile", "system login shell"),
    ("/etc/zshrc", "system, interactive shells"),
    ("/etc/zlogin", "system login shell"),
    ("~/.zshenv", "user, every zsh"),
    ("~/.zprofile", "user login shell"),
    ("~/.zshrc", "user, interactive shells"),
    ("~/.zlogin", "user login shell"),
]


@dataclass
class Assignment:
    path: str
    line: int
    raw: str
    exported: bool
    literal: str


@dataclass
class Source:
    path: str
    note: str
    exists: bool


def _expand(path: str, home: str) -> str:
    return path.replace("~", home, 1) if path.startswith("~") else path


def chain_for(shell: str, home: str) -> List[Source]:
    entries = ZSH_CHAIN if shell == "zsh" else BASH_CHAIN
    sources: List[Source] = []
    for pattern, note in entries:
        expanded = _expand(pattern, home)
        if "*" in expanded:
            for match in sorted(glob.glob(expanded)):
                sources.append(Source(match, note, True))
            continue
        sources.append(Source(expanded, note, os.path.isfile(expanded)))
    return sources


def scan_file(path: str, name: str) -> List[Assignment]:
    found: List[Assignment] = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for number, raw in enumerate(fh, start=1):
                stripped = raw.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                match = ASSIGNMENT.match(stripped)
                if not match or match.group("name") != name:
                    continue
                value = match.group("value").strip()
                if " #" in value:
                    value = value.split(" #", 1)[0].strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                found.append(Assignment(
                    path=path, line=number, raw=stripped,
                    exported=bool(match.group("export")), literal=value,
                ))
    except OSError:
        return []
    return found


def scan_chain(sources: List[Source], name: str) -> List[Assignment]:
    found: List[Assignment] = []
    for source in sources:
        if source.exists:
            found.extend(scan_file(source.path, name))
    return found


def systemd_user_value(name: str) -> Optional[str]:
    try:
        proc = subprocess.run(
            ["systemctl", "--user", "show-environment"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=5,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None
    if proc.returncode != 0:
        return None
    for line in (proc.stdout or "").splitlines():
        if line.startswith(f"{name}="):
            return line[len(name) + 1:]
    return None


def container_hint() -> Optional[str]:
    if os.path.exists("/.dockerenv"):
        return "inside a Docker container"
    if os.path.exists("/run/.containerenv"):
        return "inside a Podman container"
    try:
        with open("/proc/1/cgroup", "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        if "kubepods" in text:
            return "inside a Kubernetes pod"
        if "docker" in text:
            return "inside a Docker container"
    except OSError:
        pass
    return None


def detect_shell() -> str:
    shell = os.environ.get("SHELL", "")
    return "zsh" if shell.endswith("zsh") else "bash"
