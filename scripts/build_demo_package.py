#!/usr/bin/env python3
"""Build a zero-dependency Windows demo package for the C11 engine.

This mirrors the turnkey demo package of the comparison repository
(MSZ047/datastructure rose_demo_win64.zip): one zip that runs on a clean
Windows machine without Python, without CMake/MinGW and without the original
13 GB dataset.

Contents:
  rose_engine.exe                          compiled Windows engine
  artifacts/features_deep_trained256.bin   trained 256-d feature bank (9321 rows)
  artifacts/validate/scaler.bin            train-only scaler
  queries/q_<sample_id>.bin                ROSEQRY1 raw 256-d vectors (TEST samples)
  queries/queries_index.csv                manual reference: sample_id/label/file
  01_test_ds.bat .. 06_graph_analyze.bat   double-clickable demo scripts
  使用说明_看这里.txt / VERSION_INFO.txt / SHA256SUMS.txt

Usage:
  python scripts/build_demo_package.py
  python scripts/build_demo_package.py --out artifacts/release/packages/rose-demo-win64-1.2.0.zip
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from rose_detect.constants import EN_NAMES, ZH_NAMES  # noqa: E402

BANK_MAGIC = b"ROSEFEAT"
BANK_HEADER_BYTES = 64
QUERY_HEADER_BYTES = 16
SPLIT_TEST = 2
DEMO_QUERY_COUNT = 3


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_version(repo: Path) -> str:
    text = (repo / "rose_detect" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    return m.group(1) if m else "0.0.0"


def parse_bank(path: Path) -> Dict[str, Any]:
    raw = path.read_bytes()
    if len(raw) < BANK_HEADER_BYTES or raw[:8] != BANK_MAGIC:
        raise ValueError(f"not a ROSE bank file: {path}")
    version, track_id, n, d, dtype, _reserved = struct.unpack("<6I", raw[8:32])
    if dtype != 1 or n == 0 or d == 0:
        raise ValueError(f"unsupported bank header: n={n} d={d} dtype={dtype}")
    off_ids = BANK_HEADER_BYTES
    off_feat = off_ids + n * 4
    off_lab = off_feat + n * d * 4
    off_split = off_lab + n
    expected = off_split + n
    if len(raw) != expected:
        raise ValueError(f"bank size mismatch: got {len(raw)}, expected {expected}")
    ids = struct.unpack_from(f"<{n}I", raw, off_ids)
    labels = struct.unpack_from(f"<{n}b", raw, off_lab)
    splits = struct.unpack_from(f"<{n}B", raw, off_split)
    return {
        "raw": raw,
        "version": version,
        "track_id": track_id,
        "n": n,
        "d": d,
        "ids": ids,
        "labels": labels,
        "splits": splits,
        "off_feat": off_feat,
    }


def query_bin_bytes(bank: Dict[str, Any], row: int) -> bytes:
    d = int(bank["d"])
    start = int(bank["off_feat"]) + row * d * 4
    vec = bank["raw"][start : start + d * 4]
    return b"ROSEQRY1" + struct.pack("<II", d, 1) + vec


def pick_test_rows(bank: Dict[str, Any], count: int = DEMO_QUERY_COUNT) -> List[int]:
    picked: List[int] = []
    for i, split in enumerate(bank["splits"]):
        if int(split) == SPLIT_TEST and 0 <= int(bank["labels"][i]) < len(EN_NAMES):
            picked.append(i)
            if len(picked) >= count:
                break
    if not picked:
        raise ValueError("bank has no TEST rows to build demo queries from")
    return picked


def _bat(lines: List[str]) -> bytes:
    body = ["@echo off", "chcp 65001 >nul"] + lines + ["echo.", "echo EXIT_CODE=%ERRORLEVEL%", "pause"]
    return ("\r\n".join(body) + "\r\n").encode("utf-8")


def build_bats(query_rel: str) -> Dict[str, bytes]:
    bank = r'%~dp0artifacts\features_deep_trained256.bin'
    scaler = r'%~dp0artifacts\validate\scaler.bin'
    return {
        "01_test_ds.bat": _bat([f'"%~dp0rose_engine.exe" test-ds']),
        "02_test_ae.bat": _bat([
            f'"%~dp0rose_engine.exe" test-ae --e-dist 2.0 --trace',
            f'"%~dp0rose_engine.exe" test-ae --e-dist 1.5',
        ]),
        "03_predict_batch.bat": _bat([
            f'"%~dp0rose_engine.exe" predict-batch --bank "{bank}" --split test --k 1 --beta 0.0 --mode balltree --scaler "{scaler}" --out-pred "%~dp0out_pred.csv" --out-cm "%~dp0out_cm.csv" --filter-pair 4,3',
        ]),
        "04_predict_one.bat": _bat([
            f'"%~dp0rose_engine.exe" predict-one --train-bank "{bank}" --scaler "{scaler}" --query-bin "%~dp0{query_rel}" --k 1 --beta 0.0 --mode balltree --compare-modes',
        ]),
        "05_verify_equiv.bat": _bat([
            f'"%~dp0rose_engine.exe" verify-equiv --bank "{bank}" --k 1 --beta 0.0 --modes linear,balltree,fullsort --split test --scaler "{scaler}"',
        ]),
        "06_graph_analyze.bat": _bat([
            f'"%~dp0rose_engine.exe" predict-batch --bank "{bank}" --split test --k 1 --beta 0.0 --mode balltree --scaler "{scaler}" --out-pred "%~dp0out_pred.csv" --out-cm "%~dp0out_cm.csv"',
            f'"%~dp0rose_engine.exe" graph-analyze --cm-csv "%~dp0out_cm.csv" --out "%~dp0out_graph.json"',
        ]),
        "07_cm_from_csv.bat": _bat([
            f'"%~dp0rose_engine.exe" predict-batch --bank "{bank}" --split test --k 1 --beta 0.0 --mode balltree --scaler "{scaler}" --out-pred "%~dp0out_pred.csv" --out-cm "%~dp0out_cm.csv"',
            f'"%~dp0rose_engine.exe" cm-from-csv --pred-csv "%~dp0out_pred.csv" --cm-out "%~dp0out_cm_from_csv.csv" --mis-out "%~dp0out_mis.csv" --filter-pair 4,3',
        ]),
    }


def _readme_text(version: str, rows: List[int], bank: Dict[str, Any]) -> str:
    q_lines = []
    for row in rows:
        sid = int(bank["ids"][row])
        lab = int(bank["labels"][row])
        q_lines.append(f"  queries/q_{sid:05d}.bin   真实 TEST 样本 sample_id={sid}（{ZH_NAMES[lab]} / {EN_NAMES[lab]}）")
    return "\r\n".join([
        "《Windows 免编译演示包 · 使用说明》",
        "=====================================================",
        "",
        "【这是什么】",
        f"这是玫瑰花叶病虫害检测系统 v{version} 的 C11 引擎 rose_engine.exe + 训练好的 256 维特征库 + 3 个 TEST 查询向量。",
        "不需要 Python、不需要 CMake/MinGW、不需要下载 13GB 原图。",
        "",
        "【第 1 步：先完整解压】",
        "下载 rose-demo-win64-*.zip 后右键 -> 全部解压缩，再进入解压目录双击 01~06 的 bat 文件。",
        "不要双击 zip 预览窗口里的 bat（会找不到特征文件）。",
        "",
        "【第 2 步：SmartScreen 提示】",
        "首次运行自编译 exe 若弹蓝色提示，点【更多信息】->【仍要运行】即可。",
        "",
        "【第 3 步：01~06 脚本说明（预期结果）】",
        "01_test_ds.bat         数据结构自测：test-ds 34/34 通过，EXIT_CODE=0",
        "02_test_ae.bat         A-E 手算样例：E=2.0 与 --e-dist 1.5 两段 JSON，K=3 均预测 1 霜霉病",
        "03_predict_batch.bat   全量 TEST 批量预测：输出 out_pred.csv / out_cm.csv（含 (4,3) 筛选对）",
        "04_predict_one.bat     单查询向量预测 + 三模式等价核验（compare-modes），输出 pred_label 与 neighbors",
        "05_verify_equiv.bat    linear/balltree/fullsort 三模式全测试集等价门禁：equivalent=true",
        "06_graph_analyze.bat   由混淆矩阵构建 ConfusionGraph 并输出 out_graph.json",
        "07_cm_from_csv.bat     由逐图预测 CSV 重建混淆矩阵（cm-from-csv）：out_cm_from_csv.csv / out_mis.csv，筛对 (4,3) 命中 sample 2423",
        "",
        "【查询向量说明】",
        *q_lines,
        "  queries_index.csv 仅供人工核对；q_*.bin 内只有 float 数值，不含标签与路径。",
        "",
        "【手动命令示例】",
        r'rose_engine.exe predict-one --train-bank artifacts\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --query-bin queries\q_00022.bin --k 1 --beta 0.0 --mode balltree --compare-modes',
        "",
        "【校验】",
        "解压后执行 sha256sum -c SHA256SUMS.txt（Git Bash）或 PowerShell Get-FileHash 核对。",
        "",
    ])


def _version_info(version: str, engine_path: Path, bank_path: Path, bank: Dict[str, Any]) -> str:
    return "\r\n".join([
        f"package: rose-demo-win64 v{version}",
        f"built_at: {datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"engine: {engine_path.name} sha256={_sha256(engine_path.read_bytes())}",
        f"feature_bank: {bank_path.name} sha256={_sha256(bank_path.read_bytes())} rows={bank['n']} dim={bank['d']}",
        "dependencies: Windows 10/11 x64 only (PE32+), no Python, no third-party DLLs",
        "",
    ])


def build_demo_package(
    repo_root: Path = REPO_ROOT,
    out_path: Path | None = None,
    engine_path: Path | None = None,
    bank_path: Path | None = None,
    scaler_path: Path | None = None,
    query_count: int = DEMO_QUERY_COUNT,
) -> Dict[str, Any]:
    repo = Path(repo_root).resolve()
    version = _read_version(repo)
    engine = Path(engine_path) if engine_path else (repo / "artifacts" / "release" / "bin" / "win" / "rose_engine.exe")
    if not engine.is_file():
        engine = repo / "build" / "rose_engine.exe"
    if not engine.is_file():
        raise FileNotFoundError(f"Windows engine not found: {engine}")
    bank_file = Path(bank_path) if bank_path else repo / "artifacts" / "features" / "deep_trained" / "features_deep_trained256.bin"
    scaler_file = Path(scaler_path) if scaler_path else repo / "artifacts" / "validate" / "scaler.bin"
    if not bank_file.is_file():
        raise FileNotFoundError(f"feature bank not found: {bank_file}")
    if not scaler_file.is_file():
        raise FileNotFoundError(f"scaler not found: {scaler_file}")
    out = Path(out_path) if out_path else repo / "artifacts" / "release" / "packages" / f"rose-demo-win64-{version}.zip"
    out.parent.mkdir(parents=True, exist_ok=True)

    bank = parse_bank(bank_file)
    rows = pick_test_rows(bank, count=max(1, int(query_count)))
    entries: Dict[str, bytes] = {}
    entries["rose_engine.exe"] = engine.read_bytes()
    entries["artifacts/features_deep_trained256.bin"] = bank_file.read_bytes()
    entries["artifacts/validate/scaler.bin"] = scaler_file.read_bytes()
    q_index = ["sample_id,label_id,label_en,label_zh,file"]
    query_files: List[str] = []
    for row in rows:
        sid = int(bank["ids"][row])
        lab = int(bank["labels"][row])
        rel = f"queries/q_{sid:05d}.bin"
        entries[rel] = query_bin_bytes(bank, row)
        query_files.append(rel)
        q_index.append(f"{sid},{lab},{EN_NAMES[lab]},{ZH_NAMES[lab]},{rel}")
    entries["queries/queries_index.csv"] = ("\n".join(q_index) + "\n").encode("utf-8")
    first_query = query_files[0]
    entries.update(build_bats(first_query))
    entries["使用说明_看这里.txt"] = _readme_text(version, rows, bank).encode("utf-8")
    entries["VERSION_INFO.txt"] = _version_info(version, engine, bank_file, bank).encode("utf-8")
    sums = [f"{_sha256(data)}  {name}" for name, data in sorted(entries.items())]
    entries["SHA256SUMS.txt"] = ("\n".join(sums) + "\n").encode("utf-8")

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in sorted(entries.items()):
            zf.writestr(name, data)
    digest = _sha256(out.read_bytes())
    summary = {
        "ok": True,
        "version": version,
        "path": str(out),
        "bytes": out.stat().st_size,
        "sha256": digest,
        "entries": sorted(entries.keys()),
        "query_files": query_files,
    }
    meta_path = out.with_suffix(".json")
    meta_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the zero-dependency Windows demo package")
    ap.add_argument("--repo-root", default=str(REPO_ROOT))
    ap.add_argument("--out", default=None)
    ap.add_argument("--engine", default=None)
    ap.add_argument("--bank", default=None)
    ap.add_argument("--scaler", default=None)
    ap.add_argument("--queries", type=int, default=DEMO_QUERY_COUNT)
    args = ap.parse_args(argv)
    res = build_demo_package(
        repo_root=Path(args.repo_root),
        out_path=Path(args.out) if args.out else None,
        engine_path=Path(args.engine) if args.engine else None,
        bank_path=Path(args.bank) if args.bank else None,
        scaler_path=Path(args.scaler) if args.scaler else None,
        query_count=args.queries,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())