"""Subprocess bridge to the standalone native C11 engine ``rose_engine``."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence


class EngineError(RuntimeError):
    def __init__(self, message: str, returncode: Optional[int] = None, stdout: str = "", stderr: str = ""):
        super().__init__(message)
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def resolve_engine(explicit: Optional[str] = None) -> Path:
    """Locate rose_engine(.exe).

Order: explicit -> $ROSE_ENGINE -> repo build dirs -> PATH.
    """
    candidates: List[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    env = os.environ.get("ROSE_ENGINE")
    if env:
        candidates.append(Path(env))
    root = repo_root()
    for name in ("rose_engine.exe", "rose_engine"):
        candidates.append(root / "build" / name)
        candidates.append(root / "build" / "bin" / name)
        candidates.append(root / "build" / "Debug" / name)
        candidates.append(root / "build" / "Release" / name)
        candidates.append(root / "c" / name)
    for cand in candidates:
        if cand.is_file():
            return cand.resolve()
    found = shutil.which("rose_engine")
    if found:
        return Path(found).resolve()
    raise FileNotFoundError(
        "rose_engine executable not found. "
        "Build it first (e.g. `pwsh scripts/build.ps1` or `bash scripts/build.sh`) "
        "or set the ROSE_ENGINE environment variable."
    )


def run_engine(
    args: Sequence[str],
    engine: Optional[str] = None,
    check: bool = True,
    stdin_bytes: Optional[bytes] = None,
    timeout: Optional[float] = None,
    cwd: Optional[str] = None,
) -> subprocess.CompletedProcess:
    exe = resolve_engine(engine)
    cmd = [str(exe)] + [str(a) for a in args]
    proc = subprocess.run(
        cmd,
        input=stdin_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        cwd=cwd,
    )
    out = proc.stdout.decode("utf-8", errors="replace")
    err = proc.stderr.decode("utf-8", errors="replace")
    if check and proc.returncode != 0:
        raise EngineError(
            f"rose_engine {' '.join(str(a) for a in args)} failed with exit code {proc.returncode}\nstdout: {out}\nstderr: {err}",
            returncode=proc.returncode,
            stdout=out,
            stderr=err,
        )
    proc.stdout_text = out  # type: ignore[attr-defined]
    proc.stderr_text = err  # type: ignore[attr-defined]
    return proc


def run_engine_json(
    args: Sequence[str],
    engine: Optional[str] = None,
    check: bool = True,
    stdin_bytes: Optional[bytes] = None,
    timeout: Optional[float] = None,
    cwd: Optional[str] = None,
) -> Dict[str, Any]:
    proc = run_engine(args, engine=engine, check=check, stdin_bytes=stdin_bytes, timeout=timeout, cwd=cwd)
    text = proc.stdout_text.strip()  # type: ignore[attr-defined]
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise EngineError(
            f"failed to parse rose_engine JSON output: {exc}\nstdout: {text[:2000]}\nstderr: {proc.stderr_text[:2000]}",
            returncode=proc.returncode,
            stdout=text,
            stderr=proc.stderr_text,
        ) from exc


def run_engine_to_file_json(
    args: Sequence[str],
    out_path: str,
    engine: Optional[str] = None,
    check: bool = True,
    timeout: Optional[float] = None,
) -> Dict[str, Any]:
    """Run an engine subcommand that writes a JSON file to --out, return parsed file."""
    proc = run_engine(args, engine=engine, check=check, timeout=timeout)
    p = Path(out_path)
    if not p.exists():
        raise EngineError(f"rose_engine did not create {p}\nstdout: {proc.stdout_text}")  # type: ignore[attr-defined]
    with open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)
