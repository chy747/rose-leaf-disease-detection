#!/usr/bin/env python3
"""课程设计要求自动验收脚本（只读核查 + 真实命令执行）。

用法：
  python -B scripts/course_acceptance_check.py --repo-root <ROOT> --artifacts <ARTIFACTS> --out <OUT_JSON>

默认：
  --repo-root .
  --artifacts artifacts
  --out artifacts/course_acceptance/course_acceptance_report.json

脚本只依赖 Python 标准库与仓库现有依赖（numpy / rose_detect.features_io），
不会修改源码、测试、README、其它 docs、已有 artifacts 或 dist。
所有路径都通过命令行参数、Path(__file__).resolve().parents[1] 与 Path.home()
动态解析，不包含任何硬编码机器路径。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

sys.dont_write_bytecode = True

SCHEMA = "rose_detect.course_acceptance.v1"
DEFAULT_REPO_ROOT = "."
DEFAULT_ARTIFACTS = "artifacts"
DEFAULT_OUT = "artifacts/course_acceptance/course_acceptance_report.json"

# 五类标准映射：编号、英文名、中文名、参考原图数
CLASS_SPECS: Tuple[Tuple[int, str, str, int], ...] = (
    (0, "Black Spot", "黑斑病", 335),
    (1, "Downy Mildew", "霜霉病", 316),
    (2, "Dry Leaf", "干叶", 712),
    (3, "Healthy Leaf", "健康叶", 668),
    (4, "Insect Hole", "虫孔", 427),
)

SPLIT_NAME_TO_CODE: Dict[str, int] = {
    "TRAIN_ORIG": 0,
    "VAL": 1,
    "TEST": 2,
    "TRAIN_AUG": 3,
}

MANIFEST_COLUMNS: Tuple[str, ...] = (
    "sample_id",
    "display_id",
    "parent_orig_id",
    "rel_image_key",
    "label_id",
    "label_en",
    "label_zh",
    "split",
    "aug_tag",
    "sha256",
    "phash64",
    "homology_group_id",
)

FEATURE_BANKS: Tuple[Tuple[str, str, int, int], ...] = (
    ("traditional", "artifacts/features/traditional/features_traditional64.bin", 1, 64),
    ("deep_frozen", "artifacts/features/deep_frozen/features_deep_frozen768.bin", 2, 768),
    ("deep_trained", "artifacts/features/deep_trained/features_deep_trained256.bin", 3, 256),
)

C11_SYMBOLS: Tuple[str, ...] = (
    "SampleSeqList",
    "SampleHashIndex",
    "TopKMaxHeap",
    "MetricBallTree",
    "ConfusionGraph",
    "FeatureBank",
    "FeatureScaler",
    "FW-KkNN",
)

SPEC_EXPECTED_BYTES = 82077
SPEC_EXPECTED_LINES = 754
SPEC_EXPECTED_SHA256 = "b648b0acd5524032a4ca346748c8b64ec0d0c381f799a28c4fd20b5b7cb31d37"

CONSOLE_UI_KEYWORDS: Tuple[str, ...] = (
    "玫瑰花叶病虫害检测",
    "可视化操控台",
    "导入数据集",
    "一键完整训练并评测",
    "生成玫瑰花叶病虫害检测报告",
    "单图识别",
    "批量测试",
)

SCREENSHOT_NAMES: Tuple[str, ...] = (
    "console_batch.png",
    "console_dataset_imported.png",
    "console_overview.png",
    "console_predict.png",
    "console_report_page.png",
    "console_results.png",
)

REPORT_SECTION_KEYWORDS: Tuple[str, ...] = (
    "1　设计目标与总体方案",
    "1.1　摘要",
    "1.2　选型说明与任务边界",
    "1.3　系统总体设计",
    "2　数据准备与特征表示",
    "2.1　标签映射与样本清点",
    "2.2　样本记录与特征构建",
    "3　数据结构选型与自主实现",
    "3.4　结构图与操作前后对照",
    "4　核心算法设计与验证",
    "4.4　算法流程图与逐步核验",
    "5　对照实验与复杂度分析",
    "6　分类结果与系统演示",
    "7　总结、分工与运行复现",
    "7.5　个人过程记录与迭代佐证",
)

REPORT_FORBIDDEN_SCHEME_PAGES: Tuple[str, ...] = (
    "□　方案一　传统图像特征与 K 近邻分类（基础型）",
    "□　方案二　传统图像特征与二叉决策树分类（综合型）",
    "4　核心算法设计与验证　／　方案一",
    "4　核心算法设计与验证　／　方案二",
)

REPORT_FORBIDDEN_PROMPTS: Tuple[str, ...] = (
    "〔概括五分类任务",
    "建议完成实验后填写",
)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------
def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
            stream.reconfigure(errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


def load_json_file(path: Path) -> Tuple[Optional[Any], Optional[str]]:
    if not path.is_file():
        return None, f"文件不存在: {path}"
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        return None, f"读取失败 {path}: {exc}"
    try:
        return json.loads(text), None
    except json.JSONDecodeError as exc:
        return None, f"JSON 解析失败 {path}: {exc}"


def read_text_file(path: Path) -> Tuple[Optional[str], Optional[str]]:
    if not path.is_file():
        return None, f"文件不存在: {path}"
    try:
        return path.read_text(encoding="utf-8", errors="replace"), None
    except OSError as exc:
        return None, f"读取失败 {path}: {exc}"


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def rel_display(path: Path, repo_root: Path) -> str:
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except Exception:
        return str(path)


def load_csv_rows(path: Path) -> Tuple[Optional[List[Dict[str, str]]], Optional[str]]:
    if not path.is_file():
        return None, f"文件不存在: {path}"
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            rows = list(reader)
        return rows, None
    except Exception as exc:  # noqa: BLE001
        return None, f"CSV 读取失败 {path}: {exc}"


def run_engine(exe: Path, args: Sequence[str], timeout: int = 180) -> Dict[str, Any]:
    cmd = [str(exe)] + [str(a) for a in args]
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
    except Exception as exc:  # noqa: BLE001
        return {
            "cmd": cmd,
            "returncode": None,
            "stdout": "",
            "stderr": f"执行失败: {exc}",
            "json": None,
        }
    stdout = proc.stdout.decode("utf-8", errors="replace")
    stderr = proc.stderr.decode("utf-8", errors="replace")
    parsed: Optional[Any] = None
    for line in reversed(stdout.splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            parsed = json.loads(line)
            break
        except json.JSONDecodeError:
            continue
    return {
        "cmd": cmd,
        "returncode": proc.returncode,
        "stdout": stdout,
        "stderr": stderr,
        "json": parsed,
    }


def find_engine(repo_root: Path, artifacts: Path) -> Optional[Path]:
    win = [
        artifacts / "release" / "bin" / "win" / "rose_engine.exe",
        repo_root / "build" / "rose_engine.exe",
    ]
    nix = [
        artifacts / "release" / "bin" / "linux" / "rose_engine",
        repo_root / "build" / "rose_engine",
    ]
    order = win + nix if os.name == "nt" else nix + win
    for cand in order:
        if cand.is_file():
            return cand
    return None


def _engine_identity(exe: Path) -> str:
    try:
        digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    except OSError:
        digest = "unknown"
    return f"{exe} sha256={digest}"


def collect_markdown_links(text: str) -> List[str]:
    cleaned = re.sub(r"```.*?```", "", text, flags=re.S)
    cleaned = re.sub(r"`[^`\n]*`", "", cleaned)
    links: List[str] = []
    for m in re.finditer(r"\[[^\]]*\]\(([^)]+)\)", cleaned):
        target = m.group(1).strip()
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1].strip()
        if not target or target.startswith(("#", "http://", "https://", "mailto:")):
            continue
        path_part = target.split("#", 1)[0].split("?", 1)[0].strip()
        if path_part:
            links.append(path_part)
    return links


# ---------------------------------------------------------------------------
# 上下文：一次性加载共享数据（缺失时只记录错误，不抛异常）
# ---------------------------------------------------------------------------
class Context:
    def __init__(self, repo_root: Path, artifacts: Path):
        self.repo_root = repo_root
        self.artifacts = artifacts
        self.manifest_path = artifacts / "work_data" / "split_manifest.csv"
        self.accounting_path = artifacts / "work_data" / "accounting.json"
        self.misclassified_path = artifacts / "predict_batch" / "misclassified_test.csv"

        self.accounting, self.accounting_err = load_json_file(self.accounting_path)
        self.manifest_rows, self.manifest_err = load_csv_rows(self.manifest_path)
        if self.manifest_rows is None:
            self.manifest_rows = []

        self._bank_cache: Dict[str, Any] = {}
        self._bank_errors: Dict[str, str] = {}

    def manifest_ids(self) -> List[int]:
        return [int(r["sample_id"]) for r in self.manifest_rows]

    def manifest_labels(self) -> List[int]:
        return [int(r["label_id"]) for r in self.manifest_rows]

    def manifest_splits(self) -> List[int]:
        return [SPLIT_NAME_TO_CODE.get(r["split"], -1) for r in self.manifest_rows]

    def get_bank(self, bank_key: str, bank_rel: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        if bank_key in self._bank_cache:
            return self._bank_cache[bank_key], None
        if bank_key in self._bank_errors:
            return None, self._bank_errors[bank_key]
        path = self.repo_root / bank_rel
        if not path.is_file():
            self._bank_errors[bank_key] = f"文件不存在: {path}"
            return None, self._bank_errors[bank_key]
        try:
            from rose_detect.features_io import read_feature_bank  # local import
        except Exception as exc:  # noqa: BLE001
            self._bank_errors[bank_key] = f"无法导入 rose_detect.features_io: {type(exc).__name__}: {exc}"
            return None, self._bank_errors[bank_key]
        try:
            bank = read_feature_bank(path)
        except Exception as exc:  # noqa: BLE001
            self._bank_errors[bank_key] = f"read_feature_bank 失败: {type(exc).__name__}: {exc}"
            return None, self._bank_errors[bank_key]
        self._bank_cache[bank_key] = bank
        return bank, None


CheckResult = Tuple[bool, str, List[str]]
CheckFn = Callable[[Context], CheckResult]


# ---------------------------------------------------------------------------
# 1. 数据治理与划分清单
# ---------------------------------------------------------------------------
def check_accounting_totals(ctx: Context) -> CheckResult:
    if ctx.accounting is None:
        return False, f"无法读取 accounting.json: {ctx.accounting_err}", [rel_display(ctx.accounting_path, ctx.repo_root)]
    expected = {
        "received": 2458,
        "excluded": 5,
        "train_orig": 1717,
        "val": 246,
        "test": 490,
        "train_aug": 6868,
        "manifest_rows": 9321,
    }
    totals = ctx.accounting.get("totals", {})
    bad = []
    for key, want in expected.items():
        got = totals.get(key)
        if got != want:
            bad.append(f"{key}={got} (期望 {want})")
    passed = not bad
    detail = (
        "totals 全部匹配: " + json.dumps(totals, ensure_ascii=False)
        if passed
        else "totals 不一致: " + "; ".join(bad)
    )
    return passed, detail, [rel_display(ctx.accounting_path, ctx.repo_root)]


def check_accounting_per_class_received(ctx: Context) -> CheckResult:
    if ctx.accounting is None:
        return False, f"无法读取 accounting.json: {ctx.accounting_err}", [rel_display(ctx.accounting_path, ctx.repo_root)]
    per = ctx.accounting.get("per_class", [])
    problems = []
    if len(per) != 5:
        problems.append(f"per_class 长度={len(per)} (期望 5)")
    for idx, (lid, en, zh, received) in enumerate(CLASS_SPECS):
        row = None
        for cand in per:
            if int(cand.get("label_id", -1)) == lid:
                row = cand
                break
        if row is None:
            problems.append(f"缺少 label_id={lid}")
            continue
        if row.get("label_en") != en or row.get("label_zh") != zh:
            problems.append(
                f"label {lid} 名称={row.get('label_en')}/{row.get('label_zh')} (期望 {en}/{zh})"
            )
        if int(row.get("received", -1)) != received:
            problems.append(f"label {lid} received={row.get('received')} (期望 {received})")
    got_received = [int(r.get("received", -1)) for r in per]
    passed = not problems
    detail = (
        f"五类 received={got_received}，英文/中文名均匹配"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [rel_display(ctx.accounting_path, ctx.repo_root)]


def check_accounting_conservation(ctx: Context) -> CheckResult:
    if ctx.accounting is None:
        return False, f"无法读取 accounting.json: {ctx.accounting_err}", [rel_display(ctx.accounting_path, ctx.repo_root)]
    per = ctx.accounting.get("per_class", [])
    aug_factor = int(ctx.accounting.get("aug_factor", 5))
    problems: List[str] = []
    for row in per:
        lid = row.get("label_id")
        received = int(row.get("received", 0))
        excluded = int(row.get("excluded", 0))
        train_orig = int(row.get("train_orig", 0))
        val = int(row.get("val", 0))
        test = int(row.get("test", 0))
        train_aug = int(row.get("train_aug", 0))
        total_with_aug = int(row.get("total_with_aug", 0))
        if received - excluded != train_orig + val + test:
            problems.append(
                f"label {lid}: {received}-{excluded} != {train_orig}+{val}+{test}"
            )
        if train_aug != train_orig * (aug_factor - 1):
            problems.append(
                f"label {lid}: train_aug={train_aug} != train_orig*{aug_factor - 1}={train_orig * (aug_factor - 1)}"
            )
        if total_with_aug != train_orig + val + test + train_aug:
            problems.append(
                f"label {lid}: total_with_aug={total_with_aug} != 原图有效+增强={train_orig + val + test + train_aug}"
            )
        if not bool(row.get("conservation_ok")):
            problems.append(f"label {lid}: conservation_ok=false")

    sums = {
        "received": sum(int(r.get("received", 0)) for r in per),
        "excluded": sum(int(r.get("excluded", 0)) for r in per),
        "train_orig": sum(int(r.get("train_orig", 0)) for r in per),
        "val": sum(int(r.get("val", 0)) for r in per),
        "test": sum(int(r.get("test", 0)) for r in per),
        "train_aug": sum(int(r.get("train_aug", 0)) for r in per),
    }
    totals = ctx.accounting.get("totals", {})
    for key, got in sums.items():
        if totals.get(key) != got:
            problems.append(f"合计不一致 {key}: per_class 求和={got}, totals={totals.get(key)}")
    if int(ctx.accounting.get("val_aug_count", -1)) != 0:
        problems.append(f"val_aug_count={ctx.accounting.get('val_aug_count')} (期望 0)")
    if int(ctx.accounting.get("test_aug_count", -1)) != 0:
        problems.append(f"test_aug_count={ctx.accounting.get('test_aug_count')} (期望 0)")
    if ctx.accounting.get("aug_parents_all_train_orig") is not True:
        problems.append("aug_parents_all_train_orig != true")
    if ctx.accounting.get("conservation_asserted") is not True:
        problems.append("conservation_asserted != true")

    passed = not problems
    detail = (
        f"5 类守恒全部成立；每类 train_aug={aug_factor - 1}×train_orig；求和 received={sums['received']}, "
        f"excluded={sums['excluded']}, train_orig={sums['train_orig']}, val={sums['val']}, "
        f"test={sums['test']}, train_aug={sums['train_aug']}；VAL/TEST 增强=0"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [rel_display(ctx.accounting_path, ctx.repo_root)]


def check_manifest_structure(ctx: Context) -> CheckResult:
    if ctx.manifest_err:
        return False, ctx.manifest_err, [rel_display(ctx.manifest_path, ctx.repo_root)]
    rows = ctx.manifest_rows
    problems: List[str] = []
    if len(rows) != 9321:
        problems.append(f"行数={len(rows)} (期望 9321)")
    header = list(rows[0].keys()) if rows else []
    missing_cols = [c for c in MANIFEST_COLUMNS if c not in header]
    if missing_cols:
        problems.append(f"缺少列: {missing_cols}")
    ids = [int(r["sample_id"]) for r in rows]
    if ids != list(range(1, len(rows) + 1)):
        problems.append("sample_id 不是 1..N 连续递增")
    display_ids = [r["display_id"] for r in rows]
    if len(set(display_ids)) != len(display_ids):
        problems.append("display_id 存在重复")

    split_counts: Dict[str, int] = {}
    for r in rows:
        split_counts[r["split"]] = split_counts.get(r["split"], 0) + 1
    expected_splits = {"TRAIN_ORIG": 1717, "VAL": 246, "TEST": 490, "TRAIN_AUG": 6868}
    for k, want in expected_splits.items():
        if split_counts.get(k) != want:
            problems.append(f"split {k}={split_counts.get(k)} (期望 {want})")

    per_class_test = [0] * 5
    per_class_val = [0] * 5
    per_class_train_orig = [0] * 5
    per_class_train_aug = [0] * 5
    for r in rows:
        lid = int(r["label_id"])
        if not (0 <= lid < 5):
            problems.append(f"sample_id={r['sample_id']} label_id 越界: {lid}")
            continue
        if r["split"] == "TEST":
            per_class_test[lid] += 1
        elif r["split"] == "VAL":
            per_class_val[lid] += 1
        elif r["split"] == "TRAIN_ORIG":
            per_class_train_orig[lid] += 1
        elif r["split"] == "TRAIN_AUG":
            per_class_train_aug[lid] += 1
    if per_class_test != [67, 63, 142, 134, 84]:
        problems.append(f"TEST 每类={per_class_test} (期望 [67, 63, 142, 134, 84])")
    if per_class_val != [34, 32, 71, 67, 42]:
        problems.append(f"VAL 每类={per_class_val} (期望 [34, 32, 71, 67, 42])")
    if per_class_train_orig != [234, 221, 499, 467, 296]:
        problems.append(
            f"TRAIN_ORIG 每类={per_class_train_orig} (期望 [234, 221, 499, 467, 296])"
        )
    if per_class_train_aug != [936, 884, 1996, 1868, 1184]:
        problems.append(
            f"TRAIN_AUG 每类={per_class_train_aug} (期望 [936, 884, 1996, 1868, 1184])"
        )

    # VAL/TEST 无增强
    val_test_aug = [
        r["sample_id"] for r in rows if r["split"] in ("VAL", "TEST") and r["aug_tag"] != "0"
    ]
    if val_test_aug:
        problems.append(f"VAL/TEST 存在非零 aug_tag: {val_test_aug[:5]}")

    # 增强父样本必须是 TRAIN_ORIG 且同源簇一致
    by_id = {int(r["sample_id"]): r for r in rows}
    bad_parent = []
    bad_group = []
    for r in rows:
        if r["split"] != "TRAIN_AUG":
            continue
        parent = by_id.get(int(r["parent_orig_id"]))
        if parent is None or parent["split"] != "TRAIN_ORIG":
            bad_parent.append(r["sample_id"])
        elif parent["homology_group_id"] != r["homology_group_id"]:
            bad_group.append(r["sample_id"])
    if bad_parent:
        problems.append(f"增强行父编号非 TRAIN_ORIG: {bad_parent[:5]} (共 {len(bad_parent)})")
    if bad_group:
        problems.append(f"增强行与父样本同源簇不一致: {bad_group[:5]} (共 {len(bad_group)})")

    # 原图同源簇不得跨集合
    group_splits: Dict[str, set] = {}
    for r in rows:
        if r["split"] == "TRAIN_AUG":
            continue
        group_splits.setdefault(r["homology_group_id"], set()).add(r["split"])
    mixed = [g for g, s in group_splits.items() if len(s) > 1]
    if mixed:
        problems.append(f"同源簇跨集合: {mixed[:5]} (共 {len(mixed)})")

    passed = not problems
    detail = (
        f"manifest={len(rows)} 行；列完整；sample_id=1..{len(rows)} 连续唯一；split={split_counts}；"
        f"TEST 每类={per_class_test}；VAL/TEST 增强=0；增强父样本全部 TRAIN_ORIG 且同源；"
        f"原图同源簇 {len(group_splits)} 个，跨集合拆分 0"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [rel_display(ctx.manifest_path, ctx.repo_root)]


def check_manifest_black_sport(ctx: Context) -> CheckResult:
    if ctx.manifest_err:
        return False, ctx.manifest_err, [rel_display(ctx.manifest_path, ctx.repo_root)]
    rows = [r for r in ctx.manifest_rows if "Black Sport" in r.get("rel_image_key", "")]
    bad = [
        r["sample_id"]
        for r in rows
        if r.get("label_id") != "0" or r.get("label_en") != "Black Spot"
    ]
    if not rows:
        return False, "manifest 中没有 Black Sport 行", [rel_display(ctx.manifest_path, ctx.repo_root)]
    passed = not bad
    detail = (
        f"Black Sport 行 {len(rows)} 条，全部 label_id=0 / label_en=Black Spot"
        if passed
        else f"Black Sport 共 {len(rows)} 条，其中 {len(bad)} 条标签不是 0: {bad[:5]}"
    )
    return passed, detail, [rel_display(ctx.manifest_path, ctx.repo_root)]


# ---------------------------------------------------------------------------
# 2. 特征库
# ---------------------------------------------------------------------------
def _check_bank(ctx: Context, bank_key: str, bank_rel: str, expected_track: int, expected_dim: int) -> CheckResult:
    path = ctx.repo_root / bank_rel
    if not path.is_file():
        return False, f"特征库文件不存在: {path}", [rel_display(path, ctx.repo_root)]
    bank, err = ctx.get_bank(bank_key, bank_rel)
    if bank is None:
        return False, err or "read_feature_bank 失败", [rel_display(path, ctx.repo_root)]
    problems: List[str] = []
    if int(bank.get("track_id", -1)) != expected_track:
        problems.append(f"track_id={bank.get('track_id')} (期望 {expected_track})")
    if int(bank.get("num_samples", -1)) != 9321:
        problems.append(f"num_samples={bank.get('num_samples')} (期望 9321)")
    if int(bank.get("feat_dim", -1)) != expected_dim:
        problems.append(f"feat_dim={bank.get('feat_dim')} (期望 {expected_dim})")

    try:
        import numpy as np
        sample_ids = np.asarray(bank["sample_ids"]).astype("int64")
        labels = np.asarray(bank["labels"]).astype("int64")
        splits = np.asarray(bank["splits"]).astype("int64")
        features = np.asarray(bank["features"])
        if ctx.manifest_rows:
            exp_ids = np.asarray(ctx.manifest_ids(), dtype="int64")
            exp_labels = np.asarray(ctx.manifest_labels(), dtype="int64")
            exp_splits = np.asarray(ctx.manifest_splits(), dtype="int64")
            if sample_ids.shape != exp_ids.shape or not bool((sample_ids == exp_ids).all()):
                problems.append("sample_id 与 manifest 不对齐")
            if labels.shape != exp_labels.shape or not bool((labels == exp_labels).all()):
                problems.append("label 与 manifest 不对齐")
            if splits.shape != exp_splits.shape or not bool((splits == exp_splits).all()):
                problems.append("split 与 manifest 不对齐")
        else:
            problems.append("manifest 不可用，无法核对 sample_id/label/split 对齐")
        if features.shape != (9321, expected_dim):
            problems.append(f"features 形状={features.shape} (期望 (9321, {expected_dim}))")
        if not bool(np.isfinite(features).all()):
            problems.append("features 存在 NaN/Inf")
        norms = np.sqrt(np.einsum("ij,ij->i", features, features, dtype=np.float64))
        min_norm = float(norms.min())
        max_norm = float(norms.max())
        if min_norm <= 1e-8:
            problems.append(f"存在退化零向量 min_norm={min_norm}")
        if expected_track == 3 and (min_norm < 0.999 or max_norm > 1.001):
            problems.append(f"deep_trained 范数不在 [0.999,1.001]: min={min_norm}, max={max_norm}")
        norm_text = f"min_norm={min_norm:.6f}, max_norm={max_norm:.6f}"
    except Exception as exc:  # noqa: BLE001
        problems.append(f"特征数组检查异常: {type(exc).__name__}: {exc}")
        norm_text = "norms=unavailable"

    passed = not problems
    detail = (
        f"track_id={expected_track}, n=9321, dim={expected_dim}, 与 manifest 逐行对齐, "
        f"all finite, {norm_text}, file_bytes={bank.get('file_bytes')}"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [rel_display(path, ctx.repo_root)]


# ---------------------------------------------------------------------------
# 3. C11 引擎
# ---------------------------------------------------------------------------
def _engine_precheck(ctx: Context) -> Tuple[Optional[Path], Optional[str]]:
    exe = find_engine(ctx.repo_root, ctx.artifacts)
    if exe is None:
        return None, (
            "未找到 rose_engine：已检查 "
            + ", ".join(
                str(p)
                for p in (
                    ctx.repo_root / "build" / "rose_engine.exe",
                    ctx.repo_root / "build" / "rose_engine",
                    ctx.artifacts / "release" / "bin" / "win" / "rose_engine.exe",
                    ctx.artifacts / "release" / "bin" / "linux" / "rose_engine",
                )
            )
        )
    return exe, None


def check_engine_version(ctx: Context) -> CheckResult:
    exe, err = _engine_precheck(ctx)
    if exe is None:
        return False, err or "未找到引擎", []
    res = run_engine(exe, ["version"])
    parsed = res.get("json")
    passed = (
        res["returncode"] == 0
        and isinstance(parsed, dict)
        and parsed.get("ok") is True
        and parsed.get("command") == "version"
    )
    detail = (
        f"engine={_engine_identity(exe)}; exit={res['returncode']}, output={json.dumps(parsed, ensure_ascii=False)}"
        if passed
        else f"exit={res['returncode']}, stdout={res['stdout'][:400]!r}, stderr={res['stderr'][:400]!r}"
    )
    return passed, detail, [str(exe)]


def check_engine_test_ds(ctx: Context) -> CheckResult:
    exe, err = _engine_precheck(ctx)
    if exe is None:
        return False, err or "未找到引擎", []
    res = run_engine(exe, ["test-ds"])
    parsed = res.get("json")
    summary = parsed.get("summary") if isinstance(parsed, dict) else None
    passed = (
        res["returncode"] == 0
        and isinstance(parsed, dict)
        and parsed.get("ok") is True
        and isinstance(summary, dict)
        and summary.get("total") == 34
        and summary.get("passed") == 34
        and summary.get("failed") == 0
    )
    detail = (
        f"engine={_engine_identity(exe)}; exit={res['returncode']}, summary={json.dumps(summary, ensure_ascii=False)}"
        if passed
        else f"exit={res['returncode']}, summary={summary}, stderr={res['stderr'][:400]!r}"
    )
    return passed, detail, [str(exe)]


def check_engine_test_ae_20(ctx: Context) -> CheckResult:
    exe, err = _engine_precheck(ctx)
    if exe is None:
        return False, err or "未找到引擎", []
    res = run_engine(exe, ["test-ae", "--e-dist", "2.0", "--trace"])
    parsed = res.get("json") if isinstance(res.get("json"), dict) else {}
    k3 = parsed.get("k3", {}) if isinstance(parsed, dict) else {}
    k1 = parsed.get("k1", {}) if isinstance(parsed, dict) else {}
    passed = (
        res["returncode"] == 0
        and parsed.get("ok") is True
        and k3.get("pred_label") == 1
        and k3.get("pred_zh") == "霜霉病"
        and k1.get("pred_label") == 3
        and k1.get("pred_zh") == "健康叶"
    )
    detail = (
        f"engine={_engine_identity(exe)}; exit={res['returncode']}, K=3→{k3.get('pred_label')} {k3.get('pred_zh')}, "
        f"K=1→{k1.get('pred_label')} {k1.get('pred_zh')}"
        if passed
        else f"exit={res['returncode']}, k3={json.dumps(k3, ensure_ascii=False)[:300]}, "
        f"k1={json.dumps(k1, ensure_ascii=False)[:300]}, stderr={res['stderr'][:300]!r}"
    )
    return passed, detail, [str(exe)]


def check_engine_test_ae_15(ctx: Context) -> CheckResult:
    exe, err = _engine_precheck(ctx)
    if exe is None:
        return False, err or "未找到引擎", []
    res = run_engine(exe, ["test-ae", "--e-dist", "1.5"])
    parsed = res.get("json") if isinstance(res.get("json"), dict) else {}
    k3 = parsed.get("k3", {}) if isinstance(parsed, dict) else {}
    passed = (
        res["returncode"] == 0
        and parsed.get("ok") is True
        and k3.get("pred_label") == 1
        and k3.get("pred_zh") == "霜霉病"
        and k3.get("tie_break_level") == 3
    )
    detail = (
        f"engine={_engine_identity(exe)}; exit={res['returncode']}, e_dist={parsed.get('e_dist')}, K=3→{k3.get('pred_label')} "
        f"{k3.get('pred_zh')}, tie_break_level={k3.get('tie_break_level')}"
        if passed
        else f"exit={res['returncode']}, k3={json.dumps(k3, ensure_ascii=False)[:400]}, "
        f"stderr={res['stderr'][:300]!r}"
    )
    return passed, detail, [str(exe)]


# ---------------------------------------------------------------------------
# 4. 实现结构存在性
# ---------------------------------------------------------------------------
def check_c11_structure_symbols(ctx: Context) -> CheckResult:
    search_dirs = [ctx.repo_root / "c" / "src", ctx.repo_root / "c" / "include"]
    files: List[Path] = []
    for d in search_dirs:
        if d.is_dir():
            files.extend(sorted(list(d.glob("*.c")) + list(d.glob("*.h"))))
    if not files:
        return False, f"未找到 C11 源码目录: {[str(d) for d in search_dirs]}", []
    texts: Dict[Path, str] = {}
    for f in files:
        try:
            texts[f] = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
    missing = []
    hits: Dict[str, List[str]] = {}
    for token in C11_SYMBOLS:
        matched = [rel_display(f, ctx.repo_root) for f, t in texts.items() if token in t]
        hits[token] = matched
        if not matched:
            missing.append(token)
    passed = not missing
    if passed:
        detail = "全部符号命中: " + "; ".join(
            f"{tok}({len(hits[tok])} 个文件)" for tok in C11_SYMBOLS
        )
    else:
        detail = f"缺少符号: {missing}"
    evidence = sorted({f for tok in C11_SYMBOLS for f in hits[tok]})
    return passed, detail, evidence


def check_console_files(ctx: Context) -> CheckResult:
    required = [
        ctx.repo_root / "tests" / "test_console.py",
        ctx.repo_root / "rose_detect" / "console.py",
        ctx.repo_root / "rose_detect" / "console_ui.py",
    ]
    missing = [rel_display(p, ctx.repo_root) for p in required if not p.is_file() or p.stat().st_size == 0]
    passed = not missing
    detail = (
        "三个操控台文件均存在且非空：" + ", ".join(rel_display(p, ctx.repo_root) for p in required)
        if passed
        else f"缺少或为空: {missing}"
    )
    return passed, detail, [rel_display(p, ctx.repo_root) for p in required if p.is_file()]


# ---------------------------------------------------------------------------
# 5. VAL 选参
# ---------------------------------------------------------------------------
def check_val_selection(ctx: Context) -> CheckResult:
    val_path = ctx.artifacts / "validate" / "validate_summary.json"
    table_path = ctx.artifacts / "validate" / "selection_table.json"
    data, err = load_json_file(val_path)
    if data is None:
        return False, err or "无法读取 validate_summary.json", [rel_display(val_path, ctx.repo_root)]
    problems: List[str] = []
    if int(data.get("grid_size", -1)) != 14:
        problems.append(f"grid_size={data.get('grid_size')} (期望 14)")
    best = data.get("best", {})
    if best.get("k") != 1:
        problems.append(f"best.k={best.get('k')} (期望 1)")
    if float(best.get("beta", -1)) != 0.0:
        problems.append(f"best.beta={best.get('beta')} (期望 0.0)")
    acc = best.get("accuracy")
    if acc is None or abs(float(acc) - 0.9959349593495935) > 1e-12:
        problems.append(f"best.accuracy={acc} (期望 0.9959349593495935)")
    table, terr = load_json_file(table_path)
    if table is None:
        problems.append(f"selection_table.json 不可读: {terr}")
    else:
        grid = table.get("grid", [])
        if not isinstance(grid, list) or len(grid) != 14:
            problems.append(f"selection_table.grid 长度={len(grid) if isinstance(grid, list) else 'N/A'} (期望 14)")
        else:
            bad_rows = [
                idx
                for idx, row in enumerate(grid)
                if int(row.get("total", -1)) != 246
            ]
            if bad_rows:
                problems.append(f"grid 中 total!=246 的行: {bad_rows[:5]}")
    passed = not problems
    detail = (
        f"14 组网格；best K={best.get('k')}, beta={best.get('beta')}, "
        f"accuracy={best.get('accuracy')}, macro_recall={best.get('macro_recall')}"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [
        rel_display(val_path, ctx.repo_root),
        rel_display(table_path, ctx.repo_root),
    ]


# ---------------------------------------------------------------------------
# 6. 实验一
# ---------------------------------------------------------------------------
EXP1_EXPECTED: Dict[str, Tuple[int, int]] = {
    "traditional": (64, 450),
    "deep_frozen": (768, 481),
    "deep_trained": (256, 489),
    "deep_trained_orig_only": (256, 489),
}


def check_exp1_tracks(ctx: Context) -> CheckResult:
    path = ctx.artifacts / "exp1" / "exp1_summary.json"
    data, err = load_json_file(path)
    if data is None:
        return False, err or "无法读取 exp1_summary.json", [rel_display(path, ctx.repo_root)]
    tracks = data.get("tracks", [])
    by_name = {t.get("track"): t for t in tracks if isinstance(t, dict)}
    problems: List[str] = []
    for name, (dim, correct) in EXP1_EXPECTED.items():
        t = by_name.get(name)
        if t is None:
            problems.append(f"缺少轨道 {name}")
            continue
        if t.get("feat_dim") != dim:
            problems.append(f"{name} feat_dim={t.get('feat_dim')} (期望 {dim})")
        if t.get("total") != 490:
            problems.append(f"{name} total={t.get('total')} (期望 490)")
        if t.get("correct") != correct:
            problems.append(f"{name} correct={t.get('correct')} (期望 {correct})")
        acc = t.get("accuracy")
        if acc is None or abs(float(acc) - correct / 490.0) > 1e-12:
            problems.append(f"{name} accuracy={acc} (期望 {correct / 490.0})")
    passed = not problems
    detail = (
        "; ".join(
            f"{name}: dim={by_name[name].get('feat_dim')}, correct={by_name[name].get('correct')}/490, "
            f"acc={by_name[name].get('accuracy')}"
            for name in ("traditional", "deep_frozen", "deep_trained", "deep_trained_orig_only")
            if name in by_name
        )
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [rel_display(path, ctx.repo_root)]


def check_exp1_confusion_matrices(ctx: Context) -> CheckResult:
    expected_row_totals = [67, 63, 142, 134, 84]
    expected_correct = {"traditional": 450, "deep_trained": 489}
    problems: List[str] = []
    evidence: List[str] = []
    summaries: List[str] = []
    for track, correct in expected_correct.items():
        path = ctx.artifacts / "exp1" / track / "confusion_matrix_test.csv"
        evidence.append(rel_display(path, ctx.repo_root))
        rows, err = load_csv_rows(path)
        if rows is None:
            problems.append(f"{track}: {err}")
            continue
        if len(rows) != 5:
            problems.append(f"{track}: 行数={len(rows)} (期望 5)")
            continue
        row_totals: List[int] = []
        diag_sum = 0
        for idx, row in enumerate(rows):
            cells = [int(row.get(f"pred_{c}", -1)) for c in range(5)]
            rt = int(row.get("row_total", -1))
            row_totals.append(rt)
            if sum(cells) != rt:
                problems.append(f"{track}: 第 {idx} 行 cell 和={sum(cells)} != row_total={rt}")
            if int(row.get("true_label", -1)) != idx:
                problems.append(f"{track}: 第 {idx} 行 true_label={row.get('true_label')}")
            diag_sum += cells[idx]
        if row_totals != expected_row_totals:
            problems.append(f"{track}: 行合计={row_totals} (期望 {expected_row_totals})")
        if diag_sum != correct:
            problems.append(f"{track}: 对角线之和={diag_sum} (期望 {correct})")
        summaries.append(f"{track}: row_totals={row_totals}, diag_sum={diag_sum}")
    passed = not problems
    detail = "; ".join(summaries) if passed else "问题: " + "; ".join(problems)
    return passed, detail, evidence


def check_exp1_misclassified(ctx: Context) -> CheckResult:
    problems: List[str] = []
    summaries: List[str] = []
    evidence: List[str] = []
    for track, expected_rows in (("traditional", 40), ("deep_trained", 1)):
        path = ctx.artifacts / "exp1" / track / "misclassified_test.csv"
        evidence.append(rel_display(path, ctx.repo_root))
        rows, err = load_csv_rows(path)
        if rows is None:
            problems.append(f"{track}: {err}")
            continue
        if len(rows) != expected_rows:
            problems.append(f"{track}: 误分行数={len(rows)} (期望 {expected_rows})")
        if track == "deep_trained" and rows:
            r = rows[0]
            if r.get("sample_id") != "2423" or r.get("true_label") != "4" or r.get("pred_label") != "3":
                problems.append(
                    f"deep_trained 误分行={dict(r)} (期望 sample_id=2423, true=4, pred=3)"
                )
        summaries.append(f"{track}: {len(rows)} 行")
    passed = not problems
    detail = "; ".join(summaries) if passed else "问题: " + "; ".join(problems)
    return passed, detail, evidence


# ---------------------------------------------------------------------------
# 7. 实验二
# ---------------------------------------------------------------------------
def check_exp2_equivalence(ctx: Context) -> CheckResult:
    path = ctx.artifacts / "exp2" / "verify_equiv.json"
    data, err = load_json_file(path)
    if data is None:
        return False, err or "无法读取 verify_equiv.json", [rel_display(path, ctx.repo_root)]
    modes = data.get("modes", [])
    problems: List[str] = []
    if data.get("ok") is not True:
        problems.append(f"ok={data.get('ok')}")
    if data.get("status") != 0:
        problems.append(f"status={data.get('status')}")
    if data.get("samples_checked") != 490:
        problems.append(f"samples_checked={data.get('samples_checked')}")
    for key in ("differences", "prediction_mismatches", "topk_mismatches"):
        if data.get(key) != 0:
            problems.append(f"{key}={data.get(key)}")
    if data.get("max_distance_diff") != 0:
        problems.append(f"max_distance_diff={data.get('max_distance_diff')}")
    for m in ("linear", "balltree", "fullsort"):
        if m not in modes:
            problems.append(f"modes 缺少 {m}")
    passed = not problems
    detail = (
        f"samples_checked={data.get('samples_checked')}, modes={modes}, differences=0, "
        f"prediction_mismatches=0, topk_mismatches=0, max_distance_diff=0"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [rel_display(path, ctx.repo_root)]


def check_exp2_bench_trials(ctx: Context) -> CheckResult:
    path = ctx.artifacts / "exp2" / "bench.json"
    data, err = load_json_file(path)
    if data is None:
        return False, err or "无法读取 bench.json", [rel_display(path, ctx.repo_root)]
    problems: List[str] = []
    if data.get("trials") != 3:
        problems.append(f"trials={data.get('trials')} (期望 3)")
    if data.get("n_train") != 8585:
        problems.append(f"n_train={data.get('n_train')} (期望 8585)")
    if data.get("n_test_queries") != 490:
        problems.append(f"n_test_queries={data.get('n_test_queries')} (期望 490)")
    if "preprocess_ms" not in data:
        problems.append("缺少 preprocess_ms")
    if "index_build_ms" not in data:
        problems.append("缺少 index_build_ms")
    gate = data.get("equivalence_gate", {})
    if gate.get("passed") is not True:
        problems.append(f"equivalence_gate.passed={gate.get('passed')}")
    if gate.get("differences") != 0:
        problems.append(f"equivalence_gate.differences={gate.get('differences')}")
    main = data.get("main_experiment", {})
    summaries: List[str] = []
    for method in ("linear", "balltree"):
        m = main.get(method)
        if not isinstance(m, dict):
            problems.append(f"缺少 main_experiment.{method}")
            continue
        trials = m.get("trials_ms", [])
        if not isinstance(trials, list) or len(trials) != 3:
            problems.append(f"{method}.trials_ms 长度!=3: {trials}")
            continue
        median = sorted(float(x) for x in trials)[1]
        if abs(float(m.get("median_ms", -1)) - median) > 1e-9:
            problems.append(
                f"{method}.median_ms={m.get('median_ms')} != 3 次中位数 {median}"
            )
        for key in (
            "avg_dist_calcs",
            "nodes_visited",
            "nodes_pruned",
            "points_pruned_annular",
            "prune_rate",
        ):
            if key not in m:
                problems.append(f"{method} 缺少 {key}")
        summaries.append(
            f"{method}: trials_ms={[round(float(x), 4) for x in trials]}, "
            f"median_ms={round(float(m.get('median_ms', 0)), 4)}, "
            f"avg_dist_calcs={m.get('avg_dist_calcs')}, nodes_visited={m.get('nodes_visited')}, "
            f"nodes_pruned={m.get('nodes_pruned')}, points_pruned_annular={m.get('points_pruned_annular')}, "
            f"prune_rate={m.get('prune_rate')}"
        )
    passed = not problems
    detail = (
        f"trials={data.get('trials')}, n_train={data.get('n_train')}, n_test_queries={data.get('n_test_queries')}, "
        f"preprocess_ms={data.get('preprocess_ms')}, index_build_ms={data.get('index_build_ms')}, "
        f"equivalence_gate.passed=true, differences=0; " + "; ".join(summaries)
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [rel_display(path, ctx.repo_root)]


def check_exp2_aux_and_memory(ctx: Context) -> CheckResult:
    path = ctx.artifacts / "exp2" / "bench.json"
    data, err = load_json_file(path)
    if data is None:
        return False, err or "无法读取 bench.json", [rel_display(path, ctx.repo_root)]
    problems: List[str] = []
    aux_a = data.get("aux_a_lookup", {})
    for key in ("seq_scan", "hash"):
        entry = aux_a.get(key)
        if not isinstance(entry, dict):
            problems.append(f"aux_a_lookup 缺少 {key}")
            continue
        if len(entry.get("trials_ms", [])) != 3:
            problems.append(f"aux_a_lookup.{key}.trials_ms 长度!=3")
        if entry.get("hits") != 9321 or entry.get("mismatches") != 0:
            problems.append(
                f"aux_a_lookup.{key}: hits={entry.get('hits')}, mismatches={entry.get('mismatches')}"
            )
    aux_b = data.get("aux_b_topk", {})
    for key in ("fullsort", "heap"):
        entry = aux_b.get(key)
        if not isinstance(entry, dict):
            problems.append(f"aux_b_topk 缺少 {key}")
            continue
        if len(entry.get("trials_ms", [])) != 3:
            problems.append(f"aux_b_topk.{key}.trials_ms 长度!=3")
        for field in ("median_ms", "comparisons", "swaps_or_moves"):
            if field not in entry:
                problems.append(f"aux_b_topk.{key} 缺少 {field}")
    scaling = data.get("scaling", [])
    if not isinstance(scaling, list) or len(scaling) != 4:
        problems.append(f"scaling 长度={len(scaling) if isinstance(scaling, list) else 'N/A'} (期望 4)")
    else:
        ns = [int(x.get("n_train", -1)) for x in scaling]
        if ns != [500, 1500, 4000, 8585]:
            problems.append(f"scaling n_train={ns} (期望 [500, 1500, 4000, 8585])")
    mem = data.get("memory_bytes", {})
    required_mem_keys = (
        "shared_base_bytes",
        "scaled_train_bytes",
        "balltree_meta_bytes",
        "balltree_reordered_feats_bytes",
        "balltree_total_extra_bytes",
        "hash_extra_bytes",
        "seq_extra_bytes",
        "index_meta_bytes",
        "index_total_extra_bytes",
        "query_stack_heap_bytes",
    )
    if not isinstance(mem, dict):
        problems.append("memory_bytes 不是对象")
    else:
        for key in required_mem_keys:
            if key not in mem:
                problems.append(f"memory_bytes 缺少 {key}")
    passed = not problems
    detail = (
        f"aux_a_lookup: seq_scan median={aux_a['seq_scan'].get('median_ms')} ms, "
        f"hash median={aux_a['hash'].get('median_ms')} ms; "
        f"aux_b_topk: fullsort median={aux_b['fullsort'].get('median_ms')} ms, "
        f"heap median={aux_b['heap'].get('median_ms')} ms; "
        f"scaling n_train={[x.get('n_train') for x in scaling]}; "
        f"memory_bytes 字段数={len(mem)}"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [rel_display(path, ctx.repo_root)]


# ---------------------------------------------------------------------------
# 8. 单图与批量
# ---------------------------------------------------------------------------
def check_predict_one(ctx: Context) -> CheckResult:
    path = ctx.artifacts / "predict_one" / "pred_one.json"
    data, err = load_json_file(path)
    if data is None:
        return False, err or "无法读取 pred_one.json", [rel_display(path, ctx.repo_root)]
    pred = data.get("prediction", {})
    problems: List[str] = []
    if pred.get("pred_label") != 0:
        problems.append(f"pred_label={pred.get('pred_label')}")
    if pred.get("pred_en") != "Black Spot":
        problems.append(f"pred_en={pred.get('pred_en')}")
    if pred.get("pred_zh") != "黑斑病":
        problems.append(f"pred_zh={pred.get('pred_zh')}")
    cm = pred.get("compare_modes", {})
    eq = cm.get("equivalence", "")
    if not (isinstance(eq, str) and eq.startswith("PASS")):
        problems.append(f"compare_modes.equivalence={eq!r}")
    if cm.get("differences") != 0:
        problems.append(f"compare_modes.differences={cm.get('differences')}")
    neighbors = pred.get("neighbors", [])
    if not neighbors or int(neighbors[0].get("sample_id", -1)) != 22:
        problems.append(
            f"neighbors[0].sample_id={neighbors[0].get('sample_id') if neighbors else None}"
        )
    passed = not problems
    detail = (
        f"pred={pred.get('pred_label')} {pred.get('pred_en')} / {pred.get('pred_zh')}; "
        f"compare_modes.equivalence={eq!r}, differences={cm.get('differences')}; "
        f"neighbors[0].sample_id={neighbors[0].get('sample_id') if neighbors else None}"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [rel_display(path, ctx.repo_root)]


def check_predict_batch(ctx: Context) -> CheckResult:
    path = ctx.artifacts / "predict_batch" / "predict_batch.json"
    data, err = load_json_file(path)
    if data is None:
        return False, err or "无法读取 predict_batch.json", [rel_display(path, ctx.repo_root)]
    problems: List[str] = []
    if data.get("total") != 490:
        problems.append(f"total={data.get('total')}")
    if data.get("correct") != 489:
        problems.append(f"correct={data.get('correct')}")
    acc = data.get("accuracy")
    if acc is None or abs(float(acc) - 0.9979591836734694) > 1e-12:
        problems.append(f"accuracy={acc}")
    if data.get("row_totals") != [67, 63, 142, 134, 84]:
        problems.append(f"row_totals={data.get('row_totals')}")
    fp = data.get("filter_pair", {})
    if fp.get("sample_ids") != [2423]:
        problems.append(f"filter_pair.sample_ids={fp.get('sample_ids')}")
    if fp.get("display_ids") != ["R02422"]:
        problems.append(f"filter_pair.display_ids={fp.get('display_ids')}")
    if fp.get("true_label") != 4 or fp.get("pred_label") != 3:
        problems.append(
            f"filter_pair true={fp.get('true_label')} pred={fp.get('pred_label')} (期望 4→3)"
        )
    rows, merr = load_csv_rows(ctx.misclassified_path)
    if rows is None:
        problems.append(f"misclassified_test.csv: {merr}")
    else:
        if len(rows) != 1:
            problems.append(f"misclassified_test.csv 行数={len(rows)} (期望 1)")
        elif (
            rows[0].get("sample_id") != "2423"
            or rows[0].get("display_id") != "R02422"
            or rows[0].get("true_label") != "4"
            or rows[0].get("pred_label") != "3"
        ):
            problems.append(f"misclassified_test.csv 行={dict(rows[0])}")
    passed = not problems
    detail = (
        f"total=490, correct=489, accuracy={data.get('accuracy')}, row_totals={data.get('row_totals')}, "
        f"唯一误判 sample_id=2423 (R02422) true 4→pred 3"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [
        rel_display(path, ctx.repo_root),
        rel_display(ctx.misclassified_path, ctx.repo_root),
    ]


def check_online_offline_consistency(ctx: Context) -> CheckResult:
    path = ctx.artifacts / "predict_batch" / "online_offline_consistency.json"
    data, err = load_json_file(path)
    if data is None:
        return False, err or "无法读取 online_offline_consistency.json", [rel_display(path, ctx.repo_root)]
    problems: List[str] = []
    if data.get("samples_checked") != 20:
        problems.append(f"samples_checked={data.get('samples_checked')}")
    if data.get("passed") is not True:
        problems.append(f"passed={data.get('passed')}")
    rows = data.get("rows", [])
    if len(rows) != 20:
        problems.append(f"rows 长度={len(rows)}")
    max_diff = 0.0
    for row in rows:
        if not row.get("feature_ok"):
            problems.append(f"sample_id={row.get('sample_id')} feature_ok!=true")
        if not row.get("pred_match"):
            problems.append(f"sample_id={row.get('sample_id')} pred_match!=true")
        if not row.get("topk_match"):
            problems.append(f"sample_id={row.get('sample_id')} topk_match!=true")
        max_diff = max(max_diff, float(row.get("feature_max_abs_diff", 0.0)))
    if max_diff > 1e-5:
        problems.append(f"最大特征差={max_diff} > 1e-5")
    passed = not problems
    detail = (
        f"samples_checked=20, passed=true, 最大特征差={max_diff:.6e} (<1e-5), "
        f"20/20 feature_ok/pred_match/topk_match"
        if passed
        else "问题: " + "; ".join(problems[:10])
    )
    return passed, detail, [rel_display(path, ctx.repo_root)]


def check_path_leak_rename(ctx: Context) -> CheckResult:
    path = ctx.artifacts / "acceptance" / "path_leak_rename_test.json"
    data, err = load_json_file(path)
    if data is None:
        return False, err or "无法读取 path_leak_rename_test.json", [rel_display(path, ctx.repo_root)]
    problems: List[str] = []
    diff = data.get("max_abs_feature_diff")
    if diff is None or abs(float(diff)) > 1e-12:
        problems.append(f"max_abs_feature_diff={diff} (期望 0)")
    if data.get("same_pred_label") is not True:
        problems.append(f"same_pred_label={data.get('same_pred_label')}")
    if data.get("passed") is not True:
        problems.append(f"passed={data.get('passed')}")
    passed = not problems
    detail = (
        f"source_sample_id={data.get('source_sample_id')}, max_abs_feature_diff={diff}, "
        f"same_pred_label={data.get('same_pred_label')}, passed={data.get('passed')}"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [rel_display(path, ctx.repo_root)]


# ---------------------------------------------------------------------------
# 9. 操控台
# ---------------------------------------------------------------------------
def check_console_ui_html(ctx: Context) -> CheckResult:
    try:
        from rose_detect.console_ui import build_html
    except Exception as exc:  # noqa: BLE001
        return False, f"无法导入 rose_detect.console_ui.build_html: {type(exc).__name__}: {exc}", []
    try:
        html_text = build_html()
    except Exception as exc:  # noqa: BLE001
        return False, f"build_html() 抛出异常: {type(exc).__name__}: {exc}", []
    problems: List[str] = []
    for kw in CONSOLE_UI_KEYWORDS:
        if kw not in html_text:
            problems.append(f"缺少关键字: {kw}")
    counts = {
        "http://": html_text.count("http://"),
        "https://": html_text.count("https://"),
        "<script src=": html_text.count("<script src="),
    }
    for key, val in counts.items():
        if val != 0:
            problems.append(f"{key} 出现 {val} 次 (期望 0)")
    passed = not problems
    detail = (
        f"build_html() 长度={len(html_text)} 字符；7 个关键字全部存在；"
        f"http://=0, https://=0, <script src=0"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, ["rose_detect/console_ui.py::build_html"]


def check_screenshots(ctx: Context) -> CheckResult:
    problems: List[str] = []
    evidence: List[str] = []
    for name in SCREENSHOT_NAMES:
        path = ctx.repo_root / "docs" / "screenshots" / name
        evidence.append(rel_display(path, ctx.repo_root))
        if not path.is_file():
            problems.append(f"缺少 {name}")
            continue
        raw = path.read_bytes()
        if len(raw) < 8 or raw[:8] != PNG_MAGIC:
            problems.append(f"{name} 不是合法 PNG（前 8 字节={raw[:8].hex()}）")
        if len(raw) == 0:
            problems.append(f"{name} 为空")
    passed = not problems
    detail = (
        f"6 张截图全部存在且 PNG 魔数正确: {len(SCREENSHOT_NAMES)}/6"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, evidence


def check_console_report(ctx: Context) -> CheckResult:
    path = ctx.artifacts / "console_reports" / "rose_leaf_detection_report_latest.html"
    text, err = read_text_file(path)
    if text is None:
        return False, err or "无法读取检测报告", [rel_display(path, ctx.repo_root)]
    problems: List[str] = []
    for kw in ("黑斑病", "霜霉病", "干叶", "健康叶", "虫孔"):
        if kw not in text:
            problems.append(f"缺少中文类名 {kw}")
    if "叶容量 = 16" not in text:
        problems.append("缺少“叶容量 = 16”")
    for key in ("http://", "https://", "<script src="):
        n = text.count(key)
        if n != 0:
            problems.append(f"{key} 出现 {n} 次 (期望 0)")
    passed = not problems
    detail = (
        f"报告存在，{len(text)} 字符；五类中文名全部存在；“叶容量 = 16”存在；"
        f"http://=0, https://=0, <script src=0"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [rel_display(path, ctx.repo_root)]


# ---------------------------------------------------------------------------
# 10. 技术仪表盘与 SPEC
# ----------------------------------------------------------------
def check_dashboard_log_match(ctx: Context) -> CheckResult:
    dashboard = ctx.artifacts / "report" / "dashboard.html"
    log_path = ctx.artifacts / "logs" / "build_report.log"
    if not dashboard.is_file():
        return False, f"文件不存在: {dashboard}", [rel_display(dashboard, ctx.repo_root)]
    log_data, err = load_json_file(log_path)
    if log_data is None:
        return False, err or "无法读取 build_report.log", [rel_display(log_path, ctx.repo_root)]
    raw = dashboard.read_bytes()
    problems: List[str] = []
    if int(log_data.get("bytes", -1)) != len(raw):
        problems.append(f"log.bytes={log_data.get('bytes')} != 实际 {len(raw)}")
    actual_sha = sha256_bytes(raw)
    if log_data.get("sha256") != actual_sha:
        problems.append(f"log.sha256={log_data.get('sha256')} != 实际 {actual_sha}")
    passed = not problems
    detail = (
        f"dashboard bytes={len(raw)}, sha256={actual_sha}，与 build_report.log 完全一致"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [
        rel_display(dashboard, ctx.repo_root),
        rel_display(log_path, ctx.repo_root),
    ]


def check_dashboard_content(ctx: Context) -> CheckResult:
    path = ctx.artifacts / "report" / "dashboard.html"
    text, err = read_text_file(path)
    if text is None:
        return False, err or "无法读取 dashboard.html", [rel_display(path, ctx.repo_root)]
    sections = len(re.findall(r"<section\b", text))
    images = len(re.findall(r'src="data:image/[A-Za-z0-9.+-]+;base64,', text))
    external = {
        "http://": text.count("http://"),
        "https://": text.count("https://"),
        "<script src=": text.count("<script src="),
    }
    problems: List[str] = []
    if sections != 10:
        problems.append(f"sections={sections} (期望 10)")
    if images != 33:
        problems.append(f"base64 images={images} (期望 33)")
    for key, val in external.items():
        if val != 0:
            problems.append(f"{key} 出现 {val} 次 (期望 0)")
    passed = not problems
    detail = (
        f"sections=10, base64 图=33, http://=0, https://=0, <script src=0"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [rel_display(path, ctx.repo_root)]


def check_spec_integrity(ctx: Context) -> CheckResult:
    path = ctx.repo_root / "docs" / "SPEC.md"
    if not path.is_file():
        return False, f"文件不存在: {path}", [rel_display(path, ctx.repo_root)]
    raw = path.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    lines = len(text.splitlines())
    actual_sha = sha256_bytes(raw)
    problems: List[str] = []
    if len(raw) != SPEC_EXPECTED_BYTES:
        problems.append(f"bytes={len(raw)} (期望 {SPEC_EXPECTED_BYTES})")
    if lines != SPEC_EXPECTED_LINES:
        problems.append(f"lines={lines} (期望 {SPEC_EXPECTED_LINES})")
    if actual_sha != SPEC_EXPECTED_SHA256:
        problems.append(f"sha256={actual_sha} (期望 {SPEC_EXPECTED_SHA256})")
    passed = not problems
    detail = (
        f"lines={lines}, bytes={len(raw)}, sha256={actual_sha}"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [rel_display(path, ctx.repo_root)]


# ---------------------------------------------------------------------------
# 11. 交付文档
# ---------------------------------------------------------------------------
def check_readme_docs(ctx: Context) -> CheckResult:
    path = ctx.repo_root / "README.md"
    text, err = read_text_file(path)
    if text is None:
        return False, err or "无法读取 README.md", [rel_display(path, ctx.repo_root)]
    problems: List[str] = []
    if "如何编译、如何使用" not in text:
        problems.append("缺少“如何编译、如何使用”")
    for needle in ("scripts\\build.ps1", "scripts/build.sh", "rose-console.cmd"):
        if needle not in text:
            problems.append(f"缺少 {needle}")
    passed = not problems
    detail = (
        "README 含“如何编译、如何使用”与 scripts\\build.ps1、scripts/build.sh、rose-console.cmd"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, [rel_display(path, ctx.repo_root)]


def check_dual_platform_manual(ctx: Context) -> CheckResult:
    path = ctx.repo_root / "docs" / "DUAL_PLATFORM_USER_MANUAL.md"
    text, err = read_text_file(path)
    if text is None:
        return False, err or "无法读取 DUAL_PLATFORM_USER_MANUAL.md", [rel_display(path, ctx.repo_root)]
    passed = "零命令上手" in text
    detail = (
        "含“零命令上手”"
        if passed
        else "缺少“零命令上手”"
    )
    return passed, detail, [rel_display(path, ctx.repo_root)]


def check_optimization_report(ctx: Context) -> CheckResult:
    path = ctx.repo_root / "docs" / "OPTIMIZATION_REPORT.md"
    text, err = read_text_file(path)
    if text is None:
        return False, err or "无法读取 OPTIMIZATION_REPORT.md", [rel_display(path, ctx.repo_root)]
    passed = "可视化操控台" in text
    detail = "含“可视化操控台”" if passed else "缺少“可视化操控台”"
    return passed, detail, [rel_display(path, ctx.repo_root)]


def check_course_report_files(ctx: Context) -> CheckResult:
    md = ctx.repo_root / "docs" / "COURSE_DESIGN_REPORT.md"
    docx = ctx.repo_root / "docs" / "COURSE_DESIGN_REPORT.docx"
    missing: List[str] = []
    if not md.is_file() or md.stat().st_size == 0:
        missing.append("docs/COURSE_DESIGN_REPORT.md")
    if not docx.is_file() or docx.stat().st_size == 0:
        missing.append("docs/COURSE_DESIGN_REPORT.docx")
    passed = not missing
    if passed:
        detail = (
            f"COURSE_DESIGN_REPORT.md={md.stat().st_size} bytes, "
            f"COURSE_DESIGN_REPORT.docx={docx.stat().st_size} bytes"
        )
    else:
        detail = (
            "缺失或为空: "
            + ", ".join(missing)
            + "（等待并发 Worker 生成课程设计报告；生成后重跑本脚本即可）"
        )
    evidence = [
        rel_display(p, ctx.repo_root) for p in (md, docx) if p.is_file()
    ]
    return passed, detail, evidence


def check_engineer_notes(ctx: Context) -> CheckResult:
    path = ctx.repo_root / "docs" / "ENGINEER_TECHNICAL_NOTES.md"
    if not path.is_file() or path.stat().st_size == 0:
        return False, (
            "缺失或为空: docs/ENGINEER_TECHNICAL_NOTES.md"
            "（等待并发 Worker 生成给工程师的技术说明；生成后重跑本脚本即可）"
        ), []
    return True, f"存在，{path.stat().st_size} bytes", [rel_display(path, ctx.repo_root)]


def check_markdown_links(ctx: Context) -> CheckResult:
    files: List[Path] = []
    readme = ctx.repo_root / "README.md"
    if readme.is_file():
        files.append(readme)
    docs_dir = ctx.repo_root / "docs"
    if docs_dir.is_dir():
        files.extend(sorted(docs_dir.glob("*.md")))
    if not files:
        return False, "未找到 README.md 或 docs/*.md", []
    missing: List[str] = []
    total = 0
    for p in files:
        text, err = read_text_file(p)
        if text is None:
            missing.append(f"{rel_display(p, ctx.repo_root)}: {err}")
            continue
        for target in collect_markdown_links(text):
            total += 1
            cand = (p.parent / target)
            if not cand.exists():
                missing.append(f"{rel_display(p, ctx.repo_root)} -> {target}")
    passed = not missing
    detail = (
        f"检查 {len(files)} 个 Markdown 文件、{total} 个本地链接，全部存在"
        if passed
        else f"检查 {total} 个本地链接，缺失 {len(missing)} 个: " + "; ".join(missing[:10])
    )
    return passed, detail, [rel_display(p, ctx.repo_root) for p in files]


# ---------------------------------------------------------------------------
# 12. Release
# ---------------------------------------------------------------------------
def check_release_binaries(ctx: Context) -> CheckResult:
    win = ctx.artifacts / "release" / "bin" / "win" / "rose_engine.exe"
    linux = ctx.artifacts / "release" / "bin" / "linux" / "rose_engine"
    problems: List[str] = []
    evidence: List[str] = []
    for label, path, magic in (
        ("Windows PE", win, b"MZ"),
        ("Linux ELF", linux, b"\x7fELF"),
    ):
        evidence.append(rel_display(path, ctx.repo_root))
        if not path.is_file():
            problems.append(f"缺少 {label} 文件: {rel_display(path, ctx.repo_root)}")
            continue
        head = path.read_bytes()[: len(magic)]
        if head != magic:
            problems.append(f"{label} 文件头={head.hex()} (期望 {magic.hex()})")
    passed = not problems
    detail = (
        f"Windows PE32+ 魔数 MZ 正确；Linux ELF 魔数 7f454c46 正确；"
        f"win={win.stat().st_size if win.is_file() else 'N/A'} bytes, "
        f"linux={linux.stat().st_size if linux.is_file() else 'N/A'} bytes"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, evidence


def check_release_manifest(ctx: Context) -> CheckResult:
    path = ctx.artifacts / "release" / "RELEASE_MANIFEST.json"
    data, err = load_json_file(path)
    if data is None:
        return False, (
            (err or "无法读取 RELEASE_MANIFEST.json")
            + "（等待并发 Worker 生成 Release 清单；生成后重跑本脚本即可）"
        ), [rel_display(path, ctx.repo_root)]
    passed = isinstance(data, dict) and data.get("schema") == "rose_detect.release_manifest.v1"
    detail = (
        f"schema={data.get('schema')}, built_at={data.get('built_at')}, "
        f"engines={list((data.get('engines') or {}).keys())}"
        if passed
        else f"schema={data.get('schema') if isinstance(data, dict) else type(data).__name__} (期望 rose_detect.release_manifest.v1)"
    )
    return passed, detail, [rel_display(path, ctx.repo_root)]


# ---------------------------------------------------------------------------
# 13. 报告模板符合性
# ---------------------------------------------------------------------------
def _load_report_text(ctx: Context) -> Tuple[Optional[str], Optional[str]]:
    path = ctx.repo_root / "docs" / "COURSE_DESIGN_REPORT.md"
    if not path.is_file():
        return None, (
            "docs/COURSE_DESIGN_REPORT.md 不存在"
            "（等待并发 Worker 生成课程设计报告；生成后重跑本脚本即可）"
        )
    return read_text_file(path)


def check_report_scheme_three(ctx: Context) -> CheckResult:
    text, err = _load_report_text(ctx)
    if text is None:
        return False, err or "无法读取课程设计报告", []
    problems: List[str] = []
    if "方案三" not in text:
        problems.append("缺少“方案三”")
    for forbidden in REPORT_FORBIDDEN_SCHEME_PAGES:
        if forbidden in text:
            problems.append(f"仍包含不应保留的勾选页/专页标记: {forbidden}")
    if text.count("仅选本方案的组保留本页") > 1:
        problems.append(
            f"“仅选本方案的组保留本页”出现 {text.count('仅选本方案的组保留本页')} 次（应仅保留方案三专页）"
        )
    if "4　核心算法设计与验证　／　方案三" not in text:
        problems.append("缺少“4　核心算法设计与验证　／　方案三”专页标题")
    passed = not problems
    detail = (
        "报告含方案三专页；不含方案一/方案二勾选页或专页；仅选本方案的组保留本页不超过 1 次"
        if passed
        else "问题: " + "; ".join(problems)
    )
    return passed, detail, ["docs/COURSE_DESIGN_REPORT.md"]


def check_report_sections(ctx: Context) -> CheckResult:
    text, err = _load_report_text(ctx)
    if text is None:
        return False, err or "无法读取课程设计报告", []
    missing = [kw for kw in REPORT_SECTION_KEYWORDS if kw not in text]
    passed = not missing
    detail = (
        f"模板要求的 {len(REPORT_SECTION_KEYWORDS)} 个章节标题全部存在"
        if passed
        else f"缺少章节标题: {missing}"
    )
    return passed, detail, ["docs/COURSE_DESIGN_REPORT.md"]


def check_report_no_template_prompts(ctx: Context) -> CheckResult:
    text, err = _load_report_text(ctx)
    if text is None:
        return False, err or "无法读取课程设计报告", []
    found = [p for p in REPORT_FORBIDDEN_PROMPTS if p in text]
    passed = not found
    detail = (
        "未残留模板提示（“〔概括五分类任务”、“建议完成实验后填写”均不存在）"
        if passed
        else f"仍残留模板提示: {found}"
    )
    return passed, detail, ["docs/COURSE_DESIGN_REPORT.md"]


# ---------------------------------------------------------------------------
# 检查清单
# ---------------------------------------------------------------------------
CHECKS: Tuple[Tuple[str, str, CheckFn], ...] = (
    (
        "D01_accounting_totals",
        "数据：accounting totals received=2458, excluded=5, train_orig=1717, val=246, test=490, train_aug=6868, manifest_rows=9321",
        check_accounting_totals,
    ),
    (
        "D02_accounting_per_class_received",
        "数据：每类 received 335/316/712/668/427 且五类中英文名正确",
        check_accounting_per_class_received,
    ),
    (
        "D03_accounting_conservation",
        "数据：每类 received-excluded=train_orig+val+test；train_aug=4×train_orig；per_class 求和与 totals 一致；VAL/TEST 增强=0",
        check_accounting_conservation,
    ),
    (
        "D04_manifest_structure",
        "数据：manifest 9321 行；VAL/TEST 无增强；同源原子性；sample_id 连续；split 与每类计数正确",
        check_manifest_structure,
    ),
    (
        "D05_manifest_black_sport_label",
        "数据：Black Sport 行全部 label_id=0 / label_en=Black Spot",
        check_manifest_black_sport,
    ),
    (
        "F01_feature_bank_traditional",
        "特征库：traditional 轨存在可读，track_id=1，9321 行，64 维，与 manifest 对齐",
        lambda ctx: _check_bank(ctx, "traditional", FEATURE_BANKS[0][1], 1, 64),
    ),
    (
        "F02_feature_bank_deep_frozen",
        "特征库：deep_frozen 轨存在可读，track_id=2，9321 行，768 维，与 manifest 对齐",
        lambda ctx: _check_bank(ctx, "deep_frozen", FEATURE_BANKS[1][1], 2, 768),
    ),
    (
        "F03_feature_bank_deep_trained",
        "特征库：deep_trained 轨存在可读，track_id=3，9321 行，256 维，与 manifest 对齐且单位范数",
        lambda ctx: _check_bank(ctx, "deep_trained", FEATURE_BANKS[2][1], 3, 256),
    ),
    (
        "E01_engine_version",
        "C11 引擎：rose_engine version exit 0",
        check_engine_version,
    ),
    (
        "E02_engine_test_ds",
        "C11 引擎：rose_engine test-ds exit 0 且 total=passed=34 failed=0",
        check_engine_test_ds,
    ),
    (
        "E03_engine_test_ae_20",
        "C11 引擎：test-ae --e-dist 2.0 --trace，K=3→1 霜霉病，K=1→3 健康叶",
        check_engine_test_ae_20,
    ),
    (
        "E04_engine_test_ae_15",
        "C11 引擎：test-ae --e-dist 1.5，K=3→1 霜霉病且 tie_break_level=3",
        check_engine_test_ae_15,
    ),
    (
        "S01_c11_structure_symbols",
        "实现结构：c/src 与 c/include 含 SampleSeqList、SampleHashIndex、TopKMaxHeap、MetricBallTree、ConfusionGraph、FeatureBank、FeatureScaler、FW-KkNN",
        check_c11_structure_symbols,
    ),
    (
        "S02_console_files",
        "实现结构：tests/test_console.py、rose_detect/console.py、rose_detect/console_ui.py 存在",
        check_console_files,
    ),
    (
        "V01_val_selection",
        "VAL：14 组网格，best K=1 / beta=0.0 / accuracy≈0.9959349593495935",
        check_val_selection,
    ),
    (
        "X01_exp1_tracks",
        "实验一：4 条轨道（traditional 64、deep_frozen 768、deep_trained 256、deep_trained_orig_only 256），正确数 450/481/489/489，total 490",
        check_exp1_tracks,
    ),
    (
        "X02_exp1_confusion_matrices",
        "实验一：traditional 与 deep_trained 混淆矩阵 CSV 存在，行合计与 manifest TEST 每类一致，对角线与正确数一致",
        check_exp1_confusion_matrices,
    ),
    (
        "X03_exp1_misclassified",
        "实验一：traditional 40 条误分、deep_trained 1 条（sample_id 2423，4→3）",
        check_exp1_misclassified,
    ),
    (
        "P01_exp2_equivalence",
        "实验二：verify_equiv 等价校验通过（differences/prediction_mismatches/topk_mismatches 均为 0）",
        check_exp2_equivalence,
    ),
    (
        "P02_exp2_bench_trials",
        "实验二：bench 含 linear/balltree 各 3 trials、median、avg_dist_calcs、nodes_visited、nodes_pruned、points_pruned_annular、prune_rate、equivalence_gate.passed=true 且 differences=0",
        check_exp2_bench_trials,
    ),
    (
        "P03_exp2_aux_and_memory",
        "实验二：aux_a_lookup、aux_b_topk、scaling、memory_bytes 存在且字段完整",
        check_exp2_aux_and_memory,
    ),
    (
        "B01_predict_one",
        "单图：pred_label=0、Black Spot、黑斑病、compare_modes.equivalence 以 PASS 开头且 0 diffs、neighbors[0].sample_id=22",
        check_predict_one,
    ),
    (
        "B02_predict_batch",
        "批量：490 张、489 正确、accuracy=0.9979591836734694、行合计 [67,63,142,134,84]、唯一误判 2423（R02422，4→3）",
        check_predict_batch,
    ),
    (
        "B03_online_offline_consistency",
        "批量：online_offline_consistency 20 张 passed=True",
        check_online_offline_consistency,
    ),
    (
        "B04_path_leak_rename_test",
        "防泄露：path_leak_rename_test 最大特征差 0 且预测一致",
        check_path_leak_rename,
    ),
    (
        "C01_console_ui_html",
        "操控台：build_html() 含 7 个关键字且无 http://、https://、<script src=",
        check_console_ui_html,
    ),
    (
        "C02_screenshots",
        "操控台：docs/screenshots/ 6 张 PNG 存在且 PNG 魔数正确",
        check_screenshots,
    ),
    (
        "C03_console_report",
        "操控台：仓库示例报告存在，含五类中文名、“叶容量 = 16”，无 http://、https://、<script src=",
        check_console_report,
    ),
    (
        "T01_dashboard_log_match",
        "技术仪表盘：dashboard.html 与 build_report.log 的 bytes/sha256 一致",
        check_dashboard_log_match,
    ),
    (
        "T02_dashboard_content",
        "技术仪表盘：10 sections、33 张 base64 图、0 外链",
        check_dashboard_content,
    ),
    (
        "T03_spec_integrity",
        "SPEC：docs/SPEC.md 754 行、82,077 bytes、SHA-256 b648b0acd5524032a4ca346748c8b64ec0d0c381f799a28c4fd20b5b7cb31d37",
        check_spec_integrity,
    ),
    (
        "M01_readme_build_use",
        "交付文档：README 含“如何编译、如何使用”及 scripts\\build.ps1、scripts/build.sh、rose-console.cmd",
        check_readme_docs,
    ),
    (
        "M02_manual_zero_command",
        "交付文档：docs/DUAL_PLATFORM_USER_MANUAL.md 含“零命令上手”",
        check_dual_platform_manual,
    ),
    (
        "M03_optimization_console",
        "交付文档：docs/OPTIMIZATION_REPORT.md 含“可视化操控台”",
        check_optimization_report,
    ),
    (
        "M04_course_report_files",
        "交付文档：docs/COURSE_DESIGN_REPORT.md 与 docs/COURSE_DESIGN_REPORT.docx 存在且非空",
        check_course_report_files,
    ),
    (
        "M05_engineer_notes",
        "交付文档：docs/ENGINEER_TECHNICAL_NOTES.md 存在且非空",
        check_engineer_notes,
    ),
    (
        "M06_markdown_links",
        "交付文档：README + docs/*.md 本地 Markdown 链接无缺失（排除行内代码/代码块）",
        check_markdown_links,
    ),
    (
        "R01_release_binaries",
        "Release：Windows rose_engine.exe 为 PE（MZ）且 Linux rose_engine 为 ELF（7f454c46）",
        check_release_binaries,
    ),
    (
        "R02_release_manifest",
        "Release：artifacts/release/RELEASE_MANIFEST.json 存在且 schema=rose_detect.release_manifest.v1",
        check_release_manifest,
    ),
    (
        "RP01_report_scheme_three",
        "报告模板：报告含方案三专页，不含方案一/方案二勾选页或专页",
        check_report_scheme_three,
    ),
    (
        "RP02_report_sections",
        "报告模板：包含 15 个模板章节标题关键字",
        check_report_sections,
    ),
    (
        "RP03_report_no_template_prompts",
        "报告模板：不包含“〔概括五分类任务”、“建议完成实验后填写”",
        check_report_no_template_prompts,
    ),
)


def main(argv: Optional[Sequence[str]] = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(
        description="课程设计要求自动验收（只读核查 + 真实命令）"
    )
    parser.add_argument("--repo-root", default=DEFAULT_REPO_ROOT, help="仓库根目录（默认 .）")
    parser.add_argument("--artifacts", default=DEFAULT_ARTIFACTS, help="artifacts 目录（默认 artifacts）")
    parser.add_argument("--out", default=DEFAULT_OUT, help="输出 JSON 路径")
    args = parser.parse_args(argv)

    repo_root = Path(args.repo_root).expanduser().resolve()
    artifacts = Path(args.artifacts).expanduser()
    if not artifacts.is_absolute():
        artifacts = repo_root / artifacts
    artifacts = artifacts.resolve()
    out_path = Path(args.out).expanduser()
    if not out_path.is_absolute():
        out_path = repo_root / out_path
    out_path = out_path.resolve()

    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))

    ctx = Context(repo_root, artifacts)
    checks: List[Dict[str, Any]] = []
    for cid, requirement, fn in CHECKS:
        try:
            passed, detail, evidence = fn(ctx)
            passed = bool(passed)
            detail = str(detail)
            evidence = [str(e) for e in (evidence or [])]
        except Exception as exc:  # noqa: BLE001
            passed = False
            detail = f"检查异常：{type(exc).__name__}: {exc}"
            evidence = []
        checks.append(
            {
                "id": cid,
                "requirement": requirement,
                "passed": passed,
                "detail": detail,
                "evidence": evidence,
            }
        )
        tag = "[PASS]" if passed else "[FAIL]"
        print(f"{tag} {cid} — {detail}")
        sys.stdout.flush()

    passed_count = sum(1 for c in checks if c["passed"])
    failed_count = len(checks) - passed_count
    overall = failed_count == 0
    report = {
        "schema": SCHEMA,
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "repo_root": str(repo_root),
        "artifacts": str(artifacts),
        "passed": overall,
        "passed_count": passed_count,
        "failed_count": failed_count,
        "total": len(checks),
        "checks": checks,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(
        f"[SUMMARY] total={len(checks)} passed={passed_count} failed={failed_count} "
        f"overall={'PASS' if overall else 'FAIL'}"
    )
    print(f"[OUTPUT] {out_path}")
    return 0 if overall else 1


if __name__ == "__main__":
    raise SystemExit(main())
