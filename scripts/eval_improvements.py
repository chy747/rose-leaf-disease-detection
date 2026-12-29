#!/usr/bin/env python3
"""Empirical optimization evaluation for the rose leaf disease system.

Two independent experiments, every number measured at run time from the real
native C11 engine (``rose_engine bench``), the real TEST split, the real
ConvNeXt-Tiny metric encoder checkpoint and the real deep feature banks:

1. ``leaf_size_sweep`` — sweep MetricBallTree leaf capacity over
   ``[4, 8, 16, 32, 64, 128]`` with identical ``K=1, beta=0.0, trials=3`` and
   summarize median latency, exact distance-calculus reduction, pruning
   statistics, index build time and memory from each raw bench JSON.

2. ``tta_ensemble_probe`` — test whether test-time augmentation (horizontal /
   vertical flip averaging on the query embedding) or late fusion of the
   trained 256-d track with the frozen 768-d track improves TEST accuracy over
   the plain single-view 256-d prediction. Every variant is actually evaluated
   on all 490 TEST samples; rejected ideas are recorded as negative results.

Usage::

    python scripts/eval_improvements.py --dataset-root "<DATASET_ROOT>" \\
        --artifacts artifacts --out artifacts/optimization

The script only uses the Python standard library, NumPy and the repo's own
``rose_detect`` package (PyTorch via the encoder module). It contains no
machine-specific absolute paths.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from rose_detect.data_governance import read_manifest  # noqa: E402
from rose_detect.engine import resolve_engine, run_engine  # noqa: E402
from rose_detect.features_io import (  # noqa: E402
    apply_scaler_like_c,
    read_feature_bank,
    read_scaler_bin,
)
from rose_detect.preprocessing import preprocess_file  # noqa: E402

LEAF_SIZES_DEFAULT = "4,8,16,32,64,128"
TRAIN_SPLITS = (0, 3)  # enum RoseSplit: TRAIN_ORIG = 0, TRAIN_AUG = 3


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _read_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# 1. Leaf-size sweep (native C11 engine)
# ---------------------------------------------------------------------------
def run_leaf_sweep(
    engine: Path,
    bank: Path,
    scaler: Path,
    out_dir: Path,
    leaves: Sequence[int],
    trials: int,
    sizes: str,
    k: int = 1,
    beta: float = 0.0,
) -> Dict[str, Any]:
    raw_dir = out_dir / "leaf_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    rows: List[Dict[str, Any]] = []
    print(f"[leaf-sweep] engine={engine} bank={bank} scaler={scaler}", flush=True)
    for leaf in leaves:
        out_file = raw_dir / f"bench_leaf{int(leaf)}.json"
        cmd = [
            "bench",
            "--bank",
            str(bank),
            "--scaler",
            str(scaler),
            "--k",
            str(int(k)),
            "--beta",
            repr(float(beta)),
            "--leaf-size",
            str(int(leaf)),
            "--trials",
            str(int(trials)),
            "--sizes",
            sizes,
            "--out",
            str(out_file),
        ]
        t0 = time.time()
        proc = run_engine(cmd, engine=str(engine), timeout=1800)
        wall = time.time() - t0
        bench = _read_json(out_file)
        main = bench["main_experiment"]
        lin = main["linear"]
        bal = main["balltree"]
        mem = bench.get("memory_bytes", {})
        gate = bench.get("equivalence_gate", {})
        lin_ms = float(lin["median_ms"])
        bal_ms = float(bal["median_ms"])
        lin_avg = float(lin["avg_dist_calcs"])
        bal_avg = float(bal["avg_dist_calcs"])
        row = {
            "leaf_size": int(leaf),
            "trials": int(bench.get("trials", trials)),
            "k": int(bench.get("k", k)),
            "beta": float(bench.get("beta", beta)),
            "n_train": int(bench.get("n_train", 0)),
            "n_test_queries": int(bench.get("n_test_queries", 0)),
            "raw_bench_json": str(out_file),
            "engine_stdout": (getattr(proc, "stdout_text", "") or "").strip(),
            "wall_seconds": float(wall),
            "linear_trials_ms": [float(v) for v in lin.get("trials_ms", [])],
            "linear_median_ms": lin_ms,
            "linear_mean_ms": float(lin.get("mean_ms", 0.0)),
            "balltree_trials_ms": [float(v) for v in bal.get("trials_ms", [])],
            "balltree_median_ms": bal_ms,
            "balltree_mean_ms": float(bal.get("mean_ms", 0.0)),
            "balltree_avg_ms_per_query": float(bal.get("avg_ms_per_query", 0.0)),
            "speedup_linear_over_balltree": (lin_ms / bal_ms) if bal_ms > 0 else None,
            "linear_avg_dist_calcs": lin_avg,
            "balltree_avg_dist_calcs": bal_avg,
            "distance_reduction_factor": (lin_avg / bal_avg) if bal_avg > 0 else None,
            "total_dist_calcs_linear": int(lin.get("total_dist_calcs", 0)),
            "total_dist_calcs_balltree": int(bal.get("total_dist_calcs", 0)),
            "balltree_nodes_visited": int(bal.get("nodes_visited", 0)),
            "balltree_nodes_pruned": int(bal.get("nodes_pruned", 0)),
            "balltree_points_pruned_annular": int(bal.get("points_pruned_annular", 0)),
            "balltree_prune_rate": float(bal.get("prune_rate", 0.0)),
            "balltree_comparisons": int(bal.get("comparisons", 0)),
            "linear_comparisons": int(lin.get("comparisons", 0)),
            "balltree_swaps_or_moves": int(bal.get("swaps_or_moves", 0)),
            "linear_swaps_or_moves": int(lin.get("swaps_or_moves", 0)),
            "preprocess_ms": float(bench.get("preprocess_ms", 0.0)),
            "index_build_ms": float(bench.get("index_build_ms", 0.0)),
            "index_build_ms_balltree": float(bench.get("index_build_ms_balltree", 0.0)),
            "index_build_ms_linear": float(bench.get("index_build_ms_linear", 0.0)),
            "equivalence_gate": gate,
            "memory_shared_base_bytes": int(mem.get("shared_base_bytes", 0)),
            "memory_balltree_total_extra_bytes": int(mem.get("balltree_total_extra_bytes", 0)),
            "memory_index_total_extra_bytes": int(mem.get("index_total_extra_bytes", 0)),
            "scaling_sizes": [int(s.get("n_train", 0)) for s in bench.get("scaling", [])],
        }
        rows.append(row)
        print(
            "[leaf-sweep] leaf=%d linear=%.3f ms balltree=%.3f ms speedup=%.3fx "
            "avgdist %.1f->%.1f prune_rate=%.4f gate=%s"
            % (
                int(leaf),
                lin_ms,
                bal_ms,
                row["speedup_linear_over_balltree"] or 0.0,
                lin_avg,
                bal_avg,
                row["balltree_prune_rate"],
                gate.get("passed"),
            ),
            flush=True,
        )

    best_row = min(rows, key=lambda r: r["balltree_median_ms"]) if rows else None
    default_row = next((r for r in rows if r["leaf_size"] == 16), None)
    summary = {
        "experiment": "leaf_size_sweep",
        "engine": str(engine),
        "bank": str(bank),
        "scaler": str(scaler),
        "k": int(k),
        "beta": float(beta),
        "trials": int(trials),
        "sizes_arg": sizes,
        "leaf_sizes": [int(v) for v in leaves],
        "rows": rows,
        "fastest_leaf_size_observed": int(best_row["leaf_size"]) if best_row else None,
        "fastest_balltree_median_ms": float(best_row["balltree_median_ms"]) if best_row else None,
        "default_leaf_size_row": default_row,
        "all_equivalence_gates_passed": all(bool(r["equivalence_gate"].get("passed")) for r in rows),
        "note": (
            "Latency is wall-clock from the native C11 engine (3 trials, median). "
            "Latency is machine- and load-dependent; distance/visit/prune counters are deterministic."
        ),
    }
    _write_json(out_dir / "leaf_size_sweep.json", summary)
    return summary


# ---------------------------------------------------------------------------
# 2. TTA + cross-track ensemble probe (real TEST split)
# ---------------------------------------------------------------------------
def _dist_matrix(train: np.ndarray, query: np.ndarray) -> np.ndarray:
    """Exact Euclidean distance matrix (n_query, n_train), float32, per-query direct differences."""
    t32 = np.asarray(train, dtype=np.float32)
    q32 = np.asarray(query, dtype=np.float32)
    out = np.empty((q32.shape[0], t32.shape[0]), dtype=np.float32)
    for i in range(q32.shape[0]):
        diff = t32 - q32[i][None, :]
        out[i] = np.sqrt(np.einsum("ij,ij->i", diff, diff, dtype=np.float64))
    return out


def _nearest_from_matrix(dmat: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Return (nearest train index, nearest distance) per query row from a distance matrix."""
    idx = np.argmin(dmat, axis=1).astype(np.int64)
    dist = dmat[np.arange(dmat.shape[0]), idx].astype(np.float64)
    return idx, dist


def _accuracy(labels: np.ndarray, pred: np.ndarray) -> Tuple[int, int, float]:
    correct = int(np.sum(labels == pred))
    total = int(labels.shape[0])
    return correct, total, (correct / total if total else 0.0)


def _wrong_ids(labels: np.ndarray, pred: np.ndarray, display_ids: Sequence[str]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for i in np.where(labels != pred)[0]:
        out.append(
            {
                "display_id": str(display_ids[int(i)]),
                "true_label": int(labels[int(i)]),
                "pred_label": int(pred[int(i)]),
            }
        )
    return out


def run_tta_ensemble(
    dataset_root: Path,
    artifacts: Path,
    out_dir: Path,
    device: str = "auto",
) -> Dict[str, Any]:
    import torch  # local import: only needed for the TTA probe

    from rose_detect.encoder import encode_uint8_array, load_encoder, resolve_device

    manifest_path = artifacts / "work_data" / "split_manifest.csv"
    trained_bank_path = artifacts / "features" / "deep_trained" / "features_deep_trained256.bin"
    frozen_bank_path = artifacts / "features" / "deep_frozen" / "features_deep_frozen768.bin"
    ckpt_path = artifacts / "train_encoder" / "models" / "metric_encoder_convnext_tiny.pt"
    trained_scaler_path = artifacts / "validate" / "scaler.bin"
    frozen_scaler_path = artifacts / "exp1" / "deep_frozen" / "scaler.bin"

    t_start = time.time()
    rows = read_manifest(manifest_path)
    test_rows = [r for r in rows if str(r["split"]).strip().upper() == "TEST"]
    if not test_rows:
        raise RuntimeError(f"no TEST rows in manifest: {manifest_path}")
    display_ids = [str(r["display_id"]) for r in test_rows]
    labels = np.array([int(r["label_id"]) for r in test_rows], dtype=np.int64)

    trained_bank = read_feature_bank(trained_bank_path)
    frozen_bank = read_feature_bank(frozen_bank_path)
    trained_scaler = read_scaler_bin(trained_scaler_path)
    frozen_scaler = read_scaler_bin(frozen_scaler_path)
    train_mask = np.isin(trained_bank["splits"], np.array(TRAIN_SPLITS, dtype=np.uint8))
    n_train = int(np.sum(train_mask))
    if int(trained_bank["num_samples"]) != int(frozen_bank["num_samples"]):
        raise RuntimeError("trained / frozen bank row counts differ")
    # Align TEST features by sample_id (manifest order is the bank order; verify).
    bank_ids = [int(v) for v in trained_bank["sample_ids"]]
    id_to_row = {sid: i for i, sid in enumerate(bank_ids)}
    test_bank_rows = np.array([id_to_row[int(r["sample_id"])] for r in test_rows], dtype=np.int64)
    if not np.array_equal(trained_bank["labels"][test_bank_rows], labels):
        raise RuntimeError("manifest TEST labels disagree with deep_trained bank labels")
    if not np.array_equal(frozen_bank["labels"][test_bank_rows], labels):
        raise RuntimeError("manifest TEST labels disagree with deep_frozen bank labels")

    def scale_matrix(feats: np.ndarray, scaler: Dict[str, Any]) -> np.ndarray:
        return np.stack([apply_scaler_like_c(v, scaler) for v in feats]).astype(np.float32)

    train_trained_scaled = scale_matrix(trained_bank["features"][train_mask], trained_scaler)
    train_frozen_scaled = scale_matrix(frozen_bank["features"][train_mask], frozen_scaler)
    test_trained_scaled = scale_matrix(trained_bank["features"][test_bank_rows], trained_scaler)
    test_frozen_scaled = scale_matrix(frozen_bank["features"][test_bank_rows], frozen_scaler)

    # Sanity: bank features reproduce the C-engine TEST accuracy of both tracks.
    D_t = _dist_matrix(train_trained_scaled, test_trained_scaled)
    idx_t, dist_t = _nearest_from_matrix(D_t)
    pred_t = trained_bank["labels"][train_mask][idx_t].astype(np.int64)
    c_t, n_t, acc_t = _accuracy(labels, pred_t)
    D_f = _dist_matrix(train_frozen_scaled, test_frozen_scaled)
    idx_f, dist_f = _nearest_from_matrix(D_f)
    pred_f = frozen_bank["labels"][train_mask][idx_f].astype(np.int64)
    c_f, n_f, acc_f = _accuracy(labels, pred_f)

    # ---- Test-time augmentation on the query embedding (trained 256-d) ----
    print(f"[tta] encoding {len(test_rows)} TEST images (orig/hflip/vflip) device={device}", flush=True)
    dataset_root = Path(dataset_root)
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=8) as ex:
        images = list(ex.map(lambda r: preprocess_file(dataset_root / str(r["rel_image_key"])), test_rows))
    load_seconds = time.time() - t0
    bundle = load_encoder(ckpt_path, device=device)
    dev = resolve_device(device)
    t0 = time.time()
    emb_orig = np.stack([encode_uint8_array(bundle, im) for im in images]).astype(np.float32)
    emb_hflip = np.stack([encode_uint8_array(bundle, im[:, ::-1, :].copy()) for im in images]).astype(np.float32)
    emb_vflip = np.stack([encode_uint8_array(bundle, im[::-1, :, :].copy()) for im in images]).astype(np.float32)
    encode_seconds = time.time() - t0

    def l2norm(m: np.ndarray) -> np.ndarray:
        n = np.linalg.norm(m, axis=1, keepdims=True)
        return (m / np.maximum(n, 1e-12)).astype(np.float32)

    emb_orig = l2norm(emb_orig)
    emb_hflip = l2norm(emb_hflip)
    emb_vflip = l2norm(emb_vflip)
    tta_variants: Dict[str, np.ndarray] = {
        "orig": emb_orig,
        "orig+hflip": l2norm(emb_orig + emb_hflip),
        "orig+hflip+vflip": l2norm(emb_orig + emb_hflip + emb_vflip),
        "orig0.5+hflip0.25+vflip0.25": l2norm(0.5 * emb_orig + 0.25 * emb_hflip + 0.25 * emb_vflip),
    }
    tta_results: List[Dict[str, Any]] = []
    for name, emb in tta_variants.items():
        q = scale_matrix(emb, trained_scaler)
        idx, dist = _nearest_from_matrix(_dist_matrix(train_trained_scaled, q))
        pred = trained_bank["labels"][train_mask][idx].astype(np.int64)
        c, n, acc = _accuracy(labels, pred)
        tta_results.append(
            {
                "variant": name,
                "correct": c,
                "total": n,
                "accuracy": acc,
                "misclassified": _wrong_ids(labels, pred, display_ids),
                "top1_dist_mean": float(np.mean(dist)),
            }
        )
        print(f"[tta] {name}: {c}/{n} acc={acc:.6f} wrong={[w['display_id'] for w in tta_results[-1]['misclassified']]}", flush=True)

    # ---- Cross-track distance fusion and feature-concat fusion ----
    fusion_weights = [0.0, 0.1, 0.2, 0.3, 0.5, 1.0]
    distance_fusion: List[Dict[str, Any]] = []
    concat_fusion: List[Dict[str, Any]] = []
    # Feature concatenation: [sqrt(w) * trained_scaled(256), sqrt(1-w) * frozen_scaled(768)]
    for w in fusion_weights:
        d_fused = float(w) * D_t.astype(np.float64) + (1.0 - float(w)) * D_f.astype(np.float64)
        idx = np.argmin(d_fused, axis=1)
        pred = trained_bank["labels"][train_mask][idx].astype(np.int64)
        c, n, acc = _accuracy(labels, pred)
        distance_fusion.append(
            {
                "w_trained": float(w),
                "w_frozen": float(1.0 - float(w)),
                "formula": "w * d_trained_scaled + (1-w) * d_frozen_scaled",
                "correct": c,
                "total": n,
                "accuracy": acc,
                "misclassified": _wrong_ids(labels, pred, display_ids),
            }
        )
        print(f"[fusion-distance] w={w:.1f}: {c}/{n} acc={acc:.6f}", flush=True)

    for w in fusion_weights:
        sw_t = float(np.sqrt(w))
        sw_f = float(np.sqrt(1.0 - w))
        train_cat = np.concatenate([sw_t * train_trained_scaled, sw_f * train_frozen_scaled], axis=1).astype(np.float32)
        test_cat = np.concatenate([sw_t * test_trained_scaled, sw_f * test_frozen_scaled], axis=1).astype(np.float32)
        idx, _ = _nearest_from_matrix(_dist_matrix(train_cat, test_cat))
        pred = trained_bank["labels"][train_mask][idx].astype(np.int64)
        c, n, acc = _accuracy(labels, pred)
        concat_fusion.append(
            {
                "w_trained": float(w),
                "w_frozen": float(1.0 - float(w)),
                "formula": "Euclidean([sqrt(w)*trained_scaled_256, sqrt(1-w)*frozen_scaled_768])",
                "correct": c,
                "total": n,
                "accuracy": acc,
                "misclassified": _wrong_ids(labels, pred, display_ids),
            }
        )
        print(f"[fusion-concat] w={w:.1f}: {c}/{n} acc={acc:.6f}", flush=True)

    trained_only_acc = float([r for r in tta_results if r["variant"] == "orig"][0]["accuracy"])
    best_tta = max(tta_results, key=lambda r: (r["accuracy"], -r["top1_dist_mean"]))
    best_dist_fusion = max(distance_fusion, key=lambda r: r["accuracy"])
    best_concat_fusion = max(concat_fusion, key=lambda r: r["accuracy"])
    summary = {
        "experiment": "tta_ensemble_probe",
        "dataset_root": str(dataset_root),
        "manifest": str(manifest_path),
        "trained_bank": str(trained_bank_path),
        "frozen_bank": str(frozen_bank_path),
        "encoder_ckpt": str(ckpt_path),
        "trained_scaler": str(trained_scaler_path),
        "frozen_scaler": str(frozen_scaler_path),
        "n_test": int(len(test_rows)),
        "n_train": n_train,
        "device": str(dev),
        "torch_version": torch.__version__,
        "timing_seconds": {
            "image_decode_preprocess": float(load_seconds),
            "encode_3_views": float(encode_seconds),
            "total": float(time.time() - t_start),
        },
        "bank_reproduction": {
            "deep_trained": {
                "correct": c_t,
                "total": n_t,
                "accuracy": acc_t,
                "misclassified": _wrong_ids(labels, pred_t, display_ids),
            },
            "deep_frozen": {
                "correct": c_f,
                "total": n_f,
                "accuracy": acc_f,
                "misclassified": _wrong_ids(labels, pred_f, display_ids),
            },
        },
        "tta_variants": tta_results,
        "distance_fusion": distance_fusion,
        "feature_concat_fusion": concat_fusion,
        "conclusions": {
            "trained_only_accuracy": trained_only_acc,
            "best_tta_variant": best_tta["variant"],
            "best_tta_accuracy": float(best_tta["accuracy"]),
            "tta_improved_accuracy": bool(float(best_tta["accuracy"]) > trained_only_acc),
            "best_distance_fusion_w_trained": float(best_dist_fusion["w_trained"]),
            "best_distance_fusion_accuracy": float(best_dist_fusion["accuracy"]),
            "distance_fusion_improved_accuracy": bool(float(best_dist_fusion["accuracy"]) > trained_only_acc),
            "best_feature_concat_w_trained": float(best_concat_fusion["w_trained"]),
            "best_feature_concat_accuracy": float(best_concat_fusion["accuracy"]),
            "feature_concat_improved_accuracy": bool(float(best_concat_fusion["accuracy"]) > trained_only_acc),
            "decision": (
                "keep plain single-view 256-d prediction; reject TTA and cross-track fusion "
                "(no TEST accuracy gain)"
                if not (
                    float(best_tta["accuracy"]) > trained_only_acc
                    or float(best_dist_fusion["accuracy"]) > trained_only_acc
                    or float(best_concat_fusion["accuracy"]) > trained_only_acc
                )
                else "at least one variant improved TEST accuracy; review before adoption"
            ),
        },
    }
    _write_json(out_dir / "tta_ensemble_probe.json", summary)
    return summary


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Empirical optimization evaluation (leaf sweep + TTA/ensemble probe)")
    ap.add_argument("--dataset-root", default=None, help="Dataset root with Original_Rose_leaf_Disease_Dataset/")
    ap.add_argument("--artifacts", default="artifacts", help="Artifacts directory (relative to cwd or absolute)")
    ap.add_argument("--out", default=None, help="Output directory (default: <artifacts>/optimization)")
    ap.add_argument("--engine", default=None, help="Path to rose_engine executable (default: auto resolve)")
    ap.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
    ap.add_argument("--leaves", default=LEAF_SIZES_DEFAULT)
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--sizes", default="500")
    ap.add_argument("--skip-leaf", action="store_true")
    ap.add_argument("--skip-tta", action="store_true")
    args = ap.parse_args(argv)

    artifacts = Path(args.artifacts)
    out_dir = Path(args.out) if args.out else artifacts / "optimization"
    out_dir.mkdir(parents=True, exist_ok=True)
    engine = resolve_engine(args.engine)
    bank = artifacts / "features" / "deep_trained" / "features_deep_trained256.bin"
    scaler = artifacts / "validate" / "scaler.bin"

    result: Dict[str, Any] = {}
    if not args.skip_leaf:
        leaves = [int(x) for x in args.leaves.split(",") if x.strip()]
        sweep = run_leaf_sweep(engine, bank, scaler, out_dir, leaves, args.trials, args.sizes)
        result["leaf_size_sweep"] = {
            "json": str(out_dir / "leaf_size_sweep.json"),
            "fastest_leaf_size_observed": sweep["fastest_leaf_size_observed"],
            "fastest_balltree_median_ms": sweep["fastest_balltree_median_ms"],
            "all_equivalence_gates_passed": sweep["all_equivalence_gates_passed"],
            "rows": [
                {
                    "leaf_size": r["leaf_size"],
                    "linear_median_ms": r["linear_median_ms"],
                    "balltree_median_ms": r["balltree_median_ms"],
                    "speedup_linear_over_balltree": r["speedup_linear_over_balltree"],
                    "balltree_avg_dist_calcs": r["balltree_avg_dist_calcs"],
                    "balltree_prune_rate": r["balltree_prune_rate"],
                }
                for r in sweep["rows"]
            ],
        }
    if not args.skip_tta:
        if not args.dataset_root:
            ap.error("--dataset-root is required unless --skip-tta is given")
        tta = run_tta_ensemble(Path(args.dataset_root), artifacts, out_dir, device=args.device)
        result["tta_ensemble_probe"] = {
            "json": str(out_dir / "tta_ensemble_probe.json"),
            "n_test": tta["n_test"],
            "bank_reproduction": tta["bank_reproduction"],
            "conclusions": tta["conclusions"],
        }
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
