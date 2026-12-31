"""运行环境预检（preflight）。

在启动整系统（操控台）或执行业务子命令之前，先检查运行所需的 Python 版本、
第三方依赖、C11 引擎与（从源码编译时）构建工具链是否齐备；缺失项给出可直接
复制执行的安装命令，并返回阻塞状态，由调用方阻止继续运行。

设计要点：
- 只读检查，不自动安装、不修改宿主环境；
- 运行档（``runtime``）与源码构建档（``build``）分开：交付的成品系统自带已编译
  引擎，不需要 cmake/gcc；只有从源码编译时才把构建工具列为必需；
- 结果结构与安装命令集中在 ``run_preflight`` / ``format_report``，CLI、操控台与
  测试共用同一份事实，避免文档与实现漂移。
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

OK = "ok"
WARN = "warn"
MISSING = "missing"

# 运行必需：缺任何一项都无法完成"训练/特征提取/单图识别/批量测试"。
REQUIRED_MODULES: Sequence[tuple] = (
    ("numpy", "numpy", "数值计算与特征库读写"),
    ("PIL", "pillow", "图像解码与 JPEG 数据 URL"),
    ("torch", "torch", "ConvNeXt-Tiny 深度特征编码器"),
    ("torchvision", "torchvision", "预训练权重加载与图像变换"),
)

# 部分功能需要：实验结果图表、统计辅助、表格导出。
RECOMMENDED_MODULES: Sequence[tuple] = (
    ("matplotlib", "matplotlib", "300 DPI 可视化与结果图表"),
    ("scipy", "scipy", "统计检验与距离核辅助"),
    ("pandas", "pandas", "实验结果表格导出"),
    ("skimage", "scikit-image", "传统病理特征（颜色/纹理）"),
)

MIN_PYTHON = (3, 10)
_DATASET_DIR_NAME = "选题3-数据集"

# 安装命令（按平台给出；命令只使用官方渠道，便于用户直接复制执行）。
_PIP_DEPS = {
    "windows": 'python -m pip install --index-url https://pypi.org/simple -r requirements.txt',
    "linux": 'python3 -m pip install --index-url https://pypi.org/simple -r requirements.txt',
}
_PIP_TORCH_CUDA = {
    "windows": 'python -m pip install --index-url https://download.pytorch.org/whl/cu128 torch==2.11.0+cu128 torchvision==0.26.0+cu128',
    "linux": 'python3 -m pip install --index-url https://download.pytorch.org/whl/cu128 torch==2.11.0+cu128 torchvision==0.26.0+cu128',
}
_PIP_TORCH_CPU = {
    "windows": 'python -m pip install torch torchvision',
    "linux": 'python3 -m pip install torch torchvision',
}
_CMAKE = {
    "windows": [
        "winget install -e --id Kitware.CMake",
        'python -m pip install --index-url https://pypi.org/simple cmake',
    ],
    "linux": ["sudo apt-get update && sudo apt-get install -y cmake"],
}
_COMPILER = {
    "windows": [
        "winget install -e --id MSYS2.MSYS2",
        r"C:\msys64\usr\bin\pacman -S --needed --noconfirm mingw-w64-ucrt-x86_64-gcc",
    ],
    "linux": ["sudo apt-get update && sudo apt-get install -y build-essential gcc g++ make"],
}
_MAKE = {
    "windows": [
        "winget install -e --id MSYS2.MSYS2",
        r"C:\msys64\usr\bin\pacman -S --needed --noconfirm mingw-w64-ucrt-x86_64-make",
    ],
    "linux": ["sudo apt-get update && sudo apt-get install -y make"],
}
_ENGINE_BUILD = {
    "windows": [r"powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1"],
    "linux": ["bash scripts/build.sh"],
}


def platform_key() -> str:
    """Return ``windows`` or ``linux`` (WSL counts as linux)."""
    return "windows" if os.name == "nt" else "linux"


@dataclass
class Check:
    """One preflight item with its remediation commands."""

    id: str
    name: str
    status: str
    required: bool
    detail: str = ""
    commands: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status,
            "required": bool(self.required),
            "detail": self.detail,
            "commands": list(self.commands),
        }


def _module_status(module_name: str, finder: Optional[Callable[[str], Any]] = None) -> bool:
    try:
        spec = (finder or importlib.util.find_spec)(module_name)
        return spec is not None
    except Exception:
        return False


def _which(name: str, which: Optional[Callable[[str], Optional[str]]] = None) -> Optional[str]:
    try:
        return (which or shutil.which)(name)
    except Exception:
        return None


def _python_check() -> Check:
    ver = sys.version_info
    ok = (ver[0], ver[1]) >= MIN_PYTHON
    detail = f"当前 Python {ver.major}.{ver.minor}.{ver.micro}（要求 >= {MIN_PYTHON[0]}.{MIN_PYTHON[1]}）"
    cmds = []
    if not ok:
        cmds = ["https://www.python.org/downloads/"]
    return Check("python", "Python 解释器版本", OK if ok else MISSING, True, detail, cmds)


def _package_checks(pk: str, finder: Optional[Callable[[str], Any]]) -> List[Check]:
    checks: List[Check] = []
    for module, pip_name, purpose in REQUIRED_MODULES:
        has = _module_status(module, finder)
        checks.append(
            Check(
                f"pkg:{module}",
                f"Python 包 {pip_name}",
                OK if has else MISSING,
                True,
                f"{purpose}；导入名 {module}：" + ("已安装" if has else "缺失"),
                [] if has else [_PIP_DEPS[pk], _PIP_TORCH_CUDA[pk]],
            )
        )
    for module, pip_name, purpose in RECOMMENDED_MODULES:
        has = _module_status(module, finder)
        checks.append(
            Check(
                f"pkg:{module}",
                f"Python 包 {pip_name}",
                OK if has else WARN,
                False,
                f"{purpose}；导入名 {module}：" + ("已安装" if has else "缺失（图表/统计功能会降级）"),
                [] if has else [_PIP_DEPS[pk]],
            )
        )
    return checks


def _engine_check(engine_probe: Optional[Callable[[], Any]] = None) -> Check:
    path: Optional[str] = None
    version = None
    error = None
    if engine_probe is not None:
        try:
            res = engine_probe()
        except Exception as exc:
            res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        if isinstance(res, dict):
            path = res.get("path")
            version = res.get("version")
            error = res.get("error")
            ok = bool(res.get("ok"))
        else:
            ok = False
            error = "engine_probe 返回值无效"
    else:
        try:
            from .engine import resolve_engine

            path = str(resolve_engine(None))
            proc = subprocess.run(
                [path, "version"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            if proc.returncode == 0:
                data = json.loads(proc.stdout.strip().splitlines()[-1])
                ok = bool(data.get("ok"))
                version = data.get("version")
            else:
                ok = False
                error = (proc.stderr or proc.stdout or "").strip()[-400:]
        except Exception as exc:
            ok = False
            error = f"{type(exc).__name__}: {exc}"
    if ok:
        return Check("engine", "C11 引擎 rose_engine", OK, True, f"已就绪：{path}（version {version}）")
    pk = platform_key()
    detail = "未找到可用的 rose_engine" + (f"：{error}" if error else "")
    return Check("engine", "C11 引擎 rose_engine", MISSING, True, detail, _ENGINE_BUILD[pk])


def _tool_check(
    tool_id: str,
    name: str,
    candidates: Sequence[str],
    pk: str,
    commands: Dict[str, List[str]],
    required: bool,
    purpose: str,
    which: Optional[Callable[[str], Optional[str]]] = None,
) -> Check:
    found = None
    for cand in candidates:
        hit = _which(cand, which)
        if hit:
            found = (cand, hit)
            break
    if found:
        return Check(tool_id, name, OK, required, f"{purpose}；已找到 {found[0]} -> {found[1]}")
    detail = f"{purpose}；未在 PATH 中找到（{' / '.join(candidates)}）"
    status = MISSING if required else WARN
    if not required:
        detail += "（仅从源码编译时需要）"
    return Check(tool_id, name, status, required, detail, list(commands[pk]))


def _dataset_check() -> Check:
    roots: List[Path] = []
    env = os.environ.get("ROSE_DATASET_ROOT")
    if env:
        roots.append(Path(env))
    try:
        roots.extend(
            [
                Path.home() / "OneDrive" / "Desktop" / _DATASET_DIR_NAME,
                Path.home() / "Desktop" / _DATASET_DIR_NAME,
                Path.cwd() / _DATASET_DIR_NAME,
            ]
        )
    except Exception:
        pass
    for cand in roots:
        try:
            if cand.is_dir():
                return Check(
                    "dataset",
                    "数据集目录",
                    OK,
                    False,
                    f"已检测到数据集目录：{cand}（也可在操控台“1. 导入数据集”中指定）",
                )
        except Exception:
            continue
    return Check(
        "dataset",
        "数据集目录",
        WARN,
        False,
        "未自动检测到 Original_Rose_leaf_Disease_Dataset；训练/预测前需在操控台导入数据集目录。",
    )


def run_preflight(
    profile: str = "runtime",
    module_finder: Optional[Callable[[str], Any]] = None,
    which_fn: Optional[Callable[[str], Optional[str]]] = None,
    engine_probe: Optional[Callable[[], Any]] = None,
) -> Dict[str, Any]:
    """Run all checks and return a JSON-serialisable report.

    ``profile``:
      - ``browse``:  仅查看结果/生成报告/浏览历史（只要求 Python >= 3.10；操控台
                     以该档启动，缺 torch 等重依赖时不再整站拒绝）。
      - ``runtime``: 识别/训练全功能；numpy/pillow/torch/torchvision + 引擎为必需。
                     业务子命令（predict/train 等）以该档做门禁。
      - ``build``:   从源码编译 C11 引擎；把 gcc / make / cmake 变为必需项
                     （引擎尚未编出、Python 包与数据集均不作为该档必需项）。
    """
    if profile not in ("browse", "runtime", "build"):
        raise ValueError(f"未知 profile：{profile}")
    pk = platform_key()
    build_required = profile == "build"
    checks: List[Check] = [_python_check()]
    checks.extend(_package_checks(pk, module_finder))
    checks.append(_engine_check(engine_probe))
    checks.append(
        _tool_check(
            "compiler",
            "C11 编译器（gcc / clang / cl）",
            ("gcc", "clang", "cc", "cl"),
            pk,
            _COMPILER,
            build_required,
            "从源码编译 C11 引擎",
            which_fn,
        )
    )
    checks.append(
        _tool_check(
            "cmake",
            "CMake（>= 3.16）",
            ("cmake",),
            pk,
            _CMAKE,
            build_required,
            "用 CMakeLists.txt 生成构建文件",
            which_fn,
        )
    )
    checks.append(
        _tool_check(
            "make",
            "构建驱动（make / mingw32-make / ninja）",
            ("make", "mingw32-make", "ninja"),
            pk,
            _MAKE,
            build_required,
            "CMake 或 Makefile 的构建驱动",
            which_fn,
        )
    )
    checks.append(_dataset_check())

    if profile == "browse":
        # 浏览档：只有 Python 版本是硬门禁；其余缺失只提示安装命令。
        for c in checks:
            if c.id != "python":
                c.required = False
    elif profile == "build":
        # 源码构建档只硬性要求工具链：待编译的引擎可能还不存在，Python
        # 运行包也不是编译 C 代码的前提，缺失仅作建议提示。
        build_ids = {"python", "compiler", "cmake", "make"}
        for c in checks:
            if c.id not in build_ids:
                c.required = False

    missing_required = [c.id for c in checks if c.required and c.status == MISSING]
    warned = [c.id for c in checks if (not c.required) and c.status in (MISSING, WARN)]
    commands: List[str] = []
    for c in checks:
        for cmd in c.commands:
            if cmd not in commands:
                commands.append(cmd)
    return {
        "ok": not missing_required,
        "profile": profile,
        "platform": pk,
        "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "executable": sys.executable,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "checks": [c.to_dict() for c in checks],
        "missing_required": missing_required,
        "missing_optional": warned,
        "install_commands": commands,
    }


def format_report(report: Dict[str, Any]) -> str:
    """Render a report as human-readable Chinese text with copyable commands."""
    icon = {"ok": "[OK]", "warn": "[WARN]", "missing": "[MISSING]"}
    lines: List[str] = []
    lines.append("=" * 72)
    lines.append("玫瑰花叶病虫害检测系统 · 运行环境预检")
    lines.append(f"时间 {report.get('generated_at')}　平台 {report.get('platform')}　档位 {report.get('profile')}")
    lines.append(f"Python {report.get('python')}　{report.get('executable')}")
    lines.append("=" * 72)
    for c in report.get("checks", []):
        tag = icon.get(str(c.get("status")), "[?]")
        req = "必需" if c.get("required") else "建议"
        lines.append(f"{tag:10s} {c.get('name')}（{req}）")
        detail = str(c.get("detail") or "").strip()
        if detail:
            lines.append(f"           {detail}")
        for cmd in c.get("commands") or []:
            lines.append(f"           安装命令: {cmd}")
    lines.append("-" * 72)
    miss = report.get("missing_required") or []
    if miss:
        lines.append(f"缺失的必需项（{len(miss)}）：" + ", ".join(miss))
        lines.append("请先补齐以上必需项，再重新启动系统；安装命令可直接复制上面的行执行。")
    else:
        lines.append("必需项全部就绪，可以继续使用系统。")
    opt = report.get("missing_optional") or []
    if opt:
        lines.append(f"建议补齐项（{len(opt)}）：" + ", ".join(opt) + "（不影响基本运行；从源码编译或部分图表功能需补齐）")
    if report.get("install_commands") and miss:
        lines.append("-" * 72)
        lines.append("一次性安装命令（按顺序执行）：")
        for cmd in report["install_commands"]:
            lines.append("  " + cmd)
    lines.append("=" * 72)
    return "\n".join(lines)


# 进程内缓存，避免每次状态轮询都起子进程探测引擎。
_CACHE: Dict[str, Any] = {"key": None, "report": None, "ts": 0.0}
_CACHE_TTL_SEC = 120.0


def cached_report(profile: str = "runtime", ttl_sec: float = _CACHE_TTL_SEC) -> Dict[str, Any]:
    import time

    now = time.time()
    key = (profile, os.environ.get("ROSE_ENGINE", ""), sys.executable)
    if _CACHE["report"] is not None and _CACHE["key"] == key and (now - float(_CACHE["ts"])) < ttl_sec:
        return _CACHE["report"]
    report = run_preflight(profile)
    _CACHE.update({"key": key, "report": report, "ts": now})
    return report


def reset_cache() -> None:
    _CACHE.update({"key": None, "report": None, "ts": 0.0})


def enforce_preflight(profile: str = "runtime", force: bool = False) -> Optional[Dict[str, Any]]:
    """Return the report when the environment blocks execution, else ``None``."""
    if force:
        reset_cache()
    report = cached_report(profile) if not force else run_preflight(profile)
    return None if report.get("ok") else report


def skip_requested() -> bool:
    return str(os.environ.get("ROSE_SKIP_PREFLIGHT", "")).strip().lower() in ("1", "true", "yes", "on")


def preflight_main(profile: str = "runtime", as_json: bool = False, allow_missing: bool = False) -> int:
    """CLI entry: print the report; exit 0 when usable, 3 when blocked."""
    report = run_preflight(profile)
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_report(report))
    if report.get("ok") or allow_missing:
        return 0
    return 3
