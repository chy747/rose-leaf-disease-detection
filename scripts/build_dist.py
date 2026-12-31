#!/usr/bin/env python3
"""Build a self-contained, repo-isolated rose_detect distribution directory.

The distribution is written OUTSIDE the repository (the caller chooses
``--dist-dir``). It contains:

* ``engine/rose_engine.exe`` (Windows) or ``engine/rose_engine`` (Linux):
  freshly compiled from the repository C11 sources with the strict flags
  ``-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror``.
* ``app/rose_detect/``: an installed copy of the Python package (never
  imported from the repository at runtime).
* ``bootstrap.py``: starts the CLI with the distribution copy of the package
  and forces ``ROSE_ENGINE`` to the distribution engine. It removes the
  original repository path from ``sys.path`` and asserts that every imported
  ``rose_detect*`` module comes from this distribution.
* ``rose-detect.cmd`` / ``rose-console.cmd`` (Windows) and
  ``rose-detect.sh`` / ``rose-console.sh`` (Linux): launchers that invoke the
  runtime Python in isolated mode (``-I``) + ``bootstrap.py``; the console
  launcher opens the offline visual console in the default browser.
* ``dist_manifest.json``: build time, platform, engine version/hash, package
  file hashes, pretrained weight cache hash and self-check results.
* ``cache/torch/hub/checkpoints/``: optional offline ConvNeXt-Tiny pretrained
  weights copied from ``--pretrained-cache``.
* ``README_DIST.md``: usage notes for the distribution.

Usage (Windows)::

    python scripts\\build_dist.py --dist-dir <DIST_DIR> --runtime-python <DIST_DIR>\\.venv\\Scripts\\python.exe \\
        --pretrained-cache <PATH_TO_CONVNEXT_PTH>

Usage (WSL/Linux)::

    python3 scripts/build_dist.py --dist-dir <DIST_DIR> --runtime-python <DIST_DIR>/.venv/bin/python \\
        --pretrained-cache <PATH_TO_CONVNEXT_PTH>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_cmd(cmd: Sequence[Any], cwd: Optional[Path] = None, timeout: float = 1800.0) -> Dict[str, Any]:
    t0 = time.time()
    proc = subprocess.run(
        [str(c) for c in cmd],
        cwd=str(cwd) if cwd is not None else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return {
        "cmd": [str(c) for c in cmd],
        "returncode": int(proc.returncode),
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "elapsed_sec": round(time.time() - t0, 3),
    }


def read_version(repo: Path) -> str:
    text = (repo / "rose_detect" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    return m.group(1) if m else "0.0.0"


def compile_engine(repo: Path, engine_out: Path, extra_cflags: Sequence[str], is_windows: bool) -> Dict[str, Any]:
    engine_out.parent.mkdir(parents=True, exist_ok=True)
    srcs = sorted((repo / "c" / "src").glob("*.c"))
    main_src = repo / "c" / "cli" / "rose_engine_main.c"
    if not srcs or not main_src.is_file():
        raise RuntimeError(f"C sources not found under {repo / 'c'}")
    cmd: List[str] = [
        "gcc",
        "-std=c11",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Wpedantic",
        "-Wvla",
        "-Werror",
    ]
    if is_windows:
        cmd.append("-D__USE_MINGW_ANSI_STDIO=1")
    cmd += [
        "-finput-charset=UTF-8",
        "-fexec-charset=UTF-8",
        f"-I{repo / 'c' / 'include'}",
    ]
    cmd += list(extra_cflags)
    cmd += [str(p) for p in srcs]
    cmd += [str(main_src), "-o", str(engine_out)]
    if not is_windows:
        cmd.append("-lm")
    res = run_cmd(cmd)
    if res["returncode"] != 0:
        raise RuntimeError(
            "C11 engine compilation failed (exit %d):\nstdout: %s\nstderr: %s"
            % (res["returncode"], res["stdout"], res["stderr"])
        )
    return res


def copy_package(repo: Path, app_dir: Path, version: str) -> List[Dict[str, Any]]:
    dest = app_dir / "rose_detect"
    if dest.exists():
        shutil.rmtree(dest)
    app_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        repo / "rose_detect",
        dest,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
    )
    dist_info = app_dir / f"rose_detect-{version}.dist-info"
    dist_info.mkdir(parents=True, exist_ok=True)
    (dist_info / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: rose-detect\nVersion: {version}\n", encoding="utf-8", newline="\n"
    )
    files: List[Dict[str, Any]] = []
    for p in sorted(app_dir.rglob("*")):
        if p.is_file():
            files.append(
                {
                    "path": p.relative_to(app_dir).as_posix(),
                    "bytes": p.stat().st_size,
                    "sha256": sha256_file(p),
                }
            )
    return files


BOOTSTRAP_TEMPLATE = '''#!/usr/bin/env python3
"""Isolated bootstrap for the rose_detect distribution.

Only the distribution copy under ./app is importable as ``rose_detect`` and
the C11 engine under ./engine is used by default.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

DIST_DIR = Path(__file__).resolve().parent
APP_DIR = DIST_DIR / "app"
ENGINE_FILE = DIST_DIR / "engine" / ("rose_engine.exe" if os.name == "nt" else "rose_engine")
MANIFEST_FILE = DIST_DIR / "dist_manifest.json"

sys.path.insert(0, str(APP_DIR))
if MANIFEST_FILE.is_file():
    try:
        _manifest = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
        _source_repo = _manifest.get("source_repo")
        if _source_repo:
            _repo_resolved = str(Path(_source_repo).resolve())
            sys.path = [p for p in sys.path if not p or str(Path(p).resolve()) != _repo_resolved]
    except Exception:
        pass

if not ENGINE_FILE.is_file():
    raise SystemExit(f"[rose-dist] C11 engine not found: {ENGINE_FILE}")
os.environ["ROSE_ENGINE"] = str(ENGINE_FILE)
_cache_torch = DIST_DIR / "cache" / "torch"
if (_cache_torch / "hub" / "checkpoints").is_dir():
    os.environ.setdefault("TORCH_HOME", str(_cache_torch))
os.environ.setdefault("MPLCONFIGDIR", str(DIST_DIR / "cache" / "matplotlib"))

import rose_detect  # noqa: E402


def _assert_isolated() -> None:
    _loaded = Path(rose_detect.__file__).resolve()
    _expected = (APP_DIR / "rose_detect" / "__init__.py").resolve()
    if _loaded != _expected:
        raise SystemExit(f"[rose-dist] isolation failure: rose_detect loaded from {_loaded} (expected {_expected})")
    _dist_prefix = str(DIST_DIR.resolve()) + os.sep
    for _name, _mod in list(sys.modules.items()):
        if _name == "rose_detect" or _name.startswith("rose_detect."):
            _f = getattr(_mod, "__file__", None)
            if _f and not str(Path(_f).resolve()).startswith(_dist_prefix):
                raise SystemExit(f"[rose-dist] isolation failure: {_name} loaded from {_f}")


_assert_isolated()

from rose_detect.cli import main  # noqa: E402

_assert_isolated()

raise SystemExit(main())
'''


def write_launchers(dist_dir: Path, runtime_python: Path, is_windows: bool, version: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    # Use the absolute (non-symlink-resolved) path: inside a venv, bin/python is a
    # symlink to the base interpreter, and resolving it would lose the venv's
    # site-packages when launching in isolated mode.
    python_resolved = Path(os.path.abspath(str(runtime_python)))
    try:
        python_rel = python_resolved.relative_to(Path(os.path.abspath(str(dist_dir)))).as_posix()
    except ValueError:
        python_rel = None

    if is_windows:
        if python_rel:
            py_cmd = f'"%~dp0{python_rel.replace("/", chr(92))}"'
        else:
            py_cmd = f'"{python_resolved}"'
        cmd_path = dist_dir / "rose-detect.cmd"
        text = (
            "@echo off\r\n"
            "setlocal\r\n"
            f"{py_cmd} -I \"%~dp0bootstrap.py\" %*\r\n"
            "exit /b %ERRORLEVEL%\r\n"
        )
        cmd_path.write_bytes(text.encode("utf-8"))
        console_path = dist_dir / "rose-console.cmd"
        console_text = (
            "@echo off\r\n"
            "setlocal\r\n"
            f"{py_cmd} -I \"%~dp0bootstrap.py\" console %*\r\n"
            "exit /b %ERRORLEVEL%\r\n"
        )
        console_path.write_bytes(console_text.encode("utf-8"))
        out["launcher"] = str(cmd_path)
        out["console_launcher"] = str(console_path)
    else:
        if python_rel:
            py_exec = f'\"$DIR/{python_rel}\"'
        else:
            py_exec = f'"{python_resolved}"'
        sh_path = dist_dir / "rose-detect.sh"
        text = (
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            'DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"\n'
            f'exec {py_exec} -I "$DIR/bootstrap.py" "$@"\n'
        )
        sh_path.write_text(text, encoding="utf-8", newline="\n")
        os.chmod(sh_path, 0o755)
        console_path = dist_dir / "rose-console.sh"
        console_text = (
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            'DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"\n'
            f'exec {py_exec} -I "$DIR/bootstrap.py" console "$@"\n'
        )
        console_path.write_text(console_text, encoding="utf-8", newline="\n")
        os.chmod(console_path, 0o755)
        out["launcher"] = str(sh_path)
        out["console_launcher"] = str(console_path)
    return out


def write_readme(dist_dir: Path, version: str, is_windows: bool) -> Path:
    launcher = "rose-detect.cmd" if is_windows else "./rose-detect.sh"
    console_launcher = "rose-console.cmd" if is_windows else "./rose-console.sh"
    engine = "engine\\rose_engine.exe" if is_windows else "engine/rose_engine"
    text = f"""# rose-detect distribution {version} ({'Windows' if is_windows else 'Linux/WSL'})

This directory is a standalone copy of the system, isolated from the source repository.

- C11 engine: `{engine}`
- Python package copy: `app/rose_detect/`
- Command-line launcher: `{launcher}`
- **Visual console launcher (click buttons, no commands needed): `{console_launcher}`**
- Manifest: `dist_manifest.json`

## Visual console (recommended for end users)

Double-click `{console_launcher}` (or run it in a terminal). It starts a local
offline web console on `127.0.0.1:8765` and opens the default browser. From
there you can import a dataset, run training / evaluation, compare results,
predict one image, run the batch test and generate the Chinese detection report
with buttons only.

Options: `{launcher} console --host 127.0.0.1 --port 8765 --no-browser`

## Self-check

```powershell
{launcher} --version
{launcher} --help
{engine} version
{engine} test-ds
```

## Full pipeline (example)

```powershell
{launcher} prepare-data --dataset-root "<DATASET_ROOT>" --out-dir "<DIST_DIR>/run/artifacts/work_data" --seed 42 --ratios 0.7 0.1 0.2 --aug-factor 5
{launcher} train-encoder --dataset-root "<DATASET_ROOT>" --manifest "<DIST_DIR>/run/artifacts/work_data/split_manifest.csv" --out-dir "<DIST_DIR>/run/artifacts/train_encoder" --seed 42 --device cuda --train-mode full --epochs-warmup 5 --epochs-finetune 25 --batch-size 32
```

After training, run `extract-features`, `validate`, `exp1-features`, `exp2-structures`,
`predict-one`, `predict-batch`, `export-evidence` and `acceptance_check.py` from the
source repository (or copy of scripts) with `--artifacts "<DIST_DIR>/run/artifacts"`.
The runtime never imports `rose_detect` from the source repository.
"""
    p = dist_dir / "README_DIST.md"
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


SITECUSTOMIZE_TEMPLATE = '''"""Auto-generated isolation guard for the rose_detect distribution venv.

Even when this interpreter is launched with ``-I`` (without bootstrap.py), the
distribution ``app`` directory is placed before every inherited site-packages
path and any editable-install finder from the host interpreter is removed.
"""
from __future__ import annotations

import sys
from pathlib import Path

_here = Path(__file__).resolve()
_dist = None
for _p in _here.parents:
    if (_p / "app" / "rose_detect" / "__init__.py").is_file():
        _dist = _p
        break
if _dist is not None:
    _app = str(_dist / "app")
    if _app in sys.path:
        sys.path.remove(_app)
    sys.path.insert(0, _app)
sys.meta_path = [
    _f for _f in sys.meta_path if "editable" not in type(_f).__module__.lower()
]
'''


def write_sitecustomize(dist_dir: Path, runtime_python: Path) -> Optional[str]:
    """Install a sitecustomize.py inside the dist venv to block host editable finders."""
    probe = run_cmd(
        [str(runtime_python), "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
        timeout=60,
    )
    if probe["returncode"] != 0 or not probe["stdout"].strip():
        return None
    purelib = Path(probe["stdout"].strip().splitlines()[-1].strip()).resolve()
    try:
        purelib.relative_to(dist_dir.resolve())
    except ValueError:
        return None
    purelib.mkdir(parents=True, exist_ok=True)
    out = purelib / "sitecustomize.py"
    out.write_text(SITECUSTOMIZE_TEMPLATE, encoding="utf-8", newline="\n")
    return str(out)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Build an isolated rose_detect distribution directory")
    ap.add_argument("--dist-dir", required=True)
    ap.add_argument("--repo-root", default=str(REPO_ROOT))
    ap.add_argument("--runtime-python", default=sys.executable)
    ap.add_argument("--pretrained-cache", default=None)
    ap.add_argument("--extra-cflags", default="")
    ap.add_argument("--skip-selfcheck", action="store_true")
    ap.add_argument("--skip-compile", action="store_true", help="reuse existing engine binary (keeps its SHA-256)")
    ap.add_argument("--skip-preflight", action="store_true", help="skip the build-profile toolchain gate (gcc/cmake/make)")
    args = ap.parse_args(argv)

    repo = Path(args.repo_root).resolve()
    if (
        not args.skip_compile
        and not args.skip_preflight
        and os.environ.get("ROSE_SKIP_PREFLIGHT", "").strip().lower() not in ("1", "true", "yes", "on")
    ):
        gate = run_cmd(
            [sys.executable, "-B", "-m", "rose_detect", "preflight", "--profile", "build"],
            cwd=repo,
            timeout=180,
        )
        if gate["returncode"] != 0:
            sys.stdout.write(gate["stdout"])
            sys.stderr.write(gate["stderr"])
            print(
                "[build_dist] 已阻止源码构建：缺少编译工具链（gcc/cmake/make）。"
                "请先按上面的安装命令补齐；确认环境后可加 --skip-preflight。",
                flush=True,
            )
            return 3
    dist_dir = Path(args.dist_dir).resolve()
    runtime_python = Path(args.runtime_python)
    if not runtime_python.is_file():
        raise SystemExit(f"runtime python not found: {runtime_python}")
    is_windows = os.name == "nt"
    version = read_version(repo)

    dist_dir.mkdir(parents=True, exist_ok=True)
    engine_name = "rose_engine.exe" if is_windows else "rose_engine"
    engine_out = dist_dir / "engine" / engine_name
    extra_cflags = [x for x in args.extra_cflags.split() if x]

    print(f"[build_dist] repo={repo}", flush=True)
    print(f"[build_dist] dist={dist_dir}", flush=True)
    print(f"[build_dist] runtime_python={runtime_python}", flush=True)
    py_ver = run_cmd([str(runtime_python), "--version"], timeout=60)
    runtime_python_version = (
        (py_ver["stdout"] or py_ver["stderr"]).strip()
        if py_ver["returncode"] == 0
        else f"unavailable (exit {py_ver['returncode']})"
    )
    if args.skip_compile:
        if not engine_out.is_file():
            raise SystemExit(f"--skip-compile requested but engine does not exist: {engine_out}")
        compile_res = {"returncode": 0, "skipped": True, "reason": "reused existing engine binary (--skip-compile)"}
        print(f"[build_dist] reused {engine_out} (exit 0)", flush=True)
    else:
        compile_res = compile_engine(repo, engine_out, extra_cflags, is_windows)
        print(f"[build_dist] compiled {engine_out} (exit {compile_res['returncode']})", flush=True)

    pkg_files = copy_package(repo, dist_dir / "app", version)
    print(f"[build_dist] copied package: {len(pkg_files)} files", flush=True)

    (dist_dir / "bootstrap.py").write_text(BOOTSTRAP_TEMPLATE, encoding="utf-8", newline="\n")
    launchers = write_launchers(dist_dir, runtime_python, is_windows, version)
    sitecustomize_path = write_sitecustomize(dist_dir, runtime_python)
    print(f"[build_dist] sitecustomize: {sitecustomize_path}", flush=True)
    readme_path = write_readme(dist_dir, version, is_windows)

    weights = None
    if args.pretrained_cache:
        src = Path(args.pretrained_cache)
        if src.is_dir():
            cands = sorted(src.glob("convnext_tiny-*.pth"))
            if not cands:
                raise SystemExit(f"no convnext_tiny-*.pth in {src}")
            src = cands[0]
        if not src.is_file():
            raise SystemExit(f"pretrained cache not found: {src}")
        dst_dir = dist_dir / "cache" / "torch" / "hub" / "checkpoints"
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / src.name
        shutil.copy2(src, dst)
        weights = {"file": str(dst), "bytes": dst.stat().st_size, "sha256": sha256_file(dst)}
        print(f"[build_dist] copied pretrained weights: {dst}", flush=True)

    self_checks: Dict[str, Any] = {}
    if not args.skip_selfcheck:
        v = run_cmd([str(engine_out), "version"], timeout=60)
        self_checks["engine_version"] = {
            "returncode": v["returncode"],
            "stdout": v["stdout"].strip(),
            "stderr": v["stderr"].strip(),
        }
        td = run_cmd([str(engine_out), "test-ds"], timeout=120)
        try:
            td_json = json.loads(td["stdout"])
        except Exception:
            td_json = None
        self_checks["engine_test_ds"] = {
            "returncode": td["returncode"],
            "summary": (td_json or {}).get("summary"),
            "ok": (td_json or {}).get("ok"),
        }
        cli_v = run_cmd(
            [str(runtime_python), "-I", str(dist_dir / "bootstrap.py"), "--version"], timeout=120
        )
        self_checks["dist_cli_version"] = {
            "returncode": cli_v["returncode"],
            "stdout": cli_v["stdout"].strip(),
            "stderr": cli_v["stderr"].strip(),
            "expected": f"rose-detect {version}",
        }
        cli_console = run_cmd(
            [str(runtime_python), "-I", str(dist_dir / "bootstrap.py"), "console", "--help"], timeout=120
        )
        self_checks["dist_console_help"] = {
            "returncode": cli_console["returncode"],
            "has_port_flag": "--port" in cli_console["stdout"],
            "has_no_browser_flag": "--no-browser" in cli_console["stdout"],
            "stderr": cli_console["stderr"].strip(),
        }
        self_checks["passed"] = bool(
            self_checks["engine_version"]["returncode"] == 0
            and self_checks["engine_test_ds"].get("returncode") == 0
            and (self_checks["engine_test_ds"].get("summary") or {}).get("passed")
            == (self_checks["engine_test_ds"].get("summary") or {}).get("total")
            and self_checks["dist_cli_version"]["returncode"] == 0
            and f"rose-detect {version}" in self_checks["dist_cli_version"]["stdout"]
            and self_checks["dist_console_help"]["returncode"] == 0
            and self_checks["dist_console_help"]["has_port_flag"]
            and self_checks["dist_console_help"]["has_no_browser_flag"]
        )
        if not self_checks["passed"]:
            raise RuntimeError(f"distribution self-check failed: {json.dumps(self_checks, ensure_ascii=False)}")
        print(f"[build_dist] self-check passed: {self_checks['passed']}", flush=True)

    manifest = {
        "schema": "rose_detect.dist_manifest.v1",
        "name": "rose-detect",
        "version": version,
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "platform": {
            "os_name": os.name,
            "sys_platform": sys.platform,
            "machine": platform.machine(),
            "platform": platform.platform(),
            "is_windows": bool(is_windows),
        },
        "source_repo": str(repo),
        "isolation": {
            "package_dir": str(dist_dir / "app"),
            "engine_path": str(engine_out),
            "bootstrap": str(dist_dir / "bootstrap.py"),
            "launcher": launchers.get("launcher"),
            "console_launcher": launchers.get("console_launcher"),
            "runtime_python": str(Path(os.path.abspath(str(runtime_python)))),
            "runtime_python_version": runtime_python_version,
            "note": "runtime uses only dist/app/rose_detect and dist/engine via python -I + bootstrap.py; source_repo is stripped from sys.path",
        },
        "engine": {
            "path": str(engine_out),
            "bytes": engine_out.stat().st_size,
            "sha256": sha256_file(engine_out),
            "compile": compile_res,
            "extra_cflags": extra_cflags,
        },
        "package_files": pkg_files,
        "package_files_count": len(pkg_files),
        "pretrained_weights": weights,
        "readme": str(readme_path),
        "self_checks": self_checks,
    }
    manifest_path = dist_dir / "dist_manifest.json"
    with open(manifest_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"[build_dist] wrote {manifest_path} ({manifest_path.stat().st_size} bytes)", flush=True)
    print(
        json.dumps(
            {
                "ok": True,
                "dist_dir": str(dist_dir),
                "engine": str(engine_out),
                "engine_sha256": manifest["engine"]["sha256"],
                "package_files": len(pkg_files),
                "launcher": launchers.get("launcher"),
                "console_launcher": launchers.get("console_launcher"),
                "self_checks_passed": self_checks.get("passed"),
                "manifest": str(manifest_path),
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
