"""Online single-image prediction and batch evaluation (drives rose_engine via subprocess)."""
from __future__ import annotations

import datetime
import hashlib
import platform
import random
import socket
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import numpy as np

from .constants import MODE_BALLTREE_HEAP, MODE_NAMES, NUM_CLASSES, SPLIT_TEST
from .data_governance import read_manifest
from .encoder import encode_pil_image, encode_uint8_array, load_encoder
from .engine import run_engine_json
from .features_io import (
    read_csv_dicts,
    read_feature_bank,
    write_json,
    write_query_vec,
)
from .preprocessing import decode_rgb_image, preprocess_file, read_image_bytes


def _parse_filter_pair(filter_pair: Union[str, Sequence[int], None]) -> Optional[Tuple[int, int]]:
    if filter_pair is None:
        return None
    if isinstance(filter_pair, str):
        parts = filter_pair.split(",")
        if len(parts) != 2:
            raise ValueError("--filter-pair must be u,v")
        u, v = int(parts[0]), int(parts[1])
    else:
        seq = list(filter_pair)
        if len(seq) != 2:
            raise ValueError("--filter-pair must be (u, v)")
        u, v = int(seq[0]), int(seq[1])
    if not (0 <= u < NUM_CLASSES and 0 <= v < NUM_CLASSES):
        raise ValueError("filter pair ids must be in 0..4")
    return u, v


def softmax_confidence(pred: Dict[str, Any]) -> Optional[float]:
    """Relative confidence in [0, 1] from a softmax over -d^2 of the top-K neighbors.

    The raw engine score is an unbounded inverse-distance sum (not a probability);
    this converts the neighbour distances into a normalised confidence the UI can
    show as a percentage.
    """
    neighbors = pred.get("neighbors") or []
    if not neighbors:
        return None
    vals = []
    for nb in neighbors:
        try:
            d = float(nb.get("dist"))
        except (TypeError, ValueError):
            continue
        vals.append(-d * d)
    if not vals:
        return None
    m = max(vals)
    exps = [__import__("math").exp(v - m) for v in vals]
    total = sum(exps)
    if total <= 0:
        return None
    # Weight by vote share of the predicted label among the K neighbours.
    pred_label = pred.get("pred_label")
    votes = pred.get("votes") or []
    share = 0.0
    k_used = pred.get("k_used") or len(neighbors)
    try:
        share = float(votes[int(pred_label)]) / max(1.0, float(k_used))
    except (TypeError, ValueError, IndexError):
        share = 0.0
    # Combine distance-softmax mass of the winning class with its vote share.
    win_mass = 0.0
    for nb, e in zip(neighbors, exps):
        try:
            if int(nb.get("label")) == int(pred_label):
                win_mass += e / total
        except (TypeError, ValueError):
            continue
    return max(0.0, min(1.0, 0.5 * win_mass + 0.5 * share))


def assess_rejection(
    pred: Dict[str, Any],
    tau_abs: Optional[float],
    tau_ratio: Optional[float],
) -> Dict[str, Any]:
    """Open-set rejection assessment from the top-2 neighbour distances.

    ``tau_abs``   : reject when the top-1 distance exceeds this absolute bound.
    ``tau_ratio`` : reject when d1/d2 exceeds this ratio (d2 = second-nearest
                    neighbour of a *different* class; large ratios mean the
                    query sits deep inside one class with no competition).
    Both thresholds are calibrated on the VAL split (see
    ``scripts/calibrate_reject_thresholds.py``) and default to None (closed-set).
    """
    neighbors = pred.get("neighbors") or []
    d1 = None
    d2_other = None
    if neighbors:
        try:
            d1 = float(neighbors[0].get("dist"))
        except (TypeError, ValueError):
            d1 = None
        top_label = neighbors[0].get("label")
        for nb in neighbors[1:]:
            try:
                if int(nb.get("label")) != int(top_label):
                    d2_other = float(nb.get("dist"))
                    break
            except (TypeError, ValueError):
                continue
    rejected = False
    reason = None
    if tau_abs is not None and d1 is not None and d1 > float(tau_abs):
        rejected = True
        reason = f"top1_dist={d1:.4f} > tau_abs={float(tau_abs):.4f}"
    if (
        not rejected
        and tau_ratio is not None
        and d1 is not None
        and d2_other is not None
        and d2_other > 0
    ):
        ratio = d1 / d2_other
        if ratio > float(tau_ratio):
            rejected = True
            reason = f"top1/top2={ratio:.4f} > tau_ratio={float(tau_ratio):.4f}"
    return {
        "rejected": bool(rejected),
        "reason": reason,
        "top1_dist": d1,
        "top2_dist_other_class": d2_other,
        "tau_abs": tau_abs,
        "tau_ratio": tau_ratio,
    }


def load_reject_thresholds(
    path: Optional[Union[str, Path]] = None,
    train_bank: Optional[Union[str, Path]] = None,
) -> Dict[str, Any]:
    """Load calibrated rejection thresholds (see scripts/calibrate_reject_thresholds.py).

    Search order: explicit ``path`` -> ``$ROSE_REJECT_THRESHOLDS`` ->
    ``<train_bank>/../../validate/reject_thresholds.json`` ->
    ``<cwd>/artifacts/validate/reject_thresholds.json`` ->
    ``<package_dir>/../artifacts/validate/reject_thresholds.json`` (source tree).
    Returns ``{}`` (closed-set, no rejection) when no calibration file is found.
    """
    import json as _json
    import os as _os

    candidates: List[Path] = []
    if path is not None:
        candidates.append(Path(path))
    env = _os.environ.get("ROSE_REJECT_THRESHOLDS")
    if env:
        candidates.append(Path(env))
    if train_bank is not None:
        bank_path = Path(train_bank)
        # <artifacts>/features/<track>/bank.bin -> <artifacts>/validate/...
        for anc in (bank_path.parent.parent, bank_path.parent.parent.parent):
            candidates.append(anc / "validate" / "reject_thresholds.json")
    candidates.append(Path("artifacts") / "validate" / "reject_thresholds.json")
    # Source-tree fallback: works regardless of the current working directory
    # (e.g. the console runs the CLI with cwd = dist/app, not the repo root).
    _repo_root = Path(__file__).resolve().parent.parent
    candidates.append(_repo_root / "artifacts" / "validate" / "reject_thresholds.json")
    for cand in candidates:
        try:
            if cand.is_file():
                d = _json.loads(cand.read_text(encoding="utf-8"))
                if isinstance(d, dict):
                    return {k: d.get(k) for k in ("tau_abs", "tau_ratio", "source", "percentile") if k in d}
        except Exception:
            continue
    return {}


def _safe_sha256(path: Path) -> Optional[str]:
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def predict_one(
    image: Union[str, Path],
    encoder_ckpt: Union[str, Path],
    train_bank: Union[str, Path],
    scaler: Union[str, Path],
    k: int = 5,
    beta: float = 0.5,
    retrieval_mode: str = "balltree",
    trace_out: Optional[Union[str, Path]] = None,
    compare_modes: bool = False,
    out_json: Optional[Union[str, Path]] = None,
    figure_out: Optional[Union[str, Path]] = None,
    engine: Optional[str] = None,
    include_aug: int = 1,
    leaf_size: int = 16,
    device: str = "auto",
) -> Dict[str, Any]:
    """Path-free online single-image prediction: bytes -> RGB -> 256-d -> C11 predict-one."""
    if int(leaf_size) < 1:
        raise ValueError("leaf_size must be >= 1")
    image_path = Path(image)
    img = decode_rgb_image(read_image_bytes(image_path))  # path/name dropped here
    bundle = load_encoder(encoder_ckpt, device=device)
    vec = encode_pil_image(bundle, img)

    with tempfile.TemporaryDirectory(prefix="rose_predict_one_") as td:
        qpath = Path(td) / "QUERY_VEC_BIN.bin"
        write_query_vec(qpath, vec)
        args = [
            "predict-one",
            "--train-bank",
            str(train_bank),
            "--scaler",
            str(scaler),
            "--query-bin",
            str(qpath),
            "--k",
            str(int(k)),
            "--beta",
            repr(float(beta)),
            "--mode",
            str(retrieval_mode),
            "--include-aug",
            str(int(include_aug)),
            "--leaf-size",
            str(int(leaf_size)),
        ]
        if compare_modes:
            args.append("--compare-modes")
        pred = run_engine_json(args, engine=engine)
        trace_path = None
        if trace_out is not None:
            trace_path = Path(trace_out)
            trace_path.parent.mkdir(parents=True, exist_ok=True)
            run_engine_json(
                [
                    "trace-one",
                    "--bank",
                    str(train_bank),
                    "--scaler",
                    str(scaler),
                    "--query-bin",
                    str(qpath),
                    "--k",
                    str(int(k)),
                    "--beta",
                    repr(float(beta)),
                    "--mode",
                    str(retrieval_mode),
                    "--include-aug",
                    str(int(include_aug)),
                    "--leaf-size",
                    str(int(leaf_size)),
                    "--out",
                    str(trace_path),
                ],
                engine=engine,
            )

    conf = softmax_confidence(pred)
    thresholds = load_reject_thresholds(train_bank=train_bank)
    reject = assess_rejection(pred, thresholds.get("tau_abs"), thresholds.get("tau_ratio"))
    if conf is not None:
        pred["confidence"] = float(conf)
    pred["rejection"] = reject
    pred["closed_set_note"] = (
        "本模型为封闭集 5 类分类（黑斑病/霜霉病/干叶/健康叶/虫孔），"
        "置信度与拒识仅作参考；疑似非玫瑰叶图片请人工复核"
    )

    result: Dict[str, Any] = {
        "image": str(image_path),
        "encoder_ckpt": str(encoder_ckpt),
        "train_bank": str(train_bank),
        "scaler": str(scaler),
        "k": int(k),
        "beta": float(beta),
        "leaf_size": int(leaf_size),
        "retrieval_mode": str(retrieval_mode),
        "query_vector": [float(x) for x in vec],
        "query_vector_norm": float(np.linalg.norm(vec.astype(np.float64))),
        "prediction": pred,
        "trace_out": str(trace_path) if trace_path is not None else None,
    }
    if figure_out is not None:
        from . import plots

        fig_path = plots.plot_single_prediction(pred, str(image_path), figure_out)
        result["figure"] = str(fig_path)
    if out_json is not None:
        write_json(out_json, result)
    return result


def predict_batch(
    feature_bank: Union[str, Path],
    manifest: Union[str, Path],
    k: int,
    beta: float,
    retrieval_mode: str = "balltree",
    out_dir: Union[str, Path] = "artifacts/predict_batch",
    filter_pair: Union[str, Sequence[int], None] = None,
    scaler: Optional[Union[str, Path]] = None,
    verify_online_subset: int = 0,
    dataset_root: Optional[Union[str, Path]] = None,
    encoder_ckpt: Optional[Union[str, Path]] = None,
    engine: Optional[str] = None,
    include_aug: int = 1,
    device: str = "auto",
) -> Dict[str, Any]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    fit: Optional[Dict[str, Any]] = None
    if scaler is None:
        scaler_path = out / "scaler.bin"
        fit = run_engine_json(
            [
                "fit-scaler",
                "--train-bank",
                str(feature_bank),
                "--include-aug",
                str(int(include_aug)),
                "--fisher",
                "1",
                "--out",
                str(scaler_path),
            ],
            engine=engine,
        )
    else:
        scaler_path = Path(scaler)

    pred_csv = out / "pred_test.csv"
    cm_csv = out / "confusion_matrix_test.csv"
    errors_csv = out / "misclassified_test.csv"
    args = [
        "predict-batch",
        "--bank",
        str(feature_bank),
        "--scaler",
        str(scaler_path),
        "--split",
        "test",
        "--k",
        str(int(k)),
        "--beta",
        repr(float(beta)),
        "--mode",
        str(retrieval_mode),
        "--include-aug",
        str(int(include_aug)),
        "--out-pred",
        str(pred_csv),
        "--out-cm",
        str(cm_csv),
        "--out-errors",
        str(errors_csv),
    ]
    pair = _parse_filter_pair(filter_pair)
    pair_csv = None
    if pair is not None:
        pair_csv = out / f"filter_pair_{pair[0]}_{pair[1]}.csv"
        args += ["--filter-pair", f"{pair[0]},{pair[1]}", "--out-pair", str(pair_csv)]
    pb = run_engine_json(args, engine=engine)
    # Record provenance so the console can distinguish a live run from a
    # historical artifact shipped with the repository.
    try:
        _mh = hashlib.sha256(Path(manifest).read_bytes()).hexdigest()
    except Exception:
        _mh = None
    pb["provenance"] = {
        "generated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "host": socket.gethostname(),
        "platform": platform.platform(),
        "manifest": str(manifest),
        "manifest_sha256": _mh,
        "dataset_root": str(dataset_root) if dataset_root else None,
        "encoder_ckpt": str(encoder_ckpt) if encoder_ckpt else None,
        "feature_bank": str(feature_bank),
        "feature_bank_sha256": _safe_sha256(Path(feature_bank)),
        "device": str(device),
        "k": int(k),
        "beta": float(beta),
        "mode": str(retrieval_mode),
        "python": platform.python_version(),
    }
    write_json(out / "predict_batch.json", pb)

    graph_json = out / "confusion_graph.json"
    graph = run_engine_json(
        ["graph-analyze", "--cm-csv", str(cm_csv), "--out", str(graph_json)], engine=engine
    )
    write_json(out / "graph_analyze.json", graph)

    # --- CM conservation checks against manifest TEST rows -------------------
    manifest_rows = read_manifest(manifest)
    test_rows = [r for r in manifest_rows if str(r["split"]).upper() == "TEST"]
    expected_counts = [0] * NUM_CLASSES
    for r in test_rows:
        lb = int(r["label_id"])
        if 0 <= lb < NUM_CLASSES:
            expected_counts[lb] += 1
    cm = [[int(v) for v in row] for row in pb["confusion_matrix"]]
    row_totals = [int(sum(row)) for row in cm]
    cm_total = int(sum(row_totals))
    diag_sum = int(sum(cm[i][i] for i in range(NUM_CLASSES)))
    accuracy_from_cm = (diag_sum / cm_total) if cm_total > 0 else 0.0
    checks = {
        "row_totals_match_manifest_test": row_totals == expected_counts,
        "total_matches_manifest_test": cm_total == len(test_rows),
        "accuracy_matches_cm": abs(accuracy_from_cm - float(pb["accuracy"])) <= 1e-12,
        "graph_conservation_ok": bool(graph.get("conservation_ok", False)),
        "graph_misclassified_matches_cm": int(graph.get("total_misclassified", -1)) == (cm_total - diag_sum),
    }
    verification = {
        "manifest_test_counts": expected_counts,
        "manifest_test_total": len(test_rows),
        "cm_row_totals": row_totals,
        "cm_total": cm_total,
        "cm_correct": diag_sum,
        "accuracy_from_cm": accuracy_from_cm,
        "accuracy_reported": float(pb["accuracy"]),
        "checks": checks,
        "passed": all(bool(v) for v in checks.values()),
    }
    write_json(out / "cm_verification.json", verification)
    if not verification["passed"]:
        raise RuntimeError(f"confusion matrix verification failed: {checks}")

    # --- Optional online/offline consistency check ---------------------------
    online_json = None
    online_passed = None
    if int(verify_online_subset) > 0 and len(test_rows) > 0:
        if dataset_root is None or encoder_ckpt is None:
            raise ValueError("--verify-online-subset requires --dataset-root and --encoder-ckpt")
        n = min(int(verify_online_subset), len(test_rows))
        rng = random.Random(42)
        chosen = rng.sample(test_rows, n)
        bank_data = read_feature_bank(feature_bank)
        id_to_row = {int(sid): i for i, sid in enumerate(bank_data["sample_ids"].tolist())}
        pred_rows = {int(r["sample_id"]): r for r in read_csv_dicts(pred_csv)}
        bundle = load_encoder(encoder_ckpt, device=device)
        details: List[Dict[str, Any]] = []
        with tempfile.TemporaryDirectory(prefix="rose_online_check_") as td:
            for idx, row in enumerate(chosen):
                sid = int(row["sample_id"])
                rel = row["rel_image_key"]
                rgb = preprocess_file(Path(dataset_root) / rel)
                online_vec = encode_uint8_array(bundle, rgb)
                bank_vec = bank_data["features"][id_to_row[sid]]
                max_abs = float(np.max(np.abs(online_vec.astype(np.float64) - bank_vec.astype(np.float64))))
                q_on = Path(td) / f"q_online_{idx}.bin"
                q_off = Path(td) / f"q_offline_{idx}.bin"
                write_query_vec(q_on, online_vec)
                write_query_vec(q_off, bank_vec)
                common = [
                    "predict-one",
                    "--train-bank",
                    str(feature_bank),
                    "--scaler",
                    str(scaler_path),
                    "--k",
                    str(int(k)),
                    "--beta",
                    repr(float(beta)),
                    "--mode",
                    str(retrieval_mode),
                    "--include-aug",
                    str(int(include_aug)),
                ]
                p_on = run_engine_json(common + ["--query-bin", str(q_on)], engine=engine)
                p_off = run_engine_json(common + ["--query-bin", str(q_off)], engine=engine)
                on_ids = [int(x["sample_id"]) for x in p_on["neighbors"]]
                off_ids = [int(x["sample_id"]) for x in p_off["neighbors"]]
                batch_pred = int(pred_rows[sid]["pred_label"]) if sid in pred_rows else -999
                details.append(
                    {
                        "sample_id": sid,
                        "display_id": row["display_id"],
                        "rel_image_key": rel,
                        "feature_max_abs_diff": max_abs,
                        "feature_ok": bool(max_abs < 1e-5),
                        "online_pred_label": int(p_on["pred_label"]),
                        "offline_vec_pred_label": int(p_off["pred_label"]),
                        "batch_pred_label": batch_pred,
                        "online_topk_ids": on_ids,
                        "offline_topk_ids": off_ids,
                        "pred_match": bool(
                            int(p_on["pred_label"]) == int(p_off["pred_label"])
                            and int(p_on["pred_label"]) == batch_pred
                        ),
                        "topk_match": bool(on_ids == off_ids),
                    }
                )
        online_passed = all(
            d["feature_ok"] and d["pred_match"] and d["topk_match"] for d in details
        )
        online_json = out / "online_offline_consistency.json"
        write_json(
            online_json,
            {
                "samples_checked": len(details),
                "feature_tolerance": 1e-5,
                "passed": online_passed,
                "rows": details,
            },
        )
        if not online_passed:
            raise RuntimeError("online/offline consistency check failed")

    return {
        "out_dir": str(out),
        "fit_scaler": fit,
        "scaler_bin": str(scaler_path),
        "pred_csv": str(pred_csv),
        "cm_csv": str(cm_csv),
        "misclassified_csv": str(errors_csv),
        "graph_json": str(graph_json),
        "pair_csv": str(pair_csv) if pair_csv is not None else None,
        "predict_batch": pb,
        "graph_analyze": graph,
        "cm_verification": verification,
        "online_offline_json": str(online_json) if online_json is not None else None,
        "online_offline_passed": online_passed,
    }
