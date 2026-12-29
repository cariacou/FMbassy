#!/usr/bin/env python3
"""The gate before every push: the checks of the named countries (none: all), no id lost since origin/main, and the unit tests. Exit 0 only when all of it is green.

    python tools/gate.py [--idle] [cc ...]        --idle: leaves the computer to others

Windows' `start /wait` must not stand around this: it answers 0 whatever its program said."""
import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(command, idle=False):
    """-> the program's own exit code"""
    how = {"creationflags": subprocess.IDLE_PRIORITY_CLASS} if idle and os.name == "nt" else {"preexec_fn": lambda: os.nice(19)} if idle else {}
    return subprocess.run(command, cwd=REPO, env={**os.environ, "PYTHONIOENCODING": "utf-8"}, **how).returncode


def gate(commands, idle=False):
    """-> 0, or the exit code of the first command that fails; none after it runs."""
    for c in commands:
        code = run(c, idle)
        if code:
            print("RED:", " ".join(c[1:]), "gave", code, flush=True)
            return code
    print("GREEN", flush=True)
    return 0


def main(args):
    idle, countries = "--idle" in args, [a for a in args if a != "--idle"]
    return gate([[sys.executable, "tools/check.py", "--quiet", "--base", "origin/main", *countries],
                 [sys.executable, "-W", "ignore", "-m", "unittest", "discover", "tools/tests"]], idle)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
