"""Offline local web console for the rose leaf disease detection system.

Pure standard library HTTP server (``ThreadingHTTPServer``) that exposes every
CLI subcommand as a button-driven task, plus dataset import, single-image
prediction, result comparison and one-click Chinese detection-report export.
No third-party web framework, no external network resources.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import html
import io
import json
import mimetypes
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import uuid
import webbrowser
import zipfile
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from . import __version__
from .constants import ZH_NAMES, label_zh, normalize_label
from .data_governance import is_variant_dataset_name, read_manifest, resolve_original_root
from .engine import resolve_engine

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
_UNSAFE_NAME_RE = re.compile(r"[^A-Za-z0-9_.\-\u4e00-\u9fff]+")
DATASET_DIR_NAME = "选题3-数据集"
REPO_MARKER_DIR = "rose_detect"
# 真实 ConvNeXt-Tiny + Neck 权重约 108 MB；小于该阈值视为 LFS 指针/损坏文件。
MIN_CHECKPOINT_BYTES = 10 * 1024 * 1024
# 上传 ZIP 的大小上限（压缩包本身）与解压后的总字节上限。
MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024
MAX_EXTRACTED_BYTES = 4 * 1024 * 1024 * 1024
MAX_EXTRACTED_FILES = 60000
# 生成报告内联图片的最大边长（降采样以控制 HTML 体积）。
REPORT_IMAGE_MAX_SIZE = 800
# 保留最近的检测报告份数，其余自动清理。
REPORT_KEEP_LATEST = 5


# ---------------------------------------------------------------------------
# small file / json helpers
# ---------------------------------------------------------------------------

def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _read_json(path: Any) -> Any:
    try:
        p = Path(path)
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    return None


def _read_csv(path: Any) -> List[Dict[str, str]]:
    try:
        p = Path(path)
        if not p.is_file():
            return []
        with p.open("r", encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh))
    except Exception:
        return []


def _pct(value: Any, digits: int = 2) -> str:
    try:
        return f"{float(value) * 100:.{digits}f}%"
    except Exception:
        return "—"


def _num(value: Any, digits: int = 3) -> str:
    try:
        return f"{float(value):.{digits}f}"
    except Exception:
        return "—"


def _esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _safe_filename(name: str, default: str = "file.bin") -> str:
    base = os.path.basename(str(name or "").replace("\\", "/"))
    base = _UNSAFE_NAME_RE.sub("_", base).strip("._")
    if not base:
        base = default
    return base[:180]


def _sha256_bytes(data: bytes) -> str:
    import hashlib

    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_checkpoint_file(path: Path, expected_sha256: Optional[str] = None) -> Dict[str, Any]:
    """Validate that a model checkpoint is a real weight file, not a Git LFS pointer.

    Returns ``{"ok": bool, "reason": str, "bytes": int, "is_lfs_pointer": bool,
    "sha256": str|None}``.
    """
    info: Dict[str, Any] = {
        "ok": False,
        "reason": "",
        "bytes": 0,
        "is_lfs_pointer": False,
        "sha256": None,
    }
    try:
        if not path.is_file():
            info["reason"] = "缺少权重文件"
            return info
        size = path.stat().st_size
        info["bytes"] = int(size)
        if size == 0:
            info["reason"] = "权重文件为空（0 字节）"
            return info
        with open(path, "rb") as fh:
            head = fh.read(256)
        if head.lstrip().startswith(b"version https://git-lfs.github.com/spec/v1"):
            info["is_lfs_pointer"] = True
            info["reason"] = (
                f"权重文件是 Git LFS 指针（仅 {size} 字节），请执行 `git lfs pull` "
                "或下载完整权重后重试"
            )
            return info
        if size < MIN_CHECKPOINT_BYTES:
            info["reason"] = (
                f"权重文件过小（{size} 字节，真实权重约 108 MB），"
                "疑似下载不完整或仍是 LFS 指针"
            )
            return info
        digest = _sha256_file(path)
        info["sha256"] = digest
        if expected_sha256 and str(expected_sha256).strip():
            if digest.lower() != str(expected_sha256).strip().lower():
                info["reason"] = (
                    "权重 SHA-256 与元数据不一致："
                    f"期望 {str(expected_sha256)[:16]}…，实际 {digest[:16]}…"
                )
                return info
        info["ok"] = True
        return info
    except Exception as exc:  # pragma: no cover - defensive
        info["reason"] = f"无法读取权重文件：{type(exc).__name__}: {exc}"
        return info


def _cmd_display(cmd: Sequence[str]) -> str:
    if os.name == "nt":
        return subprocess.list2cmdline(list(cmd))
    return shlex.join(list(cmd))


def _compare_equivalence(compare_modes: Any) -> Optional[str]:
    if isinstance(compare_modes, dict):
        eq = compare_modes.get("equivalence")
        if isinstance(eq, str):
            return eq
        if "equivalent" in compare_modes:
            return f"{'PASS' if compare_modes.get('equivalent') else 'FAIL'} ({compare_modes.get('differences')} diffs)"
    if isinstance(compare_modes, str):
        return compare_modes
    return None


def _image_data_url(path: Optional[Path], max_size: Optional[int] = None) -> Optional[str]:
    """Return a data: URL for an image, optionally downscaled (JPEG)."""
    try:
        if path is None or not path.is_file():
            return None
        if max_size:
            from PIL import Image

            with Image.open(path) as im:
                im = im.convert("RGB")
                im.thumbnail((int(max_size), int(max_size)))
                buf = io.BytesIO()
                im.save(buf, format="JPEG", quality=85)
                return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        data = path.read_bytes()
        mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
        return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")
    except Exception:
        return None


def inspect_dataset_root(path: Any) -> Dict[str, Any]:
    """Validate a dataset directory and count images in Train/Test class folders."""
    raw = "" if path is None else str(path).strip()
    root = Path(raw) if raw else Path("")
    res: Dict[str, Any] = {
        "path": raw,
        "exists": bool(raw) and root.is_dir(),
        "valid": False,
        "original_root": None,
        "total_images": 0,
        "total_images_all": 0,
        "class_counts": {},
        "raw_class_dirs": {},
        "train_dir": None,
        "test_dir": None,
        "error": None,
    }
    if not raw:
        res["error"] = "未提供数据集路径"
        return res
    if not root.is_dir():
        res["error"] = "目录不存在：" + raw
        return res
    try:
        orig = resolve_original_root(root)
    except Exception as exc:
        res["error"] = "未找到 Original_Rose_leaf_Disease_Dataset：" + str(exc)
        return res
    res["original_root"] = str(orig)
    res["valid"] = True
    train = orig / "Train"
    test = orig / "Test"
    res["train_dir"] = str(train) if train.is_dir() else None
    res["test_dir"] = str(test) if test.is_dir() else None
    class_counts: Dict[str, int] = {}
    raw_class_dirs: Dict[str, int] = {}
    total_split = 0
    for split_dir in (train, test):
        if not split_dir.is_dir():
            continue
        try:
            children = sorted(split_dir.iterdir())
        except Exception:
            continue
        for child in children:
            if not child.is_dir():
                continue
            n = sum(1 for f in child.rglob("*") if f.is_file() and f.suffix.lower() in IMAGE_EXTS)
            if n:
                raw_class_dirs[child.name] = raw_class_dirs.get(child.name, 0) + n
                lid = normalize_label(child.name)
                key = label_zh(lid) if lid is not None else child.name
                class_counts[key] = class_counts.get(key, 0) + n
                total_split += n
    res["class_counts"] = class_counts
    res["raw_class_dirs"] = raw_class_dirs
    res["total_images"] = total_split
    try:
        res["total_images_all"] = sum(
            1 for f in orig.rglob("*") if f.is_file() and f.suffix.lower() in IMAGE_EXTS
        )
    except Exception:
        res["total_images_all"] = total_split
    return res


def safe_extract_zip(zip_path: Path, dest_dir: Path) -> Path:
    """Extract a zip archive while preventing path traversal; returns dest_dir."""
    dest_dir = dest_dir.resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)
    try:
        zf = zipfile.ZipFile(zip_path, "r")
    except zipfile.BadZipFile:
        raise ValueError("上传的文件不是有效的 ZIP 压缩包")
    total_bytes = 0
    actual_bytes = 0
    file_count = 0
    with zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            file_count += 1
            if file_count > MAX_EXTRACTED_FILES:
                raise ValueError(
                    f"ZIP 内文件数超过上限（{MAX_EXTRACTED_FILES}），已拒绝解压"
                )
            total_bytes += int(info.file_size or 0)
            if total_bytes > MAX_EXTRACTED_BYTES:
                raise ValueError(
                    f"ZIP 解压后总大小超过上限（{MAX_EXTRACTED_BYTES // (1024 * 1024)} MB），已拒绝解压"
                )
            target = (dest_dir / info.filename).resolve()
            try:
                target.relative_to(dest_dir)
            except ValueError:
                raise ValueError(f"不安全的 ZIP 条目：{info.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as dst:
                # Stream and count the *actual* decompressed bytes so a zip
                # bomb with forged file_size headers cannot bypass the cap.
                while True:
                    chunk = src.read(1 << 20)
                    if not chunk:
                        break
                    actual_bytes += len(chunk)
                    if actual_bytes > MAX_EXTRACTED_BYTES:
                        dst.close()
                        try:
                            target.unlink()
                        except OSError:
                            pass
                        raise ValueError(
                            f"ZIP 实际解压字节数超过上限（{MAX_EXTRACTED_BYTES // (1024 * 1024)} MB），已拒绝解压"
                        )
                    dst.write(chunk)
    return dest_dir


def _sanitize_error_text(exc: BaseException, limit: int = 800) -> str:
    """User-safe error text: type + message with local paths masked.

    Raw exception strings frequently embed absolute paths (tracebacks, subprocess
    stderr). They are replaced with ``~``-relative fragments so the frontend
    never echoes the author's directory layout, while keeping the actionable
    part of the message intact. Full details stay in the server log.
    """
    text = f"{type(exc).__name__}: {exc}"
    try:
        home = str(Path.home())
        if home:
            text = text.replace(home, "~").replace(home.replace("\\", "/"), "~")
    except Exception:
        pass
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    return text


# ---------------------------------------------------------------------------
# Background job manager
# ---------------------------------------------------------------------------

class JobManager:
    """Runs one CLI pipeline at a time in a background thread with live logs."""

    def __init__(self, console: "RoseConsole"):
        self.console = console
        self._lock = threading.Lock()
        self._current: Optional[Dict[str, Any]] = None
        self._process: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None
        self._history: List[Dict[str, Any]] = []

    # When a step produces no output for this long, log a heartbeat so the
    # UI keeps showing liveness (IO-bound phases such as dataset scanning on
    # OneDrive/network drives can legitimately stay silent for minutes).
    HEARTBEAT_SEC = 60.0

    # -- helpers ---------------------------------------------------------
    @property
    def busy(self) -> bool:
        with self._lock:
            return bool(self._current and self._current.get("state") == "running")

    def _log(self, job: Dict[str, Any], line: str) -> None:
        with self._lock:
            job["logs"].append(str(line))
            if len(job["logs"]) > 4000:
                job["logs"] = job["logs"][-3000:]

    def _set_step(self, job: Dict[str, Any], index: int, **kw: Any) -> None:
        with self._lock:
            job["steps"][index].update(kw)
            if kw.get("status") == "running":
                job["current_step_index"] = index

    def snapshot(self, include_logs: bool = True) -> Dict[str, Any]:
        with self._lock:
            if self._current is None:
                return {
                    "id": None,
                    "task": None,
                    "label": "空闲",
                    "state": "idle",
                    "steps": [],
                    "logs": [],
                    "result": None,
                    "exit_code": None,
                    "error": None,
                }
            job = self._current
            logs = list(job["logs"]) if include_logs else job["logs"][-30:]
            started = job.get("_started_ts")
            finished = job.get("_finished_ts")
            elapsed = None
            if started is not None:
                elapsed = round((finished or time.time()) - started, 3)
            return {
                "id": job["id"],
                "task": job["task"],
                "label": job["label"],
                "params": job["params"],
                "state": job["state"],
                "started_at": job["started_at"],
                "finished_at": job.get("finished_at"),
                "elapsed_sec": elapsed,
                "exit_code": job.get("exit_code"),
                "current_step_index": job.get("current_step_index", -1),
                "steps": [dict(s) for s in job["steps"]],
                "logs": logs,
                "result": job.get("result"),
                "error": job.get("error"),
            }

    # -- lifecycle -------------------------------------------------------
    def start(self, task: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        params = params or {}
        with self._lock:
            if self._current and self._current.get("state") == "running":
                raise RuntimeError("已有任务正在运行，请等待完成或先点击“取消任务”。")
        steps = self.console.build_steps(task, params)
        job: Dict[str, Any] = {
            "id": uuid.uuid4().hex[:12],
            "task": task,
            "label": self.console.task_label(task),
            "params": params,
            "state": "running",
            "started_at": _now(),
            "finished_at": None,
            "exit_code": None,
            "current_step_index": -1,
            "steps": [
                {
                    "name": s.get("name", task),
                    "status": "pending",
                    "exit_code": None,
                    "elapsed_sec": None,
                }
                for s in steps
            ],
            "logs": [],
            "_started_ts": time.time(),
            "_finished_ts": None,
            "_cancel_requested": False,
            "result": {},
            "error": None,
        }
        with self._lock:
            self._current = job
        self._thread = threading.Thread(
            target=self._run, args=(job, steps), name=f"rose-job-{job['id']}", daemon=True
        )
        self._thread.start()
        return self.snapshot()

    def cancel(self) -> Dict[str, Any]:
        proc = None
        job = None
        with self._lock:
            current = self._current
            if current and current.get("state") == "running":
                current["_cancel_requested"] = True
                proc = self._process
                job = current
        if job is not None:
            self._log(job, "[取消] 用户请求取消当前任务…")
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass
        return self.snapshot()

    # -- worker ----------------------------------------------------------
    def _run(self, job: Dict[str, Any], steps: List[Dict[str, Any]]) -> None:
        total = len(steps)
        ok = True
        error_msg = None
        last_rc: Optional[int] = None
        for idx, raw_step in enumerate(steps):
            if job.get("_cancel_requested"):
                ok = False
                self._set_step(job, idx, status="cancelled")
                break
            step = raw_step
            name = step.get("name", f"步骤 {idx + 1}")
            self._set_step(job, idx, status="running", started_at=_now())
            self._log(job, f"[步骤 {idx + 1}/{total}] {name} 开始")
            t0 = time.time()
            step_rc: Optional[int] = 0
            try:
                if step.get("deferred") is not None:
                    step = step["deferred"]()
                    if not isinstance(step, dict):
                        raise RuntimeError("步骤构造失败：deferred 未返回字典")
                    if step.get("name"):
                        name = str(step["name"])
                        self._set_step(job, idx, name=name)
                cmd = step.get("cmd")
                if cmd is None and step.get("builder") is not None:
                    cmd = step["builder"]()
                if cmd is not None:
                    cmd = [str(c) for c in cmd]
                    self._log(job, "[命令] " + _cmd_display(cmd))
                    proc = subprocess.Popen(
                        cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        bufsize=1,
                        cwd=str(self.console.work_cwd),
                        env=self.console.subprocess_env(),
                    )
                    with self._lock:
                        self._process = proc
                    hb_last = {"ts": time.time()}
                    hb_stop = threading.Event()

                    def _heartbeat(name: str = name, t0: float = t0) -> None:
                        while not hb_stop.wait(self.HEARTBEAT_SEC):
                            try:
                                still_running = proc.poll() is None
                            except Exception:
                                return
                            if not still_running:
                                return
                            silent = time.time() - hb_last["ts"]
                            elapsed = time.time() - t0
                            self._log(
                                job,
                                f"[心跳] {name} 仍在运行（已 {elapsed:.0f}s，其中无输出 {silent:.0f}s，pid={proc.pid}）。"
                                "IO 阶段（扫描/解压 OneDrive 或网盘上的数据）可能长时间无输出，属正常现象。",
                            )

                    hb_thread = threading.Thread(
                        target=_heartbeat, name=f"rose-hb-{job['id']}", daemon=True
                    )
                    hb_thread.start()
                    try:
                        if proc.stdout is not None:
                            for line in proc.stdout:
                                hb_last["ts"] = time.time()
                                self._log(job, line.rstrip("\r\n"))
                            proc.stdout.close()
                        step_rc = proc.wait()
                    finally:
                        hb_stop.set()
                    with self._lock:
                        self._process = None
                elif step.get("fn") is not None:
                    res = step["fn"]()
                    with self._lock:
                        if isinstance(res, dict):
                            job["result"].update(res)
                    step_rc = 0
                else:
                    step_rc = 0
            except Exception as exc:
                step_rc = 1
                error_msg = f"{type(exc).__name__}: {exc}"
                self._log(job, "[异常] " + error_msg)
                self._log(job, traceback.format_exc())
            elapsed = round(time.time() - t0, 3)
            cancelled = bool(job.get("_cancel_requested"))
            if cancelled:
                self._set_step(job, idx, status="cancelled", exit_code=step_rc, elapsed_sec=elapsed)
                self._log(job, f"[步骤 {idx + 1}/{total}] {name} 已取消（耗时 {elapsed:.1f}s）")
                ok = False
                break
            if step_rc == 0:
                self._set_step(job, idx, status="success", exit_code=0, elapsed_sec=elapsed)
                self._log(job, f"[步骤 {idx + 1}/{total}] {name} 完成（退出码 0，耗时 {elapsed:.1f}s）")
            else:
                self._set_step(job, idx, status="failed", exit_code=step_rc, elapsed_sec=elapsed)
                self._log(job, f"[步骤 {idx + 1}/{total}] {name} 失败（退出码 {step_rc}，耗时 {elapsed:.1f}s）")
                ok = False
                last_rc = step_rc
                if error_msg is None:
                    error_msg = f"步骤“{name}”失败，退出码 {step_rc}"
                break
        with self._lock:
            job["_finished_ts"] = time.time()
            job["finished_at"] = _now()
            job["exit_code"] = last_rc if not ok else 0
            if job.get("_cancel_requested"):
                job["state"] = "cancelled"
            elif ok:
                job["state"] = "success"
                job["exit_code"] = 0
            else:
                job["state"] = "failed"
            job["error"] = None if ok else error_msg
            self._process = None
            self._history.append(job)
            self._history = self._history[-8:]
        self._log(job, f"[任务结束] {job['label']}：{job['state']}（耗时 {job['_finished_ts'] - job['_started_ts']:.1f}s）")


# ---------------------------------------------------------------------------
# Console core
# ---------------------------------------------------------------------------

class RoseConsole:
    """State, task definitions, dataset import and report generation."""

    def __init__(
        self,
        artifacts: Optional[Any] = None,
        dataset_root: Optional[Any] = None,
        reports_dir: Optional[Any] = None,
        uploads_dir: Optional[Any] = None,
        outputs_dir: Optional[Any] = None,
        state_file: Optional[Any] = None,
    ):
        self.package_dir = Path(__file__).resolve().parent
        self.app_dir = self.package_dir.parent
        self.work_cwd = self.app_dir
        manifest_path = self.app_dir.parent / "dist_manifest.json"
        self.dist_dir: Optional[Path] = self.app_dir.parent if manifest_path.is_file() else None
        self.dist_manifest: Optional[Dict[str, Any]] = (
            _read_json(manifest_path) if self.dist_dir is not None else None
        )
        self.source_repo: Optional[Path] = None
        if isinstance(self.dist_manifest, dict) and self.dist_manifest.get("source_repo"):
            try:
                self.source_repo = Path(str(self.dist_manifest["source_repo"]))
            except Exception:
                self.source_repo = None
        if artifacts is not None and str(artifacts).strip():
            self.artifacts = Path(artifacts).resolve()
        else:
            self.artifacts = self._default_artifacts()
        self.reports_dir = Path(reports_dir).resolve() if reports_dir else self.artifacts / "console_reports"
        self.uploads_dir = Path(uploads_dir).resolve() if uploads_dir else self.artifacts / "console_uploads"
        self.outputs_dir = Path(outputs_dir).resolve() if outputs_dir else self.artifacts / "console_outputs"
        self.state_file = Path(state_file).resolve() if state_file else self.artifacts / "console_state.json"
        self._state: Dict[str, Any] = _read_json(self.state_file) or {}
        if dataset_root is not None and str(dataset_root).strip():
            self.dataset_root = str(dataset_root)
        else:
            self.dataset_root = str(self._state.get("dataset_root") or self._find_default_dataset())
        self._dataset_cache_key: Tuple[str, float] = ("", 0.0)
        self._dataset_cache: Optional[Dict[str, Any]] = None
        self._manifest_cache_key: Tuple[str, float] = ("", 0.0)
        self._manifest_cache: List[Dict[str, str]] = []
        self._engine_info: Optional[Dict[str, Any]] = None
        self.jobs = JobManager(self)

    # -- path discovery -------------------------------------------------
    def _default_artifacts(self) -> Path:
        if self.dist_dir is not None:
            return self.dist_dir / "run" / "artifacts"
        return self.app_dir / "artifacts"

    def _find_default_dataset(self) -> str:
        candidates = [
            Path.home() / "OneDrive" / "Desktop" / DATASET_DIR_NAME,
            Path.cwd() / DATASET_DIR_NAME,
            Path.cwd().parent / DATASET_DIR_NAME,
            Path.home() / "Desktop" / DATASET_DIR_NAME,
        ]
        for cand in candidates:
            try:
                if cand.is_dir():
                    return str(cand)
            except Exception:
                continue
        return ""

    def subprocess_env(self) -> Dict[str, str]:
        env = os.environ.copy()
        env.setdefault("PYTHONIOENCODING", "utf-8")
        env.setdefault("PYTHONUTF8", "1")
        eng = self.engine_info()
        if eng.get("ok") and eng.get("path"):
            env["ROSE_ENGINE"] = str(eng["path"])
        return env

    # -- dataset ---------------------------------------------------------
    def set_dataset_root(self, path: Any) -> Dict[str, Any]:
        info = inspect_dataset_root(path)
        if not info.get("valid"):
            raise ValueError(info.get("error") or "数据集路径无效")
        self.dataset_root = str(Path(str(path)))
        self._dataset_cache_key = ("", 0.0)
        self._dataset_cache = None
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            # Merge into the existing state instead of overwriting the whole
            # file: the persisted device preference must survive re-imports.
            state = dict(self._state or {})
            state["dataset_root"] = self.dataset_root
            state["imported_at"] = _now()
            self.state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            self._state = state
        except Exception:
            pass
        return info

    def dataset_info(self, refresh: bool = False) -> Dict[str, Any]:
        path = self.dataset_root
        if not path:
            return {
                "path": "",
                "exists": False,
                "valid": False,
                "original_root": None,
                "total_images": 0,
                "total_images_all": 0,
                "class_counts": {},
                "train_dir": None,
                "test_dir": None,
                "error": "尚未导入数据集",
            }
        mtime = 0.0
        try:
            mtime = Path(path).stat().st_mtime
        except Exception:
            mtime = 0.0
        key = (path, mtime)
        if not refresh and self._dataset_cache is not None and self._dataset_cache_key == key:
            return dict(self._dataset_cache)
        info = inspect_dataset_root(path)
        self._dataset_cache_key = key
        self._dataset_cache = info
        return dict(info)

    def dataset_root_valid(self) -> bool:
        info = self.dataset_info()
        return bool(info.get("valid"))

    # -- engine / model -------------------------------------------------
    def engine_info(self, refresh: bool = False) -> Dict[str, Any]:
        if self._engine_info is not None and not refresh:
            return dict(self._engine_info)
        info: Dict[str, Any] = {"ok": False, "path": None, "version": None, "protocol": None, "error": None}
        try:
            eng = str(resolve_engine(None))
            info["path"] = eng
            if not Path(eng).is_file():
                info["error"] = "未找到 C11 引擎：" + eng
            else:
                proc = subprocess.run(
                    [eng, "version"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=20,
                )
                if proc.returncode == 0:
                    data = json.loads(proc.stdout.strip().splitlines()[-1])
                    info["ok"] = bool(data.get("ok"))
                    info["version"] = data.get("version")
                    info["protocol"] = data.get("protocol")
                else:
                    info["error"] = (proc.stderr or proc.stdout or "").strip()[-500:]
        except Exception as exc:
            info["error"] = f"{type(exc).__name__}: {exc}"
        self._engine_info = info
        return dict(info)

    def model_info(self) -> Dict[str, Any]:
        meta = _read_json(self.artifacts / "train_encoder" / "models" / "metric_encoder_metadata.json")
        ckpt = self.artifacts / "train_encoder" / "models" / "metric_encoder_convnext_tiny.pt"
        if not isinstance(meta, dict) or not ckpt.is_file():
            return {
                "ready": False,
                "checkpoint_path": str(ckpt),
                "error": "尚未训练模型或缺少权重文件",
                "fix_hint": "请在“2. 训练与评测”点击“一键完整训练并评测”，或恢复随包提供的权重文件。",
            }
        ckpt_state = inspect_checkpoint_file(ckpt, meta.get("checkpoint_sha256"))
        if not ckpt_state.get("ok"):
            reason = str(ckpt_state.get("reason") or "权重文件校验失败")
            return {
                "ready": False,
                "checkpoint_path": str(ckpt),
                "checkpoint_bytes": ckpt_state.get("bytes"),
                "is_lfs_pointer": bool(ckpt_state.get("is_lfs_pointer")),
                "error": "模型权重不可用：" + reason,
                "fix_hint": (
                    "在仓库根目录执行 `git lfs pull`，或重新下载完整权重文件 "
                    "artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt"
                    "（约 108 MB），然后刷新本页。"
                ),
            }
        head_audit = _read_json(self.artifacts / "train_encoder" / "models" / "head_strip_audit.json")
        info: Dict[str, Any] = {
            "ready": True,
            "best_epoch": meta.get("best_epoch"),
            "best_val_acc": meta.get("best_val_acc"),
            "best_val_margin_ratio": meta.get("best_val_margin_ratio"),
            "num_params_total": meta.get("num_params_total"),
            "train_rows": meta.get("train_rows"),
            "val_rows": meta.get("val_rows"),
            "test_rows_excluded_from_training": meta.get("test_rows_excluded_from_training"),
            "checkpoint_sha256": meta.get("checkpoint_sha256"),
            "checkpoint_path": str(ckpt),
            "checkpoint_bytes": ckpt_state.get("bytes"),
            "checkpoint_verified": True,
            "train_mode": meta.get("train_mode"),
            "device": meta.get("device"),
            "head_strip_passed": head_audit.get("passed") if isinstance(head_audit, dict) else None,
        }
        return info

    # -- manifest helpers ----------------------------------------------
    @property
    def manifest_path(self) -> Path:
        return self.artifacts / "work_data" / "split_manifest.csv"

    def _accuracy_source(self) -> Dict[str, Any]:
        """Describe where the displayed test accuracy came from and whether it is current."""
        pb_path = self.artifacts / "predict_batch" / "predict_batch.json"
        pb = _read_json(pb_path)
        if not isinstance(pb, dict):
            return {"available": False, "is_current": False}
        prov = pb.get("provenance") if isinstance(pb.get("provenance"), dict) else {}
        current_sha = None
        manifest_path = self.manifest_path
        if manifest_path.is_file():
            try:
                import hashlib as _hl

                current_sha = _hl.sha256(manifest_path.read_bytes()).hexdigest()
            except Exception:
                current_sha = None
        recorded_sha = prov.get("manifest_sha256")
        is_current = bool(recorded_sha and current_sha and str(recorded_sha) == str(current_sha))
        return {
            "available": True,
            "accuracy": pb.get("accuracy"),
            "correct": pb.get("correct"),
            "total": pb.get("total"),
            "source_path": str(pb_path),
            "generated_at": prov.get("generated_at"),
            "host": prov.get("host"),
            "dataset_root": prov.get("dataset_root"),
            "manifest_sha256": recorded_sha,
            "current_manifest_sha256": current_sha,
            "is_current": is_current,
            "label": "本机现场评测结果" if is_current else "历史产物（非本机最新评测）",
        }

    def _manifest_rows(self) -> List[Dict[str, str]]:
        try:
            p = self.manifest_path
            if not p.is_file():
                return []
            key = (str(p), p.stat().st_mtime)
            if key != self._manifest_cache_key:
                self._manifest_cache = read_manifest(p)
                self._manifest_cache_key = key
            return self._manifest_cache
        except Exception:
            return []

    def first_test_row(self) -> Optional[Dict[str, str]]:
        rows = [r for r in self._manifest_rows() if r.get("split") == "TEST"]
        if not rows:
            return None
        try:
            rows.sort(key=lambda r: int(r.get("sample_id", "0")))
        except Exception:
            pass
        return rows[0]

    def find_test_row(self, sample_id: int) -> Optional[Dict[str, str]]:
        for row in self._manifest_rows():
            if row.get("split") != "TEST":
                continue
            try:
                if int(row.get("sample_id", "-1")) == int(sample_id):
                    return row
            except Exception:
                continue
        return None

    def resolve_manifest_image(self, rel_image_key: str) -> Optional[Path]:
        if not rel_image_key:
            return None
        rel = Path(rel_image_key)
        bases: List[Path] = []
        if self.dataset_root:
            p = Path(self.dataset_root)
            bases.extend([p, p.parent, p.parent.parent])
        bases.extend([self.app_dir, Path.cwd()])
        for base in bases:
            try:
                cand = base / rel
                if cand.is_file():
                    return cand
            except Exception:
                continue
        parts = rel.parts
        for idx, part in enumerate(parts):
            if part.lower().startswith("original_rose_leaf_disease"):
                suffix = parts[idx + 1 :]
                for base in bases:
                    try:
                        if not base.is_dir():
                            continue
                        orig = resolve_original_root(base)
                        cand = orig.joinpath(*suffix)
                        if cand.is_file():
                            return cand
                    except Exception:
                        continue
        return None

    def samples(self, limit: int = 30) -> List[Dict[str, Any]]:
        rows = [r for r in self._manifest_rows() if r.get("split") == "TEST"]
        try:
            rows.sort(key=lambda r: int(r.get("sample_id", "0")))
        except Exception:
            pass
        out: List[Dict[str, Any]] = []
        for r in rows[:limit]:
            out.append(
                {
                    "sample_id": int(r.get("sample_id", "0")),
                    "display_id": r.get("display_id", ""),
                    "label_zh": r.get("label_zh", ""),
                    "label_en": r.get("label_en", ""),
                    "file_name": Path(r.get("rel_image_key", "")).name,
                }
            )
        return out

    def best_k_beta(self) -> Tuple[int, float]:
        val = _read_json(self.artifacts / "validate" / "validate_summary.json")
        if isinstance(val, dict):
            best = val.get("best") or {}
            try:
                return int(best.get("k", 1)), float(best.get("beta", 0.0))
            except Exception:
                pass
        return 1, 0.0

    # -- artifact paths --------------------------------------------------
    @property
    def ckpt(self) -> Path:
        return self.artifacts / "train_encoder" / "models" / "metric_encoder_convnext_tiny.pt"

    @property
    def deep_bank(self) -> Path:
        return self.artifacts / "features" / "deep_trained" / "features_deep_trained256.bin"

    @property
    def frozen_bank(self) -> Path:
        return self.artifacts / "features" / "deep_frozen" / "features_deep_frozen768.bin"

    @property
    def trad_bank(self) -> Path:
        return self.artifacts / "features" / "traditional" / "features_traditional64.bin"

    @property
    def scaler(self) -> Path:
        return self.artifacts / "validate" / "scaler.bin"

    @property
    def console_pred_dir(self) -> Path:
        return self.outputs_dir / "predict_one"

    # -- technical dashboard ---------------------------------------------
    def technical_dashboard_info(self) -> Dict[str, Any]:
        candidates: List[Path] = [
            self.artifacts / "report" / "dashboard.html",
            self.app_dir / "artifacts" / "report" / "dashboard.html",
        ]
        if self.source_repo is not None:
            candidates.append(self.source_repo / "artifacts" / "report" / "dashboard.html")
        for cand in candidates:
            try:
                if cand.is_file():
                    return {"exists": True, "path": str(cand), "url": "/api/technical_doc"}
            except Exception:
                continue
        return {"exists": False, "path": None, "url": None}

    # -- task definitions -------------------------------------------------
    TASK_LABELS = {
        "full_pipeline": "一键完整训练并评测（含生成报告）",
        "quick_evaluate": "不重训，快速重新评测并生成报告",
        "prepare": "数据预处理（去重/同源聚类/7:1:2 划分/仅训练集 5× 增强）",
        "train": "训练编码器（ConvNeXt-Tiny + ArcFace + SupCon）",
        "extract": "提取三轨特征（传统 64 / 冻结 768 / 微调 256）",
        "validate": "在无增强 VAL 上网格搜索 (K*, beta*)",
        "exp1": "实验一：四种特征方案对比",
        "exp2": "实验二：线性扫描 vs 度量球树检索对比",
        "predict_one": "单图预测（测试集首张）",
        "predict_batch": "批量测试 TEST 490 张 + 混淆矩阵",
        "export_evidence": "导出 C11 测试/追踪/高清图/审计证据",
        "generate_report": "生成玫瑰花叶病虫害检测报告",
        "selfcheck": "系统自检",
    }

    def task_label(self, task: str) -> str:
        return self.TASK_LABELS.get(task, task)

    def _cli(self, *args: Any) -> List[str]:
        return [sys.executable, "-m", "rose_detect", *[str(a) for a in args]]

    def _require_dataset(self) -> str:
        if not self.dataset_root or not self.dataset_root_valid():
            info = self.dataset_info(refresh=True)
            raise RuntimeError("尚未导入有效数据集：" + str(info.get("error") or "请先在“1. 导入数据集”导入数据集"))
        return self.dataset_root

    def _require_model(self) -> None:
        info = self.model_info()
        if not info.get("ready"):
            raise RuntimeError(str(info.get("error") or "尚未训练模型或缺少权重文件"))

    def _test_image_path(self) -> Path:
        row = self.first_test_row()
        if row is None:
            raise RuntimeError("未找到测试集清单（split_manifest.csv），请先运行数据预处理或完整训练。")
        resolved = self.resolve_manifest_image(row.get("rel_image_key", ""))
        if resolved is None:
            raise RuntimeError("无法定位测试集图片：" + str(row.get("rel_image_key")))
        return resolved

    def manifest_dataset_root(self) -> str:
        """Return the directory against which manifest ``rel_image_key`` paths resolve.

        ``prepare-data`` records ``rel_image_key`` relative to whatever
        ``--dataset-root`` it received (e.g. the parent folder containing
        ``ros/Original_Rose_leaf_Disease_Dataset`` or a prepared copy).
        Downstream commands (``train-encoder``, ``extract-features``,
        ``predict-batch --verify-online-subset``) join ``dataset_root / rel_image_key``
        directly, so the console resolves the right base by probing the first
        manifest row before launching those commands.
        """
        info = self.dataset_info(refresh=True)
        if not self.dataset_root or not info.get("valid"):
            raise RuntimeError("尚未导入有效数据集：" + str(info.get("error") or "请先在“1. 导入数据集”导入数据集"))
        rows = self._manifest_rows()
        row = self.first_test_row() or (rows[0] if rows else None)
        if row:
            rel = str(row.get("rel_image_key", "")).strip()
            if rel:
                candidates: List[Path] = []
                p = Path(self.dataset_root)
                candidates.extend([p, p.parent, p.parent.parent])
                if info.get("original_root"):
                    orig = Path(str(info["original_root"]))
                    candidates.extend([orig, orig.parent, orig.parent.parent])
                for cand in candidates:
                    try:
                        if (cand / rel).is_file():
                            return str(cand)
                    except Exception:
                        continue
        return self.dataset_root

    def _step_prepare(self) -> Dict[str, Any]:
        ds = self._require_dataset()
        return {
            "name": "数据预处理（去重/同源聚类/7:1:2 划分/仅训练集 5× 增强）",
            "cmd": self._cli(
                "prepare-data",
                "--dataset-root", ds,
                "--out-dir", str(self.artifacts / "work_data"),
                "--seed", 42,
                "--ratios", "0.7", "0.1", "0.2",
                "--aug-factor", 5,
            ),
        }

    def _step_train(self, params: Dict[str, Any]) -> Dict[str, Any]:
        ds = self.manifest_dataset_root()
        device = str(params.get("device") or "auto")
        if device not in ("auto", "cpu", "cuda"):
            device = "auto"
        train_mode = str(params.get("train_mode") or "full")
        if train_mode not in ("full", "neck-only"):
            train_mode = "full"
        warmup = max(0, min(20, int(params.get("epochs_warmup", 5) or 0)))
        finetune = max(1, min(100, int(params.get("epochs_finetune", 25) or 25)))
        return {
            "name": "训练编码器（ConvNeXt-Tiny + Projection Neck + ArcFace + SupCon）",
            "cmd": self._cli(
                "train-encoder",
                "--dataset-root", ds,
                "--manifest", str(self.manifest_path),
                "--out-dir", str(self.artifacts / "train_encoder"),
                "--seed", 42,
                "--device", device,
                "--train-mode", train_mode,
                "--epochs-warmup", warmup,
                "--epochs-finetune", finetune,
                "--batch-size", 32,
                "--patience", 6,
            ),
        }

    def _step_extract(self, device: str = "auto") -> Dict[str, Any]:
        ds = self.manifest_dataset_root()
        self._require_model()
        if device not in ("auto", "cpu", "cuda"):
            device = "auto"
        return {
            "name": "提取三轨特征（传统 64 / 冻结 768 / 微调 256）",
            "cmd": self._cli(
                "extract-features",
                "--dataset-root", ds,
                "--manifest", str(self.manifest_path),
                "--track", "all",
                "--out-dir", str(self.artifacts / "features"),
                "--encoder-ckpt", str(self.ckpt),
                "--device", device,
                "--batch-size", 64,
            ),
        }

    def _step_validate(self) -> Dict[str, Any]:
        if not self.deep_bank.is_file():
            raise RuntimeError("缺少微调特征库，请先提取三轨特征。")
        return {
            "name": "VAL 选参（K 网格 × beta 网格）",
            "cmd": self._cli(
                "validate",
                "--feature-bank", str(self.deep_bank),
                "--k-grid", "1", "3", "5", "7", "9", "11", "15",
                "--beta-grid", "0.0", "0.5",
                "--out-dir", str(self.artifacts / "validate"),
                "--include-aug", 1,
            ),
        }

    def _step_exp1(self) -> Dict[str, Any]:
        if not (self.trad_bank.is_file() and self.frozen_bank.is_file() and self.deep_bank.is_file()):
            raise RuntimeError("缺少三轨特征库，请先提取三轨特征。")
        k, beta = self.best_k_beta()
        return {
            "name": "实验一：传统 64 维 vs 冻结 768 维 vs 微调 256 维（含增强消融）",
            "cmd": self._cli(
                "exp1-features",
                "--trad-bank", str(self.trad_bank),
                "--deep-frozen-bank", str(self.frozen_bank),
                "--deep-trained-bank", str(self.deep_bank),
                "--k", k,
                "--beta", beta,
                "--out-dir", str(self.artifacts / "exp1"),
            ),
        }

    def _step_exp2(self) -> Dict[str, Any]:
        if not self.deep_bank.is_file():
            raise RuntimeError("缺少微调特征库，请先提取三轨特征。")
        k, beta = self.best_k_beta()
        return {
            "name": "实验二：等价校验 + 3 次计时 + 多规模趋势（Linear vs BallTree）",
            "cmd": self._cli(
                "exp2-structures",
                "--deep-trained-bank", str(self.deep_bank),
                "--k", k,
                "--beta", beta,
                "--leaf-size", 16,
                "--out-dir", str(self.artifacts / "exp2"),
            ),
        }

    def _predict_one_cmd(self, image: Path, out_dir: Path, device: Optional[str] = None) -> List[str]:
        k, beta = self.best_k_beta()
        dev = str(device or self._default_device() or "auto").strip().lower()
        if dev not in ("auto", "cpu", "cuda"):
            dev = "auto"
        return self._cli(
            "predict-one",
            "--image", str(image),
            "--encoder-ckpt", str(self.ckpt),
            "--train-bank", str(self.deep_bank),
            "--scaler", str(self.scaler),
            "--k", k,
            "--beta", beta,
            "--retrieval-mode", "balltree",
            "--leaf-size", 16,
            "--trace-out", str(out_dir / "trace_one.json"),
            "--compare-modes",
            "--out-json", str(out_dir / "pred_one.json"),
            "--figure-out", str(out_dir / "fig3_single_prediction.png"),
            "--device", dev,
        )

    def _step_predict_one(self, image: Optional[Path] = None, out_dir: Optional[Path] = None) -> Dict[str, Any]:
        self._require_model()
        if not self.deep_bank.is_file() or not self.scaler.is_file():
            raise RuntimeError("缺少特征库或标准化参数，请先完成训练与验证。")
        img = image if image is not None else self._test_image_path()
        target = out_dir if out_dir is not None else (self.artifacts / "predict_one")
        return {"name": "单图预测（球树检索 + 线性扫描等价核验）", "cmd": self._predict_one_cmd(img, target)}

    def _step_predict_batch(self) -> Dict[str, Any]:
        self._require_model()
        if not self.deep_bank.is_file():
            raise RuntimeError("缺少微调特征库，请先完成训练与特征提取。")
        ds = self.manifest_dataset_root()
        k, beta = self.best_k_beta()
        device = self._default_device()
        return {
            "name": "批量测试 TEST 490 张 + 5×5 混淆矩阵 + 在线离线一致性抽检",
            "cmd": self._cli(
                "predict-batch",
                "--feature-bank", str(self.deep_bank),
                "--manifest", str(self.manifest_path),
                "--k", k,
                "--beta", beta,
                "--retrieval-mode", "balltree",
                "--out-dir", str(self.artifacts / "predict_batch"),
                "--filter-pair", "4,3",
                "--scaler", str(self.scaler),
                "--verify-online-subset", 20,
                "--dataset-root", ds,
                "--encoder-ckpt", str(self.ckpt),
                "--device", device,
            ),
        }

    def _default_device(self) -> str:
        """Default inference/training device chosen by the user's last training request."""
        return str(self._state.get("device") or "auto")

    def _set_device_preference(self, device: Any) -> str:
        dev = str(device or "auto").strip().lower()
        if dev not in ("auto", "cpu", "cuda"):
            dev = "auto"
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            state = dict(self._state or {})
            state["device"] = dev
            self.state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            self._state = state
        except Exception:
            pass
        return dev

    def _step_export_evidence(self) -> Dict[str, Any]:
        self._require_model()
        row = self.first_test_row()
        if row is None:
            raise RuntimeError("未找到测试集清单。")
        image = self.resolve_manifest_image(row.get("rel_image_key", ""))
        args: List[Any] = [
            "export-evidence",
            "--out-dir", str(self.artifacts / "evidence"),
            "--deep-trained-bank", str(self.deep_bank),
            "--sample-id", row.get("sample_id", "1"),
            "--e-dist", "2.0",
            "--exp1-summary", str(self.artifacts / "exp1" / "exp1_summary.json"),
            "--bench-json", str(self.artifacts / "exp2" / "bench.json"),
            "--pred-one-json", str(self.artifacts / "predict_one" / "pred_one.json"),
            "--encoder-ckpt", str(self.ckpt),
            "--scaler", str(self.scaler),
        ]
        if image is not None:
            args.extend(["--image", str(image)])
        return {"name": "导出 C11 测试/追踪/高清图/去头审计/证据索引", "cmd": self._cli(*args)}

    def _step_generate_report(self) -> Dict[str, Any]:
        return {"name": "生成玫瑰花叶病虫害检测报告", "fn": lambda: {"report": self.generate_report()}}

    def _normalize_report_meta(self, info: Any) -> Optional[Dict[str, Any]]:
        """Make a persisted report record portable across machines.

        Legacy records (and the previous generator) stored absolute ``path``/
        ``latest_path`` values from the machine that produced them. On any other
        machine those paths do not exist. New records persist only relative
        names; reading falls back to ``reports_dir / name`` so the API stays
        truthful instead of echoing a foreign absolute path.
        """
        if not isinstance(info, dict):
            return info if isinstance(info, dict) else None
        out = dict(info)
        name = out.get("name") or ""
        for key in ("path", "latest_path"):
            p = out.get(key)
            if isinstance(p, str) and p and not Path(p).is_file():
                base = name if key == "path" else (out.get("latest_name") or name)
                if base:
                    cand = self.reports_dir / base
                    out[key] = str(cand)
        return out

    def build_steps(self, task: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        params = params or {}
        if "device" in params:
            params = dict(params)
            params["device"] = self._set_device_preference(params.get("device"))
        if task == "selfcheck":
            eng = self.engine_info(refresh=True)
            engine_path = eng.get("path") or str(resolve_engine(None))
            return [
                {"name": "检查 Python 包版本", "cmd": self._cli("--version")},
                {"name": "检查 C11 引擎版本", "cmd": [str(engine_path), "version"]},
                {"name": "运行 C11 引擎原生测试（test-ds）", "cmd": [str(engine_path), "test-ds"]},
            ]
        if task == "prepare":
            return [self._step_prepare()]
        if task == "train":
            return [self._step_train(params)]
        if task == "extract":
            return [self._step_extract(str(params.get("device") or self._default_device()))]
        if task == "validate":
            return [self._step_validate()]
        if task == "exp1":
            return [self._step_exp1()]
        if task == "exp2":
            return [self._step_exp2()]
        if task == "predict_one":
            return [self._step_predict_one()]
        if task == "predict_batch":
            return [self._step_predict_batch()]
        if task == "export_evidence":
            return [self._step_export_evidence()]
        if task == "generate_report":
            return [self._step_generate_report()]
        if task == "quick_evaluate":
            self._require_dataset()
            self._require_model()
            return [self._step_predict_one(), self._step_predict_batch(), self._step_generate_report()]
        if task == "full_pipeline":
            return [
                {"name": "数据预处理", "deferred": lambda: self._step_prepare()},
                {"name": "训练编码器", "deferred": lambda: self._step_train(params)},
                {"name": "提取三轨特征", "deferred": lambda: self._step_extract(str(params.get("device") or self._default_device()))},
                {"name": "VAL 选参", "deferred": lambda: self._step_validate()},
                {"name": "实验一（特征对比）", "deferred": lambda: self._step_exp1()},
                {"name": "实验二（检索对比）", "deferred": lambda: self._step_exp2()},
                {"name": "单图预测（测试集首张）", "deferred": lambda: self._step_predict_one()},
                {"name": "批量测试 TEST 490 张", "deferred": lambda: self._step_predict_batch()},
                {"name": "导出证据", "deferred": lambda: self._step_export_evidence()},
                {"name": "生成检测报告", "deferred": lambda: self._step_generate_report()},
            ]
        raise ValueError(f"未知任务：{task}")

    # -- status / results -------------------------------------------------
    def status(self) -> Dict[str, Any]:
        ds = self.dataset_info()
        eng = self.engine_info()
        model = self.model_info()
        pb = _read_json(self.artifacts / "predict_batch" / "predict_batch.json") or {}
        latest_report = _read_json(self.reports_dir / "latest_report.json")
        latest_report = self._normalize_report_meta(latest_report)
        pre = self.preflight_info()
        runtime_ok = self.runtime_capability()
        return {
            "ok": True,
            "app": {
                "name": "玫瑰花叶病虫害检测 · 可视化操控台",
                "version": __version__,
                "python": sys.version.split()[0],
                "platform": sys.platform,
                "time": _now(),
                "is_dist": self.dist_dir is not None,
            },
            "engine": eng,
            "preflight": {
                "ok": pre.get("ok"),
                "profile": pre.get("profile"),
                "generated_at": pre.get("generated_at"),
                "missing_required": pre.get("missing_required"),
                "missing_optional": pre.get("missing_optional"),
                "required_count": sum(1 for c in pre.get("checks", []) if c.get("required")),
            },
            "runtime_ready": runtime_ok.get("ok"),
            "runtime_missing": runtime_ok.get("missing_required") or [],
            "dataset": ds if (self.dataset_root or ds.get("valid")) else None,
            "dataset_root": self.dataset_root,
            "model": model,
            "test_accuracy": pb.get("accuracy"),
            "test_correct": pb.get("correct"),
            "test_total": pb.get("total"),
            "paths": {
                "artifacts": str(self.artifacts),
                "reports": str(self.reports_dir),
                "uploads": str(self.uploads_dir),
                "outputs": str(self.outputs_dir),
                "dist_dir": str(self.dist_dir) if self.dist_dir else None,
                "source_repo": str(self.source_repo) if self.source_repo else None,
                "app_dir": str(self.app_dir),
            },
            "technical_dashboard": self.technical_dashboard_info(),
            "latest_report": latest_report,
            "uploads": self.uploads_info(),
            "test_accuracy_source": self._accuracy_source(),
            "job": self.jobs.snapshot(include_logs=False),
        }

    def runtime_capability(self) -> Dict[str, Any]:
        """Whether the full inference/training stack is available on this machine."""
        from . import preflight as _preflight

        try:
            return _preflight.cached_report("runtime")
        except Exception as exc:  # pragma: no cover - defensive
            return {"ok": True, "missing_required": [], "error": f"{type(exc).__name__}: {exc}"}

    def preflight_info(self, refresh: bool = False) -> Dict[str, Any]:
        """Return the cached environment preflight report (TTL 120s)."""
        from . import preflight as _preflight

        try:
            if refresh:
                _preflight.reset_cache()
            report = dict(_preflight.cached_report("runtime"))
            checks = [dict(c) for c in report.get("checks", [])]
            root = self.dataset_root
            if root and Path(str(root)).is_dir():
                for c in checks:
                    if c.get("id") == "dataset":
                        c["status"] = "ok"
                        c["detail"] = f"操控台已导入数据集目录：{root}"
                report["missing_optional"] = [i for i in report.get("missing_optional", []) if i != "dataset"]
            report["checks"] = checks
            return report
        except Exception as exc:  # pragma: no cover - defensive
            return {
                "ok": True,
                "profile": "runtime",
                "generated_at": _now(),
                "checks": [],
                "missing_required": [],
                "missing_optional": [],
                "error": f"{type(exc).__name__}: {exc}",
            }

    def _latest_prediction_doc(self) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        candidates = [
            self.console_pred_dir / "pred_one.json",
            self.artifacts / "predict_one" / "pred_one.json",
        ]
        for cand in candidates:
            if cand.is_file():
                doc = _read_json(cand)
                if isinstance(doc, dict):
                    return doc, str(cand)
        return None, None

    def _prediction_image_path(self, doc: Dict[str, Any]) -> Optional[Path]:
        raw = doc.get("image")
        if raw:
            p = Path(str(raw))
            if p.is_file():
                return p
        row = self.first_test_row()
        if row is not None:
            p = self.resolve_manifest_image(row.get("rel_image_key", ""))
            if p is not None:
                return p
        return None

    def _figure_url_for_doc(self, doc: Dict[str, Any], doc_path: Optional[str] = None) -> Optional[str]:
        candidates: List[Path] = []
        fig = doc.get("figure")
        if fig and str(fig).strip():
            candidates.append(Path(str(fig)))
        if doc_path:
            base = Path(doc_path).parent
            candidates.extend([base / "fig3_single_prediction.png", base / "fig3.png"])
        for cand in candidates:
            try:
                if cand.is_file():
                    for base_dir in (self.artifacts.resolve(), self.outputs_dir.resolve()):
                        try:
                            rel = cand.resolve().relative_to(base_dir)
                            return "/api/artifact_file?path=" + urllib.parse.quote(rel.as_posix())
                        except ValueError:
                            continue
            except Exception:
                continue
        return None

    def _condense_prediction(
        self,
        doc: Dict[str, Any],
        image_path: Optional[Path] = None,
        include_image: bool = False,
        doc_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        p = doc.get("prediction") or {}
        neighbors = p.get("neighbors") or []
        img = Path(image_path) if image_path is not None else self._prediction_image_path(doc)
        leaf_size = doc.get("leaf_size")
        if leaf_size is None:
            leaf_size = p.get("leaf_size", 16)
        rejection = p.get("rejection") if isinstance(p.get("rejection"), dict) else None
        out: Dict[str, Any] = {
            "image_path": str(img) if img is not None else None,
            "image_name": img.name if img is not None else None,
            "figure_url": self._figure_url_for_doc(doc, doc_path),
            "pred_label": p.get("pred_label"),
            "pred_zh": p.get("pred_zh"),
            "pred_en": p.get("pred_en"),
            "k_used": p.get("k_used"),
            "beta": p.get("beta"),
            "leaf_size": leaf_size,
            "scores": p.get("scores"),
            "votes": p.get("votes"),
            "dist_sum": p.get("dist_sum"),
            "tie_break_level": p.get("tie_break_level"),
            "neighbors": neighbors,
            "top1": neighbors[0] if neighbors else None,
            "ops": p.get("ops"),
            "compare_equivalence": _compare_equivalence(p.get("compare_modes")),
            "confidence": p.get("confidence"),
            "confidence_pct": (
                round(float(p["confidence"]) * 100.0, 1)
                if isinstance(p.get("confidence"), (int, float))
                else None
            ),
            "rejection": rejection,
            "rejected": bool(rejection.get("rejected")) if rejection else False,
            "reject_reason": (rejection or {}).get("reason"),
            "closed_set_note": p.get("closed_set_note"),
        }
        if include_image and img is not None:
            out["image_data_url"] = _image_data_url(img, max_size=480)
        return out

    def list_reports(self) -> List[Dict[str, Any]]:
        if not self.reports_dir.is_dir():
            return []
        out: List[Dict[str, Any]] = []
        for p in self.reports_dir.glob("rose_leaf_detection_report_*.html"):
            if p.name.endswith("_latest.html"):
                continue
            try:
                st = p.stat()
                out.append(
                    {
                        "name": p.name,
                        "bytes": st.st_size,
                        "modified": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                        "url": "/api/report/download?name=" + urllib.parse.quote(p.name),
                    }
                )
            except Exception:
                continue
        out.sort(key=lambda x: str(x["modified"]), reverse=True)
        return out

    def collect_results(self) -> Dict[str, Any]:
        art = self.artifacts
        val = _read_json(art / "validate" / "validate_summary.json")
        exp1 = _read_json(art / "exp1" / "exp1_summary.json")
        bench = _read_json(art / "exp2" / "bench.json")
        pb_summary = _read_json(art / "predict_batch" / "predict_batch.json")
        pb = None
        if isinstance(pb_summary, dict):
            oo = _read_json(art / "predict_batch" / "online_offline_consistency.json")
            if isinstance(oo, dict) and isinstance(oo.get("rows"), list) and oo["rows"]:
                rows = oo["rows"]
                oo["max_feature_max_abs_diff"] = max(
                    float(r.get("feature_max_abs_diff", 0.0)) for r in rows
                )
                oo["all_topk_match"] = all(bool(r.get("topk_match")) for r in rows)
                oo["all_pred_match"] = all(bool(r.get("pred_match")) for r in rows)
            pb = {
                "summary": pb_summary,
                "misclassified": _read_csv(art / "predict_batch" / "misclassified_test.csv"),
                "cm_verification": _read_json(art / "predict_batch" / "cm_verification.json"),
                "online_offline": oo,
            }
        baseline_doc = _read_json(art / "predict_one" / "pred_one.json")
        baseline_pred = (
            self._condense_prediction(
                baseline_doc, include_image=False, doc_path=str(art / "predict_one" / "pred_one.json")
            )
            if isinstance(baseline_doc, dict)
            else None
        )
        latest_doc, latest_path = self._latest_prediction_doc()
        latest_pred = (
            self._condense_prediction(latest_doc, include_image=False, doc_path=latest_path)
            if isinstance(latest_doc, dict)
            else None
        )
        avx2 = None
        for probe in (
            art / "optimization" / "avx2_opt_in" / "avx2_opt_in_probe.json",
            art / "optimization" / "avx2_opt_in_wsl" / "avx2_opt_in_probe.json",
        ):
            d = _read_json(probe)
            if isinstance(d, dict):
                a = dict(d)
                a["conclusion"] = (
                    f"可选 AVX2 核（仅显式编译开启）：Linear {float(a.get('default_linear_ms', 0.0)):.3f} → "
                    f"{float(a.get('avx2_linear_ms', 0.0)):.3f} ms（{float(a.get('linear_speedup', 0.0)):.2f}×），"
                    f"BallTree {float(a.get('default_balltree_ms', 0.0)):.3f} → {float(a.get('avx2_balltree_ms', 0.0)):.3f} ms"
                    f"（{float(a.get('balltree_speedup', 0.0)):.2f}×）；确定性计数一致="
                    f"{a.get('deterministic_counters_equal')}，等价门禁通过={a.get('both_equivalence_gates_passed')}。"
                    "默认交付构建仍为纯 ISO C11 标量核。"
                )
                if avx2 is None:
                    avx2 = a
                else:
                    avx2["conclusion"] = str(avx2["conclusion"]) + " 另一平台：" + str(a["conclusion"])
        return {
            "dataset": self.dataset_info(),
            "dataset_root": self.dataset_root,
            "model": self.model_info(),
            "validate": val,
            "exp1": exp1,
            "exp2": {"bench": bench} if isinstance(bench, dict) else None,
            "predict_batch": pb,
            "predict_one": baseline_pred,
            "latest_prediction": latest_pred,
            "reports": self.list_reports(),
            "technical_dashboard": self.technical_dashboard_info(),
            "avx2_opt_in": avx2,
        }

    # -- uploads / single prediction -------------------------------------
    def save_uploaded_image(self, data: bytes, filename: str) -> Path:
        if not data:
            raise ValueError("上传的图片内容为空")
        try:
            from .preprocessing import decode_rgb_image

            decode_rgb_image(data)
        except Exception as exc:
            raise ValueError("不是有效的图片文件：" + str(exc))
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        safe = _safe_filename(filename, "upload.jpg")
        suffix = Path(safe).suffix.lower()
        if suffix not in IMAGE_EXTS:
            safe = safe + ".jpg"
        name = datetime.now().strftime("%Y%m%d_%H%M%S_") + safe
        target = self.uploads_dir / name
        target.write_bytes(data)
        return target

    def import_dataset_zip(self, data: bytes, filename: str = "dataset.zip") -> Dict[str, Any]:
        if not data:
            raise ValueError("上传的 ZIP 内容为空")
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        zname = _safe_filename(filename, "dataset.zip")
        if not zname.lower().endswith(".zip"):
            zname += ".zip"
        zpath = self.uploads_dir / f"{stamp}_{zname}"
        zpath.write_bytes(data)
        try:
            return self.import_dataset_zip_file(zpath, filename)
        finally:
            try:
                zpath.unlink()
            except Exception:
                pass

    def import_dataset_zip_file(self, zip_path: Any, filename: str = "dataset.zip") -> Dict[str, Any]:
        """Extract an on-disk ZIP archive, locate the original dataset root and select it."""
        zip_path = Path(zip_path)
        if not zip_path.is_file() or zip_path.stat().st_size == 0:
            raise ValueError("上传的 ZIP 内容为空")
        zip_bytes = zip_path.stat().st_size
        if zip_bytes > MAX_UPLOAD_BYTES:
            raise ValueError(
                f"ZIP 超过上传上限（{MAX_UPLOAD_BYTES // (1024 * 1024)} MB），已拒绝"
            )
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        try:
            free = shutil.disk_usage(self.uploads_dir).free
        except Exception:
            free = None
        if free is not None and free < zip_bytes * 3:
            raise ValueError(
                f"磁盘剩余空间不足：需要约 {zip_bytes * 3 // (1024 * 1024)} MB，"
                f"当前仅 {free // (1024 * 1024)} MB；请清理 artifacts/console_uploads 后重试"
            )
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = self.uploads_dir / f"dataset_{stamp}_{uuid.uuid4().hex[:6]}"
        try:
            safe_extract_zip(zip_path, dest)
            info = inspect_dataset_root(dest)
            if not info.get("valid"):
                # 兜底：只接受名为 Original_Rose_leaf_Disease_Dataset 的目录，
                # 绝不把 Augmented_* / Precessed_* 变体集当作原图源。
                candidates = [
                    p for p in sorted(dest.rglob("*"))
                    if p.is_dir() and p.name == "Original_Rose_leaf_Disease_Dataset"
                ]
                if not candidates:
                    raise ValueError(
                        "ZIP 中未找到 Original_Rose_leaf_Disease_Dataset："
                        "只接受 Original_Rose_leaf_Disease_Dataset 原图目录，"
                        "Augmented_* / Precessed_* 等变体数据集不会被接受。"
                    )
                for cand in candidates:
                    info = inspect_dataset_root(cand)
                    if info.get("valid"):
                        break
            if not info.get("valid"):
                raise ValueError("ZIP 中未找到 Original_Rose_leaf_Disease_Dataset：" + str(info.get("error")))
            # 只保留原图子树：Augmented_* / Precessed_* 解压副本对系统无用，立即删除以节省磁盘。
            self._prune_variant_subtrees(dest)
            self.set_dataset_root(dest)
            self._prune_old_dataset_dirs(keep=dest)
            return self.dataset_info(refresh=True)
        except Exception:
            shutil.rmtree(dest, ignore_errors=True)
            raise

    @staticmethod
    def _prune_variant_subtrees(root: Path) -> int:
        """Delete Augmented_* / Precessed_* subtrees extracted from a dataset ZIP."""
        removed = 0
        try:
            for p in sorted(root.rglob("*"), reverse=True):
                if p.is_dir() and is_variant_dataset_name(p.name):
                    shutil.rmtree(p, ignore_errors=True)
                    removed += 1
        except Exception:
            pass
        return removed

    def _prune_old_dataset_dirs(self, keep: Optional[Path] = None) -> int:
        """Keep only the newest few extracted dataset copies under uploads_dir."""
        removed = 0
        try:
            keep_path = keep.resolve() if keep is not None else None
            dirs = sorted(
                [p for p in self.uploads_dir.iterdir() if p.is_dir() and p.name.startswith("dataset_")],
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            for i, p in enumerate(dirs):
                if i < 2:
                    continue
                if keep_path is not None and p.resolve() == keep_path:
                    continue
                shutil.rmtree(p, ignore_errors=True)
                removed += 1
        except Exception:
            pass
        return removed

    def uploads_info(self) -> Dict[str, Any]:
        """Report the size and entry count of the uploads directory."""
        total_bytes = 0
        files = 0
        dirs = 0
        try:
            for p in self.uploads_dir.rglob("*"):
                if p.is_file():
                    files += 1
                    try:
                        total_bytes += p.stat().st_size
                    except OSError:
                        pass
                elif p.is_dir():
                    dirs += 1
        except Exception:
            pass
        return {
            "path": str(self.uploads_dir),
            "bytes": total_bytes,
            "mb": round(total_bytes / (1024 * 1024), 1),
            "files": files,
            "dirs": dirs,
        }

    def clean_uploads(self) -> Dict[str, Any]:
        """Delete extracted dataset copies and uploaded images, keeping the active dataset intact."""
        before = self.uploads_info()
        active = None
        if self.dataset_root:
            try:
                active = Path(self.dataset_root).resolve()
            except Exception:
                active = None
        removed = 0
        try:
            for p in list(self.uploads_dir.iterdir()):
                if active is not None and p.is_dir() and p.resolve() == active:
                    continue
                if p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)
                    removed += 1
                elif p.is_file():
                    try:
                        p.unlink()
                        removed += 1
                    except OSError:
                        pass
        except Exception:
            pass
        after = self.uploads_info()
        return {"removed": removed, "before": before, "after": after}

    def run_single_prediction(self, image_path: Any, device: Optional[str] = None) -> Dict[str, Any]:
        self._require_model()
        if not self.deep_bank.is_file() or not self.scaler.is_file():
            raise RuntimeError("缺少特征库或标准化参数，请先完成训练与验证。")
        out_dir = self.console_pred_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        cmd = self._predict_one_cmd(Path(image_path), out_dir, device=device)
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(self.work_cwd),
            env=self.subprocess_env(),
            timeout=900,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()[-1000:]
            raise RuntimeError(f"单图预测失败（退出码 {proc.returncode}）：{detail}")
        doc = _read_json(out_dir / "pred_one.json")
        if not isinstance(doc, dict):
            raise RuntimeError("单图预测未生成 pred_one.json")
        return self._condense_prediction(
            doc, image_path=Path(image_path), include_image=True, doc_path=str(out_dir / "pred_one.json")
        )

    # -- report generation -------------------------------------------------
    def generate_report(self, output_dir: Optional[Any] = None) -> Dict[str, Any]:
        out_dir = Path(output_dir).resolve() if output_dir else self.reports_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        stamp = now.strftime("%Y%m%d_%H%M%S")
        generated_at = now.strftime("%Y-%m-%d %H:%M:%S")
        content = self._render_report_html(generated_at)
        data = content.encode("utf-8")
        filename = f"rose_leaf_detection_report_{stamp}.html"
        path = out_dir / filename
        path.write_text(content, encoding="utf-8", newline="\n")
        latest = out_dir / "rose_leaf_detection_report_latest.html"
        # Share the latest copy's bytes (hardlink when the filesystem allows,
        # else copy) instead of rendering the 6 MB HTML twice.
        try:
            if latest.exists():
                latest.unlink()
            try:
                os.link(path, latest)
            except OSError:
                shutil.copyfile(path, latest)
        except Exception:
            latest.write_text(content, encoding="utf-8", newline="\n")
        info: Dict[str, Any] = {
            "name": filename,
            "latest_name": latest.name,
            "path": str(path),
            "latest_path": str(latest),
            "bytes": len(data),
            "sha256": _sha256_bytes(data),
            "generated_at": generated_at,
            "url": "/api/report/download?name=" + urllib.parse.quote(filename),
            "latest_url": "/api/report/download?name=" + urllib.parse.quote(latest.name),
        }
        if out_dir == self.reports_dir:
            portable = {
                k: v for k, v in info.items() if k not in ("path", "latest_path")
            }
            (out_dir / "latest_report.json").write_text(
                json.dumps(portable, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            # 只保留最近 REPORT_KEEP_LATEST 份带时间戳的报告，其余清理（P2-5）。
            try:
                old_reports = sorted(
                    [
                        q
                        for q in out_dir.glob("rose_leaf_detection_report_*.html")
                        if q.name != latest.name
                    ],
                    key=lambda q: q.stat().st_mtime,
                )
                excess = old_reports[:-REPORT_KEEP_LATEST] if len(old_reports) > REPORT_KEEP_LATEST else []
                for q in excess:
                    q.unlink(missing_ok=True)
                info["pruned_old_reports"] = len(excess)
            except Exception:
                info["pruned_old_reports"] = 0
        return info

    def _render_report_html(self, generated_at: str) -> str:
        art = self.artifacts
        ds = self.dataset_info()
        accounting = _read_json(art / "work_data" / "accounting.json") or {}
        model = self.model_info()
        val = _read_json(art / "validate" / "validate_summary.json") or {}
        exp1 = _read_json(art / "exp1" / "exp1_summary.json") or {}
        bench = _read_json(art / "exp2" / "bench.json") or {}
        pb = _read_json(art / "predict_batch" / "predict_batch.json") or {}
        cm_ver = _read_json(art / "predict_batch" / "cm_verification.json") or {}
        oo = _read_json(art / "predict_batch" / "online_offline_consistency.json") or {}
        mis = _read_csv(art / "predict_batch" / "misclassified_test.csv")
        pred_doc, pred_doc_path = self._latest_prediction_doc()
        pred = (
            self._condense_prediction(pred_doc, include_image=False, doc_path=pred_doc_path)
            if isinstance(pred_doc, dict)
            else None
        )
        pred_img_path = self._prediction_image_path(pred_doc) if isinstance(pred_doc, dict) else None
        pred_img_url = _image_data_url(pred_img_path, max_size=360) if pred_img_path is not None else None
        tracks = exp1.get("tracks") or [] if isinstance(exp1, dict) else []
        trad = next((t for t in tracks if t.get("track") == "traditional"), None)
        frozen = next((t for t in tracks if t.get("track") == "deep_frozen"), None)
        deep = next((t for t in tracks if t.get("track") == "deep_trained"), None)
        deep_orig = next((t for t in tracks if t.get("track") == "deep_trained_orig_only"), None)
        delta_trad = (
            (float(deep["accuracy"]) - float(trad["accuracy"])) * 100.0
            if deep and trad
            else None
        )
        delta_frozen = (
            (float(deep["accuracy"]) - float(frozen["accuracy"])) * 100.0
            if deep and frozen
            else None
        )
        main = bench.get("main_experiment") or {}
        lin = main.get("linear") or {}
        bt = main.get("balltree") or {}
        speedup = (
            float(lin["median_ms"]) / float(bt["median_ms"])
            if lin.get("median_ms") and bt.get("median_ms")
            else None
        )
        gate = bench.get("equivalence_gate") or {}
        totals = accounting.get("totals") or {}
        cm = pb.get("confusion_matrix") or []
        class_rows: List[Dict[str, Any]] = []
        if isinstance(cm, list) and cm and isinstance(cm[0], list):
            n_cls = len(cm)
            for i in range(n_cls):
                tp = int(cm[i][i])
                row_sum = sum(int(x) for x in cm[i])
                col_sum = sum(int(cm[r][i]) for r in range(n_cls))
                precision = tp / col_sum if col_sum else 0.0
                recall = tp / row_sum if row_sum else 0.0
                f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
                class_rows.append(
                    {
                        "index": i,
                        "zh": ZH_NAMES[i] if i < len(ZH_NAMES) else str(i),
                        "support": row_sum,
                        "tp": tp,
                        "precision": precision,
                        "recall": recall,
                        "f1": f1,
                    }
                )
        acc = pb.get("accuracy")
        parts: List[str] = []

        def fig(path: Path, caption: str) -> str:
            # 报告内联图降采样到 800px / JPEG，控制单文件体积（P2-5）。
            url = _image_data_url(path, max_size=REPORT_IMAGE_MAX_SIZE)
            if not url:
                url = _image_data_url(path)
            if not url:
                return ""
            return (
                f'<figure><img class="figure" src="{url}" alt="{_esc(caption)}">'
                f"<figcaption>{_esc(caption)}</figcaption></figure>"
            )

        parts.append("<!DOCTYPE html>")
        parts.append('<html lang="zh-CN"><head><meta charset="utf-8">')
        parts.append("<title>玫瑰花叶病虫害检测报告</title>")
        parts.append(
            "<style>"
            ":root{--g:#15803d;--gd:#14532d;--gl:#dcfce7;--line:#d6e2d9;--muted:#5d6f63}"
            "*{box-sizing:border-box}"
            'body{margin:0;background:#f4f7f5;color:#14241b;font-family:"Microsoft YaHei","PingFang SC","Noto Sans CJK SC","WenQuanYi Micro Hei",Arial,sans-serif;font-size:14px;line-height:1.6}'
            ".page{max-width:1080px;margin:0 auto;padding:28px 30px 40px;background:#fff}"
            "h1{margin:0 0 4px;font-size:28px;color:var(--gd);letter-spacing:1px}"
            ".subtitle{color:var(--muted);margin:0 0 14px;font-size:14px}"
            "h2{font-size:19px;color:var(--gd);border-left:6px solid var(--g);padding-left:10px;margin:28px 0 10px}"
            "h3{font-size:15.5px;color:var(--gd);margin:18px 0 8px}"
            "table{border-collapse:collapse;width:100%;margin:8px 0 16px;font-size:13px}"
            "th,td{border:1px solid var(--line);padding:7px 9px;text-align:left;vertical-align:top}"
            "th{background:#eef7f0;color:var(--gd);font-weight:700}"
            "td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}"
            ".cards{display:flex;flex-wrap:wrap;gap:12px;margin:14px 0 6px}"
            ".card{flex:1 1 210px;border:1px solid var(--line);border-radius:10px;padding:12px 14px;background:#f8fbf9}"
            ".card .k{font-size:12.5px;color:var(--muted)}"
            ".card .v{font-size:23px;font-weight:800;color:var(--gd);margin-top:2px}"
            ".card .s{font-size:12px;color:var(--muted);margin-top:2px}"
            ".ok{color:#166534;font-weight:700}.bad{color:#991b1b;font-weight:700}.warn{color:#92400e;font-weight:700}.muted{color:var(--muted)}"
            ".tag{display:inline-block;border-radius:5px;padding:1px 7px;font-size:12px;font-weight:700;background:var(--gl);color:var(--gd)}"
            ".cm td{text-align:center;font-weight:700;min-width:58px}"
            ".cm td.diag{background:#dcfce7;color:#14532d}"
            ".cm td.err{background:#fee2e2;color:#991b1b}"
            ".figure{max-width:100%;height:auto;border:1px solid var(--line);border-radius:8px}"
            "figure{margin:10px 0 18px}figcaption{font-size:12.5px;color:var(--muted);margin-top:4px}"
            ".predbox{display:flex;flex-wrap:wrap;gap:18px;align-items:flex-start}"
            ".predbox .pic{flex:0 0 280px}.predbox .pic img{max-width:280px;max-height:280px;border:1px solid var(--line);border-radius:8px}"
            ".predbox .info{flex:1 1 420px}"
            ".big{font-size:28px;font-weight:900;color:var(--gd);margin:4px 0}"
            ".note{background:#f0fdf4;border:1px solid #bbf7d0;border-radius:8px;padding:10px 14px;margin:10px 0}"
            ".warnbox{background:#fffbeb;border:1px solid #fde68a;border-radius:8px;padding:10px 14px;margin:10px 0}"
            "ul{padding-left:22px;margin:6px 0}"
            "ol{padding-left:22px;margin:6px 0}"
            ".footer{margin-top:30px;border-top:1px solid var(--line);padding-top:10px;font-size:12px;color:var(--muted)}"
            "@media print{body{background:#fff}.page{max-width:none;padding:0}@page{size:A4;margin:12mm}h2{page-break-after:avoid}table,figure,.card{page-break-inside:avoid}}"
            "</style></head><body><div class=\"page\">"
        )
        parts.append("<h1>玫瑰花叶病虫害检测报告</h1>")
        parts.append(
            '<p class="subtitle">基于机器视觉的玫瑰花叶病害识别与 C11 精确检索系统 · 自动化检测报告</p>'
        )
        parts.append("<table>")
        parts.append(f"<tr><th style='width:150px'>报告生成时间</th><td>{_esc(generated_at)}</td></tr>")
        parts.append(
            f"<tr><th>系统与版本</th><td>rose_detect {_esc(__version__)}（Python {_esc(sys.version.split()[0])}）；"
            f"{'仓库外独立成品系统' if self.dist_dir is not None else '源码仓库运行'}</td></tr>"
        )
        parts.append(
            f"<tr><th>数据集路径</th><td>{_esc(self.dataset_root or '（未导入）')}</td></tr>"
        )
        if ds.get("original_root"):
            parts.append(
                f"<tr><th>原始数据集目录</th><td>{_esc(ds.get('original_root'))}</td></tr>"
            )
        parts.append(
            f"<tr><th>分析产物目录</th><td>{_esc(str(art))}</td></tr>"
        )
        parts.append("</table>")
        parts.append('<div class="cards">')
        parts.append(
            f'<div class="card"><div class="k">独立测试集准确率</div><div class="v">{_pct(acc) if acc is not None else "—"}</div>'
            f'<div class="s">{_esc(pb.get("correct", "—"))} / {_esc(pb.get("total", "—"))} 张识别正确</div></div>'
        )
        if deep:
            parts.append(
                f'<div class="card"><div class="k">最优特征方案</div><div class="v">{_pct(deep.get("accuracy"))}</div>'
                f'<div class="s">微调深度度量特征（256 维）</div></div>'
            )
        if delta_trad is not None:
            parts.append(
                f'<div class="card"><div class="k">较传统 64 维特征提升</div><div class="v">+{delta_trad:.2f} pp</div>'
                f'<div class="s">传统特征为 {_pct(trad.get("accuracy"))}</div></div>'
            )
        if speedup is not None:
            parts.append(
                f'<div class="card"><div class="k">C11 球树检索加速</div><div class="v">{speedup:.2f}×</div>'
                f'<div class="s">Linear {_num(lin.get("median_ms"))} ms → BallTree {_num(bt.get("median_ms"))} ms</div></div>'
            )
        parts.append("</div>")

        # ---- 1 dataset ----
        parts.append("<h2>一、数据来源与数据治理</h2>")
        if totals:
            parts.append("<table>")
            parts.append(
                f"<tr><th>收到原图</th><td class='num'>{_esc(totals.get('received'))}</td>"
                f"<th>质量/同源冲突排除</th><td class='num'>{_esc(totals.get('excluded'))}</td></tr>"
            )
            parts.append(
                f"<tr><th>训练原图</th><td class='num'>{_esc(totals.get('train_orig'))}</td>"
                f"<th>验证集 VAL</th><td class='num'>{_esc(totals.get('val'))}</td></tr>"
            )
            parts.append(
                f"<tr><th>独立测试集 TEST</th><td class='num'>{_esc(totals.get('test'))}</td>"
                f"<th>训练集增强图（仅训练集）</th><td class='num'>{_esc(totals.get('train_aug'))}</td></tr>"
            )
            parts.append(
                f"<tr><th>清单总行数</th><td class='num'>{_esc(totals.get('manifest_rows'))}</td>"
                f"<th>同源簇总数 / 多成员簇</th><td>{_esc(accounting.get('homology_groups_total'))} / {_esc(accounting.get('homology_groups_multi'))}</td></tr>"
            )
            parts.append("</table>")
        per_class = accounting.get("per_class") or []
        if per_class:
            parts.append("<h3>五类样本分布</h3>")
            parts.append(
                "<table><tr><th>类别</th><th class='num'>收到原图</th><th class='num'>排除</th>"
                "<th class='num'>训练原图</th><th class='num'>VAL</th><th class='num'>TEST</th>"
                "<th class='num'>训练增强</th><th class='num'>合计</th></tr>"
            )
            for row in per_class:
                parts.append(
                    f"<tr><td>{_esc(row.get('label_zh'))}（{_esc(row.get('label_en'))}）</td>"
                    f"<td class='num'>{_esc(row.get('received'))}</td><td class='num'>{_esc(row.get('excluded'))}</td>"
                    f"<td class='num'>{_esc(row.get('train_orig'))}</td><td class='num'>{_esc(row.get('val'))}</td>"
                    f"<td class='num'>{_esc(row.get('test'))}</td><td class='num'>{_esc(row.get('train_aug'))}</td>"
                    f"<td class='num'>{_esc(row.get('total_with_aug'))}</td></tr>"
                )
            parts.append("</table>")
        reasons = accounting.get("exclusion_reasons") or {}
        if reasons:
            parts.append(
                "<p class='muted'>排除原因："
                + "；".join(f"{_esc(k)} = {_esc(v)}" for k, v in reasons.items())
                + "。验证集与测试集不做增强（VAL 增强 "
                + _esc(accounting.get("val_aug_count"))
                + " 张，TEST 增强 "
                + _esc(accounting.get("test_aug_count"))
                + " 张）。</p>"
            )

        # ---- 2 model ----
        parts.append("<h2>二、模型与训练结果</h2>")
        if model.get("ready"):
            parts.append("<table>")
            parts.append(
                f"<tr><th>骨干网络与嵌入维度</th><td>ConvNeXt-Tiny + Projection Neck（768→256 维）</td>"
                f"<th>训练模式 / 设备</th><td>{_esc(model.get('train_mode'))} / {_esc(model.get('device'))}</td></tr>"
            )
            parts.append(
                f"<tr><th>最优轮次</th><td>{_esc(model.get('best_epoch'))}</td>"
                f"<th>验证集（VAL）最优准确率</th><td>{_pct(model.get('best_val_acc'))}</td></tr>"
            )
            parts.append(
                f"<tr><th>模型参数量</th><td>{_esc(model.get('num_params_total'))}</td>"
                f"<th>训练 / 验证 / 测试排除</th><td>{_esc(model.get('train_rows'))} / {_esc(model.get('val_rows'))} / {_esc(model.get('test_rows_excluded_from_training'))}</td></tr>"
            )
            parts.append(
                f"<tr><th>去头静态审计</th><td>{'通过' if model.get('head_strip_passed') else _esc(model.get('head_strip_passed'))}</td>"
                f"<th>权重 SHA-256</th><td style='word-break:break-all'>{_esc(model.get('checkpoint_sha256'))}</td></tr>"
            )
            parts.append("</table>")
        else:
            parts.append('<p class="warn">当前未找到已训练模型或权重文件。</p>')
        if val:
            best = val.get("best") or {}
            parts.append(
                f"<p>验证集网格搜索：K* = <b>{_esc(best.get('k'))}</b>，β* = <b>{_esc(best.get('beta'))}</b>，"
                f"VAL 准确率 = <b>{_pct(best.get('accuracy'))}</b>，VAL 宏平均召回率 = <b>{_num(best.get('macro_recall'), 4)}</b>；"
                f"选择规则：{_esc(val.get('selection_rule'))}；共评估 {len(val.get('selection_table') or [])} 组 (K, β)。</p>"
            )

        # ---- 3 comparisons ----
        parts.append("<h2>三、对比结果</h2>")
        parts.append("<h3>3.1 四种特征方案识别效果对比（实验一）</h3>")
        if tracks:
            parts.append(
                "<table><tr><th>特征方案</th><th>标识</th><th class='num'>维度</th>"
                "<th class='num'>正确 / 总数</th><th class='num'>准确率</th><th class='num'>宏平均召回率</th>"
                "<th class='num'>相对传统特征</th></tr>"
            )
            base_acc = float(trad["accuracy"]) if trad else None
            for t in tracks:
                t_acc = float(t.get("accuracy", 0.0))
                delta = (
                    f"{(t_acc - base_acc) * 100:+.2f} pp"
                    if base_acc is not None and t.get("track") != "traditional"
                    else ("基线" if t.get("track") == "traditional" else "—")
                )
                parts.append(
                    f"<tr><td>{_esc(t.get('label'))}</td><td>{_esc(t.get('track'))}</td>"
                    f"<td class='num'>{_esc(t.get('feat_dim'))}</td>"
                    f"<td class='num'>{_esc(t.get('correct'))} / {_esc(t.get('total'))}</td>"
                    f"<td class='num'><b>{_pct(t.get('accuracy'))}</b></td>"
                    f"<td class='num'>{_num(t.get('macro_recall'), 4)}</td><td class='num'>{_esc(delta)}</td></tr>"
                )
            parts.append("</table>")
            fc = exp1.get("flip_counts") or {}
            if fc:
                parts.append(
                    f"<p class='muted'>微调深度特征与传统特征逐样本对比：传统错而深度对 {_esc(fc.get('trad_wrong_deep_right'))} 张；"
                    f"传统对而深度错 {_esc(fc.get('trad_right_deep_wrong'))} 张；两者都对 {_esc(fc.get('both_right'))} 张；两者都错 {_esc(fc.get('both_wrong'))} 张。</p>"
                )
            parts.append(
                fig(art / "exp1" / "figures" / "fig_exp1_accuracy.png", "图 1：四种特征方案在独立测试集上的准确率对比")
            )
        else:
            parts.append('<p class="warn">尚未生成实验一结果。</p>')

        parts.append("<h3>3.2 检索结构性能对比（实验二：C11 引擎）</h3>")
        if lin and bt:
            parts.append(
                f"<p class='muted'>参数：K = {_esc(bench.get('k'))}，β = {_esc(bench.get('beta'))}，"
                f"特征维度 = {_esc(bench.get('feat_dim'))}，叶容量 = {_esc(bench.get('leaf_size'))}，"
                f"检索库 = {_esc(bench.get('n_train'))} 条，查询数 = {_esc(bench.get('n_test_queries'))}，重复次数 = {_esc(bench.get('trials'))}。</p>"
            )
            parts.append(
                "<table><tr><th>指标</th><th class='num'>线性扫描 + 大根堆</th><th class='num'>度量球树 + 大根堆</th><th>结论</th></tr>"
            )
            parts.append(
                f"<tr><td>耗时中位数</td><td class='num'>{_num(lin.get('median_ms'))} ms</td>"
                f"<td class='num'><b>{_num(bt.get('median_ms'))} ms</b></td>"
                f"<td>球树快 <b>{_num(speedup, 2)}×</b></td></tr>"
            )
            parts.append(
                f"<tr><td>平均每查询耗时</td><td class='num'>{_num(lin.get('avg_ms_per_query'), 4)} ms</td>"
                f"<td class='num'>{_num(bt.get('avg_ms_per_query'), 4)} ms</td><td>—</td></tr>"
            )
            parts.append(
                f"<tr><td>平均距离计算次数 / 查询</td><td class='num'>{_num(lin.get('avg_dist_calcs'), 2)}</td>"
                f"<td class='num'>{_num(bt.get('avg_dist_calcs'), 2)}</td>"
                f"<td>减少 <b>{_num(float(lin.get('avg_dist_calcs', 0)) / float(bt.get('avg_dist_calcs', 1)), 2)}×</b></td></tr>"
            )
            parts.append(
                f"<tr><td>比较次数 / 移动或交换次数</td><td class='num'>{_esc(lin.get('comparisons'))} / {_esc(lin.get('swaps_or_moves'))}</td>"
                f"<td class='num'>{_esc(bt.get('comparisons'))} / {_esc(bt.get('swaps_or_moves'))}</td><td>—</td></tr>"
            )
            parts.append(
                f"<tr><td>访问结点 / 整棵剪枝 / 环带剪枝</td><td class='num'>—</td>"
                f"<td class='num'>{_esc(bt.get('nodes_visited'))} / {_esc(bt.get('nodes_pruned'))} / {_esc(bt.get('points_pruned_annular'))}</td>"
                f"<td>整棵剪枝率 <b>{_pct(bt.get('prune_rate'))}</b></td></tr>"
            )
            gate_text = (
                "<span class='ok'>PASS</span>" if gate.get("passed") else "<span class='bad'>未通过</span>"
            )
            parts.append(
                f"<tr><td>等价门禁（预测 / Top-K / 距离）</td>"
                f"<td colspan='2' class='num'>{gate_text}："
                f"检查 {_esc(gate.get('samples_checked'))} 张，差异 {_esc(gate.get('differences'))}，最大距离差 {_esc(gate.get('max_distance_diff'))}</td>"
                f"<td>模式：{_esc(', '.join(gate.get('modes') or []))}</td></tr>"
            )
            parts.append("</table>")
            parts.append(
                fig(art / "exp2" / "figures" / "fig2_exp2_bench.png", "图 2：线性扫描与度量球树检索耗时及距离计算次数对比")
            )
        else:
            parts.append('<p class="warn">尚未生成实验二基准结果。</p>')

        parts.append("<h3>3.3 独立测试集批量评测与混淆矩阵</h3>")
        if pb:
            parts.append(
                f"<p>测试集共 <b>{_esc(pb.get('total'))}</b> 张，识别正确 <b>{_esc(pb.get('correct'))}</b> 张，"
                f"准确率 <b>{_pct(pb.get('accuracy'))}</b>（K = {_esc(pb.get('k'))}，β = {_esc(pb.get('beta'))}，检索方式 = {_esc(pb.get('mode'))}）。"
                f"混淆矩阵自检：{'通过' if cm_ver.get('passed') else '未通过'}。</p>"
            )
            if class_rows:
                parts.append(
                    "<table><tr><th>类别</th><th class='num'>测试张数</th><th class='num'>正确张数</th>"
                    "<th class='num'>精确率</th><th class='num'>召回率</th><th class='num'>F1</th></tr>"
                )
                for row in class_rows:
                    parts.append(
                        f"<tr><td>{_esc(row['zh'])}</td><td class='num'>{row['support']}</td><td class='num'>{row['tp']}</td>"
                        f"<td class='num'>{_pct(row['precision'])}</td><td class='num'>{_pct(row['recall'])}</td>"
                        f"<td class='num'>{_num(row['f1'], 4)}</td></tr>"
                    )
                parts.append("</table>")
            if isinstance(cm, list) and cm:
                parts.append("<h3>5×5 混淆矩阵（行 = 真实类别，列 = 预测类别）</h3>")
                parts.append("<table class='cm'><tr><th>真实 ↓ / 预测 →</th>")
                for i in range(len(cm)):
                    parts.append(f"<th>{_esc(ZH_NAMES[i] if i < len(ZH_NAMES) else i)}</th>")
                parts.append("</tr>")
                for ri, row in enumerate(cm):
                    parts.append(f"<tr><th>{_esc(ZH_NAMES[ri] if ri < len(ZH_NAMES) else ri)}</th>")
                    for ci, v in enumerate(row):
                        cls = "diag" if ri == ci else ("err" if int(v) > 0 else "")
                        parts.append(f"<td class='{cls}'>{_esc(v)}</td>")
                    parts.append("</tr>")
                parts.append("</table>")
            if mis:
                parts.append(f"<h3>被误判的图片（共 {len(mis)} 张）</h3>")
                parts.append(
                    "<table><tr><th>显示编号</th><th>样本编号</th><th>真实类别</th><th>预测类别</th><th class='num'>Top-1 距离</th></tr>"
                )
                for m in mis:
                    parts.append(
                        f"<tr><td>{_esc(m.get('display_id'))}</td><td>{_esc(m.get('sample_id'))}</td>"
                        f"<td>{_esc(m.get('true_label_zh'))}</td><td>{_esc(m.get('pred_label_zh'))}</td>"
                        f"<td class='num'>{_esc(m.get('top1_dist'))}</td></tr>"
                    )
                parts.append("</table>")
            else:
                parts.append("<p class='ok'>没有被误判的图片。</p>")
            if oo and oo.get("rows"):
                rows = oo["rows"]
                max_diff = max(float(r.get("feature_max_abs_diff", 0.0)) for r in rows)
                parts.append(
                    f"<p class='muted'>在线/离线一致性抽检：{_esc(oo.get('samples_checked'))} 张，"
                    f"最大特征绝对误差 {_esc(max_diff)}（容差 {_esc(oo.get('feature_tolerance'))}），"
                    f"Top-K 全部一致 = {all(bool(r.get('topk_match')) for r in rows)}，"
                    f"预测全部一致 = {all(bool(r.get('pred_match')) for r in rows)}。</p>"
                )
            parts.append(
                fig(art / "exp1" / "figures" / "fig_confusion_pair.png", "图 3：特征方案混淆矩阵对照（详见 exp1/figures）")
            )
        else:
            parts.append('<p class="warn">尚未生成批量测试结果。</p>')

        # ---- 4 single image ----
        parts.append("<h2>四、单图识别结果</h2>")
        if pred:
            parts.append('<div class="predbox">')
            if pred_img_url:
                parts.append(
                    f'<div class="pic"><img src="{pred_img_url}" alt="识别图片"></div>'
                )
            parts.append('<div class="info">')
            parts.append(f"<div class='muted'>预测结果</div><div class='big'>{_esc(pred.get('pred_label'))} · {_esc(pred.get('pred_zh'))}</div>")
            parts.append(
                f"<p>英文类别：{_esc(pred.get('pred_en'))}　|　K = {_esc(pred.get('k_used'))}，β = {_esc(pred.get('beta'))}，"
                f"叶容量 = {_esc(pred.get('leaf_size'))}，等价核验：{_esc(pred.get('compare_equivalence') or '—')}</p>"
            )
            parts.append("<table><tr><th>类别</th><th class='num'>得分</th><th class='num'>票数</th></tr>")
            scores = pred.get("scores") or []
            votes = pred.get("votes") or []
            for i, sc in enumerate(scores):
                label = ZH_NAMES[i] if i < len(ZH_NAMES) else str(i)
                parts.append(
                    f"<tr><td>{_esc(label)}</td><td class='num'>{_num(sc, 4)}</td>"
                    f"<td class='num'>{_esc(votes[i] if i < len(votes) else '')}</td></tr>"
                )
            parts.append("</table>")
            neighbors = pred.get("neighbors") or []
            if neighbors:
                parts.append(
                    "<table><tr><th>排名</th><th>最近邻样本编号</th><th>类别</th><th class='num'>距离</th></tr>"
                )
                for nb in neighbors[:3]:
                    parts.append(
                        f"<tr><td>{_esc(nb.get('rank'))}</td><td>{_esc(nb.get('sample_id'))}</td>"
                        f"<td>{_esc(nb.get('label_zh'))}</td><td class='num'>{_num(nb.get('dist'), 6)}</td></tr>"
                    )
                parts.append("</table>")
            ops = pred.get("ops") or {}
            if ops:
                parts.append(
                    f"<p class='muted'>本次预测球树操作：访问结点 {_esc(ops.get('nodes_visited'))}，"
                    f"整棵剪枝 {_esc(ops.get('nodes_pruned'))}，环带剪枝 {_esc(ops.get('points_pruned_annular'))}，"
                    f"距离计算 {_esc(ops.get('dist_calcs'))} 次。</p>"
                )
            parts.append("</div></div>")
            pred_fig_path: Optional[Path] = None
            pred_fig_caption = "图 4：单图预测说明图"
            if pred_doc_path:
                _pred_dir = Path(pred_doc_path).parent
                for _cand_name in ("fig3_single_prediction.png", "fig3.png"):
                    _cand = _pred_dir / _cand_name
                    if _cand.is_file():
                        pred_fig_path = _cand
                        break
            if pred_fig_path is None:
                for _cand in (
                    art / "predict_one" / "fig3_single_prediction.png",
                    art / "predict_one" / "fig3.png",
                ):
                    if _cand.is_file():
                        pred_fig_path = _cand
                        pred_fig_caption = "图 4：单图预测说明图（基线测试集样本）"
                        break
            if pred_fig_path is not None:
                parts.append(fig(pred_fig_path, pred_fig_caption))
        else:
            parts.append('<p class="warn">尚未运行单图预测。</p>')

        # ---- 5 conclusion ----
        parts.append("<h2>五、结论与建议</h2>")
        conclusions: List[str] = []
        if pb:
            conclusions.append(
                f"本系统在独立测试集（{_esc(pb.get('total'))} 张，未参与训练与调参）上识别正确 "
                f"{_esc(pb.get('correct'))} 张，准确率 <b>{_pct(pb.get('accuracy'))}</b>。"
            )
        if deep and trad and delta_trad is not None:
            extra = f"，较冻结预训练 768 维特征（{_pct(frozen.get('accuracy'))}）提升 <b>{delta_frozen:.2f} 个百分点</b>" if frozen and delta_frozen is not None else ""
            conclusions.append(
                f"微调后的 256 维深度度量特征效果最好（{_pct(deep.get('accuracy'))}），"
                f"较传统 64 维特征（{_pct(trad.get('accuracy'))}）提升 <b>{delta_trad:.2f} 个百分点</b>{extra}。"
            )
        if speedup is not None:
            conclusions.append(
                f"C11 度量球树精确检索相较线性扫描：耗时中位数从 {_num(lin.get('median_ms'))} ms 降到 "
                f"<b>{_num(bt.get('median_ms'))} ms</b>（加速 <b>{speedup:.2f}×</b>）；平均每查询距离计算次数从 "
                f"{_num(lin.get('avg_dist_calcs'), 0)} 降到 <b>{_num(bt.get('avg_dist_calcs'), 2)}</b>，"
                f"整棵剪枝率 {_pct(bt.get('prune_rate'))}；等价门禁"
                f"{'通过' if gate.get('passed') else '未通过'}（{_esc(gate.get('samples_checked'))} 张测试图，"
                f"差异 {_esc(gate.get('differences'))}）。"
            )
        if mis:
            mis_text = "；".join(
                f"{_esc(m.get('display_id'))}（真实：{_esc(m.get('true_label_zh'))}，预测：{_esc(m.get('pred_label_zh'))}）"
                for m in mis
            )
            conclusions.append(
                f"测试集中共有 {len(mis)} 张被误判：{mis_text}。建议对相似图片做人工复核。"
            )
        for c in conclusions:
            parts.append(f"<p>{c}</p>")
        parts.append(
            '<div class="note"><b>使用建议：</b><br>'
            "1. 新图片请使用操控台“单图识别”上传，或调用 <code>rose-detect predict-one</code>；如遇疑似病害请结合农技人员复核。<br>"
            "2. 更换数据集时，在操控台“导入数据集”重新导入，然后点击“一键完整训练并评测”，系统会自动重新训练、评测并生成新报告。<br>"
            "3. 需要 PDF 时，用浏览器打开本报告后选择“打印 → 另存为 PDF”（已做 A4 打印样式）。<br>"
            "4. 原有离线技术仪表盘（artifacts/report/dashboard.html）继续保留，作为技术细节文档。</div>"
        )

        # ---- 6 evidence files ----
        parts.append("<h2>六、主要证据文件</h2>")
        evidence_files = [
            ("数据治理账目", art / "work_data" / "accounting.json"),
            ("模型元数据", art / "train_encoder" / "models" / "metric_encoder_metadata.json"),
            ("VAL 选参", art / "validate" / "validate_summary.json"),
            ("实验一", art / "exp1" / "exp1_summary.json"),
            ("实验二基准", art / "exp2" / "bench.json"),
            ("批量测试", art / "predict_batch" / "predict_batch.json"),
            ("混淆矩阵自检", art / "predict_batch" / "cm_verification.json"),
            ("单图预测", Path(pred_doc_path) if pred_doc_path else (self.console_pred_dir / "pred_one.json")),
        ]
        parts.append("<table><tr><th>证据</th><th>路径</th><th>状态</th></tr>")
        for label, path in evidence_files:
            parts.append(
                f"<tr><td>{_esc(label)}</td><td style='word-break:break-all'>{_esc(str(path))}</td>"
                f"<td>{'存在' if path.is_file() else '缺失'}</td></tr>"
            )
        parts.append("</table>")
        parts.append(
            f'<div class="footer">本报告由玫瑰花叶病虫害检测系统可视化操控台于 {_esc(generated_at)} 自动生成。'
            f"数据与全部数值均来自本机实际运行产物，未做任何人工改写。</div>"
        )
        parts.append("</div></body></html>")
        return "\n".join(parts)


# ---------------------------------------------------------------------------
# HTTP server
# ---------------------------------------------------------------------------

class ConsoleHTTPHandler(BaseHTTPRequestHandler):
    server_version = "RoseConsole/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:  # silence default access log
        return

    # -- response helpers ------------------------------------------------
    def _send(self, status: int, body: bytes, content_type: str = "application/json; charset=utf-8", extra_headers: Optional[Dict[str, str]] = None) -> None:
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            if content_type.startswith("text/html"):
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'self'; img-src 'self' data: blob:; "
                    "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
                    "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
                )
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            if body:
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _json(self, obj: Any, status: int = 200) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send(status, data, "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json({"ok": False, "error": message}, status)

    def _read_body(self) -> bytes:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except Exception:
            length = 0
        if length <= 0:
            return b""
        if length > MAX_UPLOAD_BYTES:
            raise ValueError(
                f"请求体超过上限（{MAX_UPLOAD_BYTES // (1024 * 1024)} MB），已拒绝"
            )
        chunks: List[bytes] = []
        remaining = length
        while remaining > 0:
            chunk = self.rfile.read(min(remaining, 1024 * 1024))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def _read_json_body(self) -> Dict[str, Any]:
        raw = self._read_body()
        if not raw:
            return {}
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if "json" not in ctype:
            raise ValueError("JSON 接口必须使用 Content-Type: application/json")
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise ValueError("请求 JSON 无效：" + str(exc))
        return data if isinstance(data, dict) else {}

    def _guard(self, is_post: bool) -> Optional[str]:
        """Validate Host/Origin/Sec-Fetch-Site to block CSRF and DNS rebinding."""
        import ipaddress

        host_header = (self.headers.get("Host") or "").strip()
        srv = self.server
        try:
            bind_host = str(srv.server_address[0])
            port = int(srv.server_address[1])
        except Exception:
            bind_host = ""
            port = 0
        host_only = host_header.split(":")[0].strip("[]").lower()
        loopback_bind = bind_host in ("127.0.0.1", "localhost", "::1")
        if loopback_bind:
            if host_only not in ("127.0.0.1", "localhost", "::1"):
                return "Host 校验失败：仅允许通过 127.0.0.1 / localhost 访问本机操控台"
        elif host_only:
            # Non-loopback bind (e.g. --host 0.0.0.0): allow only localhost or
            # IP literals; reject arbitrary hostnames to block DNS rebinding.
            is_ip = False
            try:
                ipaddress.ip_address(host_only)
                is_ip = True
            except ValueError:
                is_ip = False
            if host_only not in ("127.0.0.1", "localhost", "::1", "0.0.0.0") and not is_ip:
                return "Host 校验失败：拒绝非 IP/本机主机名访问（防 DNS 重绑定）"
        if is_post:
            origin = self.headers.get("Origin")
            if origin is not None:
                origin_l = origin.strip().lower()
                allowed = {
                    f"http://127.0.0.1:{port}",
                    f"http://localhost:{port}",
                    f"http://[::1]:{port}",
                }
                if not loopback_bind and bind_host and bind_host not in ("0.0.0.0", "::"):
                    allowed.add(f"http://{bind_host}:{port}")
                if origin_l not in allowed:
                    return "Origin 校验失败：拒绝跨站请求"
            sfs = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
            if sfs and sfs not in ("same-origin", "none"):
                return "拒绝跨站请求（Sec-Fetch-Site）"
        return None

    # -- GET ---------------------------------------------------------------
    def do_GET(self) -> None:
        blocked = self._guard(is_post=False)
        if blocked:
            self._error(403, blocked)
            return
        try:
            self._handle_get()
        except ValueError as exc:
            self._error(400, str(exc))
        except Exception as exc:
            self._error(500, _sanitize_error_text(exc))

    def _handle_get(self) -> None:
        srv = self.server
        console: RoseConsole = srv.console  # type: ignore[attr-defined]
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        q = urllib.parse.parse_qs(parsed.query)
        if path in ("/", "/index.html"):
            self._send(200, srv.ui_html.encode("utf-8"), "text/html; charset=utf-8")  # type: ignore[attr-defined]
            return
        if path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
            return
        if path == "/api/status":
            self._json(console.status())
            return
        if path == "/api/job":
            self._json({"ok": True, "job": console.jobs.snapshot()})
            return
        if path == "/api/results":
            self._json({"ok": True, "results": console.collect_results()})
            return
        if path == "/api/samples":
            self._json({"ok": True, "samples": console.samples()})
            return
        if path == "/api/reports":
            self._json({"ok": True, "reports": console.list_reports()})
            return
        if path == "/api/uploads":
            self._json({"ok": True, "uploads": console.uploads_info()})
            return
        if path == "/api/preflight":
            refresh = (q.get("refresh") or ["0"])[0] in ("1", "true", "yes")
            self._json({"ok": True, "preflight": console.preflight_info(refresh=refresh)})
            return
        if path == "/api/technical_doc":
            info = console.technical_dashboard_info()
            if not info.get("exists"):
                self._error(404, "未找到技术文档仪表盘")
                return
            p = Path(str(info["path"]))
            self._send(200, p.read_bytes(), "text/html; charset=utf-8")
            return
        if path == "/api/artifact_file":
            rel = (q.get("path") or [""])[0]
            if not rel:
                raise ValueError("缺少 path 参数")
            target: Optional[Path] = None
            for base_dir in (console.artifacts.resolve(), console.outputs_dir.resolve()):
                try:
                    cand = (base_dir / rel).resolve()
                    cand.relative_to(base_dir)
                except ValueError:
                    continue
                if cand.is_file():
                    target = cand
                    break
            if target is None:
                # distinguish path traversal from a missing file
                try:
                    (console.artifacts.resolve() / rel).resolve().relative_to(console.artifacts.resolve())
                except ValueError:
                    raise ValueError("非法路径")
                self._error(404, "文件不存在")
                return
            mime = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            self._send(200, target.read_bytes(), mime)
            return
        if path == "/api/report/download":
            name = (q.get("name") or [""])[0]
            if not name or "/" in name or "\\" in name or not name.lower().endswith(".html"):
                raise ValueError("报告文件名无效")
            target = (console.reports_dir / name).resolve()
            try:
                target.relative_to(console.reports_dir.resolve())
            except ValueError:
                raise ValueError("非法报告路径")
            if not target.is_file():
                self._error(404, "报告不存在：" + name)
                return
            self._send(
                200,
                target.read_bytes(),
                "text/html; charset=utf-8",
                {"Content-Disposition": f'inline; filename="{name}"'},
            )
            return
        self._error(404, "未知接口：" + path)

    # -- POST --------------------------------------------------------------
    def do_POST(self) -> None:
        blocked = self._guard(is_post=True)
        if blocked:
            self._error(403, blocked)
            return
        try:
            self._handle_post()
        except ValueError as exc:
            self._error(400, str(exc))
        except RuntimeError as exc:
            self._error(409 if "已有任务正在运行" in str(exc) else 400, str(exc))
        except Exception as exc:
            self._error(500, _sanitize_error_text(exc))

    def _handle_post(self) -> None:
        srv = self.server
        console: RoseConsole = srv.console  # type: ignore[attr-defined]
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        q = urllib.parse.parse_qs(parsed.query)
        if path == "/api/dataset/import":
            body = self._read_json_body()
            info = console.set_dataset_root(body.get("path", ""))
            self._json({"ok": True, "dataset": info, "dataset_root": console.dataset_root})
            return
        if path == "/api/dataset/upload":
            filename = (q.get("filename") or ["dataset.zip"])[0]
            try:
                declared = int(self.headers.get("Content-Length", "0") or 0)
            except Exception:
                declared = 0
            if declared > MAX_UPLOAD_BYTES:
                raise ValueError(
                    f"上传的 ZIP 超过上限（{MAX_UPLOAD_BYTES // (1024 * 1024)} MB），已拒绝"
                )
            console.uploads_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_")
            zname = _safe_filename(filename, "dataset.zip")
            if not zname.lower().endswith(".zip"):
                zname += ".zip"
            tmp_zip = console.uploads_dir / (stamp + zname)
            total = 0
            try:
                try:
                    remaining = int(self.headers.get("Content-Length", "0") or 0)
                except Exception:
                    remaining = 0
                with tmp_zip.open("wb") as fh:
                    while remaining > 0:
                        chunk = self.rfile.read(min(remaining, 1024 * 1024))
                        if not chunk:
                            break
                        fh.write(chunk)
                        remaining -= len(chunk)
                        total += len(chunk)
                if total <= 0:
                    raise ValueError("上传的 ZIP 内容为空")
                info = console.import_dataset_zip_file(tmp_zip, filename)
            finally:
                try:
                    tmp_zip.unlink()
                except Exception:
                    pass
            self._json({"ok": True, "dataset": info, "dataset_root": console.dataset_root})
            return
        if path == "/api/job/start":
            body = self._read_json_body()
            task = str(body.get("task") or "")
            params = body.get("params") if isinstance(body.get("params"), dict) else {}
            job = console.jobs.start(task, params)
            self._json({"ok": True, "job": job})
            return
        if path == "/api/job/cancel":
            self._read_body()
            self._json({"ok": True, "job": console.jobs.cancel()})
            return
        if path == "/api/upload_image":
            data = self._read_body()
            filename = (q.get("filename") or ["upload.jpg"])[0]
            target = console.save_uploaded_image(data, filename)
            self._json({"ok": True, "image_path": str(target)})
            return
        if path == "/api/predict_image":
            data = self._read_body()
            filename = (q.get("filename") or ["upload.jpg"])[0]
            device = (q.get("device") or [None])[0]
            image_path = console.save_uploaded_image(data, filename)
            pred = console.run_single_prediction(image_path, device=device)
            self._json({"ok": True, "prediction": pred})
            return
        if path == "/api/predict_sample":
            body = self._read_json_body()
            try:
                sid = int(body.get("sample_id"))
            except Exception:
                raise ValueError("sample_id 无效")
            row = console.find_test_row(sid)
            if row is None:
                raise ValueError(f"找不到 sample_id={sid} 的测试集样本")
            img = console.resolve_manifest_image(row.get("rel_image_key", ""))
            if img is None:
                raise ValueError("无法定位样本图片：" + str(row.get("rel_image_key")))
            pred = console.run_single_prediction(img, device=body.get("device"))
            self._json({"ok": True, "prediction": pred})
            return
        if path == "/api/report/generate":
            self._read_body()
            info = console.generate_report()
            self._json({"ok": True, "report": info})
            return
        if path == "/api/uploads/clean":
            self._read_body()
            report = console.clean_uploads()
            self._json({"ok": True, "cleanup": report, "uploads": console.uploads_info()})
            return
        self._error(404, "未知接口：" + path)


class ConsoleHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr: Tuple[str, int], console: RoseConsole, ui_html: str):
        self.console = console
        self.jobs = console.jobs
        self.ui_html = ui_html
        super().__init__(addr, ConsoleHTTPHandler)


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    artifacts: Optional[Any] = None,
    dataset_root: Optional[Any] = None,
    reports_dir: Optional[Any] = None,
    uploads_dir: Optional[Any] = None,
    outputs_dir: Optional[Any] = None,
    state_file: Optional[Any] = None,
) -> ConsoleHTTPServer:
    from .console_ui import build_html

    console = RoseConsole(
        artifacts=artifacts,
        dataset_root=dataset_root,
        reports_dir=reports_dir,
        uploads_dir=uploads_dir,
        outputs_dir=outputs_dir,
        state_file=state_file,
    )
    return ConsoleHTTPServer((host, int(port)), console, build_html())


def console_main(
    host: str = "127.0.0.1",
    port: int = 8765,
    artifacts: Optional[Any] = None,
    dataset_root: Optional[Any] = None,
    open_browser: bool = True,
    skip_preflight: bool = False,
) -> int:
    from .preflight import format_report, run_preflight, skip_requested

    if not skip_preflight and not skip_requested():
        # 启动门槛用 browse 档（只硬性要求 Python 版本），缺 torch 等重依赖时
        # 操控台仍可启动浏览历史结果/生成报告；识别与训练入口在页面上被禁用并
        # 给出安装命令（业务子命令 CLI 仍以 runtime 档硬门禁）。
        report = run_preflight("browse")
        if not report.get("ok"):
            print(format_report(report), flush=True)
            print(
                "[rose-console] 已阻止启动：基础运行环境缺失。"
                "请先按上面的安装命令补齐后重试；确认环境无误时可加 --skip-preflight 或设置 ROSE_SKIP_PREFLIGHT=1。",
                flush=True,
            )
            return 3
        miss_opt = report.get("missing_optional") or []
        print(
            "[rose-console] 基础环境预检通过（browse 档）"
            + (f"；建议补齐 {len(miss_opt)} 项（识别/训练等完整功能需要，见页面“7.1 运行环境预检”）" if miss_opt else "；识别/训练功能可用"),
            flush=True,
        )
        runtime_report = run_preflight("runtime")
        if not runtime_report.get("ok"):
            print(
                "[rose-console] ⚠ 完整功能（单图识别/训练）不可用：缺少 "
                + "、".join(runtime_report.get("missing_required") or [])
                + "；页面会禁用相关入口并显示安装命令（README §3）。",
                flush=True,
            )

    server = create_server(host=host, port=port, artifacts=artifacts, dataset_root=dataset_root)
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}/"
    if str(host).strip().lower() not in ("127.0.0.1", "localhost", "::1"):
        print(
            "[rose-console] ⚠ 警告：当前绑定非回环地址 " + str(host) + "，同网段的任何设备都能在浏览器中访问本操控台；"
            "本服务无登录鉴权，仅适合受信任局域网或本机使用。日常使用请改回 --host 127.0.0.1。",
            flush=True,
        )
    print("[rose-console] 可视化操控台已启动：" + url, flush=True)
    print("[rose-console] 数据集：" + (server.console.dataset_root or "（未导入，请在页面导入）"), flush=True)
    print("[rose-console] 结果与报告目录：" + str(server.console.artifacts), flush=True)
    if open_browser:
        print("[rose-console] 浏览器将自动打开；若未打开请手动复制上面的网址。按 Ctrl+C 停止服务。", flush=True)
    else:
        print("[rose-console] 已关闭自动打开浏览器（--no-browser）；请手动打开上面的网址。按 Ctrl+C 停止服务。", flush=True)
    if open_browser:
        def _open() -> None:
            time.sleep(0.6)
            try:
                webbrowser.open(url)
            except Exception:
                pass

        threading.Thread(target=_open, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[rose-console] 收到停止信号，正在关闭…", flush=True)
    finally:
        try:
            server.server_close()
        except Exception:
            pass
    return 0
