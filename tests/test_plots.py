"""Unit tests for rose_detect.plots (run with: python tests/test_plots.py)."""
from __future__ import annotations

import sys

# Ensure importing the package under test never writes __pycache__ outside the
# allowed deliverable files.
sys.dont_write_bytecode = True

import math
import tempfile
import unittest
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt
from matplotlib import font_manager
from PIL import Image

from rose_detect import plots
from rose_detect.plots import (
    plot_ae_flow,
    plot_balltree_state,
    plot_confusion_pair,
    plot_exp1_accuracy,
    plot_exp2_bench,
    plot_heap_state,
    plot_single_prediction,
    plot_system_flow,
    save_figure,
    setup_chinese_font,
)


# ---------------------------------------------------------------------------
# Synthetic fixtures matching the C11 engine JSON contracts
# ---------------------------------------------------------------------------

SNAP_BEFORE = {
    "dim": 4,
    "leaf_size": 4,
    "leaf_size_used": 4,
    "n_samples": 3,
    "nodes": [
        {
            "node_id": 0,
            "left_child": 1,
            "right_child": 2,
            "start_idx": 0,
            "count": 3,
            "radius_min": 0.1,
            "radius_max": 2.5,
            "depth": 0,
            "is_leaf": 0,
            "center_first4": [0.0, 0.0, 0.0, 0.0],
            "members": [1001, 1002, 1003],
        },
        {
            "node_id": 1,
            "left_child": -1,
            "right_child": -1,
            "start_idx": 0,
            "count": 2,
            "radius_min": 0.2,
            "radius_max": 1.1,
            "depth": 1,
            "is_leaf": 1,
            "center_first4": [1.0, 0.0, 0.0, 0.0],
            "members": [1001, 1002],
        },
        {
            "node_id": 2,
            "left_child": -1,
            "right_child": -1,
            "start_idx": 2,
            "count": 1,
            "radius_min": 0.3,
            "radius_max": 0.8,
            "depth": 1,
            "is_leaf": 1,
            "center_first4": [-1.0, 0.0, 0.0, 0.0],
            "members": [1003],
        },
    ],
    "invariants_ok": True,
}

SNAP_AFTER = {
    "dim": 4,
    "leaf_size": 4,
    "leaf_size_used": 4,
    "n_samples": 4,
    "nodes": [
        {
            "node_id": 0,
            "left_child": 1,
            "right_child": 2,
            "start_idx": 0,
            "count": 4,
            "radius_min": 0.05,
            "radius_max": 2.9,
            "depth": 0,
            "is_leaf": 0,
            "center_first4": [0.0, 0.0, 0.0, 0.0],
            "members": [1001, 1002, 1003, 1004],
        },
        {
            "node_id": 1,
            "left_child": -1,
            "right_child": -1,
            "start_idx": 0,
            "count": 2,
            "radius_min": 0.2,
            "radius_max": 1.1,
            "depth": 1,
            "is_leaf": 1,
            "center_first4": [1.0, 0.0, 0.0, 0.0],
            "members": [1001, 1002],
        },
        {
            "node_id": 2,
            "left_child": 3,
            "right_child": 4,
            "start_idx": 2,
            "count": 2,
            "radius_min": 0.25,
            "radius_max": 1.4,
            "depth": 1,
            "is_leaf": 0,
            "center_first4": [-1.0, 0.0, 0.0, 0.0],
            "members": [1003, 1004],
        },
        {
            "node_id": 3,
            "left_child": -1,
            "right_child": -1,
            "start_idx": 2,
            "count": 1,
            "radius_min": 0.4,
            "radius_max": 0.6,
            "depth": 2,
            "is_leaf": 1,
            "center_first4": [-1.5, 0.0, 0.0, 0.0],
            "members": [1003],
        },
        {
            "node_id": 4,
            "left_child": -1,
            "right_child": -1,
            "start_idx": 3,
            "count": 1,
            "radius_min": 0.3,
            "radius_max": 0.7,
            "depth": 2,
            "is_leaf": 1,
            "center_first4": [-0.5, 0.0, 0.0, 0.0],
            "members": [1004],
        },
    ],
    "invariants_ok": True,
}


def make_ae_data():
    points = [
        {
            "name": "A",
            "sample_id": 1001,
            "vec": [4.0, 0.0],
            "label": 0,
            "label_en": "Black Spot",
            "label_zh": "黑斑病",
            "dist": 4.0,
        },
        {
            "name": "B",
            "sample_id": 1002,
            "vec": [0.0, 2.0],
            "label": 1,
            "label_en": "Downy Mildew",
            "label_zh": "霜霉病",
            "dist": 2.0,
        },
        {
            "name": "C",
            "sample_id": 1003,
            "vec": [0.0, 1.5],
            "label": 1,
            "label_en": "Downy Mildew",
            "label_zh": "霜霉病",
            "dist": 1.5,
        },
        {
            "name": "D",
            "sample_id": 1004,
            "vec": [1.0, 0.0],
            "label": 3,
            "label_en": "Healthy Leaf",
            "label_zh": "健康叶",
            "dist": 1.0,
        },
        {
            "name": "E",
            "sample_id": 1005,
            "vec": [0.0, 2.0],
            "label": 4,
            "label_en": "Insect Hole",
            "label_zh": "虫孔",
            "dist": 2.0,
        },
    ]

    def item(idx):
        p = points[idx]
        return {
            "sample_id": p["sample_id"],
            "name": p["name"],
            "label": p["label"],
            "label_en": p["label_en"],
            "label_zh": p["label_zh"],
            "dist": p["dist"],
        }

    heap3 = [item(0), item(1), item(2)]
    heap4 = [item(1), item(3), item(2)]
    heap5 = [item(1), item(3), item(2)]
    return {
        "command": "test-ae",
        "ok": True,
        "e_dist": 2.0,
        "query": [0.0, 0.0],
        "points": points,
        "k3": {
            "rounds": [
                {
                    "round": 1,
                    "sample": "A",
                    "sample_id": 1001,
                    "dist": 4.0,
                    "action": "insert",
                    "reason": "堆未满，尾插",
                    "heap_array_before": [],
                    "heap_array_after": [item(0)],
                },
                {
                    "round": 2,
                    "sample": "B",
                    "sample_id": 1002,
                    "dist": 2.0,
                    "action": "insert",
                    "reason": "堆未满，尾插",
                    "heap_array_before": [item(0)],
                    "heap_array_after": [item(0), item(1)],
                },
                {
                    "round": 3,
                    "sample": "C",
                    "sample_id": 1003,
                    "dist": 1.5,
                    "action": "insert",
                    "reason": "堆未满，尾插",
                    "heap_array_before": [item(0), item(1)],
                    "heap_array_after": heap3,
                },
                {
                    "round": 4,
                    "sample": "D",
                    "sample_id": 1004,
                    "dist": 1.0,
                    "action": "replace",
                    "reason": "D(1.0) 替换堆顶 A(4.0)，与更差孩子 B(2.0) 下沉交换",
                    "heap_array_before": heap3,
                    "heap_array_after": heap4,
                },
                {
                    "round": 5,
                    "sample": "E",
                    "sample_id": 1005,
                    "dist": 2.0,
                    "action": "reject",
                    "reason": "等距且编号更大（1005 > 1002），拒绝",
                    "heap_array_before": heap4,
                    "heap_array_after": heap5,
                },
            ],
            "sorted_neighbors": [item(3), item(2), item(1)],
            "votes": [0, 2, 0, 1, 0],
            "dist_sum": [0.0, 3.5, 0.0, 1.0, 0.0],
            "pred_label": 1,
            "pred_en": "Downy Mildew",
            "pred_zh": "霜霉病",
            "tie_break_level": 1,
        },
        "k1": {
            "rounds": [],
            "sorted_neighbors": [item(3)],
            "votes": [0, 0, 0, 1, 0],
            "dist_sum": [0.0, 0.0, 0.0, 1.0, 0.0],
            "pred_label": 3,
            "pred_en": "Healthy Leaf",
            "pred_zh": "健康叶",
            "tie_break_level": 0,
        },
        "variants": {
            "e_dist_1.5": {
                "pred_label": 1,
                "pred_en": "Downy Mildew",
                "pred_zh": "霜霉病",
                "tie_break_level": 1,
            },
            "e_dist_2.0": {
                "pred_label": 1,
                "pred_en": "Downy Mildew",
                "pred_zh": "霜霉病",
                "tie_break_level": 1,
            },
        },
        "trace": [{"step": "01", "message": "输入查询样本 [0.0, 0.0]"}],
    }


PRED_ONE = {
    "pred_label": 0,
    "pred_en": "Black Spot",
    "pred_zh": "黑斑病",
    "scores": [2.9, 0.8, 0.4, 0.2, 0.05],
    "votes": [2, 1, 1, 1, 0],
    "dist_sum": [0.33, 0.38, 0.55, 0.74, 0.0],
    "k_requested": 5,
    "k_used": 5,
    "beta": 0.5,
    "mode": "balltree",
    "feat_dim": 256,
    "tie_break_level": 1,
    "neighbors": [
        {
            "rank": 1,
            "sample_id": 1001,
            "label": 0,
            "label_en": "Black Spot",
            "label_zh": "黑斑病",
            "dist": 0.12,
        },
        {
            "rank": 2,
            "sample_id": 1006,
            "label": 0,
            "label_en": "Black Spot",
            "label_zh": "黑斑病",
            "dist": 0.21,
        },
        {
            "rank": 3,
            "sample_id": 1002,
            "label": 1,
            "label_en": "Downy Mildew",
            "label_zh": "霜霉病",
            "dist": 0.38,
        },
        {
            "rank": 4,
            "sample_id": 1003,
            "label": 2,
            "label_en": "Dry Leaf",
            "label_zh": "干叶",
            "dist": 0.55,
        },
        {
            "rank": 5,
            "sample_id": 1004,
            "label": 3,
            "label_en": "Healthy Leaf",
            "label_zh": "健康叶",
            "dist": 0.74,
        },
    ],
    "ops": {
        "dist_calcs": 1234,
        "comparisons": 5678,
        "swaps_or_moves": 12,
        "nodes_visited": 20,
        "nodes_pruned": 8,
        "points_pruned_annular": 3,
        "extra_bytes": 4096,
    },
}


BENCH = {
    "command": "bench",
    "ok": True,
    "k": 5,
    "beta": 0.5,
    "leaf_size": 16,
    "trials": 3,
    "preprocess_ms": 12.3,
    "index_build_ms": 4.5,
    "equivalence_gate": {
        "passed": True,
        "samples_checked": 491,
        "differences": 0,
        "max_distance_diff": 0.0,
    },
    "main_experiment": {
        "linear": {
            "trials_ms": [9.8, 10.1, 9.9],
            "median_ms": 9.9,
            "total_dist_calcs": 2500000,
            "avg_dist_calcs": 8600.0,
            "comparisons": 2100000,
            "nodes_visited": 0,
            "nodes_pruned": 0,
            "prune_rate": 0.0,
        },
        "balltree": {
            "trials_ms": [1.4, 1.5, 1.45],
            "median_ms": 1.45,
            "total_dist_calcs": 350000,
            "avg_dist_calcs": 1204.0,
            "comparisons": 180000,
            "nodes_visited": 3400,
            "nodes_pruned": 1200,
            "prune_rate": 0.86,
        },
    },
    "aux_a_lookup": {
        "seq_scan": {
            "trials_ms": [0.8, 0.82, 0.81],
            "median_ms": 0.81,
            "comparisons": 200000,
            "hits": 500,
        },
        "hash": {
            "trials_ms": [0.08, 0.09, 0.085],
            "median_ms": 0.085,
            "comparisons": 520,
            "hits": 500,
        },
    },
    "aux_b_topk": {
        "fullsort": {
            "median_ms": 0.91,
            "trials_ms": [0.9, 0.92, 0.91],
            "comparisons": 41000,
        },
        "heap": {
            "median_ms": 0.42,
            "trials_ms": [0.41, 0.43, 0.42],
            "comparisons": 19000,
        },
    },
    "scaling": [
        {
            "n_train": 500,
            "linear_median_ms": 1.1,
            "balltree_median_ms": 0.4,
            "linear_dist_calcs": 500,
            "balltree_dist_calcs": 140,
            "linear_avg_dist_calcs": 500.0,
            "balltree_avg_dist_calcs": 140.0,
            "linear_comparisons": 450,
            "balltree_comparisons": 200,
        },
        {
            "n_train": 1500,
            "linear_median_ms": 2.9,
            "balltree_median_ms": 0.65,
            "linear_dist_calcs": 1500,
            "balltree_dist_calcs": 230,
            "linear_avg_dist_calcs": 1500.0,
            "balltree_avg_dist_calcs": 230.0,
            "linear_comparisons": 1350,
            "balltree_comparisons": 390,
        },
        {
            "n_train": 4000,
            "linear_median_ms": 7.4,
            "balltree_median_ms": 0.95,
            "linear_dist_calcs": 4000,
            "balltree_dist_calcs": 420,
            "linear_avg_dist_calcs": 4000.0,
            "balltree_avg_dist_calcs": 420.0,
            "linear_comparisons": 3600,
            "balltree_comparisons": 710,
        },
        {
            "n_train": 8600,
            "linear_median_ms": 9.9,
            "balltree_median_ms": 1.45,
            "linear_dist_calcs": 8600,
            "balltree_dist_calcs": 1204,
            "linear_avg_dist_calcs": 8600.0,
            "balltree_avg_dist_calcs": 1204.0,
            "linear_comparisons": 7740,
            "balltree_comparisons": 1500,
        },
    ],
    "memory_bytes": {
        "shared_base_bytes": 96500000,
        "index_meta_bytes": 4200000,
        "index_total_extra_bytes": 6100000,
        "query_stack_heap_bytes": 8192,
    },
}


CM_TRAD = [
    [50, 3, 2, 3, 2],
    [4, 42, 3, 3, 3],
    [5, 6, 110, 15, 9],
    [4, 5, 12, 105, 9],
    [2, 2, 4, 8, 80],
]
CM_FROZEN = [
    [55, 2, 1, 1, 1],
    [3, 46, 2, 2, 2],
    [3, 4, 125, 8, 5],
    [2, 3, 7, 118, 5],
    [1, 2, 3, 5, 85],
]
CM_DEEP = [
    [58, 1, 0, 1, 0],
    [1, 52, 1, 1, 0],
    [1, 1, 140, 2, 1],
    [1, 1, 2, 130, 1],
    [0, 1, 1, 2, 92],
]


def _track(track, label, dim, cm, correct):
    total = sum(sum(row) for row in cm)
    return {
        "track": track,
        "label": label,
        "feat_dim": dim,
        "total": total,
        "correct": correct,
        "accuracy": round(correct / total, 6) if total else 0.0,
        "macro_recall": round(correct / total - 0.02, 6) if total else 0.0,
        "per_class_recall": [
            (cm[i][i] / sum(cm[i])) if sum(cm[i]) else 0.0 for i in range(5)
        ],
        "confusion_matrix": cm,
    }


EXP1 = {
    "tracks": [
        _track("traditional", "传统特征（64 维）", 64, CM_TRAD, 387),
        _track(
            "deep_frozen",
            "冻结预训练 ConvNeXt-Tiny（768 维）",
            768,
            CM_FROZEN,
            429,
        ),
        _track(
            "deep_trained",
            "数据集微调深度度量特征（256 维）",
            256,
            CM_DEEP,
            472,
        ),
    ],
    "baseline_track": "traditional",
    "main_track": "deep_trained",
    "flip_table": [
        {
            "sample_id": 1001,
            "traditional_pred": 0,
            "traditional_pred_zh": "黑斑病",
            "deep_pred": 1,
            "deep_pred_zh": "霜霉病",
            "flip": "traditional_wrong_deep_right",
        }
    ],
}


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------


class PlotTests(unittest.TestCase):
    def tearDown(self):
        plt.close("all")

    def assert_png(self, path):
        p = Path(path)
        self.assertTrue(p.is_file(), f"PNG not created: {p}")
        size = p.stat().st_size
        self.assertGreater(size, 10 * 1024, f"PNG too small ({size} bytes): {p}")
        with Image.open(p) as im:
            self.assertEqual(im.format, "PNG")
            im.load()
            self.assertIn(im.mode, ("RGB", "RGBA"))
            dpi = im.info.get("dpi")
            self.assertIsNotNone(dpi, f"PNG has no DPI metadata: {p}")
            self.assertAlmostEqual(float(dpi[0]), 300.0, delta=1.0)
            self.assertAlmostEqual(float(dpi[1]), 300.0, delta=1.0)
            print(
                f"  [PNG OK] {p.name}: {size} bytes, {im.size[0]}x{im.size[1]} px, "
                f"dpi=({dpi[0]:.4f}, {dpi[1]:.4f})"
            )
        self.assertGreater(len(p.read_bytes()), 10 * 1024)

    def render_and_check(self, func, *args, **kwargs):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            out = func(*args, **kwargs)
        messages = [str(w.message) for w in caught]
        glyph_warnings = [
            m
            for m in messages
            if "Glyph" in m or "missing from font" in m
        ]
        self.assertEqual(
            glyph_warnings,
            [],
            f"Missing glyph warnings from {func.__name__}: {glyph_warnings}",
        )
        self.assertIsInstance(out, Path)
        self.assert_png(out)
        if messages:
            print(f"  [warnings] {func.__name__}: {messages}")
        return out

    def make_test_image(self, directory: Path) -> Path:
        img = Image.new("RGB", (224, 224), (46, 125, 50))
        pixels = img.load()
        for y in range(224):
            for x in range(224):
                pixels[x, y] = (
                    (40 + x // 4) % 256,
                    (100 + y // 3) % 256,
                    (50 + (x + y) // 8) % 256,
                )
        path = directory / "rose_leaf_test.png"
        img.save(path, format="PNG")
        return path

    # -- font -------------------------------------------------------------

    def test_01_setup_chinese_font(self):
        font = setup_chinese_font()
        print(f"  [font] selected = {font}")
        self.assertIn(font, plots.FONT_CANDIDATES)
        self.assertNotEqual(font, "DejaVu Sans")
        self.assertEqual(plt.rcParams["font.family"], ["sans-serif"])
        self.assertEqual(plt.rcParams["axes.unicode_minus"], False)
        self.assertEqual(plt.rcParams["figure.dpi"], 300)
        self.assertEqual(plt.rcParams["savefig.dpi"], 300)
        self.assertEqual(plt.rcParams["font.sans-serif"][0], font)
        font_path = font_manager.findfont(font, fallback_to_default=False)
        self.assertTrue(Path(font_path).is_file(), f"Font file missing: {font_path}")
        print(f"  [font] resolved file = {font_path}")

    def test_02_setup_chinese_font_raises_when_no_candidate(self):
        original = font_manager.fontManager.ttflist
        try:
            font_manager.fontManager.ttflist = []
            with self.assertRaises(RuntimeError):
                setup_chinese_font()
        finally:
            font_manager.fontManager.ttflist = original
        print("  [font] RuntimeError raised when no candidate font is available")

    # -- save_figure -----------------------------------------------------

    def test_03_save_figure_creates_parent_and_returns_path(self):
        setup_chinese_font()
        with tempfile.TemporaryDirectory() as td:
            fig, ax = plt.subplots(figsize=(3.2, 2.2))
            ax.plot([0, 1, 2], [0, 2, 1])
            ax.set_title("中文字体测试：黑斑病 / 霜霉病 / 干叶 / 健康叶 / 虫孔")
            ax.set_xlabel("样本序号")
            ax.set_ylabel("得分")
            out = save_figure(fig, Path(td) / "nested" / "save_test.png")
            self.assertIsInstance(out, Path)
            self.assertEqual(out, Path(td) / "nested" / "save_test.png")
            self.assert_png(out)

    # -- all eight figures ----------------------------------------------

    def test_04_plot_system_flow(self):
        with tempfile.TemporaryDirectory() as td:
            out = self.render_and_check(
                plot_system_flow, Path(td) / "fig1_system_flow.png"
            )
            self.assertEqual(out.name, "fig1_system_flow.png")

    def test_05_plot_system_flow_with_data_override(self):
        with tempfile.TemporaryDirectory() as td:
            out = self.render_and_check(
                plot_system_flow,
                Path(td) / "fig1_system_flow_data.png",
                data={"original_total": 2458},
            )
            self.assertTrue(out.is_file())

    def test_06_plot_balltree_state(self):
        with tempfile.TemporaryDirectory() as td:
            out = self.render_and_check(
                plot_balltree_state,
                SNAP_BEFORE,
                SNAP_AFTER,
                Path(td) / "figS1_balltree_state.png",
            )
            self.assertEqual(out.name, "figS1_balltree_state.png")

    def test_07_plot_heap_state(self):
        with tempfile.TemporaryDirectory() as td:
            out = self.render_and_check(
                plot_heap_state, make_ae_data(), Path(td) / "figS2_heap_state.png"
            )
            self.assertEqual(out.name, "figS2_heap_state.png")

    def test_08_plot_ae_flow(self):
        with tempfile.TemporaryDirectory() as td:
            out = self.render_and_check(
                plot_ae_flow, make_ae_data(), Path(td) / "figA1_ae_flow.png"
            )
            self.assertEqual(out.name, "figA1_ae_flow.png")

    def test_09_plot_exp2_bench(self):
        with tempfile.TemporaryDirectory() as td:
            out = self.render_and_check(
                plot_exp2_bench, BENCH, Path(td) / "fig2_exp2_bench.png"
            )
            self.assertEqual(out.name, "fig2_exp2_bench.png")

    def test_10_plot_single_prediction(self):
        with tempfile.TemporaryDirectory() as td:
            image_path = self.make_test_image(Path(td))
            out = self.render_and_check(
                plot_single_prediction,
                PRED_ONE,
                image_path,
                Path(td) / "fig3_single_prediction.png",
            )
            self.assertEqual(out.name, "fig3_single_prediction.png")

    def test_11_plot_confusion_pair(self):
        with tempfile.TemporaryDirectory() as td:
            out = self.render_and_check(
                plot_confusion_pair,
                CM_TRAD,
                CM_DEEP,
                Path(td) / "fig_confusion_pair.png",
            )
            self.assertEqual(out.name, "fig_confusion_pair.png")

    def test_12_plot_exp1_accuracy(self):
        with tempfile.TemporaryDirectory() as td:
            out = self.render_and_check(
                plot_exp1_accuracy, EXP1, Path(td) / "fig_exp1_accuracy.png"
            )
            self.assertEqual(out.name, "fig_exp1_accuracy.png")

    # -- robustness / error surfacing ----------------------------------

    def test_13_optional_fields_and_missing_placeholders(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            image_path = self.make_test_image(td_path)
            self.render_and_check(plot_ae_flow, {}, td_path / "ae_empty.png")
            self.render_and_check(
                plot_single_prediction,
                {"pred_label": 3},
                image_path,
                td_path / "pred_minimal.png",
            )
            self.render_and_check(
                plot_single_prediction,
                {"pred_label": 3, "pred_zh": "健康叶", "neighbors": [], "scores": [], "votes": []},
                image_path,
                td_path / "pred_no_evidence.png",
            )
            ae = make_ae_data()
            ae["k3"]["rounds"] = [
                r for r in ae["k3"]["rounds"] if r.get("action") != "reject"
            ]
            self.render_and_check(
                plot_heap_state, ae, td_path / "heap_no_reject.png"
            )

    def test_14_confusion_pair_rejects_bad_shape(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                plot_confusion_pair(
                    [[1, 2], [3, 4]],
                    CM_DEEP,
                    Path(td) / "bad.png",
                )
            self.assertFalse((Path(td) / "bad.png").exists())

    def test_15_exp1_empty_tracks_raises(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                plot_exp1_accuracy({}, Path(td) / "empty.png")


if __name__ == "__main__":
    unittest.main(verbosity=2)
