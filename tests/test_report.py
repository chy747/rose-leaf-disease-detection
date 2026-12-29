"""Tests for the offline single-file HTML dashboard report.

Run with:
    python tests/test_report.py
"""
from __future__ import annotations

import sys

# Ensure importing the package under test never writes __pycache__ outside the
# allowed deliverable files.
sys.dont_write_bytecode = True

import hashlib
import html
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from rose_detect.report import (  # noqa: E402
    MISSING_TEXT,
    REPORT_TITLE,
    SECTION_ORDER,
    build_dashboard,
    collect_report_data,
    render_dashboard_html,
)

EXTERNAL_ATTR_RE = re.compile(r'(?:src|href)\s*=\s*["\']https?://', re.IGNORECASE)
EXPECTED_SECTIONS = [
    "overview",
    "data-governance",
    "encoder-features",
    "val-selection",
    "exp1-features",
    "exp2-bench",
    "predict-batch",
    "c11-evidence",
    "acceptance-optimization",
    "file-index",
]
EXPECTED_FIGURE_IDS = [
    "fig-fig_exp1_accuracy",
    "fig-fig_confusion_pair",
    "fig-fig2_exp2_bench",
    "fig-fig3_single_prediction",
    "fig-fig1_system_flow",
    "fig-figS1_balltree_state",
    "fig-figS2_heap_state",
    "fig-figA1_ae_flow",
]
EMBEDDED_DOCS = (
    "docs/OPTIMIZATION_REPORT.md",
    "docs/CRITIC_REPORT.md",
    "docs/CRITIC_REPORT_OPTIMIZATION.md",
    "docs/DELIVERY_RECORD.md",
)


def _synthetic_accounting() -> Dict[str, Any]:
    names = [
        (0, "黑斑病", "Black Spot", 335, 0, 234, 34, 67, 936, 1271),
        (1, "霜霉病", "Downy Mildew", 316, 0, 221, 32, 63, 884, 1200),
        (2, "干叶", "Dry Leaf", 712, 0, 499, 71, 142, 1996, 2708),
        (3, "健康叶", "Healthy Leaf", 668, 0, 467, 67, 134, 1868, 2536),
        (4, "虫孔", "Insect Hole", 427, 5, 296, 42, 84, 1184, 1606),
    ]
    per_class = [
        {
            "label_id": n[0],
            "label_zh": n[1],
            "label_en": n[2],
            "received": n[3],
            "excluded": n[4],
            "train_orig": n[5],
            "val": n[6],
            "test": n[7],
            "train_aug": n[8],
            "total_with_aug": n[9],
            "conservation_ok": True,
        }
        for n in names
    ]
    return {
        "schema": "rose_detect.data_governance.accounting.v1",
        "seed": 42,
        "ratios": [0.7, 0.1, 0.2],
        "aug_factor": 5,
        "per_class": per_class,
        "totals": {
            "received": 2458,
            "excluded": 5,
            "train_orig": 1717,
            "val": 246,
            "test": 490,
            "train_aug": 6868,
            "manifest_rows": 9321,
        },
        "unmapped_excluded": 0,
        "exclusion_reasons": {
            "P1_UNMAPPED_LABEL": 0,
            "P2_CORRUPT_IMAGE": 0,
            "P3_SHA256_LABEL_CONFLICT": 0,
            "P4_SHA256_EXACT_DUP": 0,
            "P5_HOMOLOGY_LABEL_CONFLICT": 5,
        },
        "conservation_asserted": True,
        "val_aug_count": 0,
        "test_aug_count": 0,
        "aug_parents_all_train_orig": True,
        "homology_groups_total": 2441,
        "homology_groups_multi": 12,
        "homology_criteria": {
            "hash": "pHash64",
            "hamming_threshold": 4,
            "pixel_mae_threshold": 12.0,
            "pixel_thumb_size": 32,
        },
    }


def _synthetic_exp1() -> Dict[str, Any]:
    def track(name: str, label: str, dim: int, aug: int, correct: int, acc: float, macro: float):
        return {
            "track": name,
            "label": label,
            "feat_dim": dim,
            "include_aug": aug,
            "bank_path": f"artifacts/features/{name}/bank.bin",
            "total": 490,
            "correct": correct,
            "accuracy": acc,
            "macro_recall": macro,
            "per_class_recall": [0.9, 1.0, 1.0, 1.0, 0.8],
            "row_totals": [67, 63, 142, 134, 84],
            "confusion_matrix": [
                [60, 1, 0, 4, 2],
                [0, 63, 0, 0, 0],
                [0, 0, 142, 0, 0],
                [0, 0, 0, 134, 0],
                [0, 0, 0, 3, 81],
            ],
            "predict_summary": {
                "ops_totals": {
                    "dist_calcs": 102487 if aug == 0 else 344647,
                    "comparisons": 190887,
                    "swaps_or_moves": 2429,
                    "nodes_visited": 36550,
                    "nodes_pruned": 8624,
                    "points_pruned_annular": 32319,
                }
            },
        }

    return {
        "experiment": "exp1-features",
        "k": 1,
        "beta": 0.0,
        "baseline_track": "traditional",
        "main_track": "deep_trained",
        "tracks": [
            track("traditional", "传统特征（64 维）", 64, 1, 450, 0.9183673469387755, 0.9102594005158646),
            track("deep_frozen", "冻结预训练 ConvNeXt-Tiny（768 维，未微调基线）", 768, 1, 481, 0.9816326530612245, 0.9785358919687278),
            track("deep_trained", "数据集微调深度度量特征（256 维，仅训练集 5× 增强）", 256, 1, 489, 0.9979591836734694, 0.9976190476190476),
            track("deep_trained_orig_only", "深度度量特征（256 维，仅原图检索库，无 5× 增强）", 256, 0, 489, 0.9979591836734694, 0.9976190476190476),
        ],
        "flip_counts": {
            "trad_wrong_deep_right": 40,
            "trad_right_deep_wrong": 1,
            "both_right": 449,
            "both_wrong": 0,
        },
    }


def _synthetic_bench() -> Dict[str, Any]:
    linear = {
        "trials_ms": [542.6247000023723, 591.1429999992251, 908.8506000041962],
        "median_ms": 591.1429999992251,
        "mean_ms": 680.8727666685978,
        "total_dist_calcs": 4206650,
        "avg_dist_calcs": 8585,
        "comparisons": 4331600,
        "swaps_or_moves": 8305,
        "nodes_visited": 0,
        "nodes_pruned": 0,
        "points_pruned_annular": 0,
        "prune_rate": 0.0,
        "avg_ms_per_query": 1.2064142857127043,
    }
    balltree = {
        "trials_ms": [92.35830000042915, 92.14919999986887, 94.42170000076294],
        "median_ms": 92.35830000042915,
        "mean_ms": 92.97640000035365,
        "total_dist_calcs": 344647,
        "avg_dist_calcs": 703.361224489796,
        "comparisons": 346751,
        "swaps_or_moves": 2939,
        "nodes_visited": 122846,
        "nodes_pruned": 28533,
        "points_pruned_annular": 114293,
        "prune_rate": 0.23226641486088273,
        "avg_ms_per_query": 0.18848632653148806,
    }
    return {
        "command": "bench",
        "ok": True,
        "status": 0,
        "k": 1,
        "beta": 0,
        "feat_dim": 256,
        "leaf_size": 16,
        "trials": 3,
        "n_train": 8585,
        "n_test_queries": 490,
        "preprocess_ms": 0.1340000033378601,
        "index_build_ms": 111.31350000202656,
        "index_build_ms_balltree": 111.31350000202656,
        "index_build_ms_linear": 0,
        "equivalence_gate": {
            "passed": True,
            "samples_checked": 490,
            "differences": 0,
            "max_distance_diff": 0.0,
            "modes": ["linear", "balltree", "fullsort"],
        },
        "main_experiment": {"linear": linear, "balltree": balltree},
        "aux_a_lookup": {
            "samples": 9321,
            "trials": 3,
            "seq_scan": {
                "trials_ms": [26.534699998795986, 26.17009999603033, 25.86550000309944],
                "median_ms": 26.17009999603033,
                "comparisons": 43445181,
                "avg_comparisons": 4661,
                "hits": 9321,
                "mismatches": 0,
            },
            "hash": {
                "trials_ms": [0.31210000067949295, 0.1995999962091446, 0.09529999643564224],
                "median_ms": 0.1995999962091446,
                "comparisons": 10685,
                "avg_comparisons": 1.1463362300182385,
                "hits": 9321,
                "mismatches": 0,
                "bucket_count": 32768,
                "load_factor": 0.284454345703125,
                "collision_count": 1243,
                "max_chain_len": 4,
            },
        },
        "aux_b_topk": {
            "fullsort": {
                "trials_ms": [1551.4703000038862, 1534.759600006044, 1485.460700005293],
                "median_ms": 1534.759600006044,
                "comparisons": 46900592,
                "swaps_or_moves": 114350810,
            },
            "heap": {
                "trials_ms": [542.6247000023723, 591.1429999992251, 908.8506000041962],
                "median_ms": 591.1429999992251,
                "comparisons": 4331600,
                "swaps_or_moves": 8305,
            },
        },
        "scaling": [
            {
                "n_train": 500,
                "trials": 3,
                "leaf_size": 16,
                "index_build_ms": 5.613699994981289,
                "linear_median_ms": 51.845499999821186,
                "linear_avg_dist_calcs": 500,
                "linear_comparisons": 244510,
                "balltree_median_ms": 15.850699998438358,
                "balltree_avg_dist_calcs": 122.88571428571429,
                "balltree_comparisons": 40424,
                "balltree_nodes_visited": 19300,
                "balltree_nodes_pruned": 4076,
                "balltree_prune_rate": 0.2111917098445596,
            },
            {
                "n_train": 8585,
                "trials": 3,
                "leaf_size": 16,
                "index_build_ms": 166.85999999940395,
                "linear_median_ms": 903.2104000002146,
                "linear_avg_dist_calcs": 8585,
                "linear_comparisons": 4206160,
                "balltree_median_ms": 91.58720000088215,
                "balltree_avg_dist_calcs": 703.361224489796,
                "balltree_comparisons": 221311,
                "balltree_nodes_visited": 122846,
                "balltree_nodes_pruned": 28533,
                "balltree_prune_rate": 0.23226641486088273,
            },
        ],
        "memory_bytes": {
            "shared_base_bytes": 9600694,
            "scaled_train_bytes": 8791040,
            "balltree_meta_bytes": 4571216,
            "balltree_reordered_feats_bytes": 16777216,
            "balltree_total_extra_bytes": 21348432,
            "hash_extra_bytes": 411280,
            "seq_extra_bytes": 196664,
            "index_meta_bytes": 13970200,
            "index_total_extra_bytes": 30747416,
            "query_stack_heap_bytes": 1072,
            "note": "index_total_extra_bytes - index_meta_bytes == reordered_feats_bytes; shared_base_bytes = feature bank bytes (excl. scaled train copy)",
        },
    }


def _synthetic_bench_after() -> Dict[str, Any]:
    """After-optimization bench: same counters, faster medians (distance unroll)."""
    bench = json.loads(json.dumps(_synthetic_bench()))
    bench["preprocess_ms"] = 0.1143999993801117
    bench["index_build_ms"] = 97.4552999958396
    bench["index_build_ms_balltree"] = 97.4552999958396
    linear = bench["main_experiment"]["linear"]
    linear["trials_ms"] = [
        425.13920000195503,
        425.20769999921322,
        424.89099999517202,
    ]
    linear["median_ms"] = 425.13920000195503
    linear["mean_ms"] = 425.07929999878007
    linear["avg_ms_per_query"] = 0.8676310204121531
    balltree = bench["main_experiment"]["balltree"]
    balltree["trials_ms"] = [
        48.607500001788139,
        47.277499996125698,
        47.227700002491474,
    ]
    balltree["median_ms"] = 47.2774999961257
    balltree["mean_ms"] = 47.704233333468437
    balltree["avg_ms_per_query"] = 0.096484693869644284
    return bench


def _synthetic_channels_last_probe() -> Dict[str, Any]:
    return {
        "experiment": "channels_last_probe",
        "input_shape": [64, 3, 224, 224],
        "output_shape": [64, 256],
        "output_max_abs_diff_channels_last_vs_contiguous": 2.9802322387695312e-08,
        "batch_64": {
            "contiguous": {
                "memory_format": "torch.contiguous_format",
                "batch_size": 64,
                "median_ms": 99.06454999872949,
            },
            "channels_last": {
                "memory_format": "torch.channels_last",
                "batch_size": 64,
                "median_ms": 101.39365000213729,
            },
            "speedup_contiguous_over_channels_last": 0.9770291334481133,
        },
        "batch_1": {
            "contiguous": {
                "memory_format": "torch.contiguous_format",
                "batch_size": 1,
                "median_ms": 4.471500000363449,
            },
            "channels_last": {
                "memory_format": "torch.channels_last",
                "batch_size": 1,
                "median_ms": 4.398850000143284,
            },
            "speedup_contiguous_over_channels_last": 1.0165156802841193,
        },
        "conclusions": {
            "channels_last_faster_on_both_batch_sizes": False,
            "decision": "keep default contiguous format (channels_last shows no consistent gain)",
        },
    }


def _synthetic_dist_status() -> Dict[str, Any]:
    return {
        "schema": "rose_detect.dist_status.v1",
        "windows": {
            "dist_dir": "dist/rose-detect-dist-win",
            "engine_path": "dist/rose-detect-dist-win/engine/rose_engine.exe",
            "engine_sha256": "1" * 64,
            "runtime_python": "dist/rose-detect-dist-win/.venv/Scripts/python.exe",
            "self_check_passed": True,
        },
        "wsl": {
            "dist_dir": "dist/rose-detect-dist-linux",
            "engine_path": "dist/rose-detect-dist-linux/engine/rose_engine",
            "engine_sha256": "2" * 64,
            "runtime_python": "dist/rose-detect-dist-linux/.venv/bin/python",
            "self_check_passed": True,
        },
        "self_check": {"passed": True, "checks": 11, "failed": 0},
        "train_test": {
            "train_rows": 8585,
            "test_total": 490,
            "test_correct": 489,
            "test_accuracy": 0.9979591836734694,
        },
        "isolation": {
            "passed": True,
            "rose_detect_from_dist": True,
            "rose_engine_from_dist": True,
        },
    }


def _synthetic_predict_batch() -> Dict[str, Any]:
    return {
        "command": "predict-batch",
        "ok": True,
        "status": 0,
        "split": "TEST",
        "k": 1,
        "beta": 0,
        "mode": "balltree",
        "total": 490,
        "correct": 489,
        "accuracy": 0.9979591836734694,
        "confusion_matrix": [
            [67, 0, 0, 0, 0],
            [0, 63, 0, 0, 0],
            [0, 0, 142, 0, 0],
            [0, 0, 0, 134, 0],
            [0, 0, 0, 1, 83],
        ],
        "row_totals": [67, 63, 142, 134, 84],
        "per_class_recall": [1, 1, 1, 1, 0.9880952380952381],
        "filter_pair": {
            "true_label": 4,
            "pred_label": 3,
            "true_en": "Insect Hole",
            "true_zh": "虫孔",
            "pred_en": "Healthy Leaf",
            "pred_zh": "健康叶",
            "count": 1,
            "sample_ids": [2423],
            "display_ids": ["R02422"],
        },
        "ops_totals": {
            "dist_calcs": 344647,
            "comparisons": 346751,
            "swaps_or_moves": 2939,
            "nodes_visited": 122846,
            "nodes_pruned": 28533,
            "points_pruned_annular": 114293,
            "extra_bytes": 23520,
        },
    }


def _synthetic_validate_summary() -> Dict[str, Any]:
    return {
        "feature_bank": "artifacts/features/deep_trained/features_deep_trained256.bin",
        "scaler_bin": "artifacts/validate/scaler.bin",
        "fit_scaler": {
            "command": "fit-scaler",
            "ok": True,
            "status": 0,
            "feat_dim": 256,
            "num_samples_in_bank": 9321,
            "n_train": 8585,
            "include_aug": 1,
            "enable_fisher": 1,
            "zero_variance_dims": 0,
            "fisher_weight_min": 0.4093947777659364,
            "fisher_weight_max": 1.8053382159946032,
            "fisher_weight_mean": 0.9635780090468146,
            "eps_std": 1e-08,
            "fisher_gamma": 0.25,
            "out": "artifacts/validate/scaler.bin",
        },
        "selection_table_csv": "artifacts/validate/selection_table.csv",
        "selection_table_json": "artifacts/validate/selection_table.json",
        "grid_size": 14,
        "best": {
            "k": 1,
            "beta": 0,
            "accuracy": 0.9959349593495935,
            "macro_recall": 0.9941176470588236,
            "selection_rule": "VAL accuracy max -> macro recall max -> smaller K -> smaller beta",
        },
        "selection_rule": "VAL accuracy max -> macro recall max -> smaller K -> smaller beta",
    }


def _synthetic_selection_table() -> Dict[str, Any]:
    rows = []
    for idx, beta in enumerate((0, 0.5)):
        rows.append(
            {
                "k": 1,
                "beta": beta,
                "total": 246,
                "correct": 245,
                "accuracy": 0.9959349593495935,
                "macro_recall": 0.9941176470588236,
                "per_class_recall": [0.9705882352941176, 1, 1, 1, 1],
                "per_class_support": [34, 32, 71, 67, 42],
                "is_best": idx == 0,
            }
        )
    return {
        "command": "select-k",
        "ok": True,
        "status": 0,
        "feat_dim": 256,
        "n_train": 8585,
        "n_val": 246,
        "include_aug": 1,
        "ks": [1, 3],
        "betas": [0, 0.5],
        "grid": rows,
        "best": {
            "k": 1,
            "beta": 0,
            "accuracy": 0.9959349593495935,
            "macro_recall": 0.9941176470588236,
        },
        "out_csv": "artifacts/validate/selection_table.csv",
    }


def _synthetic_c11_test_ds() -> Dict[str, Any]:
    return {
        "command": "test-ds",
        "ok": True,
        "summary": {"total": 2, "passed": 2, "failed": 0},
        "tests": [
            {
                "group": "label_map",
                "name": "label_map_normal_and_out_of_range",
                "passed": True,
                "detail": "0..4 EN/CN correct; -1/5/99 -> UNKNOWN/未知",
            },
            {
                "group": "TopKMaxHeap",
                "name": "heap_tie_order_and_extract_sorted",
                "passed": True,
                "detail": "K=0 rejected; equal-dist keeps smaller ids [3,4,5]",
            },
        ],
    }


def _synthetic_c11_test_ae() -> Dict[str, Any]:
    def block(k: int, pred_label: int, pred_zh: str, tie_level: int) -> Dict[str, Any]:
        return {
            "k": k,
            "rounds": [
                {
                    "round": 1,
                    "sample": "A",
                    "sample_id": 1001,
                    "dist": 4,
                    "action": "insert",
                    "reason": "堆未满，尾插并 sift_up",
                    "heap_size_before": 0,
                    "heap_size_after": 1,
                    "heap_array_before": [],
                    "heap_array_after": [
                        {"sample_id": 1001, "name": "A", "label": 0, "label_en": "Black Spot", "label_zh": "黑斑病", "dist": 4}
                    ],
                }
            ],
            "heap_array_final": [
                {"sample_id": 1003, "name": "C", "label": 3, "label_en": "Healthy Leaf", "label_zh": "健康叶", "dist": 1}
            ],
            "sorted_neighbors": [
                {"rank": 1, "sample_id": 1003, "name": "C", "label": 3, "label_en": "Healthy Leaf", "label_zh": "健康叶", "dist": 1}
            ],
            "votes": [0, 0, 0, 1, 0],
            "dist_sum": [0, 0, 0, 1, 0],
            "score": [0, 0, 0, 1, 0],
            "pred_label": pred_label,
            "pred_en": "Downy Mildew" if pred_label == 1 else "Healthy Leaf",
            "pred_zh": pred_zh,
            "tie_break_level": tie_level,
        }

    return {
        "command": "test-ae",
        "ok": True,
        "e_dist": 2,
        "query": [0.0, 0.0],
        "points": [
            {"name": "A", "sample_id": 1001, "vec": [4, 0], "label": 0, "label_en": "Black Spot", "label_zh": "黑斑病", "dist": 4},
            {"name": "B", "sample_id": 1002, "vec": [0, 2], "label": 1, "label_en": "Downy Mildew", "label_zh": "霜霉病", "dist": 2},
            {"name": "C", "sample_id": 1003, "vec": [1, 0], "label": 3, "label_en": "Healthy Leaf", "label_zh": "健康叶", "dist": 1},
        ],
        "k3": block(3, 1, "霜霉病", 1),
        "k1": block(1, 3, "健康叶", 1),
        "variants": {
            "e_dist_2.0": {
                "k3": block(3, 1, "霜霉病", 1),
                "k1": block(1, 3, "健康叶", 1),
            },
            "e_dist_1.5": {
                "k3": block(3, 1, "霜霉病", 3),
                "k1": block(1, 3, "健康叶", 1),
            },
        },
    }


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def build_synthetic_artifacts(root: Path) -> Path:
    artifacts = root / "artifacts"
    _write_json(artifacts / "work_data" / "accounting.json", _synthetic_accounting())
    _write_json(
        artifacts / "validate" / "validate_summary.json",
        _synthetic_validate_summary(),
    )
    _write_json(
        artifacts / "validate" / "selection_table.json",
        _synthetic_selection_table(),
    )
    _write_json(artifacts / "exp1" / "exp1_summary.json", _synthetic_exp1())
    _write_json(artifacts / "exp2" / "bench.json", _synthetic_bench())
    _write_json(
        artifacts / "predict_batch" / "predict_batch.json",
        _synthetic_predict_batch(),
    )
    _write_json(
        artifacts / "evidence" / "c11_test_ds.json", _synthetic_c11_test_ds()
    )
    _write_json(
        artifacts / "evidence" / "c11_test_ae.json", _synthetic_c11_test_ae()
    )
    png_path = artifacts / "evidence" / "fig1_system_flow.png"
    png_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (16, 16), (34, 120, 60)).save(png_path, format="PNG")
    return artifacts


class ReportSyntheticTests(unittest.TestCase):
    def test_synthetic_dashboard_structure_and_missing_tolerance(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = build_synthetic_artifacts(root)
            out_path = root / "out" / "dashboard.html"
            built = build_dashboard(artifacts, out_path)

            self.assertTrue(built.exists())
            self.assertEqual(built, out_path)
            raw = built.read_bytes()
            text = raw.decode("utf-8")
            self.assertTrue(text.startswith("<!DOCTYPE html>"))
            self.assertIn('<meta charset="utf-8">', text)
            self.assertIn(REPORT_TITLE, text)
            self.assertIn("方案三", text)
            self.assertEqual(SECTION_ORDER, EXPECTED_SECTIONS)
            for section_id in EXPECTED_SECTIONS:
                self.assertIn(f'id="{section_id}"', text)
            self.assertIn("data:image/png;base64,", text)
            self.assertNotIn("<script src=", text)
            self.assertNotIn('<link rel="stylesheet"', text)
            self.assertIsNone(EXTERNAL_ATTR_RE.search(text))
            self.assertNotIn("http://", text.lower())
            self.assertNotIn("https://", text.lower())
            # Missing files must not crash and must render the explicit marker.
            self.assertIn(MISSING_TEXT, text)
            self.assertIn("leaf_size_sweep.json", text)
            self.assertIn("（未提供）", text)
            # U01/U02/U03/U05: optional inputs absent from the synthetic fixture
            # still render their headings plus explicit missing markers.
            self.assertIn(
                '<h4>channels_last_probe.json</h4>'
                '<p class="source-note">路径：'
                "<code>artifacts/optimization/channels_last_probe.json</code></p>"
                f'<p class="missing">{MISSING_TEXT}</p>',
                text,
            )
            self.assertIn(
                "<h4>优化前后 bench 对照（bench_before_distance_unroll.json → exp2/bench.json）</h4>"
                '<p class="source-note">路径：'
                "<code>artifacts/optimization/bench_before_distance_unroll.json</code>"
                " → <code>artifacts/exp2/bench.json</code></p>"
                f'<p class="missing">{MISSING_TEXT}</p>',
                text,
            )
            self.assertIn(
                f'<p class="missing">docs/CRITIC_REPORT_OPTIMIZATION.md：{MISSING_TEXT}</p>',
                text,
            )
            self.assertIn("9.4 成品系统与隔离构建", text)
            self.assertIn(
                f'<p class="missing">artifacts/dist/dist_status.json：{MISSING_TEXT}</p>',
                text,
            )
            for needle in (
                "scripts/build_dist.py",
                "bootstrap.py",
                "python -I",
                "ROSE_ENGINE",
                "dist/app",
                "rose-detect.cmd",
                "rose-detect.sh",
                "docs/SPEC.md",
            ):
                self.assertIn(needle, text)
            # Raw values from synthetic JSON survive verbatim.
            self.assertIn("2458", text)
            self.assertIn("9321", text)
            self.assertIn("591.1429999992251", text)
            self.assertIn("0.9979591836734694", text)
            self.assertIn("489 / 490", text)
            self.assertIn("99.7959%", text)
            self.assertIn("K*=1 · β*=0.0", text)
            self.assertIn("6.40×", text)
            self.assertIn('class="best-row"', text)
            # LF-only output.
            self.assertNotIn(b"\r\n", raw)

    def test_collect_preserves_raw_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            artifacts = build_synthetic_artifacts(Path(tmp))
            data = collect_report_data(artifacts)
            self.assertEqual(data["accounting"]["totals"]["received"], 2458)
            self.assertEqual(data["accounting"]["totals"]["manifest_rows"], 9321)
            self.assertEqual(
                data["exp1"]["summary"]["tracks"][0]["accuracy"],
                0.9183673469387755,
            )
            self.assertEqual(
                data["exp2"]["bench"]["main_experiment"]["linear"]["median_ms"],
                591.1429999992251,
            )
            self.assertEqual(
                data["exp2"]["bench"]["main_experiment"]["balltree"]["prune_rate"],
                0.23226641486088273,
            )
            self.assertEqual(
                data["predict_batch"]["predict_batch"]["accuracy"],
                0.9979591836734694,
            )
            self.assertEqual(
                data["validate"]["summary"]["best"]["accuracy"],
                0.9959349593495935,
            )
            self.assertIsNone(data["train_encoder"]["metadata"])
            self.assertIn(
                "artifacts/train_encoder/models/metric_encoder_metadata.json",
                data["missing"],
            )
            self.assertIsNone(data["optimization"]["channels_last_probe"])
            self.assertIsNone(data["optimization"]["bench_before_distance_unroll"])
            self.assertIsNone(data["optimization"]["critic_report_optimization_md"])
            self.assertIsNone(data["system_build"]["dist_status"])
            for missing_rel in (
                "artifacts/optimization/channels_last_probe.json",
                "artifacts/optimization/bench_before_distance_unroll.json",
                "docs/CRITIC_REPORT_OPTIMIZATION.md",
                "artifacts/dist/dist_status.json",
            ):
                self.assertIn(missing_rel, data["missing"])
            index_paths = {item["path"] for item in data["file_index"]}
            self.assertNotIn("artifacts/dist/dist_status.json", index_paths)
            # Render must be defensive even when data comes from a much sparser dict.
            sparse_html = render_dashboard_html(
                {"meta": {"title": REPORT_TITLE}}, artifacts
            )
            self.assertTrue(sparse_html.startswith("<!DOCTYPE html>"))
            self.assertIn(MISSING_TEXT, sparse_html)

    def test_synthetic_optional_reports_and_dist_status(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = build_synthetic_artifacts(root)
            channels_last = _synthetic_channels_last_probe()
            bench_before = _synthetic_bench()
            bench_after = _synthetic_bench_after()
            critic_md = (
                "# Critic Optimization\n\n"
                "本地链接：http://example.invalid/critic 与 https://example.invalid/critic\n"
                "结论：channels_last 不启用；bench 前后计数一致。\n"
            )
            dist_status = _synthetic_dist_status()
            _write_json(
                artifacts / "optimization" / "channels_last_probe.json",
                channels_last,
            )
            _write_json(
                artifacts / "optimization" / "bench_before_distance_unroll.json",
                bench_before,
            )
            _write_json(artifacts / "exp2" / "bench.json", bench_after)
            _write_json(artifacts / "dist" / "dist_status.json", dist_status)
            docs_dir = root / "docs"
            docs_dir.mkdir(parents=True, exist_ok=True)
            (docs_dir / "CRITIC_REPORT_OPTIMIZATION.md").write_text(
                critic_md, encoding="utf-8", newline="\n"
            )

            out_path = root / "out" / "dashboard.html"
            built = build_dashboard(artifacts, out_path)
            raw = built.read_bytes()
            text = raw.decode("utf-8")
            self.assertTrue(text.startswith("<!DOCTYPE html>"))
            self.assertEqual(
                re.findall(r'<section id="([^"]+)"', text), EXPECTED_SECTIONS
            )
            self.assertNotIn("<script src=", text)
            self.assertNotIn('<link rel="stylesheet"', text)
            self.assertIsNone(EXTERNAL_ATTR_RE.search(text))
            self.assertNotIn("http://", text.lower())
            self.assertNotIn("https://", text.lower())
            self.assertNotIn(b"\r\n", raw)
            for needle in (
                "591.1429999992251",
                "425.13920000195503",
                "92.35830000042915",
                "47.2774999961257",
                "6.400540070534844",
                "8.992421342854305",
                "6.40×",
                "8.99×",
                "99.06454999872949",
                "101.39365000213729",
                "4.471500000363449",
                "4.398850000143284",
                "2.9802322387695312e-08",
                "rose_detect.dist_status.v1",
                "dist/rose-detect-dist-win",
                "dist/rose-detect-dist-linux",
                "dist/rose-detect-dist-linux/.venv/bin/python",
                "1" * 64,
                "2" * 64,
                "0.9979591836734694",
            ):
                self.assertIn(needle, text)
            self.assertRegex(
                text,
                r"<tr><td>channels_last_faster_on_both_batch_sizes</td><td>false</td></tr>",
            )
            pattern = re.compile(
                r'<details class="raw"[^>]*><summary>'
                + re.escape("docs/CRITIC_REPORT_OPTIMIZATION.md")
                + r"（[^）]*）</summary>"
                r'<pre class="code-block">(.*?)</pre></details>',
                re.S,
            )
            match = pattern.search(text)
            self.assertIsNotNone(match)
            self.assertEqual(html.unescape(match.group(1)), critic_md)

            data = collect_report_data(artifacts)
            self.assertEqual(data["optimization"]["channels_last_probe"], channels_last)
            self.assertEqual(
                data["optimization"]["bench_before_distance_unroll"], bench_before
            )
            self.assertEqual(
                data["optimization"]["critic_report_optimization_md"], critic_md
            )
            self.assertEqual(data["system_build"]["dist_status"], dist_status)
            index_paths = {item["path"] for item in data["file_index"]}
            for rel in (
                "artifacts/optimization/channels_last_probe.json",
                "artifacts/optimization/bench_before_distance_unroll.json",
                "artifacts/dist/dist_status.json",
                "docs/CRITIC_REPORT_OPTIMIZATION.md",
            ):
                self.assertIn(rel, index_paths)

    def test_nonexistent_artifacts_dir_does_not_crash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            artifacts = Path(tmp) / "does_not_exist"
            out_path = Path(tmp) / "out" / "dashboard.html"
            built = build_dashboard(artifacts, out_path)
            text = built.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("<!DOCTYPE html>"))
            self.assertIn(REPORT_TITLE, text)
            self.assertIn(MISSING_TEXT, text)

    def test_cli_json_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = build_synthetic_artifacts(root)
            out_path = root / "cli_out" / "dashboard.html"
            script = ROOT / "scripts" / "build_report.py"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--artifacts",
                    str(artifacts),
                    "--out",
                    str(out_path),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                cwd=str(ROOT),
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            summary = json.loads(proc.stdout.strip())
            self.assertTrue(summary["ok"])
            self.assertEqual(summary["out"], str(out_path))
            self.assertEqual(summary["bytes"], out_path.stat().st_size)
            self.assertEqual(
                summary["sha256"],
                hashlib.sha256(out_path.read_bytes()).hexdigest(),
            )
            self.assertEqual(summary["sections"], EXPECTED_SECTIONS)
            self.assertEqual(summary["images_embedded"], 1)
            self.assertEqual(len(summary["sections"]), 10)

    def test_cli_default_out_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            artifacts = build_synthetic_artifacts(Path(tmp))
            script = ROOT / "scripts" / "build_report.py"
            proc = subprocess.run(
                [sys.executable, str(script), "--artifacts", str(artifacts)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                cwd=str(ROOT),
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            summary = json.loads(proc.stdout.strip())
            expected = artifacts / "report" / "dashboard.html"
            self.assertTrue(expected.is_file())
            self.assertEqual(summary["out"], str(expected))
            self.assertEqual(summary["bytes"], expected.stat().st_size)

    def test_no_hardcoded_absolute_paths_in_sources(self) -> None:
        forbidden = [
            re.compile("[A-Za-z]:\\\\Users\\\\"),
            re.compile("[A-Za-z]:/Users/"),
            re.compile("/home/[A-Za-z0-9_.-]+/"),
            re.compile("/mnt/[a-z]/"),
        ]
        for rel in ("rose_detect/report.py", "scripts/build_report.py"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            for pattern in forbidden:
                self.assertIsNone(
                    pattern.search(text),
                    msg=f"{rel} contains hardcoded absolute path pattern {pattern.pattern}",
                )


class ReportRealArtifactsTests(unittest.TestCase):
    def test_real_artifacts_dashboard(self) -> None:
        artifacts = ROOT / "artifacts"
        self.assertTrue(
            (artifacts / "work_data" / "accounting.json").is_file(),
            "real artifacts/work_data/accounting.json is required",
        )
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "dashboard.html"
            built = build_dashboard(artifacts, out_path)
            raw = built.read_bytes()
            text = raw.decode("utf-8")
            self.assertGreater(len(raw), 200000)
            self.assertTrue(text.startswith("<!DOCTYPE html>"))
            self.assertIn(REPORT_TITLE, text)
            png_matches = re.findall(r"data:image/png;base64,[A-Za-z0-9+/=]+", text)
            self.assertGreaterEqual(len(png_matches), 8)
            self.assertGreaterEqual(text.count("data:image/png;base64,"), 8)
            for fig_id in EXPECTED_FIGURE_IDS:
                self.assertIn(f'id="{fig_id}"', text)
            for section_id in EXPECTED_SECTIONS:
                self.assertIn(f'id="{section_id}"', text)
            self.assertNotIn("<script src=", text)
            self.assertNotIn('<link rel="stylesheet"', text)
            self.assertIsNone(EXTERNAL_ATTR_RE.search(text))
            self.assertNotIn("http://", text.lower())
            self.assertNotIn("https://", text.lower())
            self.assertEqual(text.lower().count("http://"), 0)
            self.assertEqual(text.lower().count("https://"), 0)
            self.assertEqual(text.count("<script src="), 0)
            self.assertEqual(text.count('<link rel="stylesheet"'), 0)
            self.assertEqual(
                re.findall(r'<section id="([^"]+)"', text), EXPECTED_SECTIONS
            )
            self.assertEqual(len(EXPECTED_SECTIONS), 10)
            self.assertEqual(text.count("data:image/png;base64,"), 8)
            self.assertEqual(text.count("data:image/jpeg;base64,"), 25)
            self.assertEqual(
                text.count("data:image/png;base64,")
                + text.count("data:image/jpeg;base64,"),
                33,
            )
            # Key measured numbers from real artifacts (verbatim).
            for needle in (
                "2458",
                "9321",
                "0.9959349632263184",
                "0.995935",
                "K*=1 · β*=0.0",
                "489 / 490",
                "99.7959%",
                "6.40×",
                "23.23%",
                "34 / 34",
                "11 / 11",
                "186 keys · 0 violations · 0 shape violations",
                "0e2ec8067f5be8767ea4d47b957d10bdacb1a63cc839afcc0a0917ff1d5e4a1a",
            ):
                self.assertIn(needle, text)
            # 25 demo thumbnails embedded as base64 images.
            self.assertGreaterEqual(text.count("data:image/jpeg;base64,"), 25)
            self.assertIsNone(EXTERNAL_ATTR_RE.search(text))

            # U01: channels_last_probe.json structurally rendered in 9.2.
            cl_start = text.index("<h4>channels_last_probe.json</h4>")
            cl_end = text.index("<h4>leaf_size_sweep.json</h4>", cl_start)
            cl_html = text[cl_start:cl_end]
            for needle in (
                "99.06454999872949",
                "101.39365000213729",
                "4.471500000363449",
                "4.398850000143284",
                "2.9802322387695312e-08",
                "0.9770291334481133",
                "1.0165156802841193",
                "channels_last_faster_on_both_batch_sizes",
            ):
                self.assertIn(needle, cl_html)
            self.assertRegex(
                cl_html,
                r"<tr><td>channels_last_faster_on_both_batch_sizes</td><td>false</td></tr>",
            )

            # U02: before/after bench comparison table in 9.2.
            bench_start = text.index(
                "<h4>优化前后 bench 对照（bench_before_distance_unroll.json → exp2/bench.json）</h4>"
            )
            bench_end = text.index("<h4>channels_last_probe.json</h4>", bench_start)
            bench_html = text[bench_start:bench_end]
            self.assertIn('id="bench-before-after-table"', bench_html)
            for needle in (
                "591.1429999992251",
                "425.13920000195503",
                "92.35830000042915",
                "47.2774999961257",
                "6.400540070534844",
                "8.992421342854305",
                "6.40×",
                "8.99×",
                "8585",
                "703.361224489796",
                "4206650",
                "344647",
                "122846",
                "28533",
                "114293",
                "0.23226641486088273",
                "4331600",
                "346751",
                "8305",
                "2939",
                "111.31350000202656",
                "97.4552999958396",
                "0.1340000033378601",
                "0.1143999993801117",
            ):
                self.assertIn(needle, bench_html)

            # U03: every embedded doc unescapes to the exact disk text.
            for rel in EMBEDDED_DOCS:
                disk = (ROOT / rel).read_text(encoding="utf-8")
                pattern = re.compile(
                    r'<details class="raw"[^>]*><summary>'
                    + re.escape(rel)
                    + r"（[^）]*）</summary>"
                    r'<pre class="code-block">(.*?)</pre></details>',
                    re.S,
                )
                match = pattern.search(text)
                self.assertIsNotNone(match, msg=f"embedded block not found: {rel}")
                self.assertEqual(html.unescape(match.group(1)), disk)

            # U05: 9.4 finished system & isolated build lives inside section 9.
            build_start = text.index("<h3>9.4 成品系统与隔离构建</h3>")
            build_end = text.index('<section id="file-index"', build_start)
            build_html = text[build_start:build_end]
            for needle in (
                "9.4 成品系统与隔离构建",
                "scripts/build_dist.py",
                "bootstrap.py",
                "python -I",
                "ROSE_ENGINE",
                "dist/app",
                "dist_manifest.json",
                "rose-detect.cmd",
                "rose-detect.sh",
                "docs/SPEC.md",
            ):
                self.assertIn(needle, build_html)

            # Raw numeric preservation via collect_report_data.
            data = collect_report_data(artifacts)
            cl = data["optimization"]["channels_last_probe"]
            self.assertIsInstance(cl, dict)
            self.assertEqual(cl["batch_64"]["contiguous"]["median_ms"], 99.06454999872949)
            self.assertEqual(cl["batch_64"]["channels_last"]["median_ms"], 101.39365000213729)
            self.assertEqual(cl["batch_1"]["contiguous"]["median_ms"], 4.471500000363449)
            self.assertEqual(cl["batch_1"]["channels_last"]["median_ms"], 4.398850000143284)
            self.assertEqual(
                cl["output_max_abs_diff_channels_last_vs_contiguous"],
                2.9802322387695312e-08,
            )
            self.assertIs(cl["conclusions"]["channels_last_faster_on_both_batch_sizes"], False)
            before = data["optimization"]["bench_before_distance_unroll"]
            after = data["exp2"]["bench"]
            self.assertEqual(before["main_experiment"]["linear"]["median_ms"], 591.1429999992251)
            self.assertEqual(after["main_experiment"]["linear"]["median_ms"], 425.13920000195503)
            self.assertEqual(before["main_experiment"]["balltree"]["median_ms"], 92.35830000042915)
            self.assertEqual(after["main_experiment"]["balltree"]["median_ms"], 47.2774999961257)
            for mode in ("linear", "balltree"):
                for field in (
                    "avg_dist_calcs",
                    "total_dist_calcs",
                    "comparisons",
                    "swaps_or_moves",
                    "nodes_visited",
                    "nodes_pruned",
                    "points_pruned_annular",
                    "prune_rate",
                ):
                    self.assertEqual(
                        before["main_experiment"][mode][field],
                        after["main_experiment"][mode][field],
                    )
            self.assertEqual(
                data["optimization"]["critic_report_optimization_md"],
                (ROOT / "docs" / "CRITIC_REPORT_OPTIMIZATION.md").read_text(
                    encoding="utf-8"
                ),
            )
            index_paths = {item["path"] for item in data["file_index"]}
            for rel in (
                "artifacts/optimization/channels_last_probe.json",
                "artifacts/optimization/bench_before_distance_unroll.json",
                "docs/CRITIC_REPORT_OPTIMIZATION.md",
            ):
                self.assertIn(rel, index_paths)
            dist_exists = (artifacts / "dist" / "dist_status.json").is_file()
            self.assertEqual(len(data["file_index"]), 82 + int(dist_exists))
            if dist_exists:
                self.assertIn("artifacts/dist/dist_status.json", index_paths)
                self.assertIsNotNone(data["system_build"]["dist_status"])
            else:
                self.assertIsNone(data["system_build"]["dist_status"])
                self.assertIn(
                    f'<p class="missing">artifacts/dist/dist_status.json：{MISSING_TEXT}</p>',
                    build_html,
                )
            self.assertEqual(
                data["train_encoder"]["metadata"]["best_val_acc"],
                0.9959349632263184,
            )
            self.assertEqual(
                data["validate"]["summary"]["best"]["accuracy"],
                0.9959349593495935,
            )
            self.assertEqual(
                data["exp2"]["bench"]["main_experiment"]["balltree"]["prune_rate"],
                0.23226641486088273,
            )
            self.assertEqual(len(data["work_data"]["demo_samples"]), 25)
            self.assertEqual(
                data["evidence"]["c11_test_ds"]["summary"],
                {"total": 34, "passed": 34, "failed": 0},
            )
            self.assertEqual(
                data["acceptance"]["acceptance_report"]["passed_count"], 11
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
