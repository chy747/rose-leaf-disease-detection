"""Publication-quality 300 DPI figures for the rose leaf disease system.

All plotting functions return the saved :class:`pathlib.Path`.  Figures are
rendered with the non-interactive ``Agg`` backend and use a system Chinese font
so that Chinese labels never degrade into missing-glyph boxes.

The functions accept the JSON structures emitted by the native C11 engine
``rose_engine`` and use defensive ``.get`` access for optional fields while
still surfacing genuinely invalid required inputs (for example an unreadable
image or malformed confusion matrix).
"""
from __future__ import annotations

import math
import textwrap
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon  # noqa: E402
from PIL import Image  # noqa: E402

from .constants import NUM_CLASSES, label_zh  # noqa: E402

__all__ = [
    "setup_chinese_font",
    "save_figure",
    "plot_system_flow",
    "plot_balltree_state",
    "plot_heap_state",
    "plot_ae_flow",
    "plot_exp2_bench",
    "plot_single_prediction",
    "plot_confusion_pair",
    "plot_exp1_accuracy",
]

FONT_CANDIDATES: List[str] = [
    "Microsoft YaHei",
    "SimHei",
    "SimSun",
    "Noto Sans CJK SC",
    "WenQuanYi Micro Hei",
    "Arial Unicode MS",
    "DejaVu Sans",
]

CLASS_SHORT_ZH: Dict[int, str] = {
    0: "黑斑",
    1: "霜霉",
    2: "干叶",
    3: "健康",
    4: "虫孔",
}

DEFAULT_CLASS_ZH: List[str] = ["黑斑病", "霜霉病", "干叶", "健康叶", "虫孔"]


# ---------------------------------------------------------------------------
# Common helpers
# ---------------------------------------------------------------------------


def setup_chinese_font() -> str:
    """Select an installed Chinese-capable font and configure matplotlib.

    Candidates are checked in the fixed order documented in the specification.
    A :class:`RuntimeError` is raised when none of the candidates is installed,
    rather than silently plotting missing-glyph boxes.
    """
    available_names = {str(f.name) for f in font_manager.fontManager.ttflist}
    selected: Optional[str] = None
    for candidate in FONT_CANDIDATES:
        if candidate in available_names:
            selected = candidate
            break
    if selected is None:
        raise RuntimeError(
            "未找到可用的中文字体，请安装以下任一字体后重试："
            + "、".join(FONT_CANDIDATES)
        )

    fallback_order = [selected] + [
        c for c in FONT_CANDIDATES if c != selected and c in available_names
    ]
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = fallback_order
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["figure.dpi"] = 300
    plt.rcParams["savefig.dpi"] = 300
    plt.rcParams["figure.facecolor"] = "white"
    plt.rcParams["savefig.facecolor"] = "white"
    plt.rcParams["axes.facecolor"] = "white"
    plt.rcParams["font.size"] = 10
    plt.rcParams["axes.titlesize"] = 11
    plt.rcParams["axes.labelsize"] = 10
    plt.rcParams["xtick.labelsize"] = 9
    plt.rcParams["ytick.labelsize"] = 9
    plt.rcParams["legend.fontsize"] = 9
    return selected


def save_figure(fig: plt.Figure, out_path: Any) -> Path:
    """Save ``fig`` as a 300 DPI white-background PNG and return its path."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out


def _fmt_value(value: Any) -> str:
    """Render a JSON value with its original precision (no silent rounding)."""
    if value is None:
        return "N/A"
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, float):
        if math.isnan(value):
            return "NaN"
        if math.isinf(value):
            return "NaN" if value != value else ("inf" if value > 0 else "-inf")
        return str(value)
    return str(value)


def _as_float(value: Any, default: Optional[float] = None) -> Optional[float]:
    if value is None:
        return default
    try:
        out = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(out):
        return default
    return out


def _num_or_zero(value: Any) -> float:
    v = _as_float(value, 0.0)
    return 0.0 if v is None else v


def _to_percent(value: Any) -> Optional[float]:
    """Convert a rate to percent, accepting either 0..1 fractions or percents."""
    v = _as_float(value, None)
    if v is None:
        return None
    return v * 100.0 if 0.0 <= v <= 1.0 else v


def _class_zh(label_id: Any, item: Optional[Mapping[str, Any]] = None) -> str:
    if item is not None:
        zh = item.get("label_zh")
        if zh:
            return str(zh)
    try:
        cid = int(label_id)
    except (TypeError, ValueError):
        return "未知"
    if 0 <= cid < NUM_CLASSES:
        return label_zh(cid)
    return "未知"


def _class_short(label_id: Any, item: Optional[Mapping[str, Any]] = None) -> str:
    try:
        cid = int(label_id)
    except (TypeError, ValueError):
        cid = None
    if cid is not None and cid in CLASS_SHORT_ZH:
        return CLASS_SHORT_ZH[cid]
    if item is not None and item.get("label_zh"):
        zh = str(item["label_zh"])
        return zh[:-1] if len(zh) > 2 and zh.endswith("病") else zh
    return "未知"


def _wrap_text(text: str, width: int) -> List[str]:
    return textwrap.wrap(
        text, width=width, break_long_words=True, break_on_hyphens=False
    ) or [text]


def _add_box(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    facecolor: str = "#FFFFFF",
    edgecolor: str = "#475569",
    fontsize: float = 9.0,
    text_color: str = "#111827",
    linewidth: float = 1.2,
    zorder: int = 3,
    rounding: float = 0.75,
) -> FancyBboxPatch:
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle=f"round,pad=0.0,rounding_size={rounding}",
        linewidth=linewidth,
        edgecolor=edgecolor,
        facecolor=facecolor,
        zorder=zorder,
    )
    ax.add_patch(patch)
    ax.text(
        x + w / 2.0,
        y + h / 2.0,
        text,
        ha="center",
        va="center",
        fontsize=fontsize,
        color=text_color,
        linespacing=1.35,
        zorder=zorder + 1,
    )
    return patch


def _add_arrow(
    ax: plt.Axes,
    start: Tuple[float, float],
    end: Tuple[float, float],
    color: str = "#334155",
    linewidth: float = 1.7,
    mutation_scale: float = 14.0,
    connectionstyle: str = "arc3,rad=0.0",
    zorder: int = 2,
) -> FancyArrowPatch:
    arrow = FancyArrowPatch(
        start,
        end,
        arrowstyle="-|>",
        mutation_scale=mutation_scale,
        linewidth=linewidth,
        color=color,
        connectionstyle=connectionstyle,
        shrinkA=0.0,
        shrinkB=0.0,
        zorder=zorder,
    )
    ax.add_patch(arrow)
    return arrow


# ---------------------------------------------------------------------------
# Figure 1: System overview flow
# ---------------------------------------------------------------------------


def plot_system_flow(out_path: Any, data: dict | None = None) -> Path:
    """Draw 图 1：系统总体流程图 (layered Python → C11 → outputs)."""
    setup_chinese_font()
    payload: Mapping[str, Any] = data if isinstance(data, Mapping) else {}
    orig_total = payload.get(
        "original_total", payload.get("total_original", 2458)
    )

    fig, ax = plt.subplots(figsize=(18.0, 11.2))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    ax.text(
        50,
        98.2,
        "图 1  玫瑰花叶病虫害检测系统总体流程",
        ha="center",
        va="center",
        fontsize=16,
        fontweight="bold",
        color="#0F172A",
    )
    ax.text(
        50,
        95.8,
        "Python 数据治理 / 深度度量微调 / 三轨特征库  →  独立 C11 进程 rose_engine  →  可解释输出",
        ha="center",
        va="center",
        fontsize=10.2,
        color="#475569",
    )

    # ---- offline Python layers (left 73 units) ----
    _add_box(
        ax,
        1,
        80.5,
        73,
        14.2,
        "",
        facecolor="#F3F7FC",
        edgecolor="#CBD5E1",
        linewidth=0.9,
        zorder=0,
        rounding=0.9,
    )
    ax.text(2.6, 93.3, "数据治理层（Python）", fontsize=10.5, fontweight="bold", color="#1E3A5F")
    _add_box(
        ax,
        2.5,
        82.0,
        25.2,
        9.7,
        f"① 原始玫瑰花叶数据集\nOriginal {_fmt_value(orig_total)} 原图\n禁混 Precessed / Augmented",
        facecolor="#FFFFFF",
        edgecolor="#2563EB",
        fontsize=9.0,
    )
    _add_box(
        ax,
        30.3,
        82.0,
        42.0,
        9.7,
        "② Python 数据治理\nBlack Sport→黑斑病归一 · EXIF 校正 / 完整性校验\nSHA-256 去重 · 感知哈希同源聚类 · 7:1:2 分层\n仅 TRAIN 5× 增强；VAL / TEST 0 增强",
        facecolor="#FFFFFF",
        edgecolor="#2563EB",
        fontsize=8.9,
    )
    _add_arrow(ax, (27.9, 86.85), (30.0, 86.85), color="#2563EB")

    _add_box(
        ax,
        1,
        63.3,
        73,
        15.7,
        "",
        facecolor="#F1F8F2",
        edgecolor="#CBD5E1",
        linewidth=0.9,
        zorder=0,
        rounding=0.9,
    )
    ax.text(2.6, 77.65, "模型与三轨特征库（Python，离线建库）", fontsize=10.5, fontweight="bold", color="#14532D")
    _add_box(
        ax,
        2.5,
        64.9,
        70.0,
        10.2,
        "③ 深度度量微调\nConvNeXt-Tiny + Projection Neck 768→512→256\nArcFace + SupCon（仅训练期） · VAL 检索早停\n永久去头：仅导出纯视觉嵌入",
        facecolor="#FFFFFF",
        edgecolor="#16A34A",
        fontsize=9.1,
    )
    _add_arrow(ax, (51.3, 81.8), (51.3, 77.4), color="#15803D")
    ax.text(52.2, 79.6, "TRAIN 5× / VAL / TEST", fontsize=8.2, color="#166534", va="center")

    _add_box(
        ax,
        1,
        51.2,
        73,
        10.8,
        "",
        facecolor="#FFF8EE",
        edgecolor="#CBD5E1",
        linewidth=0.9,
        zorder=0,
        rounding=0.9,
    )
    ax.text(2.6, 60.75, "④ 三轨特征库（离线建库）", fontsize=10.5, fontweight="bold", color="#7C2D12")
    _add_box(
        ax,
        2.5,
        52.4,
        22.4,
        6.7,
        "主轨 deep-trained\n256 维（单位超球面）",
        facecolor="#FFFFFF",
        edgecolor="#D97706",
        fontsize=9.0,
    )
    _add_box(
        ax,
        26.1,
        52.4,
        22.4,
        6.7,
        "消融 deep-frozen\n768 维（冻结骨干）",
        facecolor="#FFFFFF",
        edgecolor="#D97706",
        fontsize=9.0,
    )
    _add_box(
        ax,
        49.7,
        52.4,
        22.4,
        6.7,
        "实验一对标 traditional\n64 维（纯像素特征）",
        facecolor="#FFFFFF",
        edgecolor="#D97706",
        fontsize=9.0,
    )
    _add_arrow(ax, (37.5, 64.7), (37.5, 59.3), color="#B45309")

    # ---- online lane (right 23 units) ----
    _add_box(
        ax,
        76,
        51.2,
        23,
        43.5,
        "",
        facecolor="#FEF3F2",
        edgecolor="#FCA5A5",
        linewidth=0.9,
        zorder=0,
        rounding=0.9,
    )
    ax.text(77.5, 93.3, "在线单图入口（Python）", fontsize=10.5, fontweight="bold", color="#7F1D1D")
    _add_box(
        ax,
        77.5,
        82.0,
        20.0,
        9.7,
        "⑥ 在线单图\n像素解码后立即丢弃路径 / 文件名\n224×224 整叶保边 RGB",
        facecolor="#FFFFFF",
        edgecolor="#DC2626",
        fontsize=8.8,
    )
    _add_box(
        ax,
        77.5,
        64.2,
        20.0,
        10.2,
        "去头度量编码器\n单图前向\n→ float[256] 查询向量",
        facecolor="#FFFFFF",
        edgecolor="#DC2626",
        fontsize=8.9,
    )
    _add_arrow(ax, (87.5, 81.8), (87.5, 74.6), color="#DC2626")
    _add_arrow(ax, (87.5, 64.0), (87.5, 47.9), color="#DC2626", linewidth=2.1)

    # ---- offline/online boundary + process boundary ----
    ax.plot(
        [0.5, 99.5],
        [49.7, 49.7],
        linestyle=(0, (7, 4)),
        linewidth=2.2,
        color="#B91C1C",
        zorder=1,
    )
    ax.text(
        2.2,
        48.55,
        "离线建库 / 在线单图 分界线",
        fontsize=9.0,
        color="#991B1B",
        fontweight="bold",
        va="center",
    )
    _add_box(
        ax,
        39.0,
        48.35,
        28.5,
        2.7,
        "进程边界：仅传 float[256]（QUERY_VEC_BIN，无路径 / 标签）",
        facecolor="#FDECEC",
        edgecolor="#B91C1C",
        fontsize=8.5,
        text_color="#7F1D1D",
        linewidth=1.4,
        zorder=5,
        rounding=0.4,
    )

    # ---- C11 engine container ----
    _add_box(
        ax,
        1,
        22.5,
        98,
        25.2,
        "",
        facecolor="#F5F3FF",
        edgecolor="#A78BFA",
        linewidth=1.2,
        zorder=0,
        rounding=0.9,
    )
    ax.text(
        2.6,
        45.9,
        "⑤ 独立 C11 进程 rose_engine（物理隔离：不接收文件路径 / 文件名 / 真实标签）",
        fontsize=10.6,
        fontweight="bold",
        color="#4C1D95",
    )
    _add_box(
        ax,
        2.7,
        33.7,
        22.2,
        10.0,
        "SampleSeqList\n基础顺序表\n+ 双计数数组",
        facecolor="#FFFFFF",
        edgecolor="#7C3AED",
        fontsize=8.9,
    )
    _add_box(
        ax,
        26.1,
        33.7,
        22.2,
        10.0,
        "FeatureScaler\nFisher 监督加权\nZ-Score → L2",
        facecolor="#FFFFFF",
        edgecolor="#7C3AED",
        fontsize=8.9,
    )
    _add_box(
        ax,
        49.5,
        33.7,
        22.2,
        10.0,
        "MetricBallTree\n+ TopKMaxHeap\n环形球树 / 定容大根堆",
        facecolor="#FFFFFF",
        edgecolor="#7C3AED",
        fontsize=8.9,
    )
    _add_box(
        ax,
        72.9,
        33.7,
        24.4,
        10.0,
        "FW-KkNN\n类均衡平方反距离核\n+ 三级破平",
        facecolor="#FFFFFF",
        edgecolor="#7C3AED",
        fontsize=8.9,
    )
    _add_box(
        ax,
        2.7,
        24.6,
        94.6,
        6.6,
        "ConfusionGraph：邻接表有向带权混淆图（Top-M 误判边 / 双向互混对 / BFS 可达性） · 统一距离核 rose_l2_distance",
        facecolor="#FFFFFF",
        edgecolor="#7C3AED",
        fontsize=8.9,
    )
    _add_arrow(ax, (37.5, 51.0), (37.5, 48.0), color="#6D28D9", linewidth=1.9)

    # ---- outputs ----
    _add_box(
        ax,
        1,
        2.0,
        98,
        17.2,
        "",
        facecolor="#F8FAFC",
        edgecolor="#CBD5E1",
        linewidth=0.9,
        zorder=0,
        rounding=0.9,
    )
    ax.text(2.6, 17.8, "⑦ 输出（JSON / CSV / 300 DPI 图表）", fontsize=10.6, fontweight="bold", color="#0F172A")
    out_boxes = [
        "类别编号 0–4\n+ 中文类别名",
        "Top-K 近邻证据\n编号 / 类别 / 距离",
        "5×5 混淆矩阵\n行合计守恒 · 混淆图分析",
        "图 1 / 图 2 / 图 3\n图 S1 / S2 / A1",
    ]
    for idx, text in enumerate(out_boxes):
        _add_box(
            ax,
            2.5 + idx * 24.0,
            3.6,
            22.5,
            12.2,
            text,
            facecolor="#FFFFFF",
            edgecolor="#475569",
            fontsize=9.4,
        )
    _add_arrow(ax, (50.0, 22.3), (50.0, 19.4), color="#334155", linewidth=2.0)

    return save_figure(fig, out_path)


# ---------------------------------------------------------------------------
# Figure S1: MetricBallTree before/after insert
# ---------------------------------------------------------------------------


def _snapshot_nodes(snap: Mapping[str, Any]) -> List[Dict[str, Any]]:
    raw = snap.get("nodes") if isinstance(snap, Mapping) else None
    if not isinstance(raw, list):
        return []
    nodes: List[Dict[str, Any]] = []
    for idx, item in enumerate(raw):
        if not isinstance(item, Mapping):
            continue
        node = dict(item)
        node.setdefault("node_id", idx)
        nodes.append(node)
    return nodes


def _select_tree_nodes(
    nodes: Sequence[Mapping[str, Any]], max_nodes: int = 12
) -> List[int]:
    if not nodes:
        return []
    by_id: Dict[int, Mapping[str, Any]] = {}
    for idx, node in enumerate(nodes):
        nid = int(node.get("node_id", idx))
        by_id[nid] = node
    child_ids = set()
    for nid, node in by_id.items():
        for key in ("left_child", "right_child"):
            c = node.get(key, -1)
            try:
                c = int(c)
            except (TypeError, ValueError):
                c = -1
            if c >= 0 and c in by_id and c != nid:
                child_ids.add(c)
    roots = [nid for nid in by_id if nid not in child_ids]
    roots.sort(key=lambda i: (0 if i == 0 else 1, i))
    if not roots:
        roots = [sorted(by_id)[0]]

    order: List[int] = []
    queue: deque[int] = deque(roots)
    while queue and len(order) < max_nodes:
        nid = queue.popleft()
        if nid in order or nid not in by_id:
            continue
        order.append(nid)
        for key in ("left_child", "right_child"):
            try:
                c = int(by_id[nid].get(key, -1))
            except (TypeError, ValueError):
                c = -1
            if c >= 0 and c in by_id and c not in order:
                queue.append(c)
    for nid in sorted(by_id):
        if len(order) >= max_nodes:
            break
        if nid not in order:
            order.append(nid)
    return order


def _tree_positions(
    nodes: Sequence[Mapping[str, Any]], selected: Sequence[int]
) -> Dict[int, Tuple[float, float]]:
    by_id = {int(n.get("node_id", i)): n for i, n in enumerate(nodes)}
    selected_set = set(selected)

    def children_of(nid: int) -> List[int]:
        out: List[int] = []
        for key in ("left_child", "right_child"):
            try:
                c = int(by_id[nid].get(key, -1))
            except (TypeError, ValueError, KeyError):
                c = -1
            if c in selected_set and c != nid and c not in out:
                out.append(c)
        return out

    has_parent = {c for nid in selected for c in children_of(nid)}
    roots = [nid for nid in selected if nid not in has_parent]
    roots.sort(key=lambda i: (0 if i == 0 else 1, i))
    if not roots and selected:
        roots = [selected[0]]

    positions: Dict[int, Tuple[float, float]] = {}
    next_leaf = 0

    def place(nid: int, depth: int) -> float:
        nonlocal next_leaf
        kids = [c for c in children_of(nid) if c not in positions]
        if not kids:
            x = float(next_leaf)
            next_leaf += 1
        else:
            xs = [place(c, depth + 1) for c in kids]
            x = sum(xs) / len(xs)
        positions[nid] = (x, float(depth))
        return x

    for root in roots:
        if root not in positions:
            place(root, 0)
    for nid in selected:
        if nid not in positions:
            place(nid, 0)
    return positions


def _node_text(
    node: Mapping[str, Any],
    change_notes: Optional[Sequence[str]] = None,
) -> str:
    nid = node.get("node_id", "?")
    is_leaf = bool(int(node.get("is_leaf", 0) or 0))
    count = node.get("count", "?")
    start = node.get("start_idx", "?")
    rmin = _fmt_value(node.get("radius_min"))
    rmax = _fmt_value(node.get("radius_max"))
    lines = [
        f"结点 #{nid}  {'[叶结点]' if is_leaf else '[内部结点]'}",
        f"count={count}  [start,count)=[{start},{count})",
        f"r_min={rmin}  r_max={rmax}",
    ]
    members = node.get("members")
    if isinstance(members, list) and members:
        lines.extend(_wrap_text("成员: " + ", ".join(str(m) for m in members), 28))
    elif is_leaf:
        lines.append("成员: （空）")
    if change_notes:
        for note in change_notes:
            lines.extend(_wrap_text("★ " + str(note), 30))
    return "\n".join(lines)


def plot_balltree_state(
    before_snap: Mapping[str, Any],
    after_snap: Mapping[str, Any],
    out_path: Any,
) -> Path:
    """Draw 图 S1：MetricBallTree 插入前 / 插入后状态对照."""
    setup_chinese_font()
    before_snap = before_snap if isinstance(before_snap, Mapping) else {}
    after_snap = after_snap if isinstance(after_snap, Mapping) else {}
    before_nodes = _snapshot_nodes(before_snap)
    after_nodes = _snapshot_nodes(after_snap)

    max_nodes = 12
    before_sel = _select_tree_nodes(before_nodes, max_nodes=max_nodes)
    after_sel = _select_tree_nodes(after_nodes, max_nodes=max_nodes)
    before_map = {
        int(n.get("node_id", i)): n for i, n in enumerate(before_nodes)
    }
    after_map = {int(n.get("node_id", i)): n for i, n in enumerate(after_nodes)}
    before_sel_map = {int(before_map[i].get("node_id", i)): before_map[i] for i in before_sel}
    after_sel_map = {int(after_map[i].get("node_id", i)): after_map[i] for i in after_sel}

    change_notes: List[str] = []
    changed_nodes: Dict[int, List[str]] = {}
    for nid, after_node in after_sel_map.items():
        before_node = before_map.get(nid)
        notes: List[str] = []
        if before_node is None:
            notes.append("新增结点")
        else:
            b_count = int(before_node.get("count", 0) or 0)
            a_count = int(after_node.get("count", 0) or 0)
            if b_count != a_count:
                notes.append(f"count: {b_count}→{a_count}")
            b_leaf = int(before_node.get("is_leaf", 0) or 0)
            a_leaf = int(after_node.get("is_leaf", 0) or 0)
            if b_leaf != a_leaf:
                notes.append(f"叶结点标志: {b_leaf}→{a_leaf}")
            b_rmin = _as_float(before_node.get("radius_min"), None)
            a_rmin = _as_float(after_node.get("radius_min"), None)
            b_rmax = _as_float(before_node.get("radius_max"), None)
            a_rmax = _as_float(after_node.get("radius_max"), None)
            if (
                b_rmin is not None
                and a_rmin is not None
                and abs(b_rmin - a_rmin) > 1e-12
            ) or (
                b_rmax is not None
                and a_rmax is not None
                and abs(b_rmax - a_rmax) > 1e-12
            ):
                notes.append(
                    f"半径: [{_fmt_value(before_node.get('radius_min'))}, {_fmt_value(before_node.get('radius_max'))}]"
                    f"→[{_fmt_value(after_node.get('radius_min'))}, {_fmt_value(after_node.get('radius_max'))}]"
                )
            b_members = set(before_node.get("members") or [])
            a_members = set(after_node.get("members") or [])
            added = sorted(a_members - b_members, key=str)
            removed = sorted(b_members - a_members, key=str)
            if added:
                notes.append("新增成员: " + ", ".join(str(x) for x in added))
            if removed:
                notes.append("移除成员: " + ", ".join(str(x) for x in removed))
        if notes:
            changed_nodes[nid] = notes
            change_notes.append(f"#{nid} " + "；".join(notes))

    for nid in sorted(set(before_sel_map) - set(after_sel_map)):
        change_notes.append(f"#{nid} 仅存在于插入前快照")

    before_n = before_snap.get("n_samples", "N/A")
    after_n = after_snap.get("n_samples", "N/A")
    if before_n != after_n:
        change_notes.insert(0, f"n_samples {before_n}→{after_n}")
    inv_b = before_snap.get("invariants_ok", "N/A")
    inv_a = after_snap.get("invariants_ok", "N/A")
    dim = after_snap.get("dim", before_snap.get("dim", "N/A"))
    leaf_size = after_snap.get("leaf_size", before_snap.get("leaf_size", "N/A"))
    leaf_used = after_snap.get(
        "leaf_size_used", before_snap.get("leaf_size_used", "N/A")
    )

    fig, axes = plt.subplots(1, 2, figsize=(17.0, 8.8))
    fig.suptitle(
        "图 S1  MetricBallTree 插入前后状态对比",
        fontsize=15,
        fontweight="bold",
        y=0.985,
    )
    fig.text(
        0.5,
        0.948,
        f"不变量：分区完备互斥 · 双边环形包围 · 叶容量约束（invariants_ok={_fmt_value(inv_b)}→{_fmt_value(inv_a)}）",
        ha="center",
        va="center",
        fontsize=10.0,
        color="#0F172A",
    )

    panels = [
        (axes[0], "插入前", before_nodes, before_sel, before_sel_map, {}),
        (axes[1], "插入后", after_nodes, after_sel, after_sel_map, changed_nodes),
    ]
    for ax, phase, nodes, selected, selected_map, changes in panels:
        ax.set_axis_on()
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_color("#CBD5E1")
            spine.set_linewidth(0.9)
        ax.set_facecolor("#FBFCFE")
        ax.set_title(
            f"{phase}（n_samples={_fmt_value(after_snap.get('n_samples') if phase == '插入后' else before_snap.get('n_samples'))}，"
            f"展示 {len(selected)}/{len(nodes)} 结点）",
            fontsize=12,
            pad=12,
        )
        if not selected:
            ax.text(
                0.5,
                0.5,
                "未提供节点快照",
                ha="center",
                va="center",
                transform=ax.transAxes,
                fontsize=11,
                color="#64748B",
            )
            continue

        positions = _tree_positions(nodes, selected)

        # edges
        for nid in selected:
            node = selected_map[nid]
            if nid not in positions:
                continue
            x1, y1 = positions[nid]
            for key in ("left_child", "right_child"):
                try:
                    cid = int(node.get(key, -1))
                except (TypeError, ValueError):
                    cid = -1
                if cid in positions and cid != nid:
                    x2, y2 = positions[cid]
                    ax.plot(
                        [x1, x2],
                        [-y1, -y2],
                        color="#94A3B8",
                        linewidth=1.5,
                        zorder=1,
                    )
                    # direction marker near the child
                    ax.annotate(
                        "",
                        xy=(x2, -y2 + 0.03),
                        xytext=(x2 - 0.02 * (x2 - x1), -y2 + 0.10),
                        arrowprops=dict(arrowstyle="-|>", color="#64748B", lw=1.2),
                        zorder=1,
                    )

        max_depth = int(max(y for _, y in positions.values())) if positions else 0
        n_slots = max(1, int(max(x for x, _ in positions.values())) + 1)
        ax.set_xlim(-0.72, max(0.72, n_slots - 0.28))
        ax.set_ylim(-max_depth - 0.85, 0.62)

        font_size = 7.2 if len(selected) >= 10 else 7.7
        for nid in selected:
            node = selected_map[nid]
            x, depth = positions[nid]
            note = changes.get(nid)
            is_changed = bool(note)
            text = _node_text(node, note if is_changed else None)
            bbox = dict(
                boxstyle="round,pad=0.36",
                facecolor="#FFF1F2" if is_changed else "#FFFFFF",
                edgecolor="#DC2626" if is_changed else "#475569",
                linewidth=1.8 if is_changed else 1.1,
            )
            ax.text(
                x,
                -depth,
                text,
                ha="center",
                va="center",
                fontsize=font_size,
                color="#7F1D1D" if is_changed else "#0F172A",
                bbox=bbox,
                zorder=3,
                linespacing=1.28,
            )

        if len(selected) < len(nodes):
            ax.text(
                0.99,
                0.02,
                f"节点较多：按层序仅展示前 {len(selected)} / {len(nodes)} 个结点",
                ha="right",
                va="bottom",
                transform=ax.transAxes,
                fontsize=8,
                color="#B45309",
            )

    summary = "；".join(change_notes) if change_notes else "无结点 / 半径 / 样本数变化"
    fig.text(
        0.5,
        0.018,
        f"红色高亮与注释（{len(changed_nodes)} 个变化结点）：{summary}",
        ha="center",
        va="bottom",
        fontsize=9,
        color="#B91C1C",
        bbox=dict(boxstyle="round,pad=0.45", facecolor="#FFF1F2", edgecolor="#FCA5A5"),
    )
    fig.text(
        0.5,
        0.920,
        f"快照参数：dim={_fmt_value(dim)} · leaf_size={_fmt_value(leaf_size)}（实际 {_fmt_value(leaf_used)}） · 节点格式：结点编号 / count / [start,count) / r_min~r_max / 是否叶结点 / 成员 sample_id",
        ha="center",
        va="center",
        fontsize=8.8,
        color="#475569",
    )
    fig.subplots_adjust(left=0.03, right=0.97, top=0.875, bottom=0.12, wspace=0.12)
    return save_figure(fig, out_path)


# ---------------------------------------------------------------------------
# Figure S2: TopKMaxHeap replacement / sift-down + equidistant reject
# ---------------------------------------------------------------------------


def _enrich_heap_item(
    item: Mapping[str, Any], ae_data: Mapping[str, Any]
) -> Dict[str, Any]:
    out = dict(item)
    points = ae_data.get("points")
    pts = [p for p in points if isinstance(p, Mapping)] if isinstance(points, list) else []
    match = None
    sid = out.get("sample_id")
    if sid is not None:
        match = next((p for p in pts if p.get("sample_id") == sid), None)
    if match is None:
        name = out.get("name")
        if name is not None:
            match = next((p for p in pts if p.get("name") == name), None)
    if match:
        for key in ("name", "label", "label_en", "label_zh", "vec"):
            if out.get(key) is None and key in match:
                out[key] = match[key]
    if out.get("name") is None:
        out["name"] = f"样本{sid}" if sid is not None else "?"
    if out.get("label") is not None and out.get("label_zh") is None:
        out["label_zh"] = label_zh(int(out["label"]))
    return out


def _heap_item_worse(a: Mapping[str, Any], b: Mapping[str, Any]) -> bool:
    da = _num_or_zero(a.get("dist"))
    db = _num_or_zero(b.get("dist"))
    if abs(da - db) > 1e-12:
        return da > db
    try:
        ia = int(a.get("sample_id", 0))
    except (TypeError, ValueError):
        ia = 0
    try:
        ib = int(b.get("sample_id", 0))
    except (TypeError, ValueError):
        ib = 0
    return ia > ib


def _heap_node_label(item: Mapping[str, Any]) -> str:
    name = item.get("name", "?")
    dist = _fmt_value(item.get("dist"))
    short = _class_short(item.get("label"), item)
    return f"{name}:{dist}/{short}"


def _draw_heap_tree(
    ax: plt.Axes,
    items: Sequence[Mapping[str, Any]],
    title: str,
    highlight_ids: Optional[set] = None,
    note: str = "",
) -> None:
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(-0.05, 1.08)
    ax.axis("off")
    if title:
        ax.set_title(title, fontsize=11.0, fontweight="bold", color="#0F172A", pad=8)
    highlight_ids = highlight_ids or set()
    if not items:
        ax.text(
            0.5,
            0.5,
            "（空堆）",
            ha="center",
            va="center",
            transform=ax.transAxes,
            fontsize=10,
            color="#64748B",
        )
        if note:
            ax.text(
                0.5,
                0.06,
                note,
                ha="center",
                va="bottom",
                transform=ax.transAxes,
                fontsize=8.4,
                color="#334155",
                wrap=True,
            )
        return

    n = len(items)
    max_depth = int(math.floor(math.log2(n))) if n > 0 else 0
    y_top = 0.86
    y_bottom = 0.24
    y_step = (y_top - y_bottom) / max_depth if max_depth > 0 else 0.0

    positions: List[Tuple[float, float]] = []
    for idx in range(n):
        depth = int(math.floor(math.log2(idx + 1)))
        level_start = 2**depth - 1
        pos_in_level = idx - level_start
        slots = 2**depth
        x = (pos_in_level + 1.0) / (slots + 1.0)
        y = y_top - depth * y_step
        positions.append((x, y))

    for idx in range(n):
        for child in (2 * idx + 1, 2 * idx + 2):
            if child < n:
                x1, y1 = positions[idx]
                x2, y2 = positions[child]
                ax.plot(
                    [x1, x2],
                    [y1, y2],
                    color="#94A3B8",
                    linewidth=1.4,
                    zorder=1,
                )

    for idx, item in enumerate(items):
        x, y = positions[idx]
        try:
            sid = item.get("sample_id")
            sid_int = int(sid) if sid is not None else None
        except (TypeError, ValueError):
            sid_int = None
        highlighted = sid_int in highlight_ids if sid_int is not None else False
        text = f"[{idx}] {_heap_node_label(item)}"
        ax.text(
            x,
            y,
            text,
            ha="center",
            va="center",
            fontsize=8.5,
            color="#7F1D1D" if highlighted else "#0F172A",
            bbox=dict(
                boxstyle="round,pad=0.42",
                facecolor="#FEE2E2" if highlighted else "#FFFFFF",
                edgecolor="#DC2626" if highlighted else "#475569",
                linewidth=1.8 if highlighted else 1.1,
            ),
            zorder=3,
        )
    if note:
        ax.text(
            0.5,
            0.015,
            note,
            ha="center",
            va="bottom",
            transform=ax.transAxes,
            fontsize=8.3,
            color="#334155",
            wrap=True,
            bbox=dict(boxstyle="round,pad=0.3", facecolor="#F8FAFC", edgecolor="#E2E8F0"),
        )


def plot_heap_state(ae_data: Mapping[str, Any], out_path: Any) -> Path:
    """Draw 图 S2：大根堆 replace 下沉前后对照 + 等距 reject 对照."""
    setup_chinese_font()
    ae_data = ae_data if isinstance(ae_data, Mapping) else {}
    k3 = ae_data.get("k3") if isinstance(ae_data.get("k3"), Mapping) else {}
    rounds = k3.get("rounds")
    rounds = [r for r in rounds if isinstance(r, Mapping)] if isinstance(rounds, list) else []

    replace_round = next(
        (r for r in rounds if str(r.get("action", "")).lower() == "replace"), None
    )
    reject_round = next(
        (r for r in rounds if str(r.get("action", "")).lower() == "reject"), None
    )
    if replace_round is None:
        replace_round = next(
            (
                r
                for r in rounds
                if r.get("heap_array_before") is not None
                and r.get("heap_array_after") is not None
                and r.get("heap_array_before") != r.get("heap_array_after")
            ),
            rounds[-1] if rounds else None,
        )

    if replace_round is None:
        fig, ax = plt.subplots(figsize=(12, 5))
        ax.axis("off")
        ax.text(
            0.5,
            0.5,
            "test-ae 数据中未找到可展示的 replace 轮次",
            ha="center",
            va="center",
            transform=ax.transAxes,
            fontsize=13,
        )
        return save_figure(fig, out_path)

    before_items = [
        _enrich_heap_item(i, ae_data)
        for i in replace_round.get("heap_array_before", [])
        if isinstance(i, Mapping)
    ]
    after_items = [
        _enrich_heap_item(i, ae_data)
        for i in replace_round.get("heap_array_after", [])
        if isinstance(i, Mapping)
    ]
    new_item = _enrich_heap_item(
        {
            "sample_id": replace_round.get("sample_id"),
            "name": replace_round.get("sample"),
            "dist": replace_round.get("dist"),
            "label": replace_round.get("label"),
            "label_zh": replace_round.get("label_zh"),
        },
        ae_data,
    )

    # Simulate sift_down from the before array + new root, then note agreement.
    simulated = [dict(i) for i in before_items]
    replaced_root = simulated[0] if simulated else None
    if simulated:
        simulated[0] = dict(new_item)
    else:
        simulated = [dict(new_item)]
    swap_events: List[Tuple[int, int, Dict[str, Any], Dict[str, Any]]] = []
    cur = 0
    while True:
        children = [c for c in (2 * cur + 1, 2 * cur + 2) if c < len(simulated)]
        if not children:
            break
        worst_child = children[0]
        for c in children[1:]:
            if _heap_item_worse(simulated[c], simulated[worst_child]):
                worst_child = c
        if _heap_item_worse(simulated[worst_child], simulated[cur]):
            swap_events.append(
                (
                    cur,
                    worst_child,
                    dict(simulated[cur]),
                    dict(simulated[worst_child]),
                )
            )
            simulated[cur], simulated[worst_child] = (
                simulated[worst_child],
                simulated[cur],
            )
            cur = worst_child
        else:
            break

    sim_matches_after = len(simulated) == len(after_items) and all(
        str(a.get("sample_id")) == str(b.get("sample_id"))
        and abs(_num_or_zero(a.get("dist")) - _num_or_zero(b.get("dist"))) <= 1e-9
        for a, b in zip(simulated, after_items)
    )
    if not after_items:
        after_items = simulated
        sim_matches_after = True

    swap_steps: List[str] = []
    if replaced_root is not None:
        swap_steps.append(
            f"{_heap_node_label(new_item)} 替换堆顶 {_heap_node_label(replaced_root)}"
        )
        for parent_idx, child_idx, displaced, child in swap_events:
            swap_steps.append(
                f"与更差孩子 {_heap_node_label(child)} 交换（数组 {parent_idx} 与 {child_idx} 互换）"
            )
    else:
        swap_steps.append(f"{_heap_node_label(new_item)} 作为根结点入堆")
    if not swap_events and replaced_root is not None:
        swap_steps.append("无需下沉（已满足大根堆性质）")
    swap_text = " → ".join(swap_steps)
    if not sim_matches_after:
        swap_text += "（注意：按数组推演结果与 after 快照不一致，图中以 after 快照为准）"

    round_no = replace_round.get("round", "?")
    reason = replace_round.get("reason", "（未提供 reason）")
    k_value = k3.get("k", ae_data.get("k", 3))
    replace_highlights = {
        int(i.get("sample_id"))
        for i in [new_item] + [e[2] for e in swap_events] + [e[3] for e in swap_events]
        if i.get("sample_id") is not None
        and str(i.get("sample_id")).lstrip("-").isdigit()
    }

    fig = plt.figure(figsize=(14.8, 8.8))
    gs = fig.add_gridspec(
        2,
        2,
        height_ratios=[1.0, 0.90],
        hspace=0.58,
        wspace=0.12,
        left=0.035,
        right=0.965,
        top=0.875,
        bottom=0.085,
    )
    fig.suptitle(
        f"图 S2  TopKMaxHeap 满堆替换下沉与等距拒绝对照（K={_fmt_value(k_value)}）",
        fontsize=15,
        fontweight="bold",
        y=0.98,
    )
    fig.text(
        0.5,
        0.942,
        f"第 {_fmt_value(round_no)} 轮 · action={_fmt_value(replace_round.get('action'))} · reason：{reason}",
        ha="center",
        va="center",
        fontsize=10,
        color="#334155",
    )

    ax_before = fig.add_subplot(gs[0, 0])
    ax_after = fig.add_subplot(gs[0, 1])
    D_highlights = (
        {int(replaced_root.get("sample_id"))}
        if replaced_root is not None
        and replaced_root.get("sample_id") is not None
        and str(replaced_root.get("sample_id")).lstrip("-").isdigit()
        else set()
    )
    _draw_heap_tree(
        ax_before,
        before_items,
        f"替换前：堆数组（size={len(before_items)}）",
        highlight_ids=D_highlights,
    )
    _draw_heap_tree(
        ax_after,
        after_items,
        f"替换并下沉后：堆数组（size={len(after_items)}）",
        highlight_ids=replace_highlights,
    )

    fig.text(
        0.5,
        0.492,
        "下沉推演：" + swap_text,
        ha="center",
        va="center",
        fontsize=9.2,
        color="#991B1B",
        bbox=dict(boxstyle="round,pad=0.4", facecolor="#FFF1F2", edgecolor="#FCA5A5"),
    )

    if reject_round is not None:
        rej_before = [
            _enrich_heap_item(i, ae_data)
            for i in reject_round.get("heap_array_before", [])
            if isinstance(i, Mapping)
        ]
        rej_after = [
            _enrich_heap_item(i, ae_data)
            for i in reject_round.get("heap_array_after", [])
            if isinstance(i, Mapping)
        ]
        if not rej_after:
            rej_after = [dict(i) for i in rej_before]
        rej_new = _enrich_heap_item(
            {
                "sample_id": reject_round.get("sample_id"),
                "name": reject_round.get("sample"),
                "dist": reject_round.get("dist"),
                "label": reject_round.get("label"),
                "label_zh": reject_round.get("label_zh"),
            },
            ae_data,
        )
        rej_root = rej_before[0] if rej_before else None
        ax_rb = fig.add_subplot(gs[1, 0])
        ax_rr = fig.add_subplot(gs[1, 1])
        _draw_heap_tree(
            ax_rb,
            rej_before,
            f"等距对照（第 {_fmt_value(reject_round.get('round', '?'))} 轮 {reject_round.get('sample', '?')}）：拒绝前堆",
            highlight_ids={
                int(rej_root.get("sample_id"))
                for _ in [0]
                if rej_root is not None
                and rej_root.get("sample_id") is not None
                and str(rej_root.get("sample_id")).lstrip("-").isdigit()
            },
        )
        rej_reason = reject_round.get("reason", "（未提供 reason）")
        rej_lines: List[str] = []
        if rej_root is not None:
            rej_lines.append(
                f"新样本：{_heap_node_label(rej_new)}（sample_id={_fmt_value(rej_new.get('sample_id'))}）"
            )
            rej_lines.append(
                f"堆顶：{_heap_node_label(rej_root)}（sample_id={_fmt_value(rej_root.get('sample_id'))}）"
            )
            same_dist = abs(
                _num_or_zero(rej_new.get("dist")) - _num_or_zero(rej_root.get("dist"))
            ) <= 1e-12
            if same_dist:
                rej_lines.append("距离相等且新样本编号更大 → 拒绝")
            else:
                rej_lines.append("拒绝原因见 reason")
        else:
            rej_lines.append("堆为空 / 未提供堆顶")
        rej_lines.append(
            "拒绝后：堆数组不变（size="
            + str(len(rej_after))
            + "）"
            if rej_before == rej_after
            else "拒绝后：堆数组（请核对快照）"
        )
        arr_text = "，".join(
            f"[{i}] {_heap_node_label(it)}" for i, it in enumerate(rej_after)
        )
        rej_lines.extend(_wrap_text(arr_text, 46))
        rej_lines.append(f"reason：{rej_reason}")
        ax_rr.axis("off")
        ax_rr.set_title(
            "等距拒绝对照：堆不变" if rej_before == rej_after else "等距拒绝对照：请核对快照",
            fontsize=11.0,
            fontweight="bold",
            color="#0F172A",
            pad=8,
        )
        ax_rr.text(
            0.03,
            0.92,
            "\n".join(rej_lines),
            transform=ax_rr.transAxes,
            ha="left",
            va="top",
            fontsize=8.6,
            color="#7F1D1D",
            linespacing=1.5,
            bbox=dict(
                boxstyle="round,pad=0.5",
                facecolor="#FEF2F2",
                edgecolor="#FCA5A5",
            ),
        )
    else:
        ax_rej = fig.add_subplot(gs[1, :])
        ax_rej.axis("off")
        ax_rej.text(
            0.5,
            0.5,
            "未提供 action=='reject'（E 点）对照记录",
            ha="center",
            va="center",
            transform=ax_rej.transAxes,
            fontsize=10,
            color="#64748B",
        )

    fig.text(
        0.5,
        0.015,
        "节点格式：样本名:距离/类别短名（黑斑=黑斑病，霜霉=霜霉病，干叶=干叶，健康=健康叶，虫孔=虫孔）；红框 = 被替换 / 新入堆 / 参与下沉交换的结点",
        ha="center",
        va="bottom",
        fontsize=8.4,
        color="#475569",
    )
    return save_figure(fig, out_path)


# ---------------------------------------------------------------------------
# Figure A1: AE flow
# ---------------------------------------------------------------------------


def _ae_result_text(ae_data: Mapping[str, Any], key: str, variant_15: bool = False) -> Tuple[str, str, str]:
    block: Any = None
    if variant_15:
        variants = ae_data.get("variants")
        if isinstance(variants, Mapping):
            block = variants.get("e_dist_1.5")
            if not isinstance(block, Mapping):
                for k, v in variants.items():
                    if "1.5" in str(k) and isinstance(v, Mapping):
                        block = v
                        break
    else:
        block = ae_data.get(key)
    if not isinstance(block, Mapping):
        return "（未提供）", "（占位）", "N/A"
    pred_label = block.get("pred_label")
    pred_zh = block.get("pred_zh")
    if not pred_zh and pred_label is not None:
        try:
            pred_zh = label_zh(int(pred_label))
        except (TypeError, ValueError):
            pred_zh = "（未提供）"
    if pred_label is None:
        pred_label_txt = "（未提供）"
    else:
        pred_label_txt = _fmt_value(pred_label)
    zh_txt = str(pred_zh) if pred_zh else "（占位）"
    tie = block.get("tie_break_level", "N/A")
    return pred_label_txt, zh_txt, _fmt_value(tie)


def plot_ae_flow(ae_data: Mapping[str, Any], out_path: Any) -> Path:
    """Draw 图 A1：KNN / 大根堆分支流程图（步骤 01–04 + A–E 实测）. """
    setup_chinese_font()
    ae_data = ae_data if isinstance(ae_data, Mapping) else {}

    fig, ax = plt.subplots(figsize=(17.5, 10.2))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    ax.text(
        50,
        97.6,
        "图 A1  TopKMaxHeap 与 FW-KkNN 分支流程",
        ha="center",
        va="center",
        fontsize=16,
        fontweight="bold",
        color="#0F172A",
    )
    ax.text(
        50,
        94.8,
        "步骤 01–04 · 大根堆维护当前 Top-K · 类均衡平方反距离核投票 · 三级确定性破平",
        ha="center",
        va="center",
        fontsize=10,
        color="#475569",
    )

    # Step 01
    _add_box(
        ax,
        26,
        84.0,
        48,
        7.6,
        "01  输入查询样本（向量 / 特征）\n"
        f"query = {_fmt_value(ae_data.get('query', '[未提供]'))} · 或在线 float[256]",
        facecolor="#EFF6FF",
        edgecolor="#2563EB",
        fontsize=9.6,
        linewidth=1.5,
    )
    _add_arrow(ax, (50, 83.8), (50, 80.6), color="#2563EB", linewidth=2.0)

    # Step 02
    _add_box(
        ax,
        26,
        73.0,
        48,
        7.5,
        "02  遍历训练样本，计算欧氏距离\n"
        "rose_l2_distance(a, b, dim, ops) → sqrt(Σ(a[i]-b[i])²)",
        facecolor="#EFF6FF",
        edgecolor="#2563EB",
        fontsize=9.6,
        linewidth=1.5,
    )
    _add_arrow(ax, (50, 72.8), (50, 69.6), color="#2563EB", linewidth=2.0)

    # Step 03 decision: heap full?
    diamond_full = Polygon(
        [(50, 69.4), (72, 64.0), (50, 58.6), (28, 64.0)],
        closed=True,
        facecolor="#FEFCE8",
        edgecolor="#CA8A04",
        linewidth=1.6,
        zorder=3,
    )
    ax.add_patch(diamond_full)
    ax.text(
        50,
        64.0,
        "03  堆满？",
        ha="center",
        va="center",
        fontsize=10.2,
        fontweight="bold",
        color="#713F12",
        zorder=4,
    )
    # No branch -> tail insert + sift_up
    _add_arrow(ax, (27.8, 64.0), (23.3, 64.0), color="#15803D", linewidth=1.9)
    ax.text(25.3, 65.0, "否", ha="center", va="bottom", fontsize=9, color="#15803D", fontweight="bold")
    _add_box(
        ax,
        1.5,
        58.8,
        21.3,
        10.4,
        "尾插到堆尾\n+ sift_up\n（堆未满）",
        facecolor="#F0FDF4",
        edgecolor="#16A34A",
        fontsize=9.2,
        linewidth=1.4,
    )

    # Yes branch -> second decision: root worse?
    _add_arrow(ax, (50, 58.4), (50, 55.3), color="#B45309", linewidth=1.9)
    ax.text(51.0, 56.8, "是", ha="left", va="center", fontsize=9, color="#B45309", fontweight="bold")
    diamond_worse = Polygon(
        [(50, 55.2), (71, 50.1), (50, 45.0), (29, 50.1)],
        closed=True,
        facecolor="#FFF7ED",
        edgecolor="#EA580C",
        linewidth=1.6,
        zorder=3,
    )
    ax.add_patch(diamond_worse)
    ax.text(
        50,
        50.1,
        "堆顶更差？\n（新元素优于堆顶）",
        ha="center",
        va="center",
        fontsize=9.4,
        fontweight="bold",
        color="#7C2D12",
        zorder=4,
    )

    # Yes -> replace + sift_down (left)
    _add_arrow(ax, (28.8, 50.1), (24.4, 50.1), color="#DC2626", linewidth=1.9)
    ax.text(26.4, 51.1, "是", ha="center", va="bottom", fontsize=9, color="#DC2626", fontweight="bold")
    _add_box(
        ax,
        1.5,
        45.0,
        22.4,
        10.2,
        "替换堆顶\n+ sift_down\n（堆顶阈值 τ 收紧）",
        facecolor="#FEF2F2",
        edgecolor="#DC2626",
        fontsize=9.2,
        linewidth=1.4,
    )

    # No -> discard (right)
    _add_arrow(ax, (71.2, 50.1), (75.5, 50.1), color="#475569", linewidth=1.9)
    ax.text(73.4, 51.1, "否", ha="center", va="bottom", fontsize=9, color="#475569", fontweight="bold")
    _add_box(
        ax,
        75.8,
        45.0,
        22.7,
        10.2,
        "丢弃（不入堆）\n继续下一个训练样本",
        facecolor="#F8FAFC",
        edgecolor="#64748B",
        fontsize=9.2,
        linewidth=1.4,
    )

    # Step 04
    _add_box(
        ax,
        1.5,
        8.5,
        69.5,
        25.0,
        "04  导出有序 Top-K（dist↑, sample_id↑）\n"
        "→ 类均衡平方反距离核加权投票\n"
        "score[c] = Σ πc / (d² + 1e-6)，votes[c]、dist_sum[c]\n"
        "→ 三级破平：score 最大 → dist_sum 最小 → 类别编号最小\n"
        "→ 输出 (pred_label, zh_name)",
        facecolor="#F5F3FF",
        edgecolor="#7C3AED",
        fontsize=9.8,
        linewidth=1.6,
    )
    # arrows converging into 04
    ax.plot(
        [21.4, 21.4, 26.0, 26.0],
        [58.6, 57.2, 57.2, 35.2],
        color="#15803D",
        linewidth=1.4,
        zorder=1,
    )
    _add_arrow(ax, (26.0, 35.2), (26.0, 33.8), color="#15803D", linewidth=1.6)
    ax.plot([14.0, 14.0], [44.8, 35.2], color="#DC2626", linewidth=1.4, zorder=1)
    _add_arrow(ax, (14.0, 35.2), (14.0, 33.8), color="#DC2626", linewidth=1.6)
    ax.plot(
        [87.0, 87.0, 60.0, 60.0],
        [44.8, 39.0, 39.0, 35.2],
        color="#64748B",
        linewidth=1.4,
        zorder=1,
    )
    _add_arrow(ax, (60.0, 35.2), (60.0, 33.8), color="#64748B", linewidth=1.6)
    ax.text(
        62.0,
        37.6,
        "遍历结束汇合 → 04",
        fontsize=8.2,
        color="#475569",
        ha="left",
        va="top",
    )

    # A-E measured results panel
    _add_box(
        ax,
        73.2,
        8.5,
        25.3,
        25.0,
        "",
        facecolor="#F8FAFC",
        edgecolor="#94A3B8",
        linewidth=1.2,
        zorder=1,
    )
    ax.text(
        85.85,
        31.8,
        "A–E 实测（rose_engine test-ae）",
        ha="center",
        va="center",
        fontsize=9.7,
        fontweight="bold",
        color="#0F172A",
        zorder=4,
    )
    k3_label, k3_zh, k3_tie = _ae_result_text(ae_data, "k3")
    var_label, var_zh, var_tie = _ae_result_text(ae_data, "k3", variant_15=True)
    k1_label, k1_zh, k1_tie = _ae_result_text(ae_data, "k1")
    badges = [
        (
            "K=3 标准（e-dist=2.0）",
            f"pred_label={k3_label} · {k3_zh}\ntie_break_level={k3_tie}",
            "#EFF6FF",
            "#2563EB",
        ),
        (
            "现场抽查：e-dist=1.5",
            f"pred_label={var_label} · {var_zh}\ntie_break_level={var_tie}",
            "#F0FDF4",
            "#16A34A",
        ),
        (
            "K=1 抽查",
            f"pred_label={k1_label} · {k1_zh}\ntie_break_level={k1_tie}",
            "#FFF7ED",
            "#EA580C",
        ),
    ]
    for idx, (head, body, fc, ec) in enumerate(badges):
        y = 24.0 - idx * 6.1
        _add_box(
            ax,
            74.4,
            y - 2.0,
            23.0,
            4.9,
            f"{head}\n{body}",
            facecolor=fc,
            edgecolor=ec,
            fontsize=8.0,
            linewidth=1.0,
            zorder=3,
            rounding=0.5,
        )
    _add_arrow(ax, (71.2, 20.0), (73.9, 20.0), color="#7C3AED", linewidth=1.4)

    ax.text(
        50,
        3.0,
        "注：A–E 实测数值全部从 test-ae JSON 读取；缺失时显示“（未提供）/（占位）”，不伪造数值。",
        ha="center",
        va="center",
        fontsize=8.5,
        color="#64748B",
    )
    return save_figure(fig, out_path)


# ---------------------------------------------------------------------------
# Figure 2: Experiment 2 benchmark comparison
# ---------------------------------------------------------------------------


def _annotate_bars(
    ax: plt.Axes,
    bars: Sequence[Any],
    labels: Sequence[str],
    fontsize: float = 8.0,
    color: str = "#0F172A",
    offset_frac: float = 0.015,
) -> None:
    ymax = ax.get_ylim()[1]
    if ymax <= 0:
        ymax = 1.0
    offset = ymax * offset_frac
    for bar, text in zip(bars, labels):
        height = bar.get_height()
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            height + offset,
            text,
            ha="center",
            va="bottom",
            fontsize=fontsize,
            color=color,
        )


def _style_axis(ax: plt.Axes, grid_axis: str = "y") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis=grid_axis, linestyle="--", linewidth=0.6, alpha=0.45, color="#94A3B8")
    ax.set_axisbelow(True)


def plot_exp2_bench(bench: Mapping[str, Any], out_path: Any) -> Path:
    """Draw 图 2：实验二综合对比（主实验 / 辅实验 A,B / 多规模 / 内存）."""
    setup_chinese_font()
    bench = bench if isinstance(bench, Mapping) else {}
    main = bench.get("main_experiment")
    main = main if isinstance(main, Mapping) else {}
    linear = main.get("linear") if isinstance(main.get("linear"), Mapping) else {}
    balltree = main.get("balltree") if isinstance(main.get("balltree"), Mapping) else {}
    aux_a = bench.get("aux_a_lookup") if isinstance(bench.get("aux_a_lookup"), Mapping) else {}
    seq_scan = aux_a.get("seq_scan") if isinstance(aux_a.get("seq_scan"), Mapping) else {}
    hash_ = aux_a.get("hash") if isinstance(aux_a.get("hash"), Mapping) else {}
    aux_b = bench.get("aux_b_topk") if isinstance(bench.get("aux_b_topk"), Mapping) else {}
    fullsort = aux_b.get("fullsort") if isinstance(aux_b.get("fullsort"), Mapping) else {}
    heap_topk = aux_b.get("heap") if isinstance(aux_b.get("heap"), Mapping) else {}
    scaling = bench.get("scaling")
    scaling = [s for s in scaling if isinstance(s, Mapping)] if isinstance(scaling, list) else []
    memory = bench.get("memory_bytes") if isinstance(bench.get("memory_bytes"), Mapping) else {}
    gate = bench.get("equivalence_gate") if isinstance(bench.get("equivalence_gate"), Mapping) else {}

    fig = plt.figure(figsize=(18.0, 19.0))
    gs = fig.add_gridspec(
        4,
        2,
        height_ratios=[1.0, 1.0, 1.08, 0.82],
        hspace=0.46,
        wspace=0.24,
        left=0.06,
        right=0.97,
        top=0.94,
        bottom=0.045,
    )

    def _ms(v: Any) -> str:
        fv = _as_float(v)
        return f"{fv:.2f} ms" if fv is not None else "N/A"

    def _int(v: Any) -> str:
        fv = _as_float(v)
        return f"{int(round(fv))}" if fv is not None else "N/A"

    fig.suptitle(
        "图 2  实验二：固定深度特征下等价数据结构多维对比",
        fontsize=16,
        fontweight="bold",
        y=0.982,
    )
    fig.text(
        0.5,
        0.961,
        f"K={_fmt_value(bench.get('k'))} · β={_fmt_value(bench.get('beta'))} · "
        f"leaf_size={_fmt_value(bench.get('leaf_size'))} · trials={_fmt_value(bench.get('trials'))} · "
        f"等价门禁 passed={_fmt_value(gate.get('passed'))}（差异样本 {_fmt_value(gate.get('differences'))}）",
        ha="center",
        va="center",
        fontsize=9.4,
        color="#475569",
    )

    # (a) main experiment median time
    ax_a = fig.add_subplot(gs[0, 0])
    lin_ms_raw = linear.get("median_ms")
    bal_ms_raw = balltree.get("median_ms")
    vals_a = [_num_or_zero(lin_ms_raw), _num_or_zero(bal_ms_raw)]
    labels_a = ["Linear+Heap", "BallTree+Heap"]
    bars_a = ax_a.bar(labels_a, vals_a, color=["#64748B", "#0EA5A4"], width=0.55)
    _style_axis(ax_a)
    ax_a.set_title("(a) 主实验：中位数耗时对比", fontweight="bold")
    ax_a.set_ylabel("中位数耗时（ms）")
    ax_a.set_xlabel("检索方式")
    ax_a.set_ylim(0, max(vals_a + [1e-9]) * 1.22)
    _annotate_bars(
        ax_a,
        bars_a,
        [_ms(lin_ms_raw), _ms(bal_ms_raw)],
        fontsize=9.0,
    )
    ax_a.text(
        0.98,
        0.95,
        f"trials={_fmt_value(bench.get('trials'))}，3 次取中位数",
        transform=ax_a.transAxes,
        ha="right",
        va="top",
        fontsize=8.2,
        color="#475569",
    )

    # (b) avg distance calcs + prune rate
    ax_b = fig.add_subplot(gs[0, 1])
    x = np.arange(2)
    width = 0.34
    lin_dist_raw = linear.get("avg_dist_calcs")
    bal_dist_raw = balltree.get("avg_dist_calcs")
    dist_vals = [_num_or_zero(lin_dist_raw), _num_or_zero(bal_dist_raw)]
    bars_b1 = ax_b.bar(
        x - width / 2,
        dist_vals,
        width,
        label="平均距离计算次数",
        color="#6366F1",
    )
    _style_axis(ax_b)
    ax_b.set_xticks(x)
    ax_b.set_xticklabels(labels_a)
    ax_b.set_ylabel("平均距离计算次数（次/查询）")
    ax_b.set_xlabel("检索方式")
    ax_b.set_ylim(0, max(dist_vals + [1e-9]) * 1.3)
    ax_b.set_title("(b) 主实验：平均距离计算次数与剪枝率", fontweight="bold")
    _annotate_bars(
        ax_b,
        bars_b1,
        [_int(lin_dist_raw), _int(bal_dist_raw)],
        fontsize=8.5,
        offset_frac=0.012,
    )
    ax_b2 = ax_b.twinx()
    lin_prune_raw = linear.get("prune_rate")
    bal_prune_raw = balltree.get("prune_rate")
    lin_prune_pct = _to_percent(lin_prune_raw) or 0.0
    bal_prune_pct = _to_percent(bal_prune_raw) or 0.0
    bars_b2 = ax_b2.bar(
        x + width / 2,
        [lin_prune_pct, bal_prune_pct],
        width,
        label="剪枝率",
        color="#F59E0B",
        alpha=0.9,
    )
    ax_b2.set_ylabel("剪枝率（%）")
    ax_b2.set_ylim(0, max([lin_prune_pct, bal_prune_pct, 1.0]) * 1.28)
    ax_b2.spines["top"].set_visible(False)
    _annotate_bars(
        ax_b2,
        bars_b2,
        [
            f"{lin_prune_pct:.2f}%",
            f"{bal_prune_pct:.2f}%",
        ],
        fontsize=8.2,
        offset_frac=0.012,
    )
    h1, l1 = ax_b.get_legend_handles_labels()
    h2, l2 = ax_b2.get_legend_handles_labels()
    ax_b.legend(h1 + h2, l1 + l2, loc="upper left", frameon=False, fontsize=8.2)

    # (c) aux A lookup
    sub_c = gs[1, 0].subgridspec(1, 2, wspace=0.42)
    ax_c1 = fig.add_subplot(sub_c[0, 0])
    ax_c2 = fig.add_subplot(sub_c[0, 1])
    c_names = ["SeqScan", "Hash"]
    seq_ms = seq_scan.get("median_ms")
    hash_ms = hash_.get("median_ms")
    c_ms = [_num_or_zero(seq_ms), _num_or_zero(hash_ms)]
    c_bars1 = ax_c1.bar(c_names, c_ms, color=["#64748B", "#0EA5A4"], width=0.55)
    _style_axis(ax_c1)
    ax_c1.set_title("(c) 辅实验 A：SeqScan vs Hash", fontweight="bold", fontsize=10.5)
    ax_c1.set_ylabel("中位数耗时（ms）")
    ax_c1.set_xlabel("样本库索引查找方式")
    ax_c1.set_ylim(0, max(c_ms + [1e-9]) * 1.25)
    _annotate_bars(
        ax_c1,
        c_bars1,
        [_ms(seq_ms), _ms(hash_ms)],
        fontsize=8.4,
    )
    seq_cmp = seq_scan.get("comparisons")
    hash_cmp = hash_.get("comparisons")
    c_cmp = [_num_or_zero(seq_cmp), _num_or_zero(hash_cmp)]
    c_bars2 = ax_c2.bar(c_names, c_cmp, color=["#94A3B8", "#14B8A6"], width=0.55)
    _style_axis(ax_c2)
    ax_c2.set_title("查找比较次数", fontweight="bold", fontsize=10.5)
    ax_c2.set_ylabel("比较次数（次）")
    ax_c2.set_xlabel("样本库索引查找方式")
    ax_c2.set_ylim(0, max(c_cmp + [1e-9]) * 1.25)
    _annotate_bars(
        ax_c2,
        c_bars2,
        [_int(seq_cmp), _int(hash_cmp)],
        fontsize=8.4,
    )

    # (d) aux B top-k
    sub_d = gs[1, 1].subgridspec(1, 2, wspace=0.42)
    ax_d1 = fig.add_subplot(sub_d[0, 0])
    ax_d2 = fig.add_subplot(sub_d[0, 1])
    d_names = ["FullSort", "MaxHeap"]
    fs_ms = fullsort.get("median_ms")
    hp_ms = heap_topk.get("median_ms")
    d_ms = [_num_or_zero(fs_ms), _num_or_zero(hp_ms)]
    d_bars1 = ax_d1.bar(d_names, d_ms, color=["#64748B", "#F59E0B"], width=0.55)
    _style_axis(ax_d1)
    ax_d1.set_title("(d) 辅实验 B：FullSort vs MaxHeap", fontweight="bold", fontsize=10.5)
    ax_d1.set_ylabel("中位数耗时（ms）")
    ax_d1.set_xlabel("Top-K 维护结构")
    ax_d1.set_ylim(0, max(d_ms + [1e-9]) * 1.25)
    _annotate_bars(
        ax_d1,
        d_bars1,
        [_ms(fs_ms), _ms(hp_ms)],
        fontsize=8.4,
    )
    fs_cmp = fullsort.get("comparisons")
    hp_cmp = heap_topk.get("comparisons")
    d_cmp = [_num_or_zero(fs_cmp), _num_or_zero(hp_cmp)]
    d_bars2 = ax_d2.bar(d_names, d_cmp, color=["#94A3B8", "#FBBF24"], width=0.55)
    _style_axis(ax_d2)
    ax_d2.set_title("Top-K 维护比较次数", fontweight="bold", fontsize=10.5)
    ax_d2.set_ylabel("比较次数（次）")
    ax_d2.set_xlabel("Top-K 维护结构")
    ax_d2.set_ylim(0, max(d_cmp + [1e-9]) * 1.25)
    _annotate_bars(
        ax_d2,
        d_bars2,
        [_int(fs_cmp), _int(hp_cmp)],
        fontsize=8.4,
    )

    # (e) scaling trends
    sub_e = gs[2, :].subgridspec(1, 2, wspace=0.14)
    ax_e1 = fig.add_subplot(sub_e[0, 0])
    ax_e2 = fig.add_subplot(sub_e[0, 1])
    if scaling:
        scaling_sorted = sorted(
            scaling,
            key=lambda r: _num_or_zero(r.get("n_train")),
        )
        n_raw = [r.get("n_train") for r in scaling_sorted]
        lin_t_raw = [r.get("linear_median_ms") for r in scaling_sorted]
        bal_t_raw = [r.get("balltree_median_ms") for r in scaling_sorted]
        lin_d_raw = [r.get("linear_avg_dist_calcs") for r in scaling_sorted]
        bal_d_raw = [r.get("balltree_avg_dist_calcs") for r in scaling_sorted]
        n_train = [_num_or_zero(v) for v in n_raw]
        lin_t = [_num_or_zero(v) for v in lin_t_raw]
        bal_t = [_num_or_zero(v) for v in bal_t_raw]
        lin_d = [_num_or_zero(v) for v in lin_d_raw]
        bal_d = [_num_or_zero(v) for v in bal_d_raw]

        ax_e1.plot(n_train, lin_t, marker="o", color="#64748B", linewidth=1.8, label="Linear+Heap")
        ax_e1.plot(n_train, bal_t, marker="s", color="#0EA5A4", linewidth=1.8, label="BallTree+Heap")
        all_t = lin_t + bal_t
        use_log_t = (
            bool(all_t)
            and all(v > 0 for v in all_t)
            and max(all_t) / min(all_t) > 10.0
        )
        if use_log_t:
            ax_e1.set_yscale("log")
        for xv, yv, raw in zip(n_train, lin_t, lin_t_raw):
            ax_e1.annotate(
                _ms(raw),
                (xv, yv),
                textcoords="offset points",
                xytext=(0, 6),
                ha="center",
                fontsize=7.4,
                color="#475569",
            )
        for xv, yv, raw in zip(n_train, bal_t, bal_t_raw):
            ax_e1.annotate(
                _ms(raw),
                (xv, yv),
                textcoords="offset points",
                xytext=(0, -12),
                ha="center",
                fontsize=7.4,
                color="#0F766E",
            )
        _style_axis(ax_e1)
        ax_e1.set_title("(e) 多规模趋势：中位数耗时", fontweight="bold")
        ax_e1.set_xlabel("训练集规模 n_train（样本数）")
        ax_e1.set_ylabel(
            "中位数耗时（ms，log 刻度）" if use_log_t else "中位数耗时（ms，线性刻度）"
        )
        ax_e1.legend(frameon=False, loc="upper left")
        ax_e1.set_xticks(n_train)
        ax_e1.set_xticklabels([_fmt_value(v) for v in n_raw])

        ax_e2.plot(n_train, lin_d, marker="o", color="#64748B", linewidth=1.8, label="Linear+Heap")
        ax_e2.plot(n_train, bal_d, marker="s", color="#0EA5A4", linewidth=1.8, label="BallTree+Heap")
        for xv, yv, raw in zip(n_train, lin_d, lin_d_raw):
            ax_e2.annotate(
                _int(raw),
                (xv, yv),
                textcoords="offset points",
                xytext=(0, 6),
                ha="center",
                fontsize=7.4,
                color="#475569",
            )
        for xv, yv, raw in zip(n_train, bal_d, bal_d_raw):
            ax_e2.annotate(
                _int(raw),
                (xv, yv),
                textcoords="offset points",
                xytext=(0, -12),
                ha="center",
                fontsize=7.4,
                color="#0F766E",
            )
        _style_axis(ax_e2)
        ax_e2.set_title("(e) 多规模趋势：平均距离计算次数", fontweight="bold")
        ax_e2.set_xlabel("训练集规模 n_train（样本数）")
        ax_e2.set_ylabel("平均距离计算次数（次/查询）")
        ax_e2.legend(frameon=False, loc="upper left")
        ax_e2.set_xticks(n_train)
        ax_e2.set_xticklabels([_fmt_value(v) for v in n_raw])
    else:
        for ax_e in (ax_e1, ax_e2):
            ax_e.axis("off")
            ax_e.text(
                0.5,
                0.5,
                "未提供 scaling 多规模数据",
                ha="center",
                va="center",
                transform=ax_e.transAxes,
                fontsize=10,
                color="#64748B",
            )

    # (f) memory bytes composition
    ax_f = fig.add_subplot(gs[3, :])
    mem_specs = [
        ("shared_base_bytes", "共享基础空间"),
        ("index_meta_bytes", "纯索引元数据"),
        ("index_total_extra_bytes", "含重排缓存索引总额外"),
        ("query_stack_heap_bytes", "查询栈 / 堆"),
    ]
    mem_vals = [_num_or_zero(memory.get(k)) for k, _ in mem_specs]
    mem_names = [label for _, label in mem_specs]
    if any(memory.get(k) is not None for k, _ in mem_specs):
        colors_f = ["#64748B", "#0EA5A4", "#F59E0B", "#EF4444"]
        bars_f = ax_f.bar(mem_names, mem_vals, color=colors_f, width=0.58)
        _style_axis(ax_f)
        ax_f.set_yscale("symlog", linthresh=1.0)
        ax_f.set_title(
            "(f) 内存字节构成（shared_base / index_meta / index_total_extra / query_stack_heap）",
            fontweight="bold",
        )
        ax_f.set_ylabel("字节数（bytes，symlog 刻度）")
        ax_f.set_xlabel("内存分项")
        ax_f.set_ylim(0, max(mem_vals + [1.0]) * 5.0)
        labels_f = [
            f"{_int(memory.get(k))} B\n({(_num_or_zero(memory.get(k)) / 1048576.0):.2f} MiB)"
            for k, _ in mem_specs
        ]
        for bar, text in zip(bars_f, labels_f):
            ax_f.text(
                bar.get_x() + bar.get_width() / 2.0,
                max(bar.get_height(), 1.0) * 1.35,
                text,
                ha="center",
                va="bottom",
                fontsize=7.8,
                color="#0F172A",
            )
    else:
        ax_f.axis("off")
        ax_f.text(
            0.5,
            0.5,
            "未提供 memory_bytes 内存数据",
            ha="center",
            va="center",
            transform=ax_f.transAxes,
            fontsize=10,
            color="#64748B",
        )
    if gate:
        ax_f.text(
            0.99,
            0.96,
            f"等价门禁：passed={_fmt_value(gate.get('passed'))} · samples_checked={_fmt_value(gate.get('samples_checked'))} · "
            f"differences={_fmt_value(gate.get('differences'))} · max_distance_diff={_fmt_value(gate.get('max_distance_diff'))}",
            transform=ax_f.transAxes,
            ha="right",
            va="top",
            fontsize=7.8,
            color="#14532D",
            bbox=dict(boxstyle="round,pad=0.3", facecolor="#F0FDF4", edgecolor="#86EFAC"),
        )
    return save_figure(fig, out_path)


# ---------------------------------------------------------------------------
# Figure 3: Single-image prediction composite
# ---------------------------------------------------------------------------


def plot_single_prediction(
    pred: Mapping[str, Any], image_path: Any, out_path: Any
) -> Path:
    """Draw 图 3：单图预测复合演示（原图 + 预测 + Top-K + score/votes）."""
    setup_chinese_font()
    pred = pred if isinstance(pred, Mapping) else {}

    with Image.open(image_path) as im:
        rgb = im.convert("RGB")
        arr = np.array(rgb)

    pred_label = pred.get("pred_label")
    pred_zh = pred.get("pred_zh")
    if not pred_zh:
        try:
            pred_zh = label_zh(int(pred_label))
        except (TypeError, ValueError):
            pred_zh = "未知"
    pred_label_txt = _fmt_value(pred_label)
    k_used = pred.get("k_used", pred.get("k_requested", "N/A"))
    beta = pred.get("beta", "N/A")
    mode = pred.get("mode", pred.get("retrieval_mode", "N/A"))
    ops = pred.get("ops") if isinstance(pred.get("ops"), Mapping) else {}
    dist_evals = pred.get("dist_evals", ops.get("dist_calcs", "N/A"))
    tie_level = pred.get("tie_break_level", "N/A")
    feat_dim = pred.get("feat_dim", "N/A")

    fig = plt.figure(figsize=(16.0, 9.5))
    gs = fig.add_gridspec(
        1,
        2,
        width_ratios=[0.95, 1.52],
        wspace=0.08,
        left=0.025,
        right=0.98,
        top=0.90,
        bottom=0.055,
    )
    fig.suptitle(
        "图 3  单图在线预测复合演示",
        fontsize=16,
        fontweight="bold",
        y=0.975,
    )
    fig.text(
        0.5,
        0.943,
        "仅像素驱动：图像 → 去头度量编码器 → float[256] → rose_engine → Top-K 可解释证据",
        ha="center",
        va="center",
        fontsize=9.8,
        color="#475569",
    )

    ax_img = fig.add_subplot(gs[0, 0])
    ax_img.imshow(arr)
    ax_img.axis("off")
    ax_img.set_title("输入图像（RGB，仅像素参与推理）", fontsize=11.5, fontweight="bold", pad=10)

    sub = gs[0, 1].subgridspec(3, 1, height_ratios=[0.72, 1.36, 1.3], hspace=0.42)
    ax_sum = fig.add_subplot(sub[0, 0])
    ax_sum.axis("off")
    ax_sum.set_title("预测输出", fontsize=11.5, fontweight="bold", loc="left", pad=6)
    ax_sum.text(
        0.0,
        0.68,
        f"{pred_label_txt}  {pred_zh}",
        transform=ax_sum.transAxes,
        ha="left",
        va="center",
        fontsize=27,
        fontweight="bold",
        color="#B91C1C",
    )
    ax_sum.text(
        0.0,
        0.20,
        f"k={_fmt_value(k_used)}   beta={_fmt_value(beta)}   retrieval_mode={_fmt_value(mode)}",
        transform=ax_sum.transAxes,
        ha="left",
        va="center",
        fontsize=10.2,
        color="#0F172A",
    )
    ax_sum.text(
        0.0,
        -0.02,
        f"dist_evals={_fmt_value(dist_evals)}   tie_break_level={_fmt_value(tie_level)}   feat_dim={_fmt_value(feat_dim)}",
        transform=ax_sum.transAxes,
        ha="left",
        va="center",
        fontsize=10.2,
        color="#0F172A",
    )

    # Top-K neighbors
    ax_nn = fig.add_subplot(sub[1, 0])
    neighbors = pred.get("neighbors")
    neighbors = [n for n in neighbors if isinstance(n, Mapping)] if isinstance(neighbors, list) else []
    ax_nn.set_title("Top-K 近邻证据（距离越小越近）", fontsize=10.8, fontweight="bold")
    if neighbors:
        display_neighbors = neighbors[:12]
        y_pos = np.arange(len(display_neighbors))
        distances = [_num_or_zero(n.get("dist")) for n in display_neighbors]
        labels = []
        for idx, n in enumerate(display_neighbors):
            rank = n.get("rank", idx + 1)
            sid = n.get("sample_id", "?")
            zh = _class_zh(n.get("label"), n)
            labels.append(f"#{rank}  id={sid}  {zh}")
        dist_max = max(distances + [1e-9])
        colors = [
            plt.cm.OrRd(0.25 + 0.55 * (d / dist_max)) if dist_max > 0 else "#94A3B8"
            for d in distances
        ]
        ax_nn.barh(y_pos, distances, color=colors, height=0.62)
        ax_nn.set_yticks(y_pos)
        ax_nn.set_yticklabels(labels, fontsize=8.3)
        ax_nn.invert_yaxis()
        ax_nn.set_xlabel("欧氏距离（无单位）")
        ax_nn.set_xlim(0, dist_max * 1.35)
        ax_nn.grid(axis="x", linestyle="--", linewidth=0.6, alpha=0.45, color="#94A3B8")
        ax_nn.set_axisbelow(True)
        for spine in ("top", "right"):
            ax_nn.spines[spine].set_visible(False)
        for i, (n, d) in enumerate(zip(display_neighbors, distances)):
            ax_nn.text(
                d + dist_max * 0.02,
                i,
                _fmt_value(n.get("dist")),
                va="center",
                ha="left",
                fontsize=8.1,
                color="#0F172A",
            )
        if len(neighbors) > len(display_neighbors):
            ax_nn.text(
                0.99,
                0.02,
                f"仅显示前 {len(display_neighbors)} / {len(neighbors)} 个近邻",
                transform=ax_nn.transAxes,
                ha="right",
                va="bottom",
                fontsize=7.8,
                color="#B45309",
            )
    else:
        ax_nn.text(
            0.5,
            0.5,
            "未提供 Top-K 近邻",
            ha="center",
            va="center",
            transform=ax_nn.transAxes,
            fontsize=10,
            color="#64748B",
        )
        ax_nn.set_xticks([])
        ax_nn.set_yticks([])

    # Scores and votes
    ax_cls = fig.add_subplot(sub[2, 0])
    ax_cls.set_title("五类 score 与 votes", fontsize=10.8, fontweight="bold")
    raw_scores = pred.get("scores")
    raw_votes = pred.get("votes")
    x5 = np.arange(NUM_CLASSES)
    x_labels = [
        f"{i} {_class_zh(i)}" for i in range(NUM_CLASSES)
    ]
    ax_cls.set_xticks(x5)
    ax_cls.set_xticklabels(x_labels, fontsize=8.5)
    ax_cls.set_xlabel("类别（编号 + 中文名）")
    ax_cls.set_ylabel("score（核加权得分）", color="#2563EB")
    ax_cls.tick_params(axis="y", labelcolor="#2563EB")
    ax_cls.grid(axis="y", linestyle="--", linewidth=0.6, alpha=0.45, color="#94A3B8")
    ax_cls.set_axisbelow(True)
    for spine in ("top",):
        ax_cls.spines[spine].set_visible(False)

    if isinstance(raw_scores, list) and raw_scores:
        score_raw = [
            raw_scores[i] if i < len(raw_scores) else None
            for i in range(NUM_CLASSES)
        ]
        scores = [_num_or_zero(v) for v in score_raw]
        bars_s = ax_cls.bar(
            x5 - 0.18,
            scores,
            width=0.36,
            color="#3B82F6",
            label="score",
        )
        smax = max(scores + [1e-9])
        ax_cls.set_ylim(0, smax * 1.25)
        for bar, raw in zip(bars_s, score_raw):
            ax_cls.text(
                bar.get_x() + bar.get_width() / 2.0,
                bar.get_height() + smax * 0.015,
                _fmt_value(raw) if raw is not None else "N/A",
                ha="center",
                va="bottom",
                fontsize=7.6,
                color="#1D4ED8",
            )
    else:
        ax_cls.text(
            0.5,
            0.62,
            "score 数据未提供",
            transform=ax_cls.transAxes,
            ha="center",
            va="center",
            fontsize=9,
            color="#64748B",
        )

    ax_cls2 = ax_cls.twinx()
    ax_cls2.set_ylabel("votes（票数）", color="#EA580C")
    ax_cls2.tick_params(axis="y", labelcolor="#EA580C")
    ax_cls2.spines["top"].set_visible(False)
    if isinstance(raw_votes, list) and raw_votes:
        vote_raw = [
            raw_votes[i] if i < len(raw_votes) else None
            for i in range(NUM_CLASSES)
        ]
        votes = [_num_or_zero(v) for v in vote_raw]
        bars_v = ax_cls2.bar(
            x5 + 0.18,
            votes,
            width=0.36,
            color="#F97316",
            alpha=0.85,
            label="votes",
        )
        vmax = max(votes + [1.0])
        ax_cls2.set_ylim(0, vmax * 1.35)
        for bar, raw in zip(bars_v, vote_raw):
            ax_cls2.text(
                bar.get_x() + bar.get_width() / 2.0,
                bar.get_height() + vmax * 0.02,
                _fmt_value(raw) if raw is not None else "N/A",
                ha="center",
                va="bottom",
                fontsize=7.6,
                color="#C2410C",
            )
    else:
        ax_cls2.set_yticks([])
        ax_cls2.text(
            0.78,
            0.62,
            "votes 未提供",
            transform=ax_cls2.transAxes,
            ha="center",
            va="center",
            fontsize=9,
            color="#64748B",
        )
    h1, l1 = ax_cls.get_legend_handles_labels()
    h2, l2 = ax_cls2.get_legend_handles_labels()
    ax_cls.legend(h1 + h2, l1 + l2, loc="upper right", frameon=False, fontsize=8.4)
    return save_figure(fig, out_path)


# ---------------------------------------------------------------------------
# Dual confusion matrices
# ---------------------------------------------------------------------------


def _coerce_cm(value: Any, name: str) -> np.ndarray:
    if isinstance(value, Mapping):
        for key in ("confusion_matrix", "cm", "matrix"):
            if key in value:
                value = value[key]
                break
    try:
        arr = np.asarray(value, dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} 不是合法的 5×5 混淆矩阵") from exc
    if arr.shape != (NUM_CLASSES, NUM_CLASSES):
        raise ValueError(
            f"{name} 必须是 {NUM_CLASSES}×{NUM_CLASSES} 混淆矩阵，实际形状为 {arr.shape}"
        )
    return arr


def plot_confusion_pair(
    cm_trad: Any,
    cm_deep: Any,
    out_path: Any,
    trad_name: str = "传统特征（64 维）",
    deep_name: str = "深度度量特征（256 维）",
) -> Path:
    """Draw two 5×5 confusion-matrix heatmaps with a shared color scale."""
    setup_chinese_font()
    cm1 = _coerce_cm(cm_trad, "cm_trad")
    cm2 = _coerce_cm(cm_deep, "cm_deep")
    vmax = max(float(cm1.max()), float(cm2.max()), 1e-9)

    fig, axes = plt.subplots(1, 2, figsize=(15.5, 6.8))
    fig.suptitle(
        "图  双 5×5 混淆矩阵热力图对比（行=真实类别，列=预测类别）",
        fontsize=15,
        fontweight="bold",
        y=1.01,
    )
    tick_labels = [f"{i} {_class_zh(i)}" for i in range(NUM_CLASSES)]
    last_im = None
    for ax, cm, name in [(axes[0], cm1, trad_name), (axes[1], cm2, deep_name)]:
        im = ax.imshow(cm, cmap="Blues", vmin=0, vmax=vmax, aspect="equal")
        last_im = im
        ax.set_xticks(range(NUM_CLASSES))
        ax.set_xticklabels(tick_labels, rotation=15, ha="right", fontsize=8.8)
        ax.set_yticks(range(NUM_CLASSES))
        ax.set_yticklabels(tick_labels, fontsize=8.8)
        ax.set_xlabel("预测类别")
        ax.set_ylabel("真实类别")
        ax.set_xlim(-0.5, 5.35)
        row_totals = cm.sum(axis=1)
        total = float(cm.sum())
        diag = float(np.trace(cm))
        acc = (diag / total) if total > 0 else float("nan")
        acc_txt = (
            f"准确率 = 对角和 / 总数 = {_fmt_value(int(diag) if diag.is_integer() else diag)} / "
            f"{_fmt_value(int(total) if total.is_integer() else total)} = "
            + (f"{acc * 100:.2f}%" if total > 0 else "N/A")
        )
        ax.set_title(f"{name}\n{acc_txt}", fontsize=10.5, pad=24, fontweight="bold")
        ax.text(
            4.72,
            -0.72,
            "行合计",
            ha="center",
            va="bottom",
            fontsize=8.6,
            fontweight="bold",
            color="#334155",
        )
        ax.plot([4.53, 4.53], [-0.5, 4.5], color="#CBD5E1", linewidth=1.0)
        for r in range(NUM_CLASSES):
            for c in range(NUM_CLASSES):
                val = cm[r, c]
                txt = _fmt_value(int(val) if float(val).is_integer() else float(val))
                ax.text(
                    c,
                    r,
                    txt,
                    ha="center",
                    va="center",
                    fontsize=9.5,
                    color="white" if val > 0.55 * vmax else "#0F172A",
                )
            rsum = row_totals[r]
            ax.text(
                4.72,
                r,
                f"Σ={_fmt_value(int(rsum) if float(rsum).is_integer() else float(rsum))}",
                ha="center",
                va="center",
                fontsize=9.0,
                fontweight="bold",
                color="#1E293B",
            )
        for spine in ax.spines.values():
            spine.set_color("#475569")
            spine.set_linewidth(0.8)

    cbar = fig.colorbar(
        last_im,
        ax=[axes[0], axes[1]],
        fraction=0.035,
        pad=0.045,
    )
    cbar.set_label("样本数（张）")
    return save_figure(fig, out_path)


# ---------------------------------------------------------------------------
# Experiment 1 accuracy grouped bars
# ---------------------------------------------------------------------------


def plot_exp1_accuracy(exp1: Mapping[str, Any], out_path: Any) -> Path:
    """Draw 实验一各特征轨道 accuracy 与 macro_recall 分组柱状图."""
    setup_chinese_font()
    exp1 = exp1 if isinstance(exp1, Mapping) else {}
    raw_tracks = exp1.get("tracks")
    if not isinstance(raw_tracks, list) or not raw_tracks:
        raise ValueError("exp1 数据缺少非空的 tracks 列表")
    tracks = [t for t in raw_tracks if isinstance(t, Mapping)]
    if not tracks:
        raise ValueError("exp1 数据的 tracks 中没有有效条目")

    labels: List[str] = []
    acc_raw: List[Any] = []
    rec_raw: List[Any] = []
    acc_pct: List[float] = []
    rec_pct: List[float] = []
    for idx, tr in enumerate(tracks):
        label = tr.get("label") or tr.get("track") or f"轨道 {idx + 1}"
        dim = tr.get("feat_dim")
        correct = tr.get("correct")
        total = tr.get("total")
        meta: List[str] = []
        if dim is not None and f"{_fmt_value(dim)} 维" not in str(label):
            meta.append(f"{_fmt_value(dim)} 维")
        if correct is not None and total is not None:
            meta.append(f"{_fmt_value(correct)}/{_fmt_value(total)}")
        labels.append(str(label) + (f"\n({', '.join(meta)})" if meta else ""))

        a_raw = tr.get("accuracy")
        if a_raw is None and correct is not None and total:
            try:
                a_raw = float(correct) / float(total)
            except (TypeError, ValueError, ZeroDivisionError):
                a_raw = None
        r_raw = tr.get("macro_recall")
        acc_raw.append(a_raw)
        rec_raw.append(r_raw)
        acc_pct.append(_to_percent(a_raw) or 0.0)
        rec_pct.append(_to_percent(r_raw) or 0.0)

    x = np.arange(len(tracks))
    width = 0.36
    fig, ax = plt.subplots(figsize=(13.8, 7.0))
    bars_acc = ax.bar(
        x - width / 2,
        acc_pct,
        width,
        color="#2563EB",
        label="accuracy（准确率）",
    )
    bars_rec = ax.bar(
        x + width / 2,
        rec_pct,
        width,
        color="#F59E0B",
        label="macro_recall（宏平均召回率）",
    )
    all_pct = [v for v in acc_pct + rec_pct]
    min_pct = min(all_pct) if all_pct else 0.0
    ymin = 50.0 if min_pct >= 50.0 else 0.0
    ymax = 100.0 if max(all_pct + [0.0]) <= 96.0 else math.ceil(max(all_pct) * 1.05)
    ax.set_ylim(ymin, ymax)
    ax.set_yticks(np.arange(ymin, ymax + 0.1, 10.0))
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9.0)
    ax.set_xlabel("特征轨道")
    ax.set_ylabel("指标（%）")
    ax.set_title(
        "图  实验一：各特征轨道 accuracy 与 macro_recall 对比",
        fontsize=14,
        fontweight="bold",
        pad=12,
    )
    _style_axis(ax)
    for bar, raw, pct in zip(bars_acc, acc_raw, acc_pct):
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            pct + (ymax - ymin) * 0.012,
            _fmt_value(raw),
            ha="center",
            va="bottom",
            fontsize=8.6,
            color="#1D4ED8",
        )
    for bar, raw, pct in zip(bars_rec, rec_raw, rec_pct):
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            pct + (ymax - ymin) * 0.012,
            _fmt_value(raw),
            ha="center",
            va="bottom",
            fontsize=8.6,
            color="#B45309",
    )
    ax.legend(frameon=False, loc="upper left")
    fig.text(
        0.985,
        0.018,
        f"数值标注为原始 JSON 值；纵轴显示范围 {_fmt_value(ymin)}%–{_fmt_value(ymax)}%",
        ha="right",
        va="center",
        fontsize=8.0,
        color="#475569",
    )
    fig.subplots_adjust(left=0.075, right=0.985, top=0.885, bottom=0.17)
    return save_figure(fig, out_path)
