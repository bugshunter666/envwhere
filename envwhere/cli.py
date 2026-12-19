"""Command line entry point for envwhere."""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from . import __version__
from .scan import chain_for, detect_shell
from .trace import Link, Trace, trace

EXIT_FOUND = 0
EXIT_NOT_FOUND = 1
EXIT_USAGE = 3


class Parser(argparse.ArgumentParser):
    """Usage errors exit 3, not argparse's default 2, so each code means one thing."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"{self.prog}: {message}", file=sys.stderr)
        raise SystemExit(EXIT_USAGE)


def _link_line(link: Link, position: int) -> List[str]:
    if link.kind == "file":
        where = f"{link.where}:{link.line}"
        out = [f"  {position}. {where}"]
        out.append(f"       {link.raw}")
        if link.where == "/etc/environment":
            out.append("       applied at login by PAM, exported to every session")
        elif link.exported:
            out.append("       export keyword present")
        else:
            out.append("       no export keyword on this line (it stays exported if it already was)")
        return out
    if link.kind == "systemd":
        return [f"  {position}. {link.where}", f"       {link.raw}"]
    if link.kind == "container":
        return [f"  {position}. cannot see: {link.where}", f"       {link.note}"]
    return [f"  {position}. cannot see: {link.where}", f"       {link.note}"]


def render(t: Trace) -> str:
    out = [f"envwhere {__version__}"]
    out.append(f"  {t.name}  shell {t.shell}"
               + ("  set" if t.value is not None else "  not set in this process"))
    out.append("")
    out.append("VERDICT")
    out.append(f"  {t.cause}")

    if t.links:
        out.append("")
        out.append(f"CHAIN (order a {t.shell} shell applies it)")
        for i, link in enumerate(t.links, start=1):
            out.extend(_link_line(link, i))
    out.append("")
    out.append("FINAL VALUE")
    if t.value is None:
        out.append("  (not set)")
    elif t.value == "":
        out.append('  (set, but empty: "")')
    else:
        out.append(f"  {t.value}")

    if t.fix:
        out.append("")
        out.append("FIX")
        for i, step in enumerate(t.fix, start=1):
            parts = step.split("\n")
            out.append(f"  {i}. {parts[0]}")
            for extra in parts[1:]:
                out.append(f"     {extra}")

    existing = [s for s in t.scanned if s.exists]
    missing = [s for s in t.scanned if not s.exists]
    out.append("")
    out.append("SCANNED")
    out.append(f"  {len(existing)} files existed and were read, {len(missing)} did not exist")
    for source in existing:
        out.append(f"  read     {source.path}  ({source.note})")
    for source in missing:
        out.append(f"  absent   {source.path}")
    if t.container:
        out.append(f"  cannot see: {t.container}'s environment as it was created")
    return "\n".join(out)


def as_json(t: Trace) -> dict:
    return {
        "tool": "envwhere",
        "version": __version__,
        "name": t.name,
        "shell": t.shell,
        "value": t.value,
        "verdict": t.verdict,
        "cause": t.cause,
        "fix": t.fix,
        "container": t.container,
        "chain": [
            {"kind": l.kind, "where": l.where, "line": l.line, "raw": l.raw,
             "exported": l.exported, "note": l.note}
            for l in t.links
        ],
        "scanned": [{"path": s.path, "exists": s.exists, "note": s.note} for s in t.scanned],
    }


def main(argv: Optional[List[str]] = None) -> int:
    p = Parser(
        prog="envwhere",
        description="Show where an environment variable comes from, in the order your shell applies it.",
        epilog="Examples:\n"
               "  envwhere PATH\n"
               "  envwhere JAVA_HOME --shell zsh\n"
               "  envwhere PATH --json",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("name", help="variable name, for example PATH")
    p.add_argument("--shell", choices=["bash", "zsh"], default=None,
                   help="shell whose startup order to use (default: from $SHELL)")
    p.add_argument("--no-systemd", action="store_true", help="skip systemctl --user")
    p.add_argument("--json", action="store_true", help="machine readable output")
    p.add_argument("--version", action="version", version=f"envwhere {__version__}")
    args = p.parse_args(argv)

    if not args.name.replace("_", "").isalnum() or args.name[0].isdigit():
        print(f"envwhere: {args.name!r} is not a valid variable name", file=sys.stderr)
        return EXIT_USAGE

    shell = args.shell or detect_shell()
    t = trace(args.name, shell=shell, check_systemd=not args.no_systemd)

    if args.json:
        print(json.dumps(as_json(t), indent=2, ensure_ascii=False))
    else:
        print(render(t))

    return EXIT_FOUND if (t.links or t.value is not None) else EXIT_NOT_FOUND


if __name__ == "__main__":
    raise SystemExit(main())
