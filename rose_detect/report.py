"""Offline, self-contained HTML delivery dashboard for the rose leaf disease system.

The report module collects every measured artifact produced by the pipeline
(data governance, encoder fine-tuning, VAL model selection, experiment 1,
experiment 2, single/batch prediction, C11 engine evidence and acceptance),
and renders them into a single offline HTML file with all CSS inline and all
figures embedded as ``data:image/...;base64,`` URIs.

Public API
-----------
``collect_report_data(artifacts_dir) -> dict``
    Read every available artifact and return a JSON-serializable summary that
    keeps the original numeric values untouched (no rounding or rewriting).
``render_dashboard_html(data, artifacts_dir) -> str``
    Render the complete standalone HTML document.
``build_dashboard(artifacts_dir, out_path) -> Path``
    Collect, render and write the UTF-8 LF HTML file, returning its path.

Missing files or malformed inputs never raise: the renderer shows
``（未提供）`` for the affected fields.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import html
import json
import re
from collections import Counter
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .constants import CLASS_SPECS, NUM_CLASSES, TRACK_ID_BY_NAME, label_zh

__all__ = [
    "MISSING_TEXT",
    "REPORT_TITLE",
    "REPORT_SCHEME",
    "SECTION_SPECS",
    "SECTION_ORDER",
    "SECTION_TITLES",
    "FIGURE_SPECS",
    "collect_report_data",
    "render_dashboard_html",
    "build_dashboard",
]

MISSING_TEXT = "（未提供）"
REPORT_TITLE = "基于机器视觉的玫瑰花叶病虫害检测系统 · 可视化交付报告"
REPORT_SCHEME = "方案三"

SECTION_SPECS: List[Tuple[str, str]] = [
    ("overview", "总览与核心指标"),
    ("data-governance", "数据治理"),
    ("encoder-features", "编码器与特征"),
    ("val-selection", "VAL 选参"),
    ("exp1-features", "实验一：特征轨道对比"),
    ("exp2-bench", "实验二：检索与数据结构基准"),
    ("predict-batch", "单图预测与批量评测"),
    ("c11-evidence", "C11 引擎与证据"),
    ("acceptance-optimization", "验收与优化"),
    ("file-index", "文件索引"),
]
SECTION_ORDER: List[str] = [sid for sid, _ in SECTION_SPECS]
SECTION_TITLES: Dict[str, str] = dict(SECTION_SPECS)

# (key, title, caption, candidate relative paths)
FIGURE_SPECS: List[Tuple[str, str, str, List[str]]] = [
    (
        "fig_exp1_accuracy",
        "图 · 实验一：各特征轨道 accuracy 与 macro_recall 对比",
        "4 条特征轨道的准确率与宏平均召回率分组柱状图（数值标注为原始 JSON 值）。",
        ["evidence/fig_exp1_accuracy.png", "exp1/figures/fig_exp1_accuracy.png"],
    ),
    (
        "fig_confusion_pair",
        "图 · 双 5×5 混淆矩阵热力图对比",
        "传统特征（64 维） vs 深度度量特征（256 维），行=真实类别，列=预测类别。",
        ["evidence/fig_confusion_pair.png", "exp1/figures/fig_confusion_pair.png"],
    ),
    (
        "fig2_exp2_bench",
        "图 2 · 实验二：等价数据结构多维对比",
        "主实验 / 辅实验 A,B / 多规模趋势 / 内存字节构成 / 等价门禁。",
        ["evidence/fig2_exp2_bench.png", "exp2/figures/fig2_exp2_bench.png"],
    ),
    (
        "fig3_single_prediction",
        "图 3 · 单图在线预测复合演示",
        "原图 + 预测类别 + Top-K 近邻 + 五类 score/votes。",
        ["evidence/fig3_single_prediction.png", "predict_one/fig3_single_prediction.png"],
    ),
    (
        "fig1_system_flow",
        "图 1 · 系统总体流程",
        "Python 数据治理 / 度量微调 / 三轨特征库 → 独立 C11 进程 rose_engine → 可解释输出。",
        ["evidence/fig1_system_flow.png"],
    ),
    (
        "figS1_balltree_state",
        "图 S1 · MetricBallTree 插入前后状态对比",
        "分区完备互斥 · 双边环形包围 · 叶容量约束（invariants_ok 对照）。",
        ["evidence/figS1_balltree_state.png"],
    ),
    (
        "figS2_heap_state",
        "图 S2 · TopKMaxHeap 满堆替换下沉与等距拒绝对照",
        "replace + sift_down 与等距 reject 的堆数组对照。",
        ["evidence/figS2_heap_state.png"],
    ),
    (
        "figA1_ae_flow",
        "图 A1 · TopKMaxHeap 与 FW-KkNN 分支流程",
        "步骤 01–04 + A–E 实测（K=3 / K=1 / e-dist=1.5）。",
        ["evidence/figA1_ae_flow.png"],
    ),
]

EXCLUSION_REASON_ZH: Dict[str, str] = {
    "P1_UNMAPPED_LABEL": "未映射标签",
    "P2_CORRUPT_IMAGE": "损坏图像",
    "P3_SHA256_LABEL_CONFLICT": "SHA-256 相同但标签冲突",
    "P4_SHA256_EXACT_DUP": "SHA-256 完全重复",
    "P5_HOMOLOGY_LABEL_CONFLICT": "同源聚类标签冲突",
}

VARIANT_STATUS_ZH: Dict[str, str] = {
    "present_changed": "变体存在但内容不同",
    "missing_in_variant": "变体中缺失",
    "extra_in_variant": "变体中多出",
}

META_FIELD_ZH: Dict[str, str] = {
    "format": "模型格式",
    "arch": "骨干网络",
    "version": "版本",
    "embedding_dim": "嵌入维度",
    "backbone_dim": "骨干输出维度",
    "train_mode": "训练模式",
    "device": "训练设备",
    "seed": "随机种子",
    "epochs_warmup": "预热轮数",
    "epochs_finetune": "微调轮数",
    "best_epoch": "最佳轮次",
    "best_stage": "最佳阶段",
    "best_val_acc": "最佳 VAL 准确率",
    "best_val_margin_ratio": "最佳 VAL margin_ratio",
    "train_rows": "训练样本数",
    "val_rows": "验证样本数",
    "test_rows_excluded_from_training": "排除出训练的 TEST 样本数",
    "preprocess": "预处理",
    "num_backbone_params": "骨干参数量",
    "num_neck_params": "投影颈参数量",
    "num_params_total": "总参数量",
    "checkpoint_sha256": "checkpoint SHA-256",
    "state_dict_sha256": "state_dict SHA-256",
    "created_at": "创建时间",
    "train_class_counts": "训练集各类计数",
    "class_weights_alpha": "类权重 alpha",
    "loss": "训练损失配置",
    "online_augmentation": "在线增强",
    "early_stopping_patience": "早停耐心",
    "margin_ratio_definition": "margin_ratio 定义",
    "val_acc_definition": "val_acc 定义",
    "test_rows_used_for_training": "TEST 是否用于训练",
    "test_rows_used_for_early_stopping": "TEST 是否用于早停",
    "head_strip_audit": "去头审计",
}

ACCEPTANCE_ITEM_ZH: Dict[str, str] = {
    "data_accounting_conservation_typo_and_train_only_aug": "数据账目守恒 / Black Sport 拼写归一 / 仅训练集增强",
    "feature_banks_binary_audit_and_manifest_alignment": "三轨特征库二进制审计与 manifest 对齐",
    "encoder_head_strip_and_source_compliance": "编码器去头审计与源码合规扫描",
    "val_grid_selection": "VAL 14 组网格选参",
    "path_leakage_rename_attack": "改名防泄露对抗验证",
    "c11_test_ds_and_test_ae": "C11 引擎 test-ds 与 test-ae（A–E）",
    "exp2_equivalence_and_native_bench": "实验二等价门禁与原生计时基准",
    "confusion_matrix_and_confusion_graph_closure": "混淆矩阵与 ConfusionGraph 守恒闭环",
    "online_offline_consistency_min20": "在线 / 离线 20 张一致性",
    "exp1_feature_comparison_and_train_gain": "实验一特征对比与训练增益",
    "figures_300dpi_non_empty": "300 DPI 插图非空且分辨率达标",
}

_KEY_FILES: List[str] = [
    "work_data/accounting.json",
    "work_data/split_manifest.csv",
    "work_data/excluded_audit.csv",
    "work_data/variant_diff.csv",
    "work_data/demo_samples/demo_samples.csv",
    "train_encoder/models/metric_encoder_metadata.json",
    "train_encoder/models/head_strip_audit.json",
    "train_encoder/models/train_log.json",
    "validate/validate_summary.json",
    "validate/selection_table.json",
    "validate/selection_table.csv",
    "validate/fit_scaler.json",
    "exp1/exp1_summary.json",
    "exp1/exp1_accuracy_table.csv",
    "exp1/exp1_flip_table.csv",
    "exp2/bench.json",
    "exp2/verify_equiv.json",
    "exp2/exp2_summary.json",
    "predict_one/pred_one.json",
    "predict_one/trace_one.json",
    "predict_batch/predict_batch.json",
    "predict_batch/confusion_matrix_test.csv",
    "predict_batch/confusion_graph.json",
    "predict_batch/cm_verification.json",
    "predict_batch/online_offline_consistency.json",
    "predict_batch/filter_pair_4_3.csv",
    "predict_batch/graph_analyze.json",
    "evidence/evidence_index.json",
    "evidence/c11_test_ds.json",
    "evidence/c11_test_ae.json",
    "evidence/asan_ubsan_run.txt",
    "evidence/head_strip_static_audit.json",
    "evidence/source_compliance_audit.json",
    "acceptance/acceptance_report.json",
    "acceptance/path_leak_rename_test.json",
    "features/traditional/feature_audit_traditional.json",
    "features/deep_frozen/feature_audit_deep_frozen.json",
    "features/deep_trained/feature_audit_deep_trained.json",
]


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------


def _dig(obj: Any, *keys: Any, default: Any = None) -> Any:
    cur = obj
    for key in keys:
        if isinstance(cur, Mapping):
            if key in cur:
                cur = cur[key]
            else:
                return default
        elif isinstance(cur, (list, tuple)) and isinstance(key, int):
            if -len(cur) <= key < len(cur):
                cur = cur[key]
            else:
                return default
        else:
            return default
    return cur


def _dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _as_float(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    if out != out or out in (float("inf"), float("-inf")):
        return None
    return out


def _ratio(numerator: Any, denominator: Any) -> Optional[float]:
    num = _as_float(numerator)
    den = _as_float(denominator)
    if num is None or den is None or den == 0:
        return None
    return num / den


def _pct(value: Any) -> Optional[float]:
    """Convert a 0..1 fraction to percent; leave values already > 1 unchanged."""
    v = _as_float(value)
    if v is None:
        return None
    return v * 100.0 if 0.0 <= v <= 1.0 else v


def _fmt_pct(value: Any, digits: int = 4) -> str:
    pct = _pct(value)
    if pct is None:
        return MISSING_TEXT
    return f"{pct:.{digits}f}%"


def _fmt_beta(value: Any) -> str:
    v = _as_float(value)
    if v is None:
        return MISSING_TEXT if value is None else _fmt(value)
    if float(v).is_integer():
        return f"{v:.1f}"
    return repr(v)


def _fmt(value: Any) -> str:
    if value is None:
        return MISSING_TEXT
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if value != value:
            return "NaN"
        if value == float("inf"):
            return "inf"
        if value == float("-inf"):
            return "-inf"
        return str(value)
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


class _Raw(str):
    """Marker for pre-escaped HTML fragments."""


_URL_SCHEME_RE = re.compile(r"(?i)(https?://)")


def _esc(value: Any) -> str:
    if isinstance(value, _Raw):
        return str(value)
    text = _fmt(value)
    out = html.escape(text, quote=True)
    out = _URL_SCHEME_RE.sub(lambda m: m.group(1).lower()[:-3] + "&#58;//", out)
    return out


def _bool_badge(value: Any, true_text: str = "通过", false_text: str = "失败") -> _Raw:
    if value is True:
        return _Raw(f'<span class="badge pass">{_esc(true_text)} · true</span>')
    if value is False:
        return _Raw(f'<span class="badge fail">{_esc(false_text)} · false</span>')
    return _Raw(f'<span class="badge neutral">{_esc(value)}</span>')


def _best_badge(value: Any) -> _Raw:
    if value is True:
        return _Raw('<span class="badge pass">最优 · true</span>')
    if value is False:
        return _Raw('<span class="badge neutral">非最优 · false</span>')
    return _Raw(f'<span class="badge neutral">{_esc(value)}</span>')


def _table(
    headers: Sequence[Any],
    rows: Sequence[Sequence[Any]],
    row_classes: Optional[Sequence[str]] = None,
    table_class: str = "data-table",
    caption: Optional[str] = None,
    table_id: Optional[str] = None,
) -> str:
    if not rows:
        return f'<p class="missing">{MISSING_TEXT}</p>'
    parts: List[str] = [f'<div class="table-wrap"><table class="{html.escape(table_class)}"']
    if table_id:
        parts.append(f' id="{html.escape(table_id)}"')
    parts.append(">")
    if caption:
        parts.append(f"<caption>{_esc(caption)}</caption>")
    parts.append("<thead><tr>")
    for header in headers:
        parts.append(f'<th scope="col">{_esc(header)}</th>')
    parts.append("</tr></thead><tbody>")
    for idx, row in enumerate(rows):
        cls = ""
        if row_classes and idx < len(row_classes) and row_classes[idx]:
            cls = row_classes[idx]
        parts.append(f'<tr class="{html.escape(cls)}">' if cls else "<tr>")
        for cell in row:
            if isinstance(cell, _Raw):
                parts.append(f"<td>{cell}</td>")
            else:
                parts.append(f"<td>{_esc(cell)}</td>")
        parts.append("</tr>")
    parts.append("</tbody></table></div>")
    return "".join(parts)


def _kv_table(rows: Sequence[Sequence[Any]], caption: Optional[str] = None) -> str:
    return _table(["字段", "值"], rows, caption=caption)


def _code_block(value: Any) -> str:
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, indent=2)
    return f'<pre class="code-block">{_esc(value)}</pre>'


def _details(title: str, inner_html: str, open_: bool = False) -> str:
    open_attr = " open" if open_ else ""
    return (
        f'<details class="raw"{open_attr}><summary>{_esc(title)}</summary>'
        f"{inner_html}</details>"
    )


def _json_details(obj: Any, title: str = "原始 JSON") -> str:
    return _details(title, _code_block(obj))


def _display_path(path: Path, artifacts_dir: Path) -> str:
    """Path relative to the artifacts directory parent when possible."""
    try:
        resolved = Path(path).resolve()
        base = Path(artifacts_dir).resolve().parent
        return resolved.relative_to(base).as_posix()
    except Exception:
        return Path(path).as_posix()


def _artifact_rel(path: Path, artifacts_dir: Path) -> Optional[str]:
    try:
        return Path(path).resolve().relative_to(Path(artifacts_dir).resolve()).as_posix()
    except Exception:
        return None


def _file_info(
    path: Path,
    artifacts_dir: Path,
    source: str = "computed",
    extra: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    info: Dict[str, Any] = {
        "path": _display_path(path, artifacts_dir),
        "rel_path": _artifact_rel(path, artifacts_dir),
        "exists": False,
        "bytes": None,
        "sha256": None,
        "source": source,
    }
    try:
        if path.is_file():
            raw = path.read_bytes()
            info["exists"] = True
            info["bytes"] = len(raw)
            info["sha256"] = hashlib.sha256(raw).hexdigest()
    except Exception:
        info["exists"] = False
    if extra:
        info.update(dict(extra))
    return info


def _mime_from_bytes(raw: bytes) -> str:
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


def _encode_image(path: Path) -> Optional[str]:
    try:
        if not path.is_file():
            return None
        raw = path.read_bytes()
    except Exception:
        return None
    mime = _mime_from_bytes(raw)
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}"


# ---------------------------------------------------------------------------
# Data collection
# ---------------------------------------------------------------------------


def collect_report_data(artifacts_dir: Path) -> Dict[str, Any]:
    """Collect every available artifact into one defensive summary dict."""
    root = Path(artifacts_dir)
    try:
        root_resolved = root.resolve()
    except Exception:
        root_resolved = root
    repo_root = root_resolved.parent
    missing: List[str] = []
    errors: List[Dict[str, str]] = []

    def note_missing(path: Path) -> None:
        disp = _display_path(path, root)
        if disp not in missing:
            missing.append(disp)

    def read_json(rel: str) -> Any:
        path = root / rel
        if not path.is_file():
            note_missing(path)
            return None
        try:
            with open(path, "r", encoding="utf-8-sig") as fh:
                return json.load(fh)
        except Exception as exc:  # noqa: BLE001 - defensive report collection
            errors.append(
                {"path": _display_path(path, root), "error": f"{type(exc).__name__}: {exc}"}
            )
            return None

    def read_csv(rel: str) -> Optional[List[Dict[str, str]]]:
        path = root / rel
        if not path.is_file():
            note_missing(path)
            return None
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as fh:
                return [dict(row) for row in csv.DictReader(fh)]
        except Exception as exc:  # noqa: BLE001
            errors.append(
                {"path": _display_path(path, root), "error": f"{type(exc).__name__}: {exc}"}
            )
            return None

    def read_text(rel: str) -> Optional[str]:
        path = root / rel
        if not path.is_file():
            note_missing(path)
            return None
        try:
            return path.read_text(encoding="utf-8-sig", errors="replace")
        except Exception as exc:  # noqa: BLE001
            errors.append(
                {"path": _display_path(path, root), "error": f"{type(exc).__name__}: {exc}"}
            )
            return None

    def read_repo_text(rel_to_repo: str) -> Optional[str]:
        candidates = [repo_root / rel_to_repo, root / rel_to_repo]
        for cand in candidates:
            if cand.is_file():
                try:
                    return cand.read_text(encoding="utf-8-sig", errors="replace")
                except Exception as exc:  # noqa: BLE001
                    errors.append(
                        {
                            "path": _display_path(cand, root),
                            "error": f"{type(exc).__name__}: {exc}",
                        }
                    )
                    return None
        note_missing(candidates[0])
        return None

    def repo_path(rel_to_repo: str) -> Path:
        first = repo_root / rel_to_repo
        if first.is_file():
            return first
        second = root / rel_to_repo
        if second.is_file():
            return second
        return first

    # --- work_data ---
    accounting = read_json("work_data/accounting.json")
    split_manifest_rows = read_csv("work_data/split_manifest.csv")
    excluded_audit_rows = read_csv("work_data/excluded_audit.csv")
    variant_diff_rows = read_csv("work_data/variant_diff.csv")
    demo_rows = read_csv("work_data/demo_samples/demo_samples.csv")

    # --- encoder ---
    encoder_metadata = read_json("train_encoder/models/metric_encoder_metadata.json")
    head_strip_audit = read_json("train_encoder/models/head_strip_audit.json")
    train_log = read_json("train_encoder/models/train_log.json")

    # --- validate ---
    validate_summary = read_json("validate/validate_summary.json")
    selection_table = read_json("validate/selection_table.json")
    selection_csv_rows = read_csv("validate/selection_table.csv")
    fit_scaler = read_json("validate/fit_scaler.json")

    # --- exp1 / exp2 ---
    exp1_summary = read_json("exp1/exp1_summary.json")
    exp1_accuracy_rows = read_csv("exp1/exp1_accuracy_table.csv")
    exp1_flip_rows = read_csv("exp1/exp1_flip_table.csv")
    bench = read_json("exp2/bench.json")
    verify_equiv = read_json("exp2/verify_equiv.json")
    exp2_summary = read_json("exp2/exp2_summary.json")

    # --- predict one / batch ---
    pred_one = read_json("predict_one/pred_one.json")
    trace_one = read_json("predict_one/trace_one.json")
    predict_batch = read_json("predict_batch/predict_batch.json")
    cm_csv_rows = read_csv("predict_batch/confusion_matrix_test.csv")
    confusion_graph = read_json("predict_batch/confusion_graph.json")
    cm_verification = read_json("predict_batch/cm_verification.json")
    online_offline = read_json("predict_batch/online_offline_consistency.json")
    filter_pair_rows = read_csv("predict_batch/filter_pair_4_3.csv")
    graph_analyze = read_json("predict_batch/graph_analyze.json")

    # --- evidence ---
    evidence_index = read_json("evidence/evidence_index.json")
    c11_test_ds = read_json("evidence/c11_test_ds.json")
    c11_test_ae = read_json("evidence/c11_test_ae.json")
    dump_vec_hash = read_json("evidence/dump_vec_hash.json")
    dump_vec_scan = read_json("evidence/dump_vec_scan.json")
    asan_text = read_text("evidence/asan_ubsan_run.txt")
    head_strip_static_audit = read_json("evidence/head_strip_static_audit.json")
    source_compliance_audit = read_json("evidence/source_compliance_audit.json")

    # --- acceptance ---
    acceptance_report = read_json("acceptance/acceptance_report.json")
    path_leak_rename_test = read_json("acceptance/path_leak_rename_test.json")

    # --- optional optimization outputs ---
    leaf_size_sweep = read_json("optimization/leaf_size_sweep.json")
    tta_ensemble_probe = read_json("optimization/tta_ensemble_probe.json")
    channels_last_probe = read_json("optimization/channels_last_probe.json")
    bench_before_distance_unroll = read_json(
        "optimization/bench_before_distance_unroll.json"
    )
    optimization_report_md = read_repo_text("docs/OPTIMIZATION_REPORT.md")
    critic_report_md = read_repo_text("docs/CRITIC_REPORT.md")
    critic_report_optimization_md = read_repo_text(
        "docs/CRITIC_REPORT_OPTIMIZATION.md"
    )
    delivery_record_md = read_repo_text("docs/DELIVERY_RECORD.md")

    # --- optional finished-system distribution status ---
    dist_status = read_json("dist/dist_status.json")

    # --- feature audits (three tracks) ---
    feature_audits: Dict[str, Any] = {}
    for track_name in ("traditional", "deep_frozen", "deep_trained"):
        feature_audits[track_name] = read_json(
            f"features/{track_name}/feature_audit_{track_name}.json"
        )

    # --- derived summaries (no rounding of original values) ---
    split_manifest_summary: Optional[Dict[str, Any]] = None
    if split_manifest_rows is not None:
        split_counts = Counter(str(r.get("split")) for r in split_manifest_rows)
        label_split_counts: Dict[str, Dict[str, int]] = {}
        for row in split_manifest_rows:
            label_key = str(row.get("label_id"))
            split_key = str(row.get("split"))
            label_split_counts.setdefault(label_key, {})
            label_split_counts[label_key][split_key] = (
                label_split_counts[label_key].get(split_key, 0) + 1
            )
        split_manifest_summary = {
            "rows": len(split_manifest_rows),
            "columns": list(split_manifest_rows[0].keys()) if split_manifest_rows else [],
            "split_counts": dict(split_counts),
            "label_split_counts": label_split_counts,
        }

    variant_diff_summary: Optional[Dict[str, Any]] = None
    if variant_diff_rows is not None:
        status_counts = Counter(str(r.get("variant_status")) for r in variant_diff_rows)
        raw_label_counts = Counter(str(r.get("raw_label")) for r in variant_diff_rows)
        examples: Dict[str, List[Dict[str, str]]] = {}
        for row in variant_diff_rows:
            status = str(row.get("variant_status"))
            bucket = examples.setdefault(status, [])
            if len(bucket) < 3:
                bucket.append(row)
        variant_diff_summary = {
            "total_rows": len(variant_diff_rows),
            "status_counts": dict(status_counts),
            "raw_label_counts": dict(raw_label_counts),
            "examples": examples,
        }

    demo_entries: List[Dict[str, Any]] = []
    if demo_rows is not None:
        demo_dir = root / "work_data" / "demo_samples"
        for row in demo_rows:
            entry: Dict[str, Any] = dict(row)
            raw_demo_path = str(row.get("demo_path") or "")
            filename = Path(raw_demo_path.replace("\\", "/")).name if raw_demo_path else ""
            if not filename:
                filename = f"{row.get('display_id', '')}.jpg"
            label_dir = str(row.get("label_en") or "").replace(" ", "_")
            candidates: List[Path] = []
            if label_dir:
                candidates.append(demo_dir / label_dir / filename)
            if raw_demo_path:
                norm = raw_demo_path.replace("\\", "/")
                candidates.append(demo_dir / Path(norm).parent.name / Path(norm).name)
            try:
                candidates.extend(sorted(demo_dir.glob(f"*/{filename}")))
            except OSError:
                pass
            found = next((c for c in candidates if c.is_file()), None)
            if found is not None:
                info = _file_info(found, root, source="computed")
                entry.update(
                    {
                        "path": info["path"],
                        "rel_path": info["rel_path"],
                        "exists": True,
                        "bytes": info["bytes"],
                        "sha256": info["sha256"],
                    }
                )
            else:
                fallback = candidates[0] if candidates else (demo_dir / label_dir / filename)
                entry.update(
                    {
                        "path": _display_path(fallback, root),
                        "rel_path": _artifact_rel(fallback, root),
                        "exists": False,
                        "bytes": None,
                        "sha256": None,
                    }
                )
            demo_entries.append(entry)

    # --- figures ---
    figures: Dict[str, Dict[str, Any]] = {}
    for fig_key, fig_title, fig_caption, candidates in FIGURE_SPECS:
        chosen: Optional[Path] = None
        for rel in candidates:
            cand = root / rel
            if cand.is_file():
                chosen = cand
                break
        if chosen is None:
            chosen = root / candidates[0]
            note_missing(chosen)
        info = _file_info(chosen, root, source="computed")
        info.update(
            {
                "key": fig_key,
                "title": fig_title,
                "caption": fig_caption,
                "candidates": list(candidates),
            }
        )
        figures[fig_key] = info

    # Discover any additional PNGs (deduplicated by content hash).
    extra_images: List[Dict[str, Any]] = []
    known_hashes = {f.get("sha256") for f in figures.values() if f.get("sha256")}
    if root.is_dir():
        # Auxiliary runtime/research directories are intentionally excluded from
        # the static dashboard: console scratch dirs are regenerated on demand
        # and analysis figures are indexed in the course evidence appendix.
        _auxiliary_dirs = {
            "console_outputs",
            "console_uploads",
            "console_reports",
            "analysis",
            # Release snapshot mirrors artifacts/release (acceptance JSONs,
            # rebuilt predict_one figure, logs). Those figures are copies of
            # the canonical ones above; after a rebuild their bytes differ
            # (PNG metadata) and must not surface as "extra images".
            "release",
        }
        for png_path in sorted(root.rglob("*.png")):
            if len(extra_images) >= 12:
                break
            try:
                _rel_parts = png_path.relative_to(root).parts
            except Exception:
                _rel_parts = ()
            if _rel_parts and _rel_parts[0] in _auxiliary_dirs:
                continue
            info = _file_info(png_path, root, source="discovered")
            if not info.get("exists"):
                continue
            if info.get("sha256") in known_hashes:
                continue
            known_hashes.add(info.get("sha256"))
            extra_images.append(info)

    # --- file index ---
    file_index: List[Dict[str, Any]] = []
    seen_index: set = set()

    def add_index_file(
        path: Path,
        source: str = "computed",
        ev_entry: Optional[Mapping[str, Any]] = None,
    ) -> None:
        try:
            key = str(Path(path).resolve()).lower()
        except Exception:
            key = str(path).lower()
        if key in seen_index:
            return
        seen_index.add(key)
        info = _file_info(path, root, source=source)
        if ev_entry is not None:
            info["evidence_index_bytes"] = ev_entry.get("bytes")
            info["evidence_index_sha256"] = ev_entry.get("sha256")
            if info.get("sha256") is not None:
                info["sha256_match"] = info.get("sha256") == ev_entry.get("sha256")
            else:
                info["sha256_match"] = None
        file_index.append(info)

    ev_files = _list(_dict(evidence_index).get("files"))
    for item in ev_files:
        if not isinstance(item, Mapping):
            continue
        raw_path = str(item.get("path") or "").replace("\\", "/")
        candidates: List[Path] = []
        if raw_path:
            if raw_path.startswith("artifacts/"):
                candidates.append(root / raw_path[len("artifacts/") :])
            if raw_path.startswith(str(root.name) + "/"):
                candidates.append(root / raw_path[len(str(root.name)) + 1 :])
            candidates.append(root / raw_path.lstrip("/"))
            candidates.append(Path(str(item.get("path"))))
        chosen = next((c for c in candidates if c.is_file()), None)
        if chosen is None and candidates:
            chosen = candidates[0]
        if chosen is not None:
            add_index_file(chosen, "evidence_index", item)

    for rel in _KEY_FILES:
        if (root / rel).is_file():
            add_index_file(root / rel, "computed")
    for fig in figures.values():
        rel = fig.get("rel_path")
        if rel:
            add_index_file(root / rel, "computed")
    for entry in demo_entries:
        rel = entry.get("rel_path")
        if rel and entry.get("exists"):
            add_index_file(root / rel, "computed")
    for extra in extra_images:
        rel = extra.get("rel_path")
        if rel:
            add_index_file(root / rel, "discovered")
    for doc_rel in (
        "docs/OPTIMIZATION_REPORT.md",
        "docs/CRITIC_REPORT.md",
        "docs/CRITIC_REPORT_OPTIMIZATION.md",
        "docs/DELIVERY_RECORD.md",
    ):
        doc_path = repo_path(doc_rel)
        if doc_path.is_file():
            add_index_file(doc_path, "computed")
    for opt_rel in (
        "optimization/leaf_size_sweep.json",
        "optimization/tta_ensemble_probe.json",
        "optimization/channels_last_probe.json",
        "optimization/bench_before_distance_unroll.json",
    ):
        opt_path = root / opt_rel
        if opt_path.is_file():
            add_index_file(opt_path, "computed")
    dist_status_index_path = root / "dist" / "dist_status.json"
    if dist_status_index_path.is_file():
        add_index_file(dist_status_index_path, "computed")

    file_index.sort(key=lambda item: str(item.get("path") or "").lower())

    generated_at = datetime.now().astimezone().isoformat(timespec="seconds")
    meta: Dict[str, Any] = {
        "schema": "rose_detect.report.v1",
        "title": REPORT_TITLE,
        "scheme": REPORT_SCHEME,
        "generated_at": generated_at,
        "artifacts_dir": str(root),
        "artifacts_dir_resolved": str(root_resolved),
        "repo_root": str(repo_root),
    }

    data: Dict[str, Any] = {
        "meta": meta,
        "accounting": accounting,
        "work_data": {
            "split_manifest": split_manifest_summary,
            "excluded_audit": excluded_audit_rows,
            "variant_diff": variant_diff_summary,
            "demo_samples": demo_entries if demo_rows is not None else None,
        },
        "train_encoder": {
            "metadata": encoder_metadata,
            "head_strip_audit": head_strip_audit,
            "train_log": train_log,
        },
        "validate": {
            "summary": validate_summary,
            "selection_table": selection_table,
            "selection_csv": selection_csv_rows,
            "fit_scaler": fit_scaler,
        },
        "exp1": {
            "summary": exp1_summary,
            "accuracy_table_csv": exp1_accuracy_rows,
            "flip_table_csv": exp1_flip_rows,
        },
        "exp2": {
            "bench": bench,
            "verify_equiv": verify_equiv,
            "summary": exp2_summary,
        },
        "predict_one": {
            "pred_one": pred_one,
            "trace_one": trace_one,
        },
        "predict_batch": {
            "predict_batch": predict_batch,
            "confusion_matrix_csv": cm_csv_rows,
            "confusion_graph": confusion_graph,
            "cm_verification": cm_verification,
            "online_offline": online_offline,
            "filter_pair_csv": filter_pair_rows,
            "graph_analyze": graph_analyze,
        },
        "evidence": {
            "evidence_index": evidence_index,
            "c11_test_ds": c11_test_ds,
            "c11_test_ae": c11_test_ae,
            "dump_vec_hash": dump_vec_hash,
            "dump_vec_scan": dump_vec_scan,
            "asan_ubsan_run": asan_text,
            "head_strip_static_audit": head_strip_static_audit,
            "source_compliance_audit": source_compliance_audit,
        },
        "features": {"audits": feature_audits},
        "acceptance": {
            "acceptance_report": acceptance_report,
            "path_leak_rename_test": path_leak_rename_test,
        },
        "optimization": {
            "leaf_size_sweep": leaf_size_sweep,
            "tta_ensemble_probe": tta_ensemble_probe,
            "channels_last_probe": channels_last_probe,
            "bench_before_distance_unroll": bench_before_distance_unroll,
            "optimization_report_md": optimization_report_md,
            "critic_report_md": critic_report_md,
            "critic_report_optimization_md": critic_report_optimization_md,
            "delivery_record_md": delivery_record_md,
            "optimization_report_path": _display_path(
                repo_path("docs/OPTIMIZATION_REPORT.md"), root
            ),
            "critic_report_path": _display_path(
                repo_path("docs/CRITIC_REPORT.md"), root
            ),
            "critic_report_optimization_path": _display_path(
                repo_path("docs/CRITIC_REPORT_OPTIMIZATION.md"), root
            ),
            "delivery_record_path": _display_path(
                repo_path("docs/DELIVERY_RECORD.md"), root
            ),
        },
        "system_build": {
            "dist_status": dist_status,
            "dist_status_path": _display_path(
                root / "dist" / "dist_status.json", root
            ),
            "contract_files": {
                "scripts/build_dist.py": _file_info(
                    repo_path("scripts/build_dist.py"), root
                ),
                "rose-detect.cmd": _file_info(repo_path("rose-detect.cmd"), root),
                "rose-detect.sh": _file_info(repo_path("rose-detect.sh"), root),
                "docs/SPEC.md": _file_info(repo_path("docs/SPEC.md"), root),
            },
        },
        "figures": figures,
        "extra_images": extra_images,
        "file_index": file_index,
        "missing": missing,
        "errors": errors,
    }
    return data


# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------


def _figure_html(fig: Mapping[str, Any], artifacts_dir: Path) -> str:
    key = str(fig.get("key") or "figure")
    title = fig.get("title") if fig.get("title") is not None else key
    caption = fig.get("caption") if fig.get("caption") is not None else ""
    display_path = fig.get("path") or MISSING_TEXT
    rel = fig.get("rel_path")
    uri: Optional[str] = None
    if rel:
        uri = _encode_image(Path(artifacts_dir) / str(rel))
    if uri:
        img_html = (
            f'<img class="fig" src="{uri}" alt="{_esc(title)}">'
        )
    else:
        img_html = f'<div class="fig-placeholder">{MISSING_TEXT}</div>'
    meta_bits: List[str] = [f'<code class="path">{_esc(display_path)}</code>']
    if fig.get("bytes") is not None:
        meta_bits.append(f'<span class="meta-item">{_esc(fig.get("bytes"))} bytes</span>')
    if fig.get("sha256"):
        meta_bits.append(
            f'<span class="meta-item">sha256 {_esc(fig.get("sha256"))}</span>'
        )
    return (
        f'<figure class="fig-card" id="fig-{html.escape(key)}">'
        f"{img_html}"
        f'<figcaption><div class="fig-title">{_esc(title)}</div>'
        f'<div class="fig-desc">{_esc(caption)}</div>'
        f'<div class="fig-meta">{"".join(meta_bits)}</div>'
        f"</figcaption></figure>"
    )


def _figure_by_key(data: Mapping[str, Any], key: str, artifacts_dir: Path) -> str:
    figs = data.get("figures")
    fig: Any = figs.get(key) if isinstance(figs, Mapping) else None
    if not isinstance(fig, Mapping):
        spec = next((s for s in FIGURE_SPECS if s[0] == key), None)
        if spec is None:
            fig = {"key": key, "title": key, "caption": "", "path": MISSING_TEXT}
        else:
            cand = Path(artifacts_dir) / spec[3][0]
            info = _file_info(cand, Path(artifacts_dir), source="computed")
            info.update(
                {
                    "key": spec[0],
                    "title": spec[1],
                    "caption": spec[2],
                    "candidates": spec[3],
                }
            )
            fig = info
    return _figure_html(fig, artifacts_dir)


def _metric_card(label: str, value_html: str, sub_html: str = "", tone: str = "") -> str:
    tone_cls = f" {tone}" if tone else ""
    return (
        f'<div class="metric-card{tone_cls}">'
        f'<div class="metric-label">{_esc(label)}</div>'
        f'<div class="metric-value">{value_html}</div>'
        f'<div class="metric-sub">{sub_html}</div>'
        f"</div>"
    )


def _class_name(label_id: Any) -> str:
    try:
        cid = int(label_id)
    except (TypeError, ValueError):
        return "未知"
    if 0 <= cid < NUM_CLASSES:
        return label_zh(cid)
    return "未知"


def _class_en(label_id: Any) -> str:
    try:
        cid = int(label_id)
    except (TypeError, ValueError):
        return "UNKNOWN"
    for spec in CLASS_SPECS:
        if int(spec["id"]) == cid:
            return str(spec["en"])
    return "UNKNOWN"


def _per_class_text(values: Any, sep: str = " · ") -> str:
    items = values if isinstance(values, list) else []
    if not items:
        return MISSING_TEXT
    parts = []
    for idx, value in enumerate(items):
        parts.append(f"{idx} {_class_name(idx)}={_fmt(value)}")
    return sep.join(parts)


def _neighbors_text(items: Any) -> str:
    if not isinstance(items, list) or not items:
        return MISSING_TEXT
    parts = []
    for item in items:
        if not isinstance(item, Mapping):
            continue
        name = item.get("name") or item.get("sample_id") or "?"
        samples = item.get("sample_id")
        dist = item.get("dist")
        zh = item.get("label_zh") or _class_name(item.get("label"))
        parts.append(
            f"{name}(id={_fmt(samples)}, dist={_fmt(dist)}, {zh})"
        )
    return "；".join(parts) if parts else MISSING_TEXT


def _render_demo_grid(entries: Any, artifacts_dir: Path) -> str:
    if not isinstance(entries, list) or not entries:
        return f'<p class="missing">{MISSING_TEXT}</p>'
    cards: List[str] = []
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        display_id = entry.get("display_id")
        label_zh_text = entry.get("label_zh") or _class_name(entry.get("label_id"))
        label_en_text = entry.get("label_en")
        rel = entry.get("rel_path")
        uri = _encode_image(Path(artifacts_dir) / str(rel)) if rel else None
        if uri:
            img_html = (
                f'<img class="thumb" loading="lazy" src="{uri}" '
                f'alt="{_esc(display_id)} {_esc(label_zh_text)}">'
            )
        else:
            img_html = f'<div class="thumb placeholder">{MISSING_TEXT}</div>'
        path_html = (
            f'<code class="path">{_esc(entry.get("path"))}</code>'
            if entry.get("path")
            else f'<code class="path">{MISSING_TEXT}</code>'
        )
        cards.append(
            f'<figure class="demo-card">{img_html}'
            f'<figcaption><div class="demo-head"><span class="demo-id">{_esc(display_id)}</span>'
            f'<span class="demo-label">{_esc(label_zh_text)}</span></div>'
            f'<div class="demo-sub">sample_id={_esc(entry.get("sample_id"))} · {_esc(label_en_text)}</div>'
            f"{path_html}</figcaption></figure>"
        )
    return f'<div class="demo-grid">{"".join(cards)}</div>'


def _render_generic_json(value: Any, include_raw: bool = True) -> str:
    if value is None:
        return f'<p class="missing">{MISSING_TEXT}</p>'
    if isinstance(value, list):
        if not value:
            return _code_block("[]")
        if all(isinstance(item, Mapping) for item in value):
            headers: List[str] = []
            for item in value:
                for key in item.keys():
                    if key not in headers:
                        headers.append(str(key))
            rows = [[item.get(h) for h in headers] for item in value]
            return _table(headers, rows)
        return _code_block(value)
    if isinstance(value, Mapping):
        parts: List[str] = []
        scalars = {
            k: v
            for k, v in value.items()
            if not isinstance(v, (list, dict))
        }
        if scalars:
            parts.append(
                _table(["字段", "值"], [[k, v] for k, v in scalars.items()])
            )
        for k, v in value.items():
            if isinstance(v, list) and v and all(isinstance(x, Mapping) for x in v):
                headers: List[str] = []
                for item in v:
                    for kk in item.keys():
                        if kk not in headers:
                            headers.append(str(kk))
                rows = [[item.get(h) for h in headers] for item in v]
                parts.append(f"<h4>{_esc(k)}</h4>")
                parts.append(_table(headers, rows))
            elif isinstance(v, (list, dict)):
                if isinstance(v, list) and not v:
                    continue
                parts.append(f"<h4>{_esc(k)}</h4>")
                parts.append(_render_generic_json(v, include_raw=False))
        if include_raw:
            parts.append(_json_details(value, "原始 JSON"))
        return "".join(parts)
    return f'<p class="scalar">{_esc(value)}</p>'


def _section_html(
    section_id: str,
    title: str,
    body: str,
    alias: Optional[str] = None,
) -> str:
    num = ""
    if section_id in SECTION_ORDER:
        num = f"{SECTION_ORDER.index(section_id) + 1:02d}"
    alias_html = (
        f'<span id="{html.escape(alias)}" class="anchor-alias"></span>'
        if alias
        else ""
    )
    return (
        f'<section id="{html.escape(section_id)}" class="card section">'
        f"{alias_html}"
        f'<div class="section-head"><h2><span class="sec-num">{num}</span>{_esc(title)}</h2></div>'
        f"{body}"
        f"</section>"
    )


def _note_path(text: str) -> str:
    return f'<p class="source-note">数据来源：{_esc(text)}</p>'


def _chips(items: Sequence[Sequence[Any]]) -> str:
    parts: List[str] = []
    for label, value in items:
        parts.append(
            f'<span class="chip"><span class="chip-label">{_esc(label)}</span>'
            f'<span class="chip-value">{_esc(value)}</span></span>'
        )
    return f'<div class="chips">{"".join(parts)}</div>'


# ---------------------------------------------------------------------------
# Section 1: overview
# ---------------------------------------------------------------------------


def _render_overview(data: Mapping[str, Any], artifacts_dir: Path) -> str:
    meta = _dict(data.get("meta"))
    accounting = _dict(data.get("accounting"))
    totals = _dict(accounting.get("totals"))
    metadata = _dict(_dict(data.get("train_encoder")).get("metadata"))
    validate_summary = _dict(_dict(data.get("validate")).get("summary"))
    best = _dict(validate_summary.get("best"))
    predict_batch = _dict(
        _dict(data.get("predict_batch")).get("predict_batch")
    )
    bench = _dict(_dict(data.get("exp2")).get("bench"))
    main = _dict(bench.get("main_experiment"))
    linear = _dict(main.get("linear"))
    balltree = _dict(main.get("balltree"))
    c11_ds = _dict(_dict(data.get("evidence")).get("c11_test_ds"))
    c11_summary = _dict(c11_ds.get("summary"))
    acceptance = _dict(
        _dict(data.get("acceptance")).get("acceptance_report")
    )

    speedup = _ratio(linear.get("median_ms"), balltree.get("median_ms"))
    prune_rate = _as_float(balltree.get("prune_rate"))
    best_val_acc = _as_float(metadata.get("best_val_acc"))
    pb_acc = _as_float(predict_batch.get("accuracy"))

    cards: List[str] = []
    cards.append(
        _metric_card(
            "实收原图",
            _esc(totals.get("received")),
            "accounting.totals.received · Original 原图",
        )
    )
    cards.append(
        _metric_card(
            "排除原图",
            _esc(totals.get("excluded")),
            "排除原因："
            + " · ".join(
                f"{k}={_fmt(v)}"
                for k, v in _dict(accounting.get("exclusion_reasons")).items()
            )
            + f" · 守恒断言 {_esc(accounting.get('conservation_asserted'))}",
        )
    )
    cards.append(
        _metric_card(
            "Manifest 行数",
            _esc(totals.get("manifest_rows")),
            "split_manifest.csv 总行数（含 TRAIN_AUG）",
        )
    )
    cards.append(
        _metric_card(
            "最佳轮次 / VAL 准确率",
            f"epoch {_esc(metadata.get('best_epoch'))}",
            (
                f"best_val_acc = {_esc(metadata.get('best_val_acc'))}"
                + (
                    f"（≈ {best_val_acc:.6f}）"
                    if best_val_acc is not None
                    else ""
                )
            ),
        )
    )
    cards.append(
        _metric_card(
            "VAL 选参",
            f"K*={_esc(best.get('k'))} · β*={_esc(_fmt_beta(best.get('beta')))}",
            f"VAL accuracy = {_esc(best.get('accuracy'))} · macro_recall = {_esc(best.get('macro_recall'))}",
        )
    )
    cards.append(
        _metric_card(
            "TEST 批量评测",
            f"{_esc(predict_batch.get('correct'))} / {_esc(predict_batch.get('total'))}",
            (
                f"accuracy = {_esc(predict_batch.get('accuracy'))}"
                + (f"（{pb_acc * 100:.4f}%）" if pb_acc is not None else "")
            ),
        )
    )
    cards.append(
        _metric_card(
            "实验二加速比",
            f"{speedup:.2f}×" if speedup is not None else MISSING_TEXT,
            (
                f"Linear median_ms = {_esc(linear.get('median_ms'))} ms · "
                f"BallTree median_ms = {_esc(balltree.get('median_ms'))} ms"
            ),
        )
    )
    cards.append(
        _metric_card(
            "BallTree 剪枝率",
            f"{prune_rate * 100.0:.2f}%" if prune_rate is not None else MISSING_TEXT,
            f"prune_rate = {_esc(balltree.get('prune_rate'))}",
        )
    )
    cards.append(
        _metric_card(
            "C 测试",
            f"{_esc(c11_summary.get('passed'))} / {_esc(c11_summary.get('total'))}",
            f"rose_engine test-ds · failed = {_esc(c11_summary.get('failed'))}",
        )
    )
    cards.append(
        _metric_card(
            "自动验收",
            f"{_esc(acceptance.get('passed_count'))} / {_esc(acceptance.get('total'))}",
            f"acceptance_report.json · failed_count = {_esc(acceptance.get('failed_count'))}",
        )
    )

    # Derived conservation line
    conservation_html = ""
    try:
        received = totals.get("received")
        excluded = totals.get("excluded")
        train_orig = totals.get("train_orig")
        val_n = totals.get("val")
        test_n = totals.get("test")
        if None not in (received, excluded, train_orig, val_n, test_n):
            conservation_html = (
                f"数据治理守恒：{received} − {excluded} = "
                f"{int(received) - int(excluded)} = "
                f"{train_orig} + {val_n} + {test_n}"
            )
    except (TypeError, ValueError):
        conservation_html = ""

    notes = [
        conservation_html,
        f"VAL / TEST 增强数：val_aug_count={_fmt(accounting.get('val_aug_count'))} · "
        f"test_aug_count={_fmt(accounting.get('test_aug_count'))} · "
        f"aug_parents_all_train_orig={_fmt(accounting.get('aug_parents_all_train_orig'))}",
        "所有数值均直接来自 artifacts 下的 JSON / CSV 原文；缺失字段显示“（未提供）”",
    ]
    notes_html = "".join(
        f'<li>{_esc(note)}</li>' for note in notes if note
    )

    meta_pills = [
        f'<span class="pill pill-strong">{_esc(meta.get("scheme") or REPORT_SCHEME)}</span>',
        f'<span class="pill">生成时间：{_esc(meta.get("generated_at"))}</span>',
        f'<span class="pill">数据源：<code>{_esc(meta.get("artifacts_dir"))}</code></span>',
        f'<span class="pill">解析路径：<code>{_esc(meta.get("artifacts_dir_resolved"))}</code></span>',
        '<span class="pill">单文件离线 HTML · 无 CDN / 无外链</span>',
    ]

    missing_alert = ""
    missing_list = _list(data.get("missing"))
    errors_list = _list(data.get("errors"))
    if missing_list or errors_list:
        items_html = "".join(
            f"<li><code>{_esc(p)}</code> → {MISSING_TEXT}</li>" for p in missing_list
        )
        err_html = "".join(
            f"<li><code>{_esc(_dict(e).get('path'))}</code>：{_esc(_dict(e).get('error'))}</li>"
            for e in errors_list
        )
        missing_alert = (
            '<div class="alert alert-info"><strong>缺失 / 可选产物提示</strong>'
            + (f"<ul>{items_html}</ul>" if items_html else "")
            + (
                f'<div class="alert-sub">解析错误：<ul>{err_html}</ul></div>'
                if err_html
                else ""
            )
            + "</div>"
        )

    return (
        f'<section id="overview" class="hero card">'
        f'<span id="top" class="anchor-alias"></span>'
        f'<div class="hero-kicker">方案三 · 本地离线可视化交付报告</div>'
        f"<h1>{_esc(meta.get('title') or REPORT_TITLE)}</h1>"
        f'<div class="hero-meta">{"".join(meta_pills)}</div>'
        '<h2 class="hero-subtitle">核心指标</h2>'
        f'<div class="metrics-grid">{"".join(cards)}</div>'
        f'<ul class="hero-notes">{notes_html}</ul>'
        f"{missing_alert}"
        f"</section>"
    )


# ---------------------------------------------------------------------------
# Section 2: data governance
# ---------------------------------------------------------------------------


def _render_governance(data: Mapping[str, Any], artifacts_dir: Path) -> str:
    work = _dict(data.get("work_data"))
    accounting = _dict(data.get("accounting"))
    totals = _dict(accounting.get("totals"))
    parts: List[str] = []
    parts.append(
        '<p class="section-lead">多源隔离、Black Sport 拼写归一、SHA-256 去重、'
        "感知哈希同源聚类、分层抽样（ratios="
        f"{_esc(accounting.get('ratios'))}）与仅 TRAIN 增强（aug_factor="
        f"{_esc(accounting.get('aug_factor'))}）的完整账目与审计。</p>"
    )

    # 2.1 accounting per class
    parts.append("<h3>2.1 五类数据账目</h3>")
    per_class = _list(accounting.get("per_class"))
    rows: List[List[Any]] = []
    for item in per_class:
        item = _dict(item)
        rows.append(
            [
                item.get("label_id"),
                item.get("label_zh"),
                item.get("label_en"),
                item.get("received"),
                item.get("excluded"),
                item.get("train_orig"),
                item.get("val"),
                item.get("test"),
                item.get("train_aug"),
                item.get("total_with_aug"),
                item.get("conservation_ok"),
            ]
        )
    if per_class:
        sum_total_with_aug = 0
        sum_ok = True
        for item in per_class:
            item = _dict(item)
            try:
                sum_total_with_aug += int(item.get("total_with_aug"))
            except (TypeError, ValueError):
                sum_ok = False
        rows.append(
            [
                "合计（totals）",
                "全部类别",
                "all",
                totals.get("received"),
                totals.get("excluded"),
                totals.get("train_orig"),
                totals.get("val"),
                totals.get("test"),
                totals.get("train_aug"),
                sum_total_with_aug if sum_ok else None,
                accounting.get("conservation_asserted"),
            ]
        )
    parts.append(
        _table(
            [
                "label_id",
                "中文名",
                "英文名",
                "received",
                "excluded",
                "train_orig",
                "val",
                "test",
                "train_aug",
                "total_with_aug",
                "conservation_ok",
            ],
            rows,
            caption="五类数据账目（per_class + totals）",
        )
    )
    parts.append(
        _chips(
            [
                ("seed", accounting.get("seed")),
                ("ratios", accounting.get("ratios")),
                ("aug_factor", accounting.get("aug_factor")),
                ("val_aug_count", accounting.get("val_aug_count")),
                ("test_aug_count", accounting.get("test_aug_count")),
                ("unmapped_excluded", accounting.get("unmapped_excluded")),
                ("manifest_rows", totals.get("manifest_rows")),
                ("conservation_asserted", accounting.get("conservation_asserted")),
                ("aug_parents_all_train_orig", accounting.get("aug_parents_all_train_orig")),
                ("homology_groups_total", accounting.get("homology_groups_total")),
                ("homology_groups_multi", accounting.get("homology_groups_multi")),
            ]
        )
    )

    # 2.2 exclusion reasons
    parts.append("<h3>2.2 排除原因</h3>")
    reasons = _dict(accounting.get("exclusion_reasons"))
    reason_rows = [
        [code, EXCLUSION_REASON_ZH.get(str(code), str(code)), count]
        for code, count in reasons.items()
    ]
    parts.append(
        _table(["排除代码", "说明", "数量"], reason_rows, caption="exclusion_reasons")
    )
    excluded_rows = work.get("excluded_audit")
    if isinstance(excluded_rows, list):
        parts.append("<h4>excluded_audit.csv 明细</h4>")
        parts.append(
            _table(
                ["rel_image_key", "raw_label", "exclude_reason", "detail"],
                [
                    [
                        _dict(r).get("rel_image_key"),
                        _dict(r).get("raw_label"),
                        _dict(r).get("exclude_reason"),
                        _dict(r).get("detail"),
                    ]
                    for r in excluded_rows
                ],
            )
        )
    else:
        parts.append(
            f'<p class="missing">excluded_audit.csv：{MISSING_TEXT}</p>'
        )

    # 2.3 homology criteria
    parts.append("<h3>2.3 同源判定标准</h3>")
    criteria = _dict(accounting.get("homology_criteria"))
    crit_rows: List[List[Any]] = [
        [key, value] for key, value in criteria.items()
    ]
    crit_rows.append(["homology_groups_total", accounting.get("homology_groups_total")])
    crit_rows.append(["homology_groups_multi", accounting.get("homology_groups_multi")])
    parts.append(_table(["字段", "值"], crit_rows))
    manifest_summary = _dict(work.get("split_manifest"))
    if manifest_summary:
        parts.append("<h4>split_manifest.csv 拆分统计</h4>")
        parts.append(
            _table(
                ["split", "行数"],
                [[k, v] for k, v in _dict(manifest_summary.get("split_counts")).items()],
                caption=f"manifest 总行数 = {_fmt(manifest_summary.get('rows'))}",
            )
        )
        parts.append(
            _table(
                ["label_id", "各 split 行数"],
                [
                    [k, v]
                    for k, v in _dict(
                        manifest_summary.get("label_split_counts")
                    ).items()
                ],
            )
        )
    else:
        parts.append(
            f'<p class="missing">split_manifest.csv：{MISSING_TEXT}</p>'
        )

    # 2.4 variant diff
    parts.append("<h3>2.4 变体差异统计（Precessed 审计）</h3>")
    variant = work.get("variant_diff")
    if isinstance(variant, Mapping):
        parts.append(
            _chips(
                [
                    ("variant_diff 总行数", variant.get("total_rows")),
                    ("状态种类数", len(_dict(variant.get("status_counts")))),
                ]
            )
        )
        parts.append("<h4>按 variant_status 统计</h4>")
        parts.append(
            _table(
                ["variant_status", "说明", "数量"],
                [
                    [status, VARIANT_STATUS_ZH.get(str(status), str(status)), count]
                    for status, count in _dict(variant.get("status_counts")).items()
                ],
            )
        )
        parts.append("<h4>按 raw_label 统计</h4>")
        parts.append(
            _table(
                ["raw_label", "数量"],
                [
                    [label, count]
                    for label, count in _dict(variant.get("raw_label_counts")).items()
                ],
            )
        )
        examples = _dict(variant.get("examples"))
        if examples:
            parts.append("<h4>差异样例（每类前 3 行）</h4>")
            example_rows: List[List[Any]] = []
            for status, items in examples.items():
                for item in _list(items):
                    item = _dict(item)
                    example_rows.append(
                        [
                            status,
                            item.get("rel_image_key"),
                            item.get("raw_label"),
                            item.get("label_id"),
                            item.get("detail"),
                        ]
                    )
            parts.append(
                _table(
                    ["variant_status", "rel_image_key", "raw_label", "label_id", "detail"],
                    example_rows,
                )
            )
        parts.append(
            '<p class="source-note">说明：Precessed 变体仅用于差异审计，严禁作为主数据源；'
            "主数据仅来自 Original_Rose_leaf_Disease_Dataset。</p>"
        )
    else:
        parts.append(
            f'<p class="missing">artifacts/work_data/variant_diff.csv：{MISSING_TEXT}</p>'
        )

    # 2.5 demo samples
    demo_entries = work.get("demo_samples")
    demo_count = len(demo_entries) if isinstance(demo_entries, list) else 0
    parts.append(f"<h3>2.5 Demo 样例缩略图（{demo_count} 张）</h3>")
    parts.append(
        _render_demo_grid(demo_entries, artifacts_dir)
    )
    return "".join(parts)


# ---------------------------------------------------------------------------
# Section 3: encoder and features
# ---------------------------------------------------------------------------


def _render_encoder(data: Mapping[str, Any], artifacts_dir: Path) -> str:
    encoder = _dict(data.get("train_encoder"))
    metadata = _dict(encoder.get("metadata"))
    head_strip = _dict(encoder.get("head_strip_audit"))
    static_audit = _dict(_dict(data.get("evidence")).get("head_strip_static_audit"))
    train_log = _list(encoder.get("train_log"))
    parts: List[str] = []
    parts.append(
        f'<p class="section-lead">{_esc(metadata.get("arch"))} + Projection Neck 深度度量编码器的训练元数据、'
        "逐轮训练日志、永久去头审计与三轨特征库审计。</p>"
    )

    # 3.1 metadata
    parts.append("<h3>3.1 模型配置与训练元数据</h3>")
    meta_rows: List[List[Any]] = []
    for key, value in metadata.items():
        if key == "head_strip_audit":
            continue
        meta_rows.append([META_FIELD_ZH.get(str(key), str(key)), key, value])
    parts.append(
        _table(
            ["中文说明", "字段", "原始值"],
            meta_rows,
            caption="train_encoder/models/metric_encoder_metadata.json",
        )
    )

    # 3.2 train log
    parts.append("<h3>3.2 训练日志</h3>")
    log_rows: List[List[Any]] = []
    log_classes: List[str] = []
    best_epoch = metadata.get("best_epoch")
    for entry in train_log:
        entry = _dict(entry)
        log_rows.append(
            [
                entry.get("epoch"),
                entry.get("stage"),
                entry.get("stage_epoch"),
                entry.get("loss"),
                entry.get("arcface_loss"),
                entry.get("supcon_loss"),
                entry.get("val_acc"),
                entry.get("margin_ratio"),
                entry.get("lr_backbone"),
                entry.get("lr_neck"),
                entry.get("elapsed_sec"),
                entry.get("train_rows"),
                entry.get("val_rows"),
                entry.get("test_rows_excluded"),
            ]
        )
        log_classes.append(
            "best-row" if best_epoch is not None and entry.get("epoch") == best_epoch else ""
        )
    parts.append(
        _table(
            [
                "epoch",
                "stage",
                "stage_epoch",
                "loss",
                "arcface_loss",
                "supcon_loss",
                "val_acc",
                "margin_ratio",
                "lr_backbone",
                "lr_neck",
                "elapsed_sec",
                "train_rows",
                "val_rows",
                "test_rows_excluded",
            ],
            log_rows,
            row_classes=log_classes,
            caption=f"train_log.json · best epoch = {_fmt(best_epoch)}（高亮行）",
        )
    )

    # 3.3 head strip audit
    parts.append("<h3>3.3 去头审计摘要</h3>")
    hs_keys = head_strip.get("checked_keys")
    hs_keys_count = len(hs_keys) if isinstance(hs_keys, list) else None
    hs_violations = _list(head_strip.get("violations"))
    hs_shape_violations = _list(head_strip.get("shape_violations"))
    hs_sha = head_strip.get("checkpoint_sha256")
    hs_violating_tensors = _list(head_strip.get("violating_tensors"))
    static_keys_count = static_audit.get("keys_count")
    static_violations = _list(static_audit.get("forbidden_token_violations"))
    static_shape_violations = _list(static_audit.get("shape_violations"))
    static_sha = static_audit.get("sha256")
    effective_keys = static_keys_count if static_keys_count is not None else hs_keys_count
    effective_violations = len(static_violations) if static_audit else len(hs_violations)
    effective_shape_violations = (
        len(static_shape_violations) if static_audit else len(hs_shape_violations)
    )
    effective_sha = static_sha if static_sha is not None else hs_sha
    parts.append(
        '<p class="headline-line"><strong>'
        f"{_esc(effective_keys)} keys · {effective_violations} violations · "
        f"{effective_shape_violations} shape violations · sha256 {_esc(effective_sha)}"
        "</strong></p>"
    )
    parts.append(
        _chips(
            [
                ("keys_count", static_keys_count if static_keys_count is not None else hs_keys_count),
                ("forbidden_token_violations", len(static_violations)),
                ("violations", len(hs_violations)),
                ("shape_violations", len(static_shape_violations) if static_audit else len(hs_shape_violations)),
                ("violating_tensors", len(hs_violating_tensors)),
                ("parameter_count", static_audit.get("parameter_count")),
                ("has_nonfinite_tensors", static_audit.get("has_nonfinite_tensors")),
                ("passed", static_audit.get("passed") if static_audit else head_strip.get("passed")),
                ("sha256", static_sha if static_sha is not None else hs_sha),
            ]
        )
    )
    parts.append(
        _table(
            ["指标", "train_encoder/models/head_strip_audit.json", "evidence/head_strip_static_audit.json"],
            [
                ["权重键数量", hs_keys_count, static_keys_count],
                ["forbidden_token_violations（数量）", len(hs_violations), len(static_violations)],
                ["violations（原始列表）", head_strip.get("violations"), static_audit.get("forbidden_token_violations")],
                ["shape_violations（数量）", len(hs_shape_violations), len(static_shape_violations)],
                ["violating_tensors（数量）", len(hs_violating_tensors), None],
                ["forbidden_modules（数量）", len(_list(head_strip.get("forbidden_modules"))), None],
                ["metadata_contains_tensor", head_strip.get("metadata_contains_tensor"), None],
                ["parameter_count", None, static_audit.get("parameter_count")],
                ["has_nonfinite_tensors", None, static_audit.get("has_nonfinite_tensors")],
                ["checkpoint_sha256", hs_sha, static_sha],
                ["passed", head_strip.get("passed"), static_audit.get("passed")],
            ],
            caption="去头静态审计双来源对照",
        )
    )
    parts.append(
        _chips(
            [
                ("禁用 token", _list(static_audit.get("forbidden_tokens")) or _list(head_strip.get("forbidden_tokens"))),
                ("禁用张量形状", _list(static_audit.get("forbidden_tensor_shapes")) or _list(head_strip.get("forbidden_tensor_shapes"))),
            ]
        )
    )

    # 3.4 three-track feature banks
    parts.append("<h3>3.4 三轨特征库</h3>")
    exp1 = _dict(data.get("exp1"))
    exp1_tracks = {}
    for tr in _list(_dict(exp1.get("summary")).get("tracks")):
        tr = _dict(tr)
        if tr.get("track") is not None:
            exp1_tracks[str(tr.get("track"))] = tr
    audits = _dict(_dict(data.get("features")).get("audits"))
    track_rows: List[List[Any]] = []
    for track_name in ("traditional", "deep_frozen", "deep_trained"):
        audit = _dict(audits.get(track_name))
        track = _dict(exp1_tracks.get(track_name))
        audit_block = _dict(audit.get("audit")) if isinstance(audit.get("audit"), dict) else audit
        checks = _list(audit_block.get("checks"))
        checks_text = "；".join(
            f"{_dict(c).get('name')}: {_dict(c).get('detail')}"
            for c in checks
            if isinstance(c, Mapping)
        )
        track_rows.append(
            [
                audit.get("track") or track.get("track") or track_name,
                audit.get("track_id")
                if audit.get("track_id") is not None
                else TRACK_ID_BY_NAME.get(track_name),
                audit.get("track_name") or track_name,
                audit.get("feat_dim") if audit.get("feat_dim") is not None else track.get("feat_dim"),
                audit.get("num_samples")
                if audit.get("num_samples") is not None
                else _dig(data, "accounting", "totals", "manifest_rows"),
                audit.get("out_bank") or track.get("bank_path"),
                audit_block.get("passed") if audit_block else None,
                track.get("label"),
                track.get("include_aug"),
                checks_text if checks_text else None,
            ]
        )
    parts.append(
        _table(
            [
                "track",
                "track_id",
                "track_name",
                "feat_dim",
                "num_samples",
                "out_bank / bank_path",
                "audit.passed",
                "exp1 label",
                "include_aug",
                "feature audit checks",
            ],
            track_rows,
            caption="三轨特征库（traditional 64 维 / deep_frozen 768 维 / deep_trained 256 维）",
        )
    )
    return "".join(parts)


# ---------------------------------------------------------------------------
# Section 4: VAL selection
# ---------------------------------------------------------------------------


def _render_validate(data: Mapping[str, Any], artifacts_dir: Path) -> str:
    validate = _dict(data.get("validate"))
    summary = _dict(validate.get("summary"))
    best = _dict(summary.get("best"))
    selection = validate.get("selection_table")
    selection_dict = _dict(selection)
    grid = _list(selection_dict.get("grid"))
    if not grid and isinstance(selection, list):
        grid = _list(selection)
    if not grid:
        grid = _list(validate.get("selection_csv"))
    parts: List[str] = []
    n_val = selection_dict.get("n_val")
    grid_size = summary.get("grid_size")
    if grid_size is None and grid:
        grid_size = len(grid)
    parts.append(
        f'<p class="section-lead">在无增强 VAL（{_esc(n_val)} 张）上对 K × β 共 '
        f"{_esc(grid_size)} 组网格完整评测，按规则选参并输出全部原始指标。</p>"
    )
    parts.append(
        _chips(
            [
                ("grid_size", grid_size),
                ("best.k", best.get("k")),
                ("best.beta", _fmt_beta(best.get("beta"))),
                ("best.accuracy", best.get("accuracy")),
                ("best.macro_recall", best.get("macro_recall")),
                ("selection_rule", summary.get("selection_rule")),
                ("feat_dim", selection_dict.get("feat_dim")),
                ("n_train", selection_dict.get("n_train")),
                ("n_val", selection_dict.get("n_val")),
                ("include_aug", selection_dict.get("include_aug")),
            ]
        )
    )
    fit_scaler = _dict(summary.get("fit_scaler")) or _dict(validate.get("fit_scaler"))
    if fit_scaler:
        parts.append("<h3>4.1 Scaler 拟合摘要</h3>")
        parts.append(
            _table(
                ["字段", "原始值"],
                [[k, v] for k, v in fit_scaler.items()],
            )
        )
    parts.append(f"<h3>4.2 {_esc(grid_size)} 组选参完整网格</h3>")
    rows: List[List[Any]] = []
    row_classes: List[str] = []
    for idx, item in enumerate(grid):
        item = _dict(item)
        is_best = item.get("is_best")
        per_class = item.get("per_class_recall")
        rows.append(
            [
                idx + 1,
                item.get("k"),
                item.get("beta"),
                item.get("total"),
                item.get("correct"),
                item.get("accuracy"),
                _fmt_pct(item.get("accuracy"), 4),
                item.get("macro_recall"),
                per_class,
                _Raw(f'<div class="sub-line">{_esc(_per_class_text(per_class))}</div>'),
                item.get("per_class_support"),
                _best_badge(is_best) if is_best is not None else _esc(None),
            ]
        )
        row_classes.append("best-row" if is_best is True else "")
    parts.append(
        _table(
            [
                "#",
                "k",
                "beta",
                "total",
                "correct",
                "accuracy",
                "accuracy（%）",
                "macro_recall",
                "per_class_recall（原始）",
                "per_class_recall（中文）",
                "per_class_support",
                "is_best",
            ],
            rows,
            row_classes=row_classes,
            caption="selection_table.json / selection_table.csv · 最优行高亮",
        )
    )
    return "".join(parts)


# ---------------------------------------------------------------------------
# Section 5: experiment 1
# ---------------------------------------------------------------------------


def _render_exp1(data: Mapping[str, Any], artifacts_dir: Path) -> str:
    exp1 = _dict(data.get("exp1"))
    summary = _dict(exp1.get("summary"))
    tracks = _list(summary.get("tracks"))
    parts: List[str] = []
    parts.append(
        f'<p class="section-lead">同分类器下 {len(tracks)} 条特征轨道对比'
        "（传统 / 冻结预训练 / 微调深度度量 / 仅原图检索库）。</p>"
    )
    parts.append(
        _chips(
            [
                ("k", summary.get("k")),
                ("beta", summary.get("beta")),
                ("baseline_track", summary.get("baseline_track")),
                ("main_track", summary.get("main_track")),
            ]
        )
    )
    rows: List[List[Any]] = []
    row_classes: List[str] = []
    for track in tracks:
        track = _dict(track)
        ops = _dict(track.get("predict_summary") and _dict(track.get("predict_summary")).get("ops_totals"))
        main_track = track.get("track") == summary.get("main_track")
        rows.append(
            [
                track.get("track"),
                track.get("label"),
                track.get("feat_dim"),
                track.get("include_aug"),
                track.get("total"),
                track.get("correct"),
                track.get("accuracy"),
                _fmt_pct(track.get("accuracy"), 4),
                track.get("macro_recall"),
                track.get("per_class_recall"),
                _Raw(f'<div class="sub-line">{_esc(_per_class_text(track.get("per_class_recall")))}</div>'),
                track.get("row_totals"),
                ops.get("dist_calcs"),
                ops.get("comparisons"),
                ops.get("swaps_or_moves"),
                ops.get("nodes_visited"),
                ops.get("nodes_pruned"),
                ops.get("points_pruned_annular"),
                track.get("bank_path"),
            ]
        )
        row_classes.append("main-row" if main_track else "")
    parts.append("<h3>5.1 四轨道对比表</h3>")
    parts.append(
        _table(
            [
                "track",
                "label",
                "feat_dim",
                "include_aug",
                "total",
                "correct",
                "accuracy",
                "accuracy（%）",
                "macro_recall",
                "per_class_recall",
                "各类召回（中文）",
                "row_totals",
                "ops.dist_calcs",
                "ops.comparisons",
                "ops.swaps_or_moves",
                "ops.nodes_visited",
                "ops.nodes_pruned",
                "ops.points_pruned_annular",
                "bank_path",
            ],
            rows,
            row_classes=row_classes,
            caption="exp1_summary.json tracks（main_track 高亮）",
        )
    )

    # confusion matrices in collapsible blocks
    cm_parts: List[str] = []
    for track in tracks:
        track = _dict(track)
        cm_parts.append(
            _details(
                f"混淆矩阵 · {_fmt(track.get('track'))} · {_fmt(track.get('label'))}",
                _code_block(track.get("confusion_matrix")),
            )
        )
    parts.append("".join(cm_parts))

    # flip stats
    parts.append("<h3>5.2 翻转统计（传统 vs 微调深度特征）</h3>")
    flip_counts = _dict(summary.get("flip_counts"))
    flip_rows: List[List[Any]] = []
    if flip_counts:
        flip_label_map = [
            ("trad_wrong_deep_right", "传统错 → 深度对"),
            ("trad_right_deep_wrong", "传统对 → 深度错"),
            ("both_right", "两者都对"),
            ("both_wrong", "两者都错"),
        ]
        for key, label in flip_label_map:
            flip_rows.append([key, label, flip_counts.get(key)])
        for key, value in flip_counts.items():
            if key not in {k for k, _ in flip_label_map}:
                flip_rows.append([key, key, value])
    else:
        flip_rows = []
    if flip_rows:
        parts.append(_table(["category", "说明", "数量"], flip_rows))
    else:
        flip_csv = _list(exp1.get("flip_table_csv"))
        if flip_csv:
            counts = Counter(str(_dict(r).get("category")) for r in flip_csv)
            parts.append(
                _table(
                    ["category", "数量（由 exp1_flip_table.csv 统计）"],
                    [[k, v] for k, v in counts.items()],
                )
            )
        else:
            parts.append(f'<p class="missing">flip_counts：{MISSING_TEXT}</p>')

    parts.append("<h3>5.3 实验一插图（300 DPI）</h3>")
    parts.append(
        f'<div class="figure-grid">'
        f"{_figure_by_key(data, 'fig_exp1_accuracy', artifacts_dir)}"
        f"{_figure_by_key(data, 'fig_confusion_pair', artifacts_dir)}"
        f"</div>"
    )
    return "".join(parts)


# ---------------------------------------------------------------------------
# Section 6: experiment 2
# ---------------------------------------------------------------------------


def _render_exp2(data: Mapping[str, Any], artifacts_dir: Path) -> str:
    exp2 = _dict(data.get("exp2"))
    bench = _dict(exp2.get("bench"))
    verify = _dict(exp2.get("verify_equiv"))
    exp2_summary = _dict(exp2.get("summary"))
    main = _dict(bench.get("main_experiment"))
    linear = _dict(main.get("linear"))
    balltree = _dict(main.get("balltree"))
    aux_a = _dict(bench.get("aux_a_lookup"))
    seq_scan = _dict(aux_a.get("seq_scan"))
    hash_ = _dict(aux_a.get("hash"))
    aux_b = _dict(bench.get("aux_b_topk"))
    fullsort = _dict(aux_b.get("fullsort"))
    heap = _dict(aux_b.get("heap"))
    scaling = [s for s in _list(bench.get("scaling")) if isinstance(s, Mapping)]
    memory = _dict(bench.get("memory_bytes"))
    gate = _dict(bench.get("equivalence_gate"))
    parts: List[str] = []
    parts.append(
        f'<p class="section-lead">固定深度特征（{_esc(bench.get("feat_dim"))} 维）下，'
        "Linear+Heap、BallTree+Heap 与 FullSort 的等价性门禁、"
        "主/辅实验计时与比较次数、多规模趋势、内存字节构成。</p>"
    )
    parts.append(
        _chips(
            [
                ("k", bench.get("k")),
                ("beta", bench.get("beta")),
                ("feat_dim", bench.get("feat_dim")),
                ("leaf_size", bench.get("leaf_size")),
                ("trials", bench.get("trials")),
                ("n_train", bench.get("n_train")),
                ("n_test_queries", bench.get("n_test_queries")),
                ("preprocess_ms", bench.get("preprocess_ms")),
                ("index_build_ms", bench.get("index_build_ms")),
                ("index_build_ms_linear", bench.get("index_build_ms_linear")),
                ("index_build_ms_balltree", bench.get("index_build_ms_balltree")),
            ]
        )
    )

    # 6.1 equivalence gate
    parts.append("<h3>6.1 等价门禁（Equivalence Gate）</h3>")
    gate_rows = [
        ["equivalence_gate.passed", _bool_badge(gate.get("passed"))],
        ["equivalence_gate.samples_checked", gate.get("samples_checked")],
        ["equivalence_gate.differences", gate.get("differences")],
        ["equivalence_gate.max_distance_diff", gate.get("max_distance_diff")],
        ["equivalence_gate.modes", gate.get("modes")],
        ["verify_equiv.k", verify.get("k")],
        ["verify_equiv.beta", verify.get("beta")],
        ["verify_equiv.split", verify.get("split")],
        ["verify_equiv.samples_checked", verify.get("samples_checked")],
        ["verify_equiv.differences", verify.get("differences")],
        ["verify_equiv.prediction_mismatches", verify.get("prediction_mismatches")],
        ["verify_equiv.topk_mismatches", verify.get("topk_mismatches")],
        ["verify_equiv.max_distance_diff", verify.get("max_distance_diff")],
        ["verify_equiv.tolerance", verify.get("tolerance")],
    ]
    parts.append(_table(["字段", "值"], gate_rows))
    pairwise = _list(verify.get("pairwise"))
    if pairwise:
        parts.append(
            _table(
                ["left", "right", "prediction_mismatches", "topk_mismatches", "max_distance_diff"],
                [
                    [
                        _dict(r).get("left"),
                        _dict(r).get("right"),
                        _dict(r).get("prediction_mismatches"),
                        _dict(r).get("topk_mismatches"),
                        _dict(r).get("max_distance_diff"),
                    ]
                    for r in pairwise
                ],
                caption="verify-equiv pairwise",
            )
        )
    lookup_check = _dict(verify.get("lookup_check"))
    if lookup_check:
        parts.append(
            _table(
                ["字段", "值"],
                [[k, v] for k, v in lookup_check.items()],
                caption="verify-equiv lookup_check",
            )
        )

    # 6.2 main
    parts.append("<h3>6.2 主实验对比（Linear+Heap vs BallTree+Heap）</h3>")
    main_rows: List[List[Any]] = []
    for name, block in (("linear", linear), ("balltree", balltree)):
        main_rows.append(
            [
                name,
                block.get("trials_ms"),
                block.get("median_ms"),
                block.get("mean_ms"),
                block.get("avg_ms_per_query"),
                block.get("avg_dist_calcs"),
                block.get("total_dist_calcs"),
                block.get("comparisons"),
                block.get("swaps_or_moves"),
                block.get("nodes_visited"),
                block.get("nodes_pruned"),
                block.get("points_pruned_annular"),
                block.get("prune_rate"),
                _fmt_pct(block.get("prune_rate"), 4),
            ]
        )
    parts.append(
        _table(
            [
                "mode",
                "trials_ms",
                "median_ms",
                "mean_ms",
                "avg_ms_per_query",
                "avg_dist_calcs",
                "total_dist_calcs",
                "comparisons",
                "swaps_or_moves",
                "nodes_visited",
                "nodes_pruned",
                "points_pruned_annular",
                "prune_rate",
                "prune_rate（%）",
            ],
            main_rows,
            caption="bench.json main_experiment",
        )
    )
    speedup = _ratio(linear.get("median_ms"), balltree.get("median_ms"))
    dist_ratio = _ratio(linear.get("avg_dist_calcs"), balltree.get("avg_dist_calcs"))
    query_ratio = _ratio(linear.get("avg_ms_per_query"), balltree.get("avg_ms_per_query"))
    parts.append(
        _chips(
            [
                (
                    "中位数加速比 = linear.median_ms / balltree.median_ms",
                    f"{_fmt(linear.get('median_ms'))} / {_fmt(balltree.get('median_ms'))} = {_fmt(speedup)}（{speedup:.2f}×）" if speedup is not None else MISSING_TEXT,
                ),
                (
                    "平均距离计算缩减 = linear.avg_dist_calcs / balltree.avg_dist_calcs",
                    f"{_fmt(linear.get('avg_dist_calcs'))} / {_fmt(balltree.get('avg_dist_calcs'))} = {_fmt(dist_ratio)}" if dist_ratio is not None else MISSING_TEXT,
                ),
                (
                    "平均单查询耗时缩减 = linear.avg_ms_per_query / balltree.avg_ms_per_query",
                    f"{_fmt(linear.get('avg_ms_per_query'))} / {_fmt(balltree.get('avg_ms_per_query'))} = {_fmt(query_ratio)}" if query_ratio is not None else MISSING_TEXT,
                ),
            ]
        )
    )

    # 6.3 aux A
    parts.append("<h3>6.3 辅实验 A：样本库索引查找（SeqScan vs Hash）</h3>")
    parts.append(
        _chips(
            [
                ("samples", aux_a.get("samples")),
                ("trials", aux_a.get("trials")),
            ]
        )
    )
    aux_a_rows: List[List[Any]] = []
    for name, block in (("seq_scan", seq_scan), ("hash", hash_)):
        aux_a_rows.append(
            [
                name,
                block.get("trials_ms"),
                block.get("median_ms"),
                block.get("comparisons"),
                block.get("avg_comparisons"),
                block.get("hits"),
                block.get("mismatches"),
                block.get("bucket_count"),
                block.get("load_factor"),
                block.get("collision_count"),
                block.get("max_chain_len"),
            ]
        )
    parts.append(
        _table(
            [
                "mode",
                "trials_ms",
                "median_ms",
                "comparisons",
                "avg_comparisons",
                "hits",
                "mismatches",
                "bucket_count",
                "load_factor",
                "collision_count",
                "max_chain_len",
            ],
            aux_a_rows,
            caption="aux_a_lookup",
        )
    )

    # 6.4 aux B
    parts.append("<h3>6.4 辅实验 B：Top-K 维护（FullSort vs MaxHeap）</h3>")
    aux_b_rows: List[List[Any]] = []
    for name, block in (("fullsort", fullsort), ("heap", heap)):
        aux_b_rows.append(
            [
                name,
                block.get("trials_ms"),
                block.get("median_ms"),
                block.get("comparisons"),
                block.get("swaps_or_moves"),
            ]
        )
    parts.append(
        _table(
            [
                "mode",
                "trials_ms",
                "median_ms",
                "comparisons",
                "swaps_or_moves",
            ],
            aux_b_rows,
            caption="aux_b_topk",
        )
    )

    # 6.5 scaling
    parts.append("<h3>6.5 多规模趋势</h3>")
    scaling_sorted = sorted(
        scaling, key=lambda r: _as_float(_dict(r).get("n_train")) or 0.0
    )
    scaling_rows: List[List[Any]] = []
    for row in scaling_sorted:
        row = _dict(row)
        scale_speedup = _ratio(
            row.get("linear_median_ms"), row.get("balltree_median_ms")
        )
        scaling_rows.append(
            [
                row.get("n_train"),
                row.get("trials"),
                row.get("leaf_size"),
                row.get("index_build_ms"),
                row.get("linear_median_ms"),
                row.get("linear_avg_dist_calcs"),
                row.get("linear_comparisons"),
                row.get("balltree_median_ms"),
                row.get("balltree_avg_dist_calcs"),
                row.get("balltree_comparisons"),
                row.get("balltree_nodes_visited"),
                row.get("balltree_nodes_pruned"),
                row.get("balltree_prune_rate"),
                scale_speedup,
            ]
        )
    parts.append(
        _table(
            [
                "n_train",
                "trials",
                "leaf_size",
                "index_build_ms",
                "linear_median_ms",
                "linear_avg_dist_calcs",
                "linear_comparisons",
                "balltree_median_ms",
                "balltree_avg_dist_calcs",
                "balltree_comparisons",
                "balltree_nodes_visited",
                "balltree_nodes_pruned",
                "balltree_prune_rate",
                "加速比（linear/balltree）",
            ],
            scaling_rows,
            caption="scaling",
        )
    )

    # 6.6 memory
    parts.append("<h3>6.6 内存字节构成</h3>")
    mem_rows: List[List[Any]] = []
    for key, value in memory.items():
        if key == "note":
            continue
        mib: Any = None
        fv = _as_float(value)
        if fv is not None:
            mib = f"{fv / 1048576.0:.6f}"
        mem_rows.append([key, value, mib])
    parts.append(
        _table(["字段", "bytes", "MiB（派生显示）"], mem_rows)
    )
    if memory.get("note") is not None:
        parts.append(
            f'<p class="source-note">memory_bytes.note：{_esc(memory.get("note"))}</p>'
        )

    # exp2 summary
    if exp2_summary:
        summary_items = [
            ["deep_trained_bank", exp2_summary.get("deep_trained_bank")],
            ["scaler_bin", exp2_summary.get("scaler_bin")],
            ["bench_json", exp2_summary.get("bench_json")],
            ["verify_equiv_json", exp2_summary.get("verify_equiv_json")],
            ["figure_exp2", exp2_summary.get("figure_exp2")],
        ]
        parts.append(
            _details(
                "exp2_summary.json 摘要",
                _table(["字段", "值"], summary_items)
                + (
                    f'<h4>bench_stdout</h4>{_code_block(exp2_summary.get("bench_stdout"))}'
                    if exp2_summary.get("bench_stdout") is not None
                    else ""
                ),
            )
        )

    parts.append("<h3>6.7 实验二插图（300 DPI）</h3>")
    parts.append(_figure_by_key(data, "fig2_exp2_bench", artifacts_dir))
    return "".join(parts)


# ---------------------------------------------------------------------------
# Section 7: prediction
# ---------------------------------------------------------------------------


def _render_predict(data: Mapping[str, Any], artifacts_dir: Path) -> str:
    pred_one = _dict(data.get("predict_one"))
    pred_doc = _dict(pred_one.get("pred_one"))
    prediction = _dict(pred_doc.get("prediction"))
    trace = _dict(pred_one.get("trace_one"))
    batch = _dict(data.get("predict_batch"))
    pb = _dict(batch.get("predict_batch"))
    cg = _dict(batch.get("confusion_graph"))
    cmv = _dict(batch.get("cm_verification"))
    online = _dict(batch.get("online_offline"))
    rename = _dict(_dict(data.get("acceptance")).get("path_leak_rename_test"))

    parts: List[str] = []
    parts.append(
        '<p class="section-lead">单图在线预测（图 3）、五类 score/votes、编号化 trace，'
        f"以及 {_esc(pb.get('total'))} 张 {_esc(pb.get('split'))} 批量评测的 5×5 混淆矩阵、"
        "ConfusionGraph、在线/离线一致性与改名防泄露验证。</p>"
    )
    parts.append("<h3>7.1 单图在线预测（图 3）</h3>")
    parts.append(_figure_by_key(data, "fig3_single_prediction", artifacts_dir))

    query_vec = pred_doc.get("query_vector")
    query_vec_len = len(query_vec) if isinstance(query_vec, list) else None
    ops = _dict(prediction.get("ops"))
    steps = _list(trace.get("steps"))
    neighbors = _list(prediction.get("neighbors"))
    top1 = _dict(neighbors[0]) if neighbors else {}
    parts.append(
        _chips(
            [
                ("图像", pred_doc.get("image")),
                ("encoder_ckpt", pred_doc.get("encoder_ckpt")),
                ("train_bank", pred_doc.get("train_bank")),
                ("scaler", pred_doc.get("scaler")),
                ("k", pred_doc.get("k")),
                ("beta", pred_doc.get("beta")),
                ("retrieval_mode", pred_doc.get("retrieval_mode")),
                ("query_vector 维数", query_vec_len),
                ("query_vector_norm", pred_doc.get("query_vector_norm")),
                ("k_requested", prediction.get("k_requested")),
                ("k_used", prediction.get("k_used")),
                ("pred_label", prediction.get("pred_label")),
                ("pred_zh", prediction.get("pred_zh")),
                ("pred_en", prediction.get("pred_en")),
                ("tie_break_level", prediction.get("tie_break_level")),
                (
                    "Top-1 近邻",
                    (
                        f"rank={_fmt(top1.get('rank'))} · sample_id={_fmt(top1.get('sample_id'))} · "
                        f"dist={_fmt(top1.get('dist'))} · {_fmt(top1.get('label_zh'))}"
                        if top1
                        else MISSING_TEXT
                    ),
                ),
                ("trace 步数", len(steps)),
            ]
        )
    )

    scores = _list(prediction.get("scores"))
    votes = _list(prediction.get("votes"))
    dist_sum = _list(prediction.get("dist_sum"))
    class_rows: List[List[Any]] = []
    for idx in range(NUM_CLASSES):
        class_rows.append(
            [
                idx,
                _class_name(idx),
                _class_en(idx),
                scores[idx] if idx < len(scores) else None,
                votes[idx] if idx < len(votes) else None,
                dist_sum[idx] if idx < len(dist_sum) else None,
            ]
        )
    parts.append(
        _table(
            ["类别编号", "中文名", "英文名", "score", "votes", "dist_sum"],
            class_rows,
            caption="单图预测五类分数（pred_one.json prediction.scores / votes / dist_sum）",
        )
    )
    parts.append("<h4>Top-K 近邻</h4>")
    parts.append(
        _table(
            ["rank", "sample_id", "row_idx", "label", "label_en", "label_zh", "dist"],
            [
                [
                    _dict(n).get("rank"),
                    _dict(n).get("sample_id"),
                    _dict(n).get("row_idx"),
                    _dict(n).get("label"),
                    _dict(n).get("label_en"),
                    _dict(n).get("label_zh"),
                    _dict(n).get("dist"),
                ]
                for n in neighbors
            ],
        )
    )
    parts.append("<h4>算子计数（ops）</h4>")
    parts.append(
        _table(
            ["字段", "值"],
            [[k, v] for k, v in ops.items()],
        )
    )
    compare_modes = _dict(prediction.get("compare_modes"))
    mode_rows: List[List[Any]] = []
    for mode_name, block in compare_modes.items():
        if not isinstance(block, Mapping):
            continue
        mode_ops = _dict(block.get("ops"))
        mode_rows.append(
            [
                mode_name,
                block.get("pred_label"),
                block.get("pred_en"),
                block.get("scores"),
                block.get("votes"),
                mode_ops.get("dist_calcs"),
                mode_ops.get("comparisons"),
                mode_ops.get("swaps_or_moves"),
                mode_ops.get("nodes_visited"),
                mode_ops.get("nodes_pruned"),
                mode_ops.get("points_pruned_annular"),
                mode_ops.get("extra_bytes"),
            ]
        )
    parts.append("<h4>三模式对比（compare_modes）</h4>")
    parts.append(
        _table(
            [
                "mode",
                "pred_label",
                "pred_en",
                "scores",
                "votes",
                "ops.dist_calcs",
                "ops.comparisons",
                "ops.swaps_or_moves",
                "ops.nodes_visited",
                "ops.nodes_pruned",
                "ops.points_pruned_annular",
                "ops.extra_bytes",
            ],
            mode_rows,
        )
    )
    parts.append(
        _chips(
            [
                ("equivalent", compare_modes.get("equivalent")),
                ("differences", compare_modes.get("differences")),
                ("max_distance_diff", compare_modes.get("max_distance_diff")),
                ("equivalence", compare_modes.get("equivalence")),
            ]
        )
    )

    # trace
    parts.append("<h4>编号化 trace 追踪</h4>")
    trace_ops = _dict(trace.get("ops"))
    parts.append(
        _table(
            [
                "command",
                "sample_id",
                "split",
                "feat_dim",
                "k",
                "beta",
                "mode",
                "tie_break_level",
                "pred_label",
                "pred_zh",
                "steps 数量",
            ],
            [
                [
                    trace.get("command"),
                    trace.get("sample_id"),
                    trace.get("split"),
                    trace.get("feat_dim"),
                    trace.get("k"),
                    trace.get("beta"),
                    trace.get("mode"),
                    trace.get("tie_break_level"),
                    trace.get("pred_label"),
                    trace.get("pred_zh"),
                    len(steps),
                ]
            ],
        )
    )
    parts.append(
        _table(
            ["ops 字段", "值"],
            [[k, v] for k, v in trace_ops.items()],
        )
    )
    step_rows: List[List[Any]] = []
    for step in steps[:12]:
        step = _dict(step)
        step_rows.append(
            [
                step.get("step"),
                step.get("phase"),
                step.get("event"),
                step.get("action"),
                step.get("message"),
            ]
        )
    parts.append("<h4>trace 前 12 步</h4>")
    parts.append(
        _table(["step", "phase", "event", "action", "message"], step_rows)
    )
    parts.append(
        _details(
            f"完整 trace_one.json（{len(steps)} 步）",
            _code_block(trace),
        )
    )

    # 7.2 batch
    parts.append(
        f"<h3>7.2 批量评测（{_esc(pb.get('split'))} {_esc(pb.get('total'))} 张）</h3>"
    )
    pb_acc = _as_float(pb.get("accuracy"))
    parts.append(
        _chips(
            [
                ("split", pb.get("split")),
                ("k", pb.get("k")),
                ("beta", pb.get("beta")),
                ("mode", pb.get("mode")),
                ("total", pb.get("total")),
                ("correct", pb.get("correct")),
                ("accuracy", pb.get("accuracy")),
                ("accuracy（%）", f"{pb_acc * 100:.4f}%" if pb_acc is not None else MISSING_TEXT),
                ("row_totals", pb.get("row_totals")),
                ("per_class_recall", pb.get("per_class_recall")),
            ]
        )
    )
    cm = _list(pb.get("confusion_matrix"))
    matrix_headers = ["真实 \\ 预测"] + [
        f"{i} {_class_name(i)}" for i in range(NUM_CLASSES)
    ] + ["行合计"]
    matrix_rows: List[List[Any]] = []
    for r in range(NUM_CLASSES):
        row_vals = _list(cm[r]) if r < len(cm) else []
        cells: List[Any] = [f"{r} {_class_name(r)}"]
        for c in range(NUM_CLASSES):
            val = row_vals[c] if c < len(row_vals) else None
            if r == c:
                cells.append(_Raw(f'<span class="cm-cell cm-diag">{_esc(val)}</span>'))
            else:
                nonzero = _as_float(val) not in (None, 0.0)
                cls = "cm-cell cm-err" if nonzero else "cm-cell cm-zero"
                cells.append(_Raw(f'<span class="{cls}">{_esc(val)}</span>'))
        row_totals = _list(pb.get("row_totals"))
        cells.append(row_totals[r] if r < len(row_totals) else None)
        matrix_rows.append(cells)
    parts.append("<h4>5×5 混淆矩阵（行=真实类别，列=预测类别）</h4>")
    parts.append(_table(matrix_headers, matrix_rows))
    parts.append(
        _details(
            "confusion_matrix_test.csv 原始行",
            _table(
                [
                    "true_label",
                    "true_en",
                    "true_zh",
                    "pred_0",
                    "pred_1",
                    "pred_2",
                    "pred_3",
                    "pred_4",
                    "row_total",
                ],
                [
                    [
                        _dict(r).get("true_label"),
                        _dict(r).get("true_en"),
                        _dict(r).get("true_zh"),
                        _dict(r).get("pred_0"),
                        _dict(r).get("pred_1"),
                        _dict(r).get("pred_2"),
                        _dict(r).get("pred_3"),
                        _dict(r).get("pred_4"),
                        _dict(r).get("row_total"),
                    ]
                    for r in _list(batch.get("confusion_matrix_csv"))
                ],
            ),
        )
    )
    filter_pair = _dict(pb.get("filter_pair"))
    parts.append(
        _table(
            ["字段", "值"],
            [
                ["true_label", filter_pair.get("true_label")],
                ["true_zh", filter_pair.get("true_zh")],
                ["true_en", filter_pair.get("true_en")],
                ["pred_label", filter_pair.get("pred_label")],
                ["pred_zh", filter_pair.get("pred_zh")],
                ["pred_en", filter_pair.get("pred_en")],
                ["count", filter_pair.get("count")],
                ["sample_ids", filter_pair.get("sample_ids")],
                ["display_ids", filter_pair.get("display_ids")],
            ],
            caption="唯一误分对（filter_pair）",
        )
    )
    parts.append(
        _details(
            "filter_pair_4_3.csv",
            _table(
                ["sample_id", "display_id", "true_label", "pred_label"],
                [
                    [
                        _dict(r).get("sample_id"),
                        _dict(r).get("display_id"),
                        _dict(r).get("true_label"),
                        _dict(r).get("pred_label"),
                    ]
                    for r in _list(batch.get("filter_pair_csv"))
                ],
            ),
        )
    )
    ops_totals = _dict(pb.get("ops_totals"))
    parts.append("<h4>批量评测 ops_totals</h4>")
    parts.append(
        _table(["字段", "值"], [[k, v] for k, v in ops_totals.items()])
    )

    # 7.3 confusion graph + cm verification
    parts.append("<h3>7.3 ConfusionGraph 与混淆矩阵闭环核验</h3>")
    parts.append(
        _chips(
            [
                ("num_vertices", cg.get("num_vertices")),
                ("num_edges", cg.get("num_edges")),
                ("total_misclassified", cg.get("total_misclassified")),
                ("total_samples", cg.get("total_samples")),
                ("conservation_ok", cg.get("conservation_ok")),
            ]
        )
    )
    edges = _list(cg.get("edges"))
    parts.append("<h4>ConfusionGraph 边</h4>")
    parts.append(
        _table(
            ["from", "from_zh", "from_en", "to", "to_zh", "to_en", "weight"],
            [
                [
                    _dict(e).get("from"),
                    _dict(e).get("from_zh"),
                    _dict(e).get("from_en"),
                    _dict(e).get("to"),
                    _dict(e).get("to_zh"),
                    _dict(e).get("to_en"),
                    _dict(e).get("weight"),
                ]
                for e in edges
            ],
        )
    )
    vertices = _list(cg.get("vertices"))
    parts.append("<h4>ConfusionGraph 顶点</h4>")
    parts.append(
        _table(
            ["id", "en", "zh", "correct", "out_degree", "in_degree", "out_weight", "in_weight"],
            [
                [
                    _dict(v).get("id"),
                    _dict(v).get("en"),
                    _dict(v).get("zh"),
                    _dict(v).get("correct"),
                    _dict(v).get("out_degree"),
                    _dict(v).get("in_degree"),
                    _dict(v).get("out_weight"),
                    _dict(v).get("in_weight"),
                ]
                for v in vertices
            ],
        )
    )
    simple_paths = _list(cg.get("simple_paths"))
    parts.append(
        _chips(
            [
                ("adjacency", cg.get("adjacency")),
                ("simple_paths", simple_paths),
                ("top_edges", cg.get("top_edges")),
                ("mutual_pairs", cg.get("mutual_pairs")),
            ]
        )
    )
    if isinstance(cg.get("bfs"), list):
        parts.append(
            _details(
                "BFS 结果（confusion_graph.json）",
                _code_block(cg.get("bfs")),
            )
        )
    if _dict(batch.get("graph_analyze")):
        parts.append(_json_details(batch.get("graph_analyze"), "graph_analyze.json"))

    checks = _dict(cmv.get("checks"))
    parts.append("<h4>cm_verification.json</h4>")
    parts.append(
        _chips(
            [
                ("passed", cmv.get("passed")),
                ("manifest_test_counts", cmv.get("manifest_test_counts")),
                ("manifest_test_total", cmv.get("manifest_test_total")),
                ("cm_row_totals", cmv.get("cm_row_totals")),
                ("cm_total", cmv.get("cm_total")),
                ("cm_correct", cmv.get("cm_correct")),
                ("accuracy_from_cm", cmv.get("accuracy_from_cm")),
                ("accuracy_reported", cmv.get("accuracy_reported")),
            ]
        )
    )
    parts.append(
        _table(
            ["检查项", "结果"],
            [[k, _bool_badge(v)] if isinstance(v, bool) else [k, v] for k, v in checks.items()],
        )
    )

    # 7.4 online/offline
    parts.append(
        f"<h3>7.4 在线 / 离线一致性（{_esc(online.get('samples_checked'))} 张 TEST）</h3>"
    )
    online_rows = _list(online.get("rows"))
    max_diff: Optional[float] = None
    for row in online_rows:
        v = _as_float(_dict(row).get("feature_max_abs_diff"))
        if v is not None and (max_diff is None or v > max_diff):
            max_diff = v
    parts.append(
        _chips(
            [
                ("samples_checked", online.get("samples_checked")),
                ("feature_tolerance", online.get("feature_tolerance")),
                ("passed", online.get("passed")),
                ("实测 max(feature_max_abs_diff)", max_diff),
            ]
        )
    )
    parts.append(
        _table(
            [
                "sample_id",
                "display_id",
                "rel_image_key",
                "feature_max_abs_diff",
                "feature_ok",
                "online_pred_label",
                "offline_vec_pred_label",
                "batch_pred_label",
                "online_topk_ids",
                "offline_topk_ids",
                "pred_match",
                "topk_match",
            ],
            [
                [
                    _dict(r).get("sample_id"),
                    _dict(r).get("display_id"),
                    _dict(r).get("rel_image_key"),
                    _dict(r).get("feature_max_abs_diff"),
                    _dict(r).get("feature_ok"),
                    _dict(r).get("online_pred_label"),
                    _dict(r).get("offline_vec_pred_label"),
                    _dict(r).get("batch_pred_label"),
                    _dict(r).get("online_topk_ids"),
                    _dict(r).get("offline_topk_ids"),
                    _dict(r).get("pred_match"),
                    _dict(r).get("topk_match"),
                ]
                for r in online_rows
            ],
            caption="online_offline_consistency.json rows",
        )
    )

    # 7.5 rename anti-leak
    parts.append("<h3>7.5 改名防泄露测试</h3>")
    rename_rows = [
        [key, value]
        for key, value in rename.items()
        if key != "decoy_files"
    ]
    parts.append(_table(["字段", "值"], rename_rows))
    parts.append(
        _table(
            ["decoy_files"],
            [[p] for p in _list(rename.get("decoy_files"))],
        )
    )
    return "".join(parts)


# ---------------------------------------------------------------------------
# Section 8: C11 evidence
# ---------------------------------------------------------------------------


def _ae_block_summary(block: Mapping[str, Any]) -> Dict[str, Any]:
    block = _dict(block)
    return {
        "k": block.get("k"),
        "pred_label": block.get("pred_label"),
        "pred_zh": block.get("pred_zh"),
        "pred_en": block.get("pred_en"),
        "tie_break_level": block.get("tie_break_level"),
        "votes": block.get("votes"),
        "score": block.get("score"),
        "dist_sum": block.get("dist_sum"),
        "sorted_neighbors": block.get("sorted_neighbors"),
        "heap_array_final": block.get("heap_array_final"),
        "rounds_count": len(_list(block.get("rounds"))),
    }


def _render_c11(data: Mapping[str, Any], artifacts_dir: Path) -> str:
    evidence = _dict(data.get("evidence"))
    c11_ds = _dict(evidence.get("c11_test_ds"))
    c11_ae = _dict(evidence.get("c11_test_ae"))
    asan = evidence.get("asan_ubsan_run")
    ev_index = _dict(evidence.get("evidence_index"))
    source_audit = _dict(evidence.get("source_compliance_audit"))
    ds_summary = _dict(c11_ds.get("summary"))
    parts: List[str] = []
    parts.append(
        f'<p class="section-lead">独立 C11 进程 rose_engine 的 test-ds {_esc(ds_summary.get("total"))} 项测试、test-ae A–E 手算验收、'
        "ASan+UBSan 运行日志与系统结构插图。</p>"
    )

    parts.append("<h3>8.1 系统与数据结构插图（300 DPI）</h3>")
    parts.append(
        '<div class="figure-grid">'
        f"{_figure_by_key(data, 'fig1_system_flow', artifacts_dir)}"
        f"{_figure_by_key(data, 'figS1_balltree_state', artifacts_dir)}"
        f"{_figure_by_key(data, 'figS2_heap_state', artifacts_dir)}"
        f"{_figure_by_key(data, 'figA1_ae_flow', artifacts_dir)}"
        f"</div>"
    )

    # 8.2 A-E
    parts.append("<h3>8.2 A–E 手算验收（K=3 标准、K=1、e-dist=1.5 变体）</h3>")
    e_dist = c11_ae.get("e_dist")
    variants = _dict(c11_ae.get("variants"))
    ae_cases: List[Tuple[str, Any, Mapping[str, Any]]] = [
        ("K=3 标准", e_dist, _dict(c11_ae.get("k3"))),
        ("K=1 抽查", e_dist, _dict(c11_ae.get("k1"))),
    ]
    for vkey, vblock in variants.items():
        vblock = _dict(vblock)
        if "1.5" in str(vkey):
            ae_cases.append(
                (f"K=3 变体（{vkey}）", str(vkey).replace("e_dist_", ""), _dict(vblock.get("k3")))
            )
            ae_cases.append(
                (f"K=1 变体（{vkey}）", str(vkey).replace("e_dist_", ""), _dict(vblock.get("k1")))
            )
    ae_rows: List[List[Any]] = []
    ae_row_classes: List[str] = []
    for case_name, ed, block in ae_cases:
        info = _ae_block_summary(block)
        ae_rows.append(
            [
                case_name,
                ed,
                info.get("k"),
                info.get("pred_label"),
                info.get("pred_zh"),
                info.get("pred_en"),
                info.get("tie_break_level"),
                info.get("score"),
                info.get("votes"),
                info.get("dist_sum"),
                _neighbors_text(info.get("sorted_neighbors")),
                [
                    f"{_dict(x).get('name')}:id={_dict(x).get('sample_id')},dist={_dict(x).get('dist')}"
                    for x in _list(info.get("heap_array_final"))
                ],
                info.get("rounds_count"),
            ]
        )
        ae_row_classes.append("warn-row" if "变体" in case_name else "")
    parts.append(
        _table(
            [
                "配置",
                "e_dist",
                "k",
                "pred_label",
                "pred_zh",
                "pred_en",
                "tie_break_level",
                "score",
                "votes",
                "dist_sum",
                "sorted_neighbors（有序 Top-K）",
                "heap_array_final",
                "rounds",
            ],
            ae_rows,
            row_classes=ae_row_classes,
            caption="c11_test_ae.json · 变体行高亮",
        )
    )
    parts.append("<h4>测试点（A–E）</h4>")
    parts.append(
        _table(
            ["name", "sample_id", "vec", "label", "label_en", "label_zh", "dist"],
            [
                [
                    _dict(p).get("name"),
                    _dict(p).get("sample_id"),
                    _dict(p).get("vec"),
                    _dict(p).get("label"),
                    _dict(p).get("label_en"),
                    _dict(p).get("label_zh"),
                    _dict(p).get("dist"),
                ]
                for p in _list(c11_ae.get("points"))
            ],
        )
    )
    k3_block = _dict(c11_ae.get("k3"))
    k3_rounds = _list(k3_block.get("rounds"))
    parts.append("<h4>K=3 标准：逐轮堆状态</h4>")
    parts.append(
        _table(
            [
                "round",
                "sample",
                "sample_id",
                "dist",
                "action",
                "reason",
                "heap_size_before",
                "heap_size_after",
                "heap_array_after",
            ],
            [
                [
                    _dict(r).get("round"),
                    _dict(r).get("sample"),
                    _dict(r).get("sample_id"),
                    _dict(r).get("dist"),
                    _dict(r).get("action"),
                    _dict(r).get("reason"),
                    _dict(r).get("heap_size_before"),
                    _dict(r).get("heap_size_after"),
                    [
                        f"{_dict(x).get('name')}({_dict(x).get('dist')})"
                        for x in _list(_dict(r).get("heap_array_after"))
                    ],
                ]
                for r in k3_rounds
            ],
        )
    )

    # 8.3 test-ds group summary
    parts.append(
        f"<h3>8.3 test-ds {_esc(ds_summary.get('total'))} 项按 group 汇总</h3>"
    )
    summary = ds_summary
    tests = _list(c11_ds.get("tests"))
    parts.append(
        _chips(
            [
                ("command", c11_ds.get("command")),
                ("ok", c11_ds.get("ok")),
                ("total", summary.get("total")),
                ("passed", summary.get("passed")),
                ("failed", summary.get("failed")),
            ]
        )
    )
    group_order: List[str] = []
    group_stats: Dict[str, Dict[str, int]] = {}
    for test in tests:
        test = _dict(test)
        group = str(test.get("group"))
        if group not in group_stats:
            group_order.append(group)
            group_stats[group] = {"total": 0, "passed": 0, "failed": 0}
        group_stats[group]["total"] += 1
        if test.get("passed") is True:
            group_stats[group]["passed"] += 1
        else:
            group_stats[group]["failed"] += 1
    parts.append(
        _table(
            ["group", "total", "passed", "failed"],
            [[g, group_stats[g]["total"], group_stats[g]["passed"], group_stats[g]["failed"]] for g in group_order],
            caption="test-ds 分组统计",
        )
    )
    parts.append(
        _details(
            f"test-ds 全部 {len(tests)} 项明细",
            _table(
                ["group", "name", "passed", "detail"],
                [
                    [
                        _dict(t).get("group"),
                        _dict(t).get("name"),
                        _dict(t).get("passed"),
                        _dict(t).get("detail"),
                    ]
                    for t in tests
                ],
            ),
        )
    )

    # 8.4 evidence index summary
    parts.append("<h3>8.4 evidence_index.json 摘要</h3>")
    trace_sum = _dict(ev_index.get("trace_one_summary"))
    ev_rows = [
        ["export_evidence", ev_index.get("export_evidence")],
        ["out_dir", ev_index.get("out_dir")],
        ["elapsed_sec", ev_index.get("elapsed_sec")],
        ["c11_test_ds_summary", ev_index.get("c11_test_ds_summary")],
        ["c11_test_ae_e_dist", ev_index.get("c11_test_ae_e_dist")],
        ["c11_test_ae_k3_pred_label", ev_index.get("c11_test_ae_k3_pred_label")],
        ["c11_test_ae_k3_pred_zh", ev_index.get("c11_test_ae_k3_pred_zh")],
        ["c11_test_ae_k1_pred_label", ev_index.get("c11_test_ae_k1_pred_label")],
        ["c11_test_ae_variant_e15_pred_label", ev_index.get("c11_test_ae_variant_e15_pred_label")],
        ["trace_one_summary.pred_label", trace_sum.get("pred_label")],
        ["trace_one_summary.pred_zh", trace_sum.get("pred_zh")],
        ["trace_one_summary.k_used", trace_sum.get("k_used")],
        ["trace_one_summary.steps_count", trace_sum.get("steps_count")],
    ]
    parts.append(_table(["字段", "值"], ev_rows))
    dump_hash = _dict(evidence.get("dump_vec_hash"))
    dump_scan = _dict(evidence.get("dump_vec_scan"))
    parts.append("<h4>dump-vec：Hash 查找 vs SeqScan 对比</h4>")
    parts.append(
        _table(
            [
                "lookup",
                "sample_id",
                "feat_dim",
                "split",
                "label_zh",
                "ops",
                "seq_size",
                "hash_stats",
                "first8",
            ],
            [
                [
                    _dict(d).get("lookup"),
                    _dict(d).get("sample_id"),
                    _dict(d).get("feat_dim"),
                    _dict(d).get("split"),
                    _dict(d).get("label_zh"),
                    _dict(d).get("ops"),
                    _dict(d).get("seq_size"),
                    _dict(d).get("hash_stats"),
                    _dict(d).get("first8"),
                ]
                for d in (dump_hash, dump_scan)
                if d
            ],
        )
    )

    # 8.5 ASan log
    parts.append("<h3>8.5 ASan + UBSan 运行日志</h3>")
    if isinstance(asan, str):
        lines = asan.splitlines()
        parts.append(f"<p>日志行数：{len(lines)} 行（前 10 行如下）</p>")
        parts.append(_code_block("\n".join(lines[:10])))
        parts.append(_details("完整 asan_ubsan_run.txt", _code_block(asan)))
    else:
        parts.append(
            f'<p class="missing">artifacts/evidence/asan_ubsan_run.txt：{MISSING_TEXT}</p>'
        )

    # 8.6 source compliance
    parts.append("<h3>8.6 源码合规扫描（source_compliance_audit.json）</h3>")
    parts.append(
        _chips(
            [
                ("passed", source_audit.get("passed")),
                ("python_files_scanned", len(_list(source_audit.get("python_files_scanned")))),
                ("banned_imports_checked", source_audit.get("banned_imports_checked")),
                ("banned_import_hits", source_audit.get("banned_import_hits")),
                ("hardcoded_path_hits", source_audit.get("hardcoded_path_hits")),
                ("precedence_note", source_audit.get("precedence_note")),
            ]
        )
    )
    return "".join(parts)


# ---------------------------------------------------------------------------
# Section 9: acceptance and optimization
# ---------------------------------------------------------------------------


_OPT_BENCH_PARAMS = (
    "k",
    "beta",
    "feat_dim",
    "leaf_size",
    "trials",
    "n_train",
    "n_test_queries",
)
_OPT_BENCH_MODES = ("linear", "balltree")
_OPT_BENCH_FIELDS = (
    "median_ms",
    "mean_ms",
    "avg_ms_per_query",
    "avg_dist_calcs",
    "total_dist_calcs",
    "comparisons",
    "swaps_or_moves",
    "nodes_visited",
    "nodes_pruned",
    "points_pruned_annular",
    "prune_rate",
)
_OPT_BENCH_TOP_FIELDS = (
    "preprocess_ms",
    "index_build_ms",
    "index_build_ms_balltree",
    "index_build_ms_linear",
)
_OPT_BENCH_GATE_FIELDS = (
    "passed",
    "samples_checked",
    "differences",
    "max_distance_diff",
)


def _speedup_cell(numerator: Any, denominator: Any) -> str:
    ratio = _ratio(numerator, denominator)
    if ratio is None:
        return MISSING_TEXT
    return f"{_fmt(ratio)}（{ratio:.2f}×）"


def _render_bench_before_after(before: Any, after: Any) -> str:
    """Render the before/after bench comparison using raw JSON values only."""
    b = _dict(before)
    a = _dict(after)
    if not b or not a:
        return f'<p class="missing">{MISSING_TEXT}</p>'
    parts: List[str] = []
    params_match = all(b.get(key) == a.get(key) for key in _OPT_BENCH_PARAMS)
    parts.append(
        '<p class="source-note">参数一致：'
        + _esc(params_match)
        + "（"
        + "，".join(f"{key}={_esc(b.get(key))}" for key in _OPT_BENCH_PARAMS)
        + "）；等价门禁：before passed="
        + _esc(_dig(b, "equivalence_gate", "passed"))
        + " / after passed="
        + _esc(_dig(a, "equivalence_gate", "passed"))
        + "</p>"
    )
    b_lin = _dig(b, "main_experiment", "linear", "median_ms")
    b_bt = _dig(b, "main_experiment", "balltree", "median_ms")
    a_lin = _dig(a, "main_experiment", "linear", "median_ms")
    a_bt = _dig(a, "main_experiment", "balltree", "median_ms")
    b_speed = _ratio(b_lin, b_bt)
    a_speed = _ratio(a_lin, a_bt)
    parts.append(
        _chips(
            [
                (
                    "Linear median_ms：优化前 → 优化后",
                    f"{_fmt(b_lin)} → {_fmt(a_lin)} ms（{_speedup_cell(b_lin, a_lin)}）",
                ),
                (
                    "BallTree median_ms：优化前 → 优化后",
                    f"{_fmt(b_bt)} → {_fmt(a_bt)} ms（{_speedup_cell(b_bt, a_bt)}）",
                ),
                (
                    "加速比 linear.median_ms / balltree.median_ms：优化前 → 优化后",
                    (
                        f"{_fmt(b_speed)}（{b_speed:.2f}×） → {_fmt(a_speed)}（{a_speed:.2f}×）"
                        if b_speed is not None and a_speed is not None
                        else MISSING_TEXT
                    ),
                ),
            ]
        )
    )
    rows: List[List[Any]] = []
    for mode in _OPT_BENCH_MODES:
        bm = _dict(_dig(b, "main_experiment", mode))
        am = _dict(_dig(a, "main_experiment", mode))
        for field in _OPT_BENCH_FIELDS:
            bv = bm.get(field)
            av = am.get(field)
            rows.append([mode, field, bv, av, _ratio(bv, av)])
    rows.append(
        [
            "summary",
            "加速比 linear.median_ms / balltree.median_ms",
            (
                f"{_fmt(b_speed)}（{b_speed:.2f}×）"
                if b_speed is not None
                else MISSING_TEXT
            ),
            (
                f"{_fmt(a_speed)}（{a_speed:.2f}×）"
                if a_speed is not None
                else MISSING_TEXT
            ),
            _ratio(b_speed, a_speed),
        ]
    )
    for field in _OPT_BENCH_TOP_FIELDS:
        bv = b.get(field)
        av = a.get(field)
        rows.append(["top-level", field, bv, av, _ratio(bv, av)])
    for field in _OPT_BENCH_GATE_FIELDS:
        bv = _dig(b, "equivalence_gate", field)
        av = _dig(a, "equivalence_gate", field)
        rows.append(
            ["equivalence_gate", field, bv, av, "一致" if bv == av else "不一致"]
        )
    parts.append(
        _table(
            [
                "分组",
                "字段",
                "优化前（bench_before_distance_unroll.json）",
                "优化后（exp2/bench.json）",
                "优化前 / 优化后",
            ],
            rows,
            caption="优化前后 bench 对照",
            table_id="bench-before-after-table",
        )
    )
    parts.append(
        _json_details(
            b, "优化前 bench 原始 JSON（bench_before_distance_unroll.json）"
        )
    )
    return "".join(parts)


def _render_system_build(data: Mapping[str, Any]) -> str:
    """Render section 9.4: finished system distribution status and contracts."""
    system_build = _dict(data.get("system_build"))
    dist_status = system_build.get("dist_status")
    parts: List[str] = []
    parts.append("<h3>9.4 成品系统与隔离构建</h3>")
    parts.append(
        '<p class="section-lead">成品系统在仓库外独立 dist 目录中构建与运行；'
        "下方展示 dist 状态产物（若已提供）与固定的构建/运行契约。</p>"
    )
    parts.append("<h4>成品系统状态（artifacts/dist/dist_status.json）</h4>")
    parts.append(
        '<p class="source-note">路径：<code>artifacts/dist/dist_status.json</code></p>'
    )
    if dist_status is not None:
        parts.append(_render_generic_json(dist_status))
    else:
        parts.append(
            f'<p class="missing">artifacts/dist/dist_status.json：{MISSING_TEXT}</p>'
            '<p class="source-note">若提供 <code>artifacts/dist/dist_status.json</code>，'
            "将在此处显示其中的全部字段：Windows 与 WSL 成品目录、引擎路径与 SHA-256、"
            "运行时 Python、自检结果、训练/测试结果、隔离验证等。</p>"
        )
    contract_rows = [
        [
            "scripts/build_dist.py",
            "在仓库外生成 dist：编译 rose_engine（-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror）、"
            "复制 rose_detect 到 dist/app/rose_detect、生成 bootstrap.py、启动器与 dist_manifest.json。",
        ],
        [
            "python -I + bootstrap.py",
            "隔离启动：python -I 启动 dist 内 bootstrap.py；bootstrap.py 移除 source_repo 路径，"
            "强制 ROSE_ENGINE 指向 dist 引擎，并断言所有已加载的 rose_detect* 模块均来自 dist。",
        ],
        [
            "rose-detect.cmd（仓库根）",
            "Windows 统一 CLI 包装：python -m rose_detect %*",
        ],
        [
            "rose-detect.sh（仓库根）",
            'Linux/WSL 统一 CLI 包装：exec python3 -m rose_detect "$@"',
        ],
        [
            "docs/SPEC.md",
            "冻结契约：C11 冻结头文件、二进制文件头与 JSON 协议字段；契约只读铁律与变更升级仲裁（§10.4）。",
        ],
    ]
    parts.append("<h4>构建与运行契约</h4>")
    parts.append(_kv_table(contract_rows, caption="成品系统与隔离构建契约"))
    contract_files = _dict(system_build.get("contract_files"))
    if contract_files:
        file_rows: List[List[Any]] = []
        for rel, info in contract_files.items():
            info = _dict(info)
            file_rows.append(
                [rel, info.get("exists"), info.get("bytes"), info.get("sha256")]
            )
        parts.append(
            _table(
                ["契约文件", "存在", "字节数", "SHA-256"],
                file_rows,
                caption="构建与运行契约文件（磁盘实时核对）",
            )
        )
    return "".join(parts)


def _render_acceptance(data: Mapping[str, Any], artifacts_dir: Path) -> str:
    acceptance_data = _dict(data.get("acceptance"))
    acceptance = _dict(acceptance_data.get("acceptance_report"))
    optimization = _dict(data.get("optimization"))
    items = _list(acceptance.get("items"))
    parts: List[str] = []
    parts.append(
        f'<p class="section-lead">SPEC 11.2 自动化验收矩阵 {_esc(acceptance.get("total"))} 项结果，以及可选性能优化产物'
        "（缺失时显示“（未提供）”，生成后自动渲染）。</p>"
    )
    parts.append(
        f'<h3>9.1 自动验收矩阵（{_esc(acceptance.get("total"))} 项）</h3>'
    )
    parts.append(
        _chips(
            [
                ("passed", acceptance.get("passed")),
                ("total", acceptance.get("total")),
                ("passed_count", acceptance.get("passed_count")),
                ("failed_count", acceptance.get("failed_count")),
                ("acceptance_matrix", acceptance.get("acceptance_matrix")),
                ("timestamp", acceptance.get("timestamp")),
                ("python", acceptance.get("python")),
                ("dataset_root", acceptance.get("dataset_root")),
            ]
        )
    )
    item_rows: List[List[Any]] = []
    item_classes: List[str] = []
    for idx, item in enumerate(items):
        item = _dict(item)
        name = item.get("name")
        item_rows.append(
            [
                idx + 1,
                name,
                ACCEPTANCE_ITEM_ZH.get(str(name), str(name)),
                _bool_badge(item.get("passed"), "通过", "失败"),
                item.get("detail"),
            ]
        )
        item_classes.append("" if item.get("passed") is True else "fail-row")
    parts.append(
        _table(
            ["#", "检查项（name）", "中文说明", "结果", "detail"],
            item_rows,
            row_classes=item_classes,
            caption="acceptance_report.json items",
        )
    )
    if items:
        parts.append(
            _json_details(
                [dict(_dict(it)) for it in items],
                f"{len(items)} 项验收原始证据（items）",
            )
        )

    # 9.2 optimization
    parts.append("<h3>9.2 可选优化产物</h3>")
    before = optimization.get("bench_before_distance_unroll")
    after = _dict(_dict(data.get("exp2")).get("bench"))
    parts.append(
        "<h4>优化前后 bench 对照（bench_before_distance_unroll.json → exp2/bench.json）</h4>"
    )
    parts.append(
        '<p class="source-note">路径：<code>artifacts/optimization/bench_before_distance_unroll.json</code>'
        " → <code>artifacts/exp2/bench.json</code></p>"
    )
    parts.append(_render_bench_before_after(before, after))
    channels_last = optimization.get("channels_last_probe")
    parts.append("<h4>channels_last_probe.json</h4>")
    parts.append(
        '<p class="source-note">路径：<code>artifacts/optimization/channels_last_probe.json</code></p>'
    )
    parts.append(_render_generic_json(channels_last))
    leaf = optimization.get("leaf_size_sweep")
    parts.append("<h4>leaf_size_sweep.json</h4>")
    parts.append(f'<p class="source-note">路径：<code>artifacts/optimization/leaf_size_sweep.json</code></p>')
    parts.append(_render_generic_json(leaf))
    tta = optimization.get("tta_ensemble_probe")
    parts.append("<h4>tta_ensemble_probe.json</h4>")
    parts.append(f'<p class="source-note">路径：<code>artifacts/optimization/tta_ensemble_probe.json</code></p>')
    parts.append(_render_generic_json(tta))
    opt_md = optimization.get("optimization_report_md")
    parts.append("<h4>docs/OPTIMIZATION_REPORT.md</h4>")
    if isinstance(opt_md, str):
        parts.append(_details("docs/OPTIMIZATION_REPORT.md（纯文本）", _code_block(opt_md), open_=True))
    else:
        parts.append(f'<p class="missing">docs/OPTIMIZATION_REPORT.md：{MISSING_TEXT}</p>')

    # 9.3 optional docs
    parts.append("<h3>9.3 过程与审查文档（可选）</h3>")
    for label, key in (
        ("docs/CRITIC_REPORT.md", "critic_report_md"),
        ("docs/CRITIC_REPORT_OPTIMIZATION.md", "critic_report_optimization_md"),
        ("docs/DELIVERY_RECORD.md", "delivery_record_md"),
    ):
        text = optimization.get(key)
        if isinstance(text, str):
            parts.append(_details(f"{label}（{len(text)} chars）", _code_block(text)))
        else:
            parts.append(f'<p class="missing">{_esc(label)}：{MISSING_TEXT}</p>')

    # 9.4 finished system and isolated build
    parts.append(_render_system_build(data))
    return "".join(parts)


# ---------------------------------------------------------------------------
# Section 10: file index
# ---------------------------------------------------------------------------


def _render_file_index(data: Mapping[str, Any], artifacts_dir: Path) -> str:
    file_index = _list(data.get("file_index"))
    missing = _list(data.get("missing"))
    rows: List[List[Any]] = []
    for idx, item in enumerate(file_index):
        item = _dict(item)
        source = str(item.get("source") or "")
        if source == "evidence_index":
            match = item.get("sha256_match")
            if match is True:
                source_html = _Raw('<span class="badge pass">evidence_index · SHA-256 一致</span>')
            elif match is False:
                source_html = _Raw(
                    '<span class="badge fail">evidence_index · SHA-256 不一致</span>'
                    '<div class="sub-line">记录值：bytes='
                    + _esc(item.get("evidence_index_bytes"))
                    + " · sha256="
                    + _esc(item.get("evidence_index_sha256"))
                    + "</div>"
                )
            else:
                source_html = _Raw(f'<span class="badge neutral">{_esc(source)}</span>')
        else:
            source_html = _Raw(f'<span class="badge neutral">{_esc(source)}</span>')
        rows.append(
            [
                idx + 1,
                _Raw(f'<code class="path">{_esc(item.get("path"))}</code>'),
                item.get("bytes"),
                item.get("sha256"),
                source_html,
            ]
        )
    parts: List[str] = []
    parts.append(
        '<p class="section-lead">关键文件相对路径、字节数与 SHA-256（evidence_index.json 条目与磁盘实时计算交叉核对）。</p>'
    )
    parts.append(
        f'<div class="file-search-wrap"><label for="file-search">筛选文件：</label>'
        f'<input id="file-search" type="search" placeholder="输入路径片段，例如 evidence / fig / demo_samples">'
        f'<span class="source-note">共 {len(file_index)} 个文件</span></div>'
    )
    parts.append(
        _table(
            ["#", "相对路径", "大小（bytes）", "SHA-256", "来源 / 核对"],
            rows,
            table_class="data-table file-index-table",
            table_id="file-index-table",
        )
    )
    if missing:
        parts.append("<h3>未提供的文件（缺失）</h3>")
        parts.append(
            _table(
                ["相对路径", "状态"],
                [[p, MISSING_TEXT] for p in missing],
            )
        )
    return "".join(parts)


# ---------------------------------------------------------------------------
# CSS / JS
# ---------------------------------------------------------------------------


_CSS = """
:root {
  --bg: #eef2f8;
  --card: #ffffff;
  --text: #0f172a;
  --muted: #475569;
  --line: #e2e8f0;
  --blue: #1d4ed8;
  --blue-soft: #eff6ff;
  --teal: #0f766e;
  --green: #166534;
  --green-soft: #dcfce7;
  --red: #b91c1c;
  --red-soft: #fee2e2;
  --amber: #b45309;
  --amber-soft: #fff7ed;
  --radius: 16px;
  --shadow: 0 10px 30px rgba(15, 23, 42, 0.07);
  --mono: "Cascadia Code", "Consolas", "SFMono-Regular", "Menlo", monospace;
  --sans: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Hiragino Sans GB", "Source Han Sans SC", "Segoe UI", Arial, sans-serif;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  font-family: var(--sans);
  color: var(--text);
  background:
    radial-gradient(1100px 520px at 8% -5%, #dbeafe 0%, rgba(219, 234, 254, 0) 60%),
    radial-gradient(900px 460px at 100% 0%, #ccfbf1 0%, rgba(204, 251, 241, 0) 55%),
    var(--bg);
  line-height: 1.6;
  font-size: 14px;
}
.topbar {
  position: sticky;
  top: 0;
  z-index: 50;
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 10px 22px;
  background: rgba(255, 255, 255, 0.92);
  backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--line);
  box-shadow: 0 4px 18px rgba(15, 23, 42, 0.05);
}
.brand { font-weight: 800; color: #0b2a5b; white-space: nowrap; letter-spacing: .2px; }
.nav {
  display: flex;
  gap: 4px;
  overflow-x: auto;
  flex: 1 1 auto;
  padding: 2px;
  scrollbar-width: thin;
}
.nav a {
  color: #334155;
  text-decoration: none;
  padding: 6px 10px;
  border-radius: 999px;
  white-space: nowrap;
  font-size: 13px;
  transition: background .15s ease, color .15s ease;
}
.nav a:hover { background: #e0ecff; color: #1d4ed8; }
.nav a.active { background: #1d4ed8; color: #fff; }
.toggle-btn {
  border: 1px solid #cbd5e1;
  background: #f8fafc;
  color: #334155;
  border-radius: 999px;
  padding: 6px 12px;
  cursor: pointer;
  white-space: nowrap;
  font-family: inherit;
  font-size: 12px;
}
.toggle-btn:hover { background: #e2e8f0; }
.container { max-width: 1500px; margin: 0 auto; padding: 24px 22px 60px; }
.card {
  background: var(--card);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  border: 1px solid rgba(226, 232, 240, 0.9);
}
.hero {
  padding: 30px clamp(20px, 3vw, 40px);
  margin-bottom: 22px;
  background: linear-gradient(140deg, #0b2a5b 0%, #153e8a 46%, #0e7490 100%);
  color: #fff;
  border: none;
  box-shadow: 0 18px 44px rgba(11, 42, 91, 0.28);
}
.hero-kicker {
  text-transform: uppercase;
  letter-spacing: 1.8px;
  font-size: 12px;
  font-weight: 700;
  color: #bfdbfe;
}
.hero h1 {
  margin: 10px 0 16px;
  font-size: clamp(24px, 3.2vw, 38px);
  line-height: 1.28;
  font-weight: 800;
  letter-spacing: .3px;
}
.hero-meta { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 22px; }
.hero-subtitle {
  margin: 4px 0 10px;
  font-size: 14px;
  font-weight: 800;
  letter-spacing: 1.2px;
  color: #bfdbfe;
  text-transform: uppercase;
}
.pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: rgba(255, 255, 255, 0.14);
  border: 1px solid rgba(255, 255, 255, 0.24);
  padding: 5px 12px;
  border-radius: 999px;
  font-size: 12.5px;
  color: #f8fafc;
  word-break: break-all;
}
.pill-strong { background: #fff; color: #0b2a5b; font-weight: 800; border-color: #fff; }
.pill code { font-family: var(--mono); font-size: 12px; color: inherit; background: rgba(255,255,255,.16); padding: 1px 5px; border-radius: 5px; }
.pill-strong code { background: #e2e8f0; }
.metrics-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 12px;
  margin: 8px 0 20px;
}
.metric-card {
  background: rgba(255, 255, 255, 0.96);
  color: var(--text);
  border-radius: 14px;
  padding: 14px 16px;
  border: 1px solid rgba(255, 255, 255, 0.55);
  box-shadow: 0 8px 20px rgba(2, 6, 23, 0.18);
  min-width: 0;
}
.metric-label { font-size: 12.5px; color: #475569; font-weight: 700; letter-spacing: .2px; }
.metric-value {
  font-size: clamp(21px, 2vw, 29px);
  font-weight: 800;
  line-height: 1.25;
  margin: 4px 0;
  color: #0b2a5b;
  word-break: break-word;
}
.metric-sub { font-size: 12px; color: #64748b; word-break: break-word; }
.hero-notes {
  margin: 8px 0 0;
  padding-left: 20px;
  color: #e0f2fe;
  font-size: 13px;
}
.hero-notes li { margin: 3px 0; }
.hero .alert-info {
  background: rgba(255, 255, 255, 0.14);
  color: #f8fafc;
  border: 1px solid rgba(255, 255, 255, 0.3);
  box-shadow: none;
}
.hero .alert-info code { color: #fde68a; }
.section {
  padding: 26px clamp(18px, 2.4vw, 34px);
  margin-bottom: 22px;
  scroll-margin-top: 70px;
}
.section-head { margin-bottom: 12px; }
.section-head h2 {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 0;
  font-size: clamp(20px, 2.1vw, 26px);
  letter-spacing: .2px;
}
.sec-num {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 34px;
  height: 28px;
  border-radius: 8px;
  background: linear-gradient(135deg, #1d4ed8, #0e7490);
  color: #fff;
  font-size: 13px;
  font-weight: 800;
  padding: 0 6px;
}
.section-lead { color: var(--muted); margin: 4px 0 16px; }
.headline-line {
  background: #f0fdf4;
  border: 1px solid #86efac;
  border-radius: 10px;
  padding: 10px 14px;
  color: #14532d;
  word-break: break-all;
}
h3 {
  margin: 24px 0 10px;
  font-size: 17px;
  color: #0b2a5b;
  padding-left: 10px;
  border-left: 4px solid #1d4ed8;
}
h4 { margin: 16px 0 8px; font-size: 14.5px; color: #1e3a5f; }
.table-wrap {
  width: 100%;
  overflow-x: auto;
  margin: 10px 0 14px;
  border-radius: 10px;
  border: 1px solid var(--line);
}
table.data-table {
  border-collapse: collapse;
  width: 100%;
  min-width: max-content;
  font-size: 12.8px;
}
table.data-table caption {
  text-align: left;
  padding: 8px 10px;
  color: #475569;
  background: #f8fafc;
  font-weight: 700;
  border-bottom: 1px solid var(--line);
}
table.data-table th {
  background: #0b2a5b;
  color: #f8fafc;
  font-weight: 700;
  text-align: left;
  padding: 8px 10px;
  border: 1px solid rgba(148, 163, 184, 0.35);
  white-space: nowrap;
  position: sticky;
  top: 0;
}
table.data-table td {
  padding: 7px 10px;
  border: 1px solid #e2e8f0;
  vertical-align: top;
  word-break: break-word;
  overflow-wrap: anywhere;
}
table.data-table tbody tr:nth-child(even) td { background: #f8fafc; }
table.data-table tbody tr:hover td { background: #eef6ff; }
table.data-table tr.best-row td { background: #fff7ed; font-weight: 600; }
table.data-table tr.best-row td:first-child { box-shadow: inset 4px 0 0 #f59e0b; }
table.data-table tr.main-row td { background: #eff6ff; }
table.data-table tr.warn-row td { background: #fefce8; }
table.data-table tr.fail-row td { background: #fee2e2; }
.sub-line { font-family: var(--mono); font-size: 11.5px; color: #475569; margin-top: 3px; }
.missing {
  color: #b45309;
  background: #fff7ed;
  border: 1px dashed #fdba74;
  border-radius: 8px;
  padding: 8px 10px;
  display: inline-block;
}
.chips { display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0; }
.chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: #f8fafc;
  border: 1px solid var(--line);
  border-radius: 999px;
  padding: 4px 10px;
  font-size: 12px;
  max-width: 100%;
}
.chip-label { color: #64748b; font-weight: 700; white-space: nowrap; }
.chip-value { color: #0f172a; font-family: var(--mono); word-break: break-all; }
.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 800;
  white-space: nowrap;
  border: 1px solid transparent;
}
.badge.pass { background: var(--green-soft); color: var(--green); border-color: #86efac; }
.badge.fail { background: var(--red-soft); color: var(--red); border-color: #fca5a5; }
.badge.neutral { background: #e2e8f0; color: #334155; border-color: #cbd5e1; }
.alert {
  border-radius: 10px;
  padding: 10px 14px;
  margin: 12px 0;
  border: 1px solid #bfdbfe;
  background: #eff6ff;
  color: #1e3a8a;
}
.alert ul { margin: 6px 0 0; padding-left: 20px; }
.alert-sub { margin-top: 6px; font-size: 12.5px; }
.fig-card {
  margin: 12px 0 18px;
  padding: 14px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fbfdff;
}
.figure-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(420px, 1fr));
  gap: 14px;
  align-items: start;
}
.figure-grid .fig-card { margin: 0; }
.fig {
  display: block;
  width: 100%;
  height: auto;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #fff;
}
.fig-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 120px;
  border: 1px dashed #fdba74;
  border-radius: 8px;
  background: #fff7ed;
  color: #b45309;
  font-weight: 700;
}
.fig-title { font-weight: 800; color: #0b2a5b; margin-top: 8px; }
.fig-desc { color: #475569; font-size: 12.8px; margin: 2px 0 6px; }
.fig-meta { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.meta-item { font-size: 11.5px; color: #64748b; font-family: var(--mono); word-break: break-all; }
code.path {
  font-family: var(--mono);
  font-size: 11.5px;
  color: #334155;
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  padding: 2px 6px;
  word-break: break-all;
}
.demo-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: 12px;
  margin-top: 10px;
}
.demo-card {
  margin: 0;
  border: 1px solid var(--line);
  border-radius: 12px;
  overflow: hidden;
  background: #fff;
  box-shadow: 0 4px 12px rgba(15, 23, 42, 0.05);
}
.thumb { display: block; width: 100%; aspect-ratio: 1 / 1; object-fit: cover; background: #f1f5f9; }
.thumb.placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  color: #b45309;
  background: #fff7ed;
  border-bottom: 1px dashed #fdba74;
  font-size: 12px;
}
.demo-card figcaption { padding: 8px 10px 10px; display: flex; flex-direction: column; gap: 4px; }
.demo-head { display: flex; justify-content: space-between; gap: 6px; align-items: baseline; }
.demo-id { font-family: var(--mono); font-weight: 800; color: #0b2a5b; }
.demo-label { color: #0f766e; font-weight: 800; font-size: 12.5px; }
.demo-sub { color: #64748b; font-size: 11.5px; }
.code-block {
  font-family: var(--mono);
  font-size: 12px;
  background: #0f172a;
  color: #e2e8f0;
  padding: 14px;
  border-radius: 10px;
  overflow: auto;
  max-height: 460px;
  white-space: pre-wrap;
  word-break: break-word;
  border: 1px solid #1e293b;
}
details.raw {
  margin: 10px 0 14px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: #fbfdff;
  padding: 6px 10px;
}
details.raw > summary {
  cursor: pointer;
  color: #1d4ed8;
  font-weight: 700;
  padding: 4px 2px;
}
details.raw[open] > summary { margin-bottom: 8px; }
.source-note { color: #64748b; font-size: 12.5px; margin: 6px 0; }
.scalar { font-family: var(--mono); }
.cm-cell { display: inline-block; min-width: 28px; text-align: center; padding: 2px 6px; border-radius: 6px; font-family: var(--mono); }
.cm-diag { background: #dcfce7; color: #166534; font-weight: 800; }
.cm-err { background: #fee2e2; color: #991b1b; font-weight: 800; }
.cm-zero { color: #94a3b8; }
.file-search-wrap { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin: 8px 0 12px; }
#file-search {
  border: 1px solid #cbd5e1;
  border-radius: 999px;
  padding: 7px 14px;
  min-width: 300px;
  font-family: inherit;
  font-size: 13px;
  outline: none;
}
#file-search:focus { border-color: #1d4ed8; box-shadow: 0 0 0 3px rgba(29, 78, 216, 0.15); }
.file-index-table td:nth-child(4) { font-family: var(--mono); font-size: 11px; }
.anchor-alias { display: block; height: 0; }
footer {
  text-align: center;
  color: #64748b;
  font-size: 12.5px;
  padding: 18px 10px 6px;
}
.back-top {
  position: fixed;
  right: 18px;
  bottom: 18px;
  background: #0b2a5b;
  color: #fff;
  text-decoration: none;
  border-radius: 999px;
  padding: 8px 14px;
  font-size: 12px;
  box-shadow: 0 8px 20px rgba(15, 23, 42, 0.25);
  opacity: .9;
}
.back-top:hover { opacity: 1; }
@media (max-width: 760px) {
  .topbar { flex-wrap: wrap; padding: 8px 12px; }
  .brand { width: 100%; }
  .container { padding: 14px 10px 40px; }
  .section { padding: 16px 12px; }
  .figure-grid { grid-template-columns: 1fr; }
  .metrics-grid { grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); }
  .demo-grid { grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); }
}
@media print {
  .topbar, .back-top, .toggle-btn { display: none !important; }
  body { background: #fff; }
  .card { box-shadow: none; break-inside: avoid; }
}
"""

_JS = """
(function () {
  "use strict";
  var links = Array.prototype.slice.call(document.querySelectorAll(".topbar .nav a[data-section]"));
  var sections = links.map(function (a) { return document.getElementById(a.getAttribute("data-section")); }).filter(Boolean);
  function setActive(id) {
    links.forEach(function (a) { a.classList.toggle("active", a.getAttribute("data-section") === id); });
  }
  if (sections.length && "IntersectionObserver" in window) {
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) { if (entry.isIntersecting) { setActive(entry.target.id); } });
    }, { rootMargin: "-30% 0px -60% 0px", threshold: 0 });
    sections.forEach(function (s) { observer.observe(s); });
  }
  var toggleBtn = document.getElementById("toggle-details");
  if (toggleBtn) {
    toggleBtn.addEventListener("click", function () {
      var all = document.querySelectorAll("details");
      var allOpen = all.length > 0 && document.querySelectorAll("details[open]").length === all.length;
      all.forEach(function (d) { d.open = !allOpen; });
      toggleBtn.textContent = allOpen ? "展开全部折叠内容" : "收起全部折叠内容";
    });
  }
  var search = document.getElementById("file-search");
  if (search) {
    search.addEventListener("input", function () {
      var q = search.value.toLowerCase();
      var rows = document.querySelectorAll("#file-index-table tbody tr");
      rows.forEach(function (tr) {
        tr.style.display = tr.textContent.toLowerCase().indexOf(q) >= 0 ? "" : "none";
      });
    });
  }
})();
"""


# ---------------------------------------------------------------------------
# Public render / build
# ---------------------------------------------------------------------------


def render_dashboard_html(data: dict, artifacts_dir: Path) -> str:
    """Render the complete standalone offline HTML dashboard."""
    data = data if isinstance(data, dict) else {}
    artifacts_path = Path(artifacts_dir)
    meta = _dict(data.get("meta"))
    sections_html: List[str] = [
        _render_overview(data, artifacts_path),
        _section_html(
            "data-governance",
            "数据治理",
            _render_governance(data, artifacts_path),
            alias="governance",
        ),
        _section_html(
            "encoder-features",
            "编码器与特征",
            _render_encoder(data, artifacts_path),
            alias="encoder",
        ),
        _section_html(
            "val-selection",
            "VAL 选参",
            _render_validate(data, artifacts_path),
            alias="val",
        ),
        _section_html(
            "exp1-features",
            "实验一：特征轨道对比",
            _render_exp1(data, artifacts_path),
            alias="exp1",
        ),
        _section_html(
            "exp2-bench",
            "实验二：检索与数据结构基准",
            _render_exp2(data, artifacts_path),
            alias="exp2",
        ),
        _section_html(
            "predict-batch",
            "单图预测与批量评测",
            _render_predict(data, artifacts_path),
            alias="predict",
        ),
        _section_html(
            "c11-evidence",
            "C11 引擎与证据",
            _render_c11(data, artifacts_path),
            alias="c11",
        ),
        _section_html(
            "acceptance-optimization",
            "验收与优化",
            _render_acceptance(data, artifacts_path),
            alias="acceptance",
        ),
        _section_html(
            "file-index",
            "文件索引",
            _render_file_index(data, artifacts_path),
            alias="files",
        ),
    ]

    # Extra auto-discovered images (only if any genuinely extra PNG exists).
    extra_images = _list(data.get("extra_images"))
    if extra_images:
        extra_html: List[str] = []
        for idx, info in enumerate(extra_images):
            info = _dict(info)
            fig = dict(info)
            fig.setdefault("key", f"extra_{idx + 1}")
            fig.setdefault("title", f"附加图像 · {info.get('path')}")
            fig.setdefault("caption", "自动发现的附加 PNG 图像")
            extra_html.append(_figure_html(fig, artifacts_path))
        sections_html.insert(
            9,
            _section_html(
                "extra-images",
                "附加图像",
                f'<div class="figure-grid">{"".join(extra_html)}</div>',
            ),
        )

    nav_links = "".join(
        f'<a href="#{html.escape(sid)}" data-section="{html.escape(sid)}">{_esc(title)}</a>'
        for sid, title in SECTION_SPECS
    )
    title = str(meta.get("title") or REPORT_TITLE)
    return (
        "<!DOCTYPE html>\n"
        '<html lang="zh-CN">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_esc(title)}</title>\n"
        f"<style>{_CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        '<header class="topbar">'
        '<div class="brand">玫瑰花叶病虫害检测系统 · 交付报告</div>'
        f'<nav class="nav" aria-label="章节导航">{nav_links}</nav>'
        '<button type="button" id="toggle-details" class="toggle-btn">展开全部折叠内容</button>'
        "</header>\n"
        f'<main class="container">\n{"".join(sections_html)}\n</main>\n'
        f'<footer>离线单文件报告 · 数据源：<code>{_esc(meta.get("artifacts_dir"))}</code> · '
        f'生成时间：{_esc(meta.get("generated_at"))}</footer>\n'
        '<a class="back-top" href="#overview">↑ 回到顶部</a>\n'
        f"<script>{_JS}</script>\n"
        "</body>\n"
        "</html>\n"
    )


def build_dashboard(artifacts_dir: Path, out_path: Path) -> Path:
    """Collect artifacts, render the dashboard and write it as UTF-8 LF HTML."""
    artifacts_path = Path(artifacts_dir)
    out = Path(out_path)
    data = collect_report_data(artifacts_path)
    html_text = render_dashboard_html(data, artifacts_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    normalized = html_text.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized.endswith("\n"):
        normalized += "\n"
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(normalized)
    return out
