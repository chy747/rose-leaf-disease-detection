#!/usr/bin/env python3
"""Run one command, capture exact stdout/stderr bytes and exit code into a UTF-8 log file.

Usage:
  python run_logged.py --log <LOG> --cwd <DIR> [--env KEY=VAL ...] -- <CMD> [ARGS...]
"""
from __future__ import annotations

import argparse
import datetime
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True)
    ap.add_argument("--cwd", default=None)
    ap.add_argument("--env", action="append", default=[])
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    args = ap.parse_args()

    cmd = list(args.cmd)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        ap.error("missing command")

    env = dict(os.environ)
    for item in args.env:
        if "=" not in item:
            ap.error(f"bad --env value: {item!r}")
        k, v = item.split("=", 1)
        env[k] = v

    log_path = Path(args.log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    started = datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
    proc = subprocess.run(cmd, cwd=args.cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    ended = datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z")

    stdout = proc.stdout.decode("utf-8", errors="replace")
    stderr = proc.stderr.decode("utf-8", errors="replace")

    lines = [
        f"COMMAND={' '.join(cmd)}",
        f"CWD={args.cwd}",
        f"ENV_OVERRIDES={'; '.join(args.env) if args.env else '(none)'}",
        f"TIMESTAMP_START={started}",
        f"TIMESTAMP_END={ended}",
        f"EXIT_CODE={proc.returncode}",
        f"STDOUT_BYTES={len(proc.stdout)}",
        f"STDERR_BYTES={len(proc.stderr)}",
        "----- STDOUT -----",
        stdout,
        "----- STDERR -----",
        stderr,
        "----- END -----",
    ]
    log_path.write_text("\n".join(lines), encoding="utf-8")

    print(f"LOG={log_path}")
    print(f"EXIT_CODE={proc.returncode}")
    print(f"STDOUT_BYTES={len(proc.stdout)} STDERR_BYTES={len(proc.stderr)}")
    print("----- STDOUT (head/tail) -----")
    out_lines = stdout.splitlines()
    if len(out_lines) <= 40:
        print(stdout)
    else:
        print("\n".join(out_lines[:20]))
        print(f"... [{len(out_lines) - 40} lines omitted] ...")
        print("\n".join(out_lines[-20:]))
    if stderr.strip():
        print("----- STDERR -----")
        print(stderr)
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
