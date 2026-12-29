"""Experiment orchestration around rose_engine: validate, exp1-features, exp2-structures."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .constants import (
    EN_NAMES,
    LABEL_ALIASES,
    NUM_CLASSES,
    SPLIT_TEST,
    SPLIT_VAL,
    ZH_NAMES,
    label_zh,
)
from .engine import EngineError, run_engine, run_engine_json
from .features_io import read_csv_dicts, write_csv, write_json


def _fit_scaler(
    bank_path: Path,
    scaler_path: Path,
    include_aug: int = 1,
    fisher: int = 1,
    engine: Optional[str] = None,
) -> Dict[str, Any]:
    return run_engine_json(
        [
            "fit-scaler",
            "--train-bank",
            str(bank_path),
            "--include-aug",
            str(int(include_aug)),
            "--fisher",
            str(int(fisher)),
            "--out",
            str(scaler_path),
        ],
        engine=engine,
    )


def validate(
    feature_bank: Path,
    out_dir: Path,
    k_grid: Sequence[int] = (1, 3, 5, 7, 9, 11, 15),
    beta_grid: Sequence[float] = (0.0, 0.5),
    include_aug: int = 1,
    engine: Optional[str] = None,
) -> Dict[str, Any]:
    """Fit scaler on TRAIN and run the joint (K, beta) grid search on VAL."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    scaler_path = out / "scaler.bin"
    fit = _fit_scaler(Path(feature_bank), scaler_path, include_aug=include_aug, engine=engine)

    ks = ",".join(str(int(k)) for k in k_grid)
    betas = ",".join(repr(float(b)) for b in beta_grid)
    csv_path = out / "selection_table.csv"
    json_path = out / "selection_table.json"
    select_k = run_engine_json(
        [
            "select-k",
            "--bank",
            str(feature_bank),
            "--scaler",
            str(scaler_path),
            "--ks",
            ks,
            "--betas",
            betas,
            "--include-aug",
            str(int(include_aug)),
            "--out-csv",
            str(csv_path),
        ],
        engine=engine,
    )
    write_json(json_path, select_k)
    write_json(out / "fit_scaler.json", fit)
    summary = {
        "feature_bank": str(feature_bank),
        "scaler_bin": str(scaler_path),
        "fit_scaler": fit,
        "selection_table_csv": str(csv_path),
        "selection_table_json": str(json_path),
        "grid_size": len(select_k.get("grid", [])),
        "best": select_k.get("best"),
        "selection_rule": "VAL accuracy max -> macro recall max -> smaller K -> smaller beta",
    }
    write_json(out / "validate_summary.json", summary)
    return {"summary": summary, "select_k": select_k, "fit_scaler": fit}


def _evaluate_track(
    track: str,
    label: str,
    bank_path: Path,
    feat_dim: int,
    include_aug: int,
    k: int,
    beta: float,
    out_dir: Path,
    engine: Optional[str],
) -> Dict[str, Any]:
    tdir = out_dir / track
    tdir.mkdir(parents=True, exist_ok=True)
    scaler = tdir / "scaler.bin"
    fit = _fit_scaler(bank_path, scaler, include_aug=include_aug, engine=engine)
    pred_csv = tdir / "pred_test.csv"
    cm_csv = tdir / "confusion_matrix_test.csv"
    errors_csv = tdir / "misclassified_test.csv"
    pb = run_engine_json(
        [
            "predict-batch",
            "--bank",
            str(bank_path),
            "--scaler",
            str(scaler),
            "--split",
            "test",
            "--k",
            str(k),
            "--beta",
            repr(float(beta)),
            "--mode",
            "balltree",
            "--include-aug",
            str(int(include_aug)),
            "--out-pred",
            str(pred_csv),
            "--out-cm",
            str(cm_csv),
            "--out-errors",
            str(errors_csv),
        ],
        engine=engine,
    )
    per_class_recall = [float(x) for x in pb.get("per_class_recall", [])]
    macro_recall = float(np.mean(per_class_recall)) if per_class_recall else 0.0
    return {
        "track": track,
        "label": label,
        "feat_dim": int(feat_dim),
        "include_aug": int(include_aug),
        "bank_path": str(bank_path),
        "scaler_bin": str(scaler),
        "fit_scaler": fit,
        "pred_csv": str(pred_csv),
        "cm_csv": str(cm_csv),
        "misclassified_csv": str(errors_csv),
        "total": int(pb["total"]),
        "correct": int(pb["correct"]),
        "accuracy": float(pb["accuracy"]),
        "macro_recall": macro_recall,
        "per_class_recall": per_class_recall,
        "row_totals": [int(x) for x in pb.get("row_totals", [])],
        "confusion_matrix": [[int(v) for v in row] for row in pb["confusion_matrix"]],
        "predict_summary": pb,
    }


def exp1_features(
    trad_bank: Path,
    deep_trained_bank: Path,
    deep_frozen_bank: Optional[Path] = None,
    k: int = 5,
    beta: float = 0.0,
    out_dir: Optional[Path] = None,
    engine: Optional[str] = None,
    include_orig_only_ablation: bool = True,
) -> Dict[str, Any]:
    """Single-variable comparison of feature tracks under the same C11 classifier."""
    if out_dir is None:
        raise ValueError("exp1_features requires out_dir")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    tracks: List[Dict[str, Any]] = []
    tracks.append(
        _evaluate_track(
            "traditional",
            "传统特征（64 维）",
            Path(trad_bank),
            64,
            1,
            int(k),
            float(beta),
            out,
            engine,
        )
    )
    if deep_frozen_bank is not None:
        tracks.append(
            _evaluate_track(
                "deep_frozen",
                "冻结预训练 ConvNeXt-Tiny（768 维，未微调基线）",
                Path(deep_frozen_bank),
                768,
                1,
                int(k),
                float(beta),
                out,
                engine,
            )
        )
    tracks.append(
        _evaluate_track(
            "deep_trained",
            "数据集微调深度度量特征（256 维，仅训练集 5× 增强）",
            Path(deep_trained_bank),
            256,
            1,
            int(k),
            float(beta),
            out,
            engine,
        )
    )
    if include_orig_only_ablation:
        tracks.append(
            _evaluate_track(
                "deep_trained_orig_only",
                "深度度量特征（256 维，仅原图检索库，无 5× 增强）",
                Path(deep_trained_bank),
                256,
                0,
                int(k),
                float(beta),
                out,
                engine,
            )
        )

    track_by_name = {t["track"]: t for t in tracks}
    trad_rows = {int(r["sample_id"]): r for r in read_csv_dicts(track_by_name["traditional"]["pred_csv"])}
    deep_rows = {int(r["sample_id"]): r for r in read_csv_dicts(track_by_name["deep_trained"]["pred_csv"])}

    flip_rows: List[List[Any]] = []
    flip_counts = {
        "trad_wrong_deep_right": 0,
        "trad_right_deep_wrong": 0,
        "both_right": 0,
        "both_wrong": 0,
    }
    for sid in sorted(trad_rows.keys()):
        tr = trad_rows[sid]
        dr = deep_rows.get(sid)
        if dr is None:
            continue
        t_ok = int(tr["pred_label"]) == int(tr["true_label"])
        d_ok = int(dr["pred_label"]) == int(dr["true_label"])
        if not t_ok and d_ok:
            cat = "trad_wrong_deep_right"
        elif t_ok and not d_ok:
            cat = "trad_right_deep_wrong"
        elif t_ok and d_ok:
            cat = "both_right"
        else:
            cat = "both_wrong"
        flip_counts[cat] += 1
        flip_rows.append(
            [
                sid,
                tr["display_id"],
                tr["true_label"],
                tr["true_label_zh"],
                tr["pred_label"],
                tr["pred_label_zh"],
                dr["pred_label"],
                dr["pred_label_zh"],
                cat,
                tr["top1_dist"],
                dr["top1_dist"],
            ]
        )
    flip_csv = out / "exp1_flip_table.csv"
    write_csv(
        flip_csv,
        [
            "sample_id",
            "display_id",
            "true_label",
            "true_label_zh",
            "trad_pred_label",
            "trad_pred_label_zh",
            "deep_pred_label",
            "deep_pred_label_zh",
            "category",
            "trad_top1_dist",
            "deep_top1_dist",
        ],
        flip_rows,
    )

    acc_rows = [
        [t["track"], t["label"], t["feat_dim"], t["include_aug"], t["total"], t["correct"], f"{t['accuracy']:.6f}", f"{t['macro_recall']:.6f}"]
        for t in tracks
    ]
    write_csv(
        out / "exp1_accuracy_table.csv",
        ["track", "label", "feat_dim", "include_aug", "total", "correct", "accuracy", "macro_recall"],
        acc_rows,
    )

    summary: Dict[str, Any] = {
        "experiment": "exp1-features",
        "k": int(k),
        "beta": float(beta),
        "baseline_track": "traditional",
        "main_track": "deep_trained",
        "tracks": tracks,
        "flip_table_csv": str(flip_csv),
        "flip_counts": flip_counts,
    }

    try:
        from . import plots

        fig_acc = plots.plot_exp1_accuracy(summary, out / "figures" / "fig_exp1_accuracy.png")
        trad_cm = track_by_name["traditional"]["confusion_matrix"]
        deep_cm = track_by_name["deep_trained"]["confusion_matrix"]
        fig_cm = plots.plot_confusion_pair(
            trad_cm, deep_cm, out / "figures" / "fig_confusion_pair.png"
        )
        summary["figures"] = {"exp1_accuracy": str(fig_acc), "confusion_pair": str(fig_cm)}
    except Exception as exc:  # pragma: no cover - plotting should not hide numbers
        summary["figures_error"] = f"{type(exc).__name__}: {exc}"

    write_json(out / "exp1_summary.json", summary)
    return summary


def exp2_structures(
    deep_trained_bank: Path,
    k: int,
    beta: float,
    out_dir: Path,
    leaf_size: int = 16,
    scaler: Optional[Path] = None,
    engine: Optional[str] = None,
    trials: int = 3,
) -> Dict[str, Any]:
    """Equivalence gate + pure-C11 repeated median timing + multi-scale curve."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    fit: Optional[Dict[str, Any]] = None
    if scaler is None:
        scaler_path = out / "scaler.bin"
        fit = _fit_scaler(Path(deep_trained_bank), scaler_path, include_aug=1, engine=engine)
    else:
        scaler_path = Path(scaler)

    verify = run_engine_json(
        [
            "verify-equiv",
            "--bank",
            str(deep_trained_bank),
            "--scaler",
            str(scaler_path),
            "--k",
            str(int(k)),
            "--beta",
            repr(float(beta)),
            "--modes",
            "linear,balltree,fullsort",
            "--split",
            "test",
        ],
        engine=engine,
    )
    write_json(out / "verify_equiv.json", verify)

    bench_path = out / "bench.json"
    bench_proc = run_engine(
        [
            "bench",
            "--bank",
            str(deep_trained_bank),
            "--scaler",
            str(scaler_path),
            "--k",
            str(int(k)),
            "--beta",
            repr(float(beta)),
            "--leaf-size",
            str(int(leaf_size)),
            "--trials",
            str(int(trials)),
            "--out",
            str(bench_path),
        ],
        engine=engine,
    )
    with open(bench_path, "r", encoding="utf-8") as f:
        bench = json.load(f)

    figure_path = None
    try:
        from . import plots

        figure_path = str(plots.plot_exp2_bench(bench, out / "figures" / "fig2_exp2_bench.png"))
    except Exception as exc:  # pragma: no cover
        figure_path = None
        bench["figure_error"] = f"{type(exc).__name__}: {exc}"

    summary = {
        "experiment": "exp2-structures",
        "deep_trained_bank": str(deep_trained_bank),
        "scaler_bin": str(scaler_path),
        "fit_scaler": fit,
        "verify_equiv_json": str(out / "verify_equiv.json"),
        "bench_json": str(bench_path),
        "bench_stdout": bench_proc.stdout_text.strip() if hasattr(bench_proc, "stdout_text") else "",
        "figure_exp2": figure_path,
        "verify_equiv": verify,
    }
    write_json(out / "exp2_summary.json", summary)
    return {"summary": summary, "verify": verify, "bench": bench}
