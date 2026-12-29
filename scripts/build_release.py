#!/usr/bin/env python3
"""构建并验证当前平台的 Release 版 ``rose_engine``，并生成 Release 清单。

用法（在仓库根目录）::

    python -B scripts/build_release.py
    python -B scripts/build_release.py --skip-compile
    python -B scripts/build_release.py --skip-compile --skip-acceptance

默认行为：
1. Windows：调用 ``pwsh -NoProfile -File scripts/build.ps1 -Out artifacts/release/bin/win/rose_engine.exe``；
   Linux/WSL：调用 ``bash scripts/build.sh artifacts/release/bin/linux/rose_engine``。
   只写 ``<artifacts>/release/bin/...``，绝不触碰 dist 引擎。
2. 用 Release 引擎运行 ``version``、``test-ds``、``test-ae --e-dist 2.0 --trace``、
   ``test-ae --e-dist 1.5``，把引擎原始 stdout 分别写入
   ``<artifacts>/release/acceptance/*.json``，并把命令、exit code、stdout/stderr 写入日志。
3. 设置 ``ROSE_ENGINE`` 指向 Release 引擎，运行 ``scripts/acceptance_check.py``
   （``--out-dir <artifacts>/release/acceptance``）与 ``python -B -m rose_detect predict-one``。
4. 写入 ``<artifacts>/release/RELEASE_MANIFEST.json``（schema ``rose_detect.release_manifest.v1``）
   并向 stdout 打印 JSON 摘要。
"""
from __future__ import annotations

import argparse
import csv
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

SCHEMA = "rose_detect.release_manifest.v1"
ORIGINAL_DIR_NAME = "Original_Rose_leaf_Disease_Dataset"


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:
            pass


def _now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _now_text() -> str:
    return datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_text_lf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text.replace("\r\n", "\n"))
        if not text.endswith("\n"):
            fh.write("\n")


def _write_json_lf(path: Path, obj: Any) -> None:
    _write_text_lf(path, json.dumps(obj, ensure_ascii=False, indent=2))


def _read_json(path: Path) -> Optional[Any]:
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            return json.load(fh)
    except Exception:
        return None


def _display_cmd(cmd: Sequence[Any]) -> str:
    """Quote only arguments containing whitespace (readable, copy-pasteable)."""
    parts: List[str] = []
    for item in cmd:
        text = str(item)
        if any(ch.isspace() for ch in text):
            parts.append('"' + text.replace('"', '\\"') + '"')
        else:
            parts.append(text)
    return " ".join(parts)


def _rel(path: Optional[Path], repo_root: Path) -> Optional[str]:
    if path is None:
        return None
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except Exception:
        return str(path)


def _decode(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


class CommandLogger:
    """Collects commands run this session and writes one log file per group."""

    def __init__(self, repo_root: Path):
        self.repo_root = repo_root
        self._sections: Dict[Path, List[str]] = {}
        self.records: List[Dict[str, Any]] = []

    def _append_section(self, log_path: Path, lines: List[str]) -> None:
        self._sections.setdefault(log_path, []).extend(lines)

    def run(
        self,
        cmd: Sequence[Any],
        log_path: Path,
        step: str,
        platform_key: str,
        cwd: Path,
        out_file: Optional[Path] = None,
        env_extra: Optional[Dict[str, str]] = None,
        mirror_logs: Sequence[Path] = (),
    ) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        overrides: List[str] = []
        if env_extra:
            for key, value in env_extra.items():
                env[key] = str(value)
                overrides.append(f"{key}={value}")
        started = _now_text()
        proc = subprocess.run(
            [str(c) for c in cmd],
            cwd=str(cwd),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        ended = _now_text()
        stdout = _decode(proc.stdout)
        stderr = _decode(proc.stderr)
        if out_file is not None:
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.write_bytes(proc.stdout)
        lines = [
            f"COMMAND={_display_cmd(cmd)}",
            f"CWD={cwd}",
            f"ENV_OVERRIDES={'; '.join(overrides) if overrides else '(none)'}",
            f"TIMESTAMP_START={started}",
            f"TIMESTAMP_END={ended}",
            f"EXIT_CODE={proc.returncode}",
            f"STDOUT_BYTES={len(proc.stdout)}",
            f"STDERR_BYTES={len(proc.stderr)}",
        ]
        if out_file is not None:
            lines.append(f"STDOUT_FILE={out_file}")
        lines.extend(
            [
                "----- STDOUT -----",
                stdout,
                "----- STDERR -----",
                stderr,
                "----- END -----",
                "",
            ]
        )
        for target in [log_path, *mirror_logs]:
            self._append_section(target, lines)
        record = {
            "step": step,
            "platform": platform_key,
            "command": _display_cmd(cmd),
            "argv": [str(c) for c in cmd],
            "exit_code": proc.returncode,
            "log": _rel(log_path, self.repo_root),
            "stdout_file": _rel(out_file, self.repo_root) if out_file is not None else None,
            "stdout_bytes": len(proc.stdout),
            "stderr_bytes": len(proc.stderr),
            "timestamp_start": started,
            "timestamp_end": ended,
        }
        self.records.append(record)
        self.flush()
        return proc

    def flush(self) -> None:
        for log_path, lines in self._sections.items():
            _write_text_lf(log_path, "\n".join(lines))


def _resolve_dataset_root(repo_root: Path, artifacts: Path, explicit: Optional[str]) -> Path:
    candidates: List[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    home = Path.home()
    candidates.extend(
        [
            home / "Desktop" / "选题3-数据集" / "ros",
            home / "OneDrive" / "Desktop" / "选题3-数据集" / "ros",
            home / "OneDrive" / "Desktop" / "选题3-数据集",
            home / "Desktop" / "选题3-数据集",
        ]
    )
    accounting = _read_json(artifacts / "work_data" / "accounting.json")
    if isinstance(accounting, dict):
        for key in ("dataset_root", "original_root"):
            value = accounting.get(key)
            if value:
                candidates.append(Path(str(value)))
    seen = set()
    for cand in candidates:
        key = str(cand)
        if key in seen:
            continue
        seen.add(key)
        try:
            if (cand / ORIGINAL_DIR_NAME).is_dir():
                return cand.resolve()
        except OSError:
            continue
    raise FileNotFoundError(
        "找不到包含 Original_Rose_leaf_Disease_Dataset 的数据集根目录；"
        "请用 --dataset-root 指定（例如包含 ros 的上级目录）。"
    )


def _first_test_row(manifest_path: Path) -> Dict[str, str]:
    with open(manifest_path, "r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    test_rows = [r for r in rows if str(r.get("split", "")).strip() == "TEST"]
    if not test_rows:
        raise RuntimeError(f"manifest 中没有 TEST 行：{manifest_path}")
    test_rows.sort(key=lambda r: int(r["sample_id"]))
    return test_rows[0]


def _summarize_test_ae(doc: Dict[str, Any]) -> Dict[str, Any]:
    variant = (doc.get("variants") or {}).get("e_dist_1.5") or {}
    k3 = doc.get("k3") or {}
    k1 = doc.get("k1") or {}
    v_k3 = variant.get("k3") or {}

    def _item(block: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "pred_label": block.get("pred_label"),
            "pred_zh": block.get("pred_zh"),
            "tie_break_level": block.get("tie_break_level"),
        }

    return {
        "e_dist": doc.get("e_dist"),
        "k3": _item(k3),
        "k1": _item(k1),
        "variant_e_dist_1.5": {"k3": _item(v_k3)},
    }


def _validate_test_ds(doc: Dict[str, Any]) -> bool:
    summary = doc.get("summary") or {}
    return (
        doc.get("ok") is True
        and int(summary.get("total", 0)) >= 30
        and int(summary.get("failed", 1)) == 0
        and int(summary.get("passed", -1)) == int(summary.get("total", -2))
    )


def _validate_test_ae(doc: Dict[str, Any], expected_e_dist: float) -> bool:
    k3 = doc.get("k3") or {}
    k1 = doc.get("k1") or {}
    variant = (doc.get("variants") or {}).get("e_dist_1.5") or {}
    v_k3 = variant.get("k3") or {}
    return (
        doc.get("ok") is True
        and abs(float(doc.get("e_dist", -1.0)) - expected_e_dist) <= 1e-12
        and k3.get("pred_label") == 1
        and k3.get("pred_zh") == "霜霉病"
        and k1.get("pred_label") == 3
        and k1.get("pred_zh") == "健康叶"
        and v_k3.get("pred_label") == 1
        and v_k3.get("pred_zh") == "霜霉病"
        and v_k3.get("tie_break_level") == 3
    )


def _parse_linux_check_commands(log_path: Path, repo_root: Path) -> List[Dict[str, Any]]:
    """Recover COMMAND/EXIT_CODE pairs from a run_logged-style Linux checks log."""
    if not log_path.is_file():
        return []
    records: List[Dict[str, Any]] = []
    current_cmd: Optional[str] = None
    for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("COMMAND="):
            current_cmd = line[len("COMMAND=") :]
        elif line.startswith("EXIT_CODE=") and current_cmd is not None:
            try:
                code = int(line[len("EXIT_CODE=") :])
            except ValueError:
                code = None
            records.append(
                {
                    "step": "linux_engine_check",
                    "platform": "linux",
                    "command": current_cmd,
                    "exit_code": code,
                    "log": _rel(log_path, repo_root),
                    "source_note": "由 WSL 中执行的 Linux Release 引擎检查写入（真实输出见日志与 acceptance/linux_*.json）",
                }
            )
            current_cmd = None
    return records


def _build_engine_evidence(
    acc_dir: Path, platform_key: str, repo_root: Path
) -> Optional[Dict[str, Any]]:
    if platform_key == "win":
        names = {
            "version": "c11_version.json",
            "test_ds": "c11_test_ds.json",
            "test_ae": "c11_test_ae.json",
            "test_ae_edist1_5": "c11_test_ae_edist1_5.json",
        }
    else:
        names = {
            "version": "linux_version.json",
            "test_ds": "linux_test_ds.json",
            "test_ae": "linux_test_ae.json",
            "test_ae_edist1_5": "linux_test_ae_edist1_5.json",
        }
    version_doc = _read_json(acc_dir / names["version"])
    ds_doc = _read_json(acc_dir / names["test_ds"])
    ae_doc = _read_json(acc_dir / names["test_ae"])
    ae15_doc = _read_json(acc_dir / names["test_ae_edist1_5"])
    if not isinstance(version_doc, dict) or not isinstance(ds_doc, dict) or not isinstance(ae_doc, dict):
        return None
    out: Dict[str, Any] = {
        "version": version_doc.get("version"),
        "protocol": version_doc.get("protocol"),
        "test_ds_summary": ds_doc.get("summary"),
        "test_ae": _summarize_test_ae(ae_doc),
        "evidence": {
            "version_json": _rel(acc_dir / names["version"], repo_root),
            "test_ds_json": _rel(acc_dir / names["test_ds"], repo_root),
            "test_ae_json": _rel(acc_dir / names["test_ae"], repo_root),
            "test_ae_edist1_5_json": _rel(acc_dir / names["test_ae_edist1_5"], repo_root)
            if ae15_doc is not None
            else None,
        },
    }
    if isinstance(ae15_doc, dict):
        out["test_ae_edist1_5"] = {
            "e_dist": ae15_doc.get("e_dist"),
            "k3": {
                "pred_label": (ae15_doc.get("k3") or {}).get("pred_label"),
                "pred_zh": (ae15_doc.get("k3") or {}).get("pred_zh"),
                "tie_break_level": (ae15_doc.get("k3") or {}).get("tie_break_level"),
            },
        }
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    _configure_stdio()
    ap = argparse.ArgumentParser(
        description="构建并验证当前平台的 Release 版 rose_engine，生成 RELEASE_MANIFEST.json"
    )
    ap.add_argument("--repo-root", default=".", help="源码仓库根目录（默认当前目录）")
    ap.add_argument("--artifacts", default="artifacts", help="artifacts 目录（相对 repo-root 或绝对路径）")
    ap.add_argument("--skip-compile", action="store_true", help="复用已有 Release 引擎，不重新编译")
    ap.add_argument("--skip-acceptance", action="store_true", help="跳过 11 项自动验收矩阵")
    ap.add_argument("--skip-predict-one", action="store_true", help="跳过单图预测验证")
    ap.add_argument("--dataset-root", default=None, help="包含 Original_Rose_leaf_Disease_Dataset 的根目录")
    args = ap.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    artifacts = Path(args.artifacts)
    if not artifacts.is_absolute():
        artifacts = (repo_root / artifacts).resolve()
    release_dir = artifacts / "release"
    acc_dir = release_dir / "acceptance"
    pred_dir = release_dir / "predict_one"
    acc_dir.mkdir(parents=True, exist_ok=True)
    pred_dir.mkdir(parents=True, exist_ok=True)

    platform_key = "win" if os.name == "nt" else "linux"
    platform_label = "Windows" if platform_key == "win" else "Linux/WSL"
    if platform_key == "win":
        engine_path = release_dir / "bin" / "win" / "rose_engine.exe"
    else:
        engine_path = release_dir / "bin" / "linux" / "rose_engine"

    logger = CommandLogger(repo_root)
    failures: List[str] = []
    summary: Dict[str, Any] = {
        "schema": SCHEMA,
        "platform": platform_key,
        "repo_root": str(repo_root),
        "engine": str(engine_path),
        "compiled": False,
        "engine_checks": {},
        "release_acceptance": None,
        "predict_one": None,
        "manifest": None,
        "failures": failures,
    }

    # ------------------------------------------------------------------ 1. compile
    if not args.skip_compile:
        try:
            out_rel = engine_path.resolve().relative_to(repo_root).as_posix()
        except ValueError:
            out_rel = str(engine_path)
        if platform_key == "win":
            shell = shutil.which("pwsh") or shutil.which("powershell")
            if not shell:
                failures.append("未找到 pwsh/powershell，无法调用 scripts/build.ps1")
                cmd: List[str] = []
            else:
                cmd = [shell, "-NoProfile", "-File", str(repo_root / "scripts" / "build.ps1"), "-Out", out_rel]
        else:
            cmd = ["bash", str(repo_root / "scripts" / "build.sh"), str(engine_path)]
        if cmd:
            proc = logger.run(
                cmd,
                artifacts / "logs" / "release_build.log",
                step="compile",
                platform_key=platform_key,
                cwd=repo_root,
                mirror_logs=[release_dir / "logs" / f"build_{platform_key}.log"],
            )
            summary["compiled"] = proc.returncode == 0
            if proc.returncode != 0:
                failures.append(f"编译失败，exit code {proc.returncode}")
    if not engine_path.is_file():
        failures.append(f"Release 引擎不存在：{engine_path}")
        logger.flush()
        summary["failures"] = failures
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 1

    # ------------------------------------------------------------------ 2. engine checks
    check_log = (
        artifacts / "logs" / "release_engine_checks.log"
        if platform_key == "win"
        else release_dir / "logs" / "linux_checks.log"
    )
    if platform_key == "win":
        names = {
            "version": "c11_version.json",
            "test_ds": "c11_test_ds.json",
            "test_ae": "c11_test_ae.json",
            "test_ae_edist1_5": "c11_test_ae_edist1_5.json",
        }
    else:
        names = {
            "version": "linux_version.json",
            "test_ds": "linux_test_ds.json",
            "test_ae": "linux_test_ae.json",
            "test_ae_edist1_5": "linux_test_ae_edist1_5.json",
        }
    check_specs = [
        ("version", ["version"], names["version"]),
        ("test_ds", ["test-ds"], names["test_ds"]),
        ("test_ae", ["test-ae", "--e-dist", "2.0", "--trace"], names["test_ae"]),
        ("test_ae_edist1_5", ["test-ae", "--e-dist", "1.5"], names["test_ae_edist1_5"]),
    ]
    check_results: Dict[str, Any] = {}
    for step, engine_args, out_name in check_specs:
        out_file = acc_dir / out_name
        proc = logger.run(
            [str(engine_path), *engine_args],
            check_log,
            step=f"engine_{step}",
            platform_key=platform_key,
            cwd=repo_root,
            out_file=out_file,
        )
        doc = _read_json(out_file)
        ok = proc.returncode == 0 and isinstance(doc, dict)
        if step == "version":
            ok = ok and doc.get("ok") is True and bool(doc.get("version"))
        elif step == "test_ds":
            ok = ok and _validate_test_ds(doc)
        elif step == "test_ae":
            ok = ok and _validate_test_ae(doc, 2.0)
        elif step == "test_ae_edist1_5":
            ok = ok and _validate_test_ae(doc, 1.5)
        check_results[step] = {
            "passed": bool(ok),
            "exit_code": proc.returncode,
            "stdout_file": _rel(out_file, repo_root),
        }
        if not ok:
            failures.append(f"引擎检查失败：{step}（exit={proc.returncode}）")
    summary["engine_checks"] = check_results

    # ------------------------------------------------------------------ 3. acceptance
    dataset_root: Optional[Path] = None
    acceptance_report_path = acc_dir / "acceptance_report.json"
    if not args.skip_acceptance or not args.skip_predict_one:
        try:
            dataset_root = _resolve_dataset_root(repo_root, artifacts, args.dataset_root)
        except Exception as exc:
            failures.append(f"数据集根目录解析失败：{exc}")
            dataset_root = None
    if not args.skip_acceptance and dataset_root is not None:
        rel_artifacts = _rel(artifacts, repo_root) or str(artifacts)
        rel_out = _rel(acc_dir, repo_root) or str(acc_dir)
        proc = logger.run(
            [
                sys.executable,
                "-B",
                "scripts/acceptance_check.py",
                "--dataset-root",
                str(dataset_root),
                "--artifacts",
                rel_artifacts,
                "--out-dir",
                rel_out,
            ],
            artifacts / "logs" / "release_acceptance.log",
            step="acceptance_check",
            platform_key=platform_key,
            cwd=repo_root,
            env_extra={"ROSE_ENGINE": str(engine_path)},
        )
        if proc.returncode != 0:
            failures.append(f"acceptance_check 失败，exit code {proc.returncode}")
    report = _read_json(acceptance_report_path)
    if isinstance(report, dict):
        summary["release_acceptance"] = {
            "passed": report.get("passed"),
            "passed_count": report.get("passed_count"),
            "total": report.get("total"),
            "failed_count": report.get("failed_count"),
            "timestamp": report.get("timestamp"),
            "report_path": _rel(acceptance_report_path, repo_root),
            "executed_this_run": not args.skip_acceptance,
        }
        if report.get("passed") is not True or int(report.get("failed_count", 1)) != 0:
            failures.append("acceptance_report.json 不是全部通过")

    # ------------------------------------------------------------------ 4. predict-one
    predict_doc: Optional[Dict[str, Any]] = None
    if not args.skip_predict_one and dataset_root is not None:
        manifest_path = artifacts / "work_data" / "split_manifest.csv"
        try:
            row = _first_test_row(manifest_path)
            image_path = dataset_root / row["rel_image_key"]
            if not image_path.is_file():
                raise FileNotFoundError(f"测试集图片不存在：{image_path}")
            pred_json = pred_dir / "pred_one.json"
            trace_json = pred_dir / "trace_one.json"
            fig_png = pred_dir / "fig3_single_prediction.png"
            cmd = [
                sys.executable,
                "-B",
                "-m",
                "rose_detect",
                "predict-one",
                "--image",
                str(image_path),
                "--encoder-ckpt",
                "artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt",
                "--train-bank",
                "artifacts/features/deep_trained/features_deep_trained256.bin",
                "--scaler",
                "artifacts/validate/scaler.bin",
                "--k",
                "1",
                "--beta",
                "0.0",
                "--retrieval-mode",
                "balltree",
                "--leaf-size",
                "16",
                "--compare-modes",
                "--device",
                "auto",
                "--trace-out",
                _rel(trace_json, repo_root) or str(trace_json),
                "--out-json",
                _rel(pred_json, repo_root) or str(pred_json),
                "--figure-out",
                _rel(fig_png, repo_root) or str(fig_png),
            ]
            proc = logger.run(
                cmd,
                artifacts / "logs" / "release_predict_one.log",
                step="predict_one",
                platform_key=platform_key,
                cwd=repo_root,
                env_extra={"ROSE_ENGINE": str(engine_path)},
            )
            predict_doc = _read_json(pred_json)
            if proc.returncode != 0 or not isinstance(predict_doc, dict):
                failures.append(f"predict-one 失败，exit code {proc.returncode}")
            else:
                pred = predict_doc.get("prediction") or {}
                compare = pred.get("compare_modes") or {}
                equivalence = compare.get("equivalence")
                if not equivalence and isinstance(compare, dict) and "equivalent" in compare:
                    equivalence = (
                        f"{'PASS' if compare.get('equivalent') else 'FAIL'} "
                        f"({compare.get('differences')} diffs)"
                    )
                top1 = (pred.get("neighbors") or [{}])[0]
                summary["predict_one"] = {
                    "pred_label": pred.get("pred_label"),
                    "pred_zh": pred.get("pred_zh"),
                    "compare_modes_equivalence": equivalence,
                    "top1_sample_id": top1.get("sample_id"),
                    "top1_dist": top1.get("dist"),
                    "out_json": _rel(pred_json, repo_root),
                    "trace_json": _rel(trace_json, repo_root),
                    "figure": _rel(fig_png, repo_root),
                    "image": str(image_path),
                    "compare_modes_equivalent": compare.get("equivalent"),
                    "compare_modes_differences": compare.get("differences"),
                    "executed_this_run": True,
                }
                if pred.get("pred_label") != 0 or pred.get("pred_zh") != "黑斑病":
                    failures.append(
                        f"predict-one 预测不是 0 黑斑病：{pred.get('pred_label')} {pred.get('pred_zh')}"
                    )
                if compare.get("equivalent") is not True or compare.get("differences") != 0:
                    failures.append(
                        f"predict-one compare_modes 非等价：equivalent={compare.get('equivalent')} "
                        f"differences={compare.get('differences')}"
                    )
                if not fig_png.is_file() or fig_png.stat().st_size <= 0:
                    failures.append(f"predict-one 图片未生成：{fig_png}")
                if not (pred_dir / "trace_one.json").is_file():
                    failures.append(f"predict-one trace 未生成：{pred_dir / 'trace_one.json'}")
        except Exception as exc:
            failures.append(f"predict-one 执行异常：{type(exc).__name__}: {exc}")

    # ------------------------------------------------------------------ 5. manifest
    logger.flush()
    engines: Dict[str, Any] = {}
    for key in ("win", "linux"):
        if key == "win":
            bin_path = release_dir / "bin" / "win" / "rose_engine.exe"
        else:
            bin_path = release_dir / "bin" / "linux" / "rose_engine"
        evidence = _build_engine_evidence(acc_dir, key, repo_root) if bin_path.is_file() else None
        if not bin_path.is_file():
            continue
        entry: Dict[str, Any] = {
            "path": _rel(bin_path, repo_root),
            "absolute_path": str(bin_path),
            "bytes": bin_path.stat().st_size,
            "sha256": _sha256_file(bin_path),
            "version": (evidence or {}).get("version"),
            "protocol": (evidence or {}).get("protocol"),
            "test_ds_summary": (evidence or {}).get("test_ds_summary"),
            "test_ae": (evidence or {}).get("test_ae"),
            "evidence": (evidence or {}).get("evidence"),
        }
        if evidence and "test_ae_edist1_5" in evidence:
            entry["test_ae_edist1_5"] = evidence["test_ae_edist1_5"]
        if evidence is None:
            entry["evidence_note"] = "缺少该平台的原始 JSON 输出（请在该平台运行本脚本或检查 acceptance 目录）"
        engines[key] = entry

    commands: List[Dict[str, Any]] = list(logger.records)
    if platform_key != "linux":
        commands.extend(_parse_linux_check_commands(release_dir / "logs" / "linux_checks.log", repo_root))

    manifest_path = release_dir / "RELEASE_MANIFEST.json"
    manifest: Dict[str, Any] = {
        "schema": SCHEMA,
        "generator": "scripts/build_release.py",
        "built_at": _now_iso(),
        "repo_root": str(repo_root),
        "platform": platform_key,
        "dataset_root": str(dataset_root) if dataset_root is not None else None,
        "engines": engines,
        "release_acceptance": summary["release_acceptance"],
        "predict_one": summary["predict_one"],
        "commands": commands,
        "failures": failures,
    }
    _write_json_lf(manifest_path, manifest)
    summary["manifest"] = _rel(manifest_path, repo_root)
    summary["failures"] = failures

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
