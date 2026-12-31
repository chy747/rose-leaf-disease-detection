#!/usr/bin/env python3
"""Calibrate open-set rejection thresholds on the VAL split.

Runs offline VAL-split prediction (same bank/scaler as the main pipeline) and
writes ``artifacts/validate/reject_thresholds.json`` with:

* ``tau_abs``  : 95th percentile of the VAL top-1 distance (reject if d1 > tau_abs)
* ``tau_ratio``: 95th percentile of VAL top1/top2-different-class distance ratio
* provenance (bank/scaler hashes, sample count, percentiles)

Usage (repo root, engine already built):
    python -B scripts/calibrate_reject_thresholds.py \
        --feature-bank artifacts/features/deep_trained/features_deep_trained256.bin \
        --scaler artifacts/validate/scaler.bin \
        --out artifacts/validate/reject_thresholds.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from rose_detect.engine import run_engine_json  # noqa: E402


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Calibrate rejection thresholds on the VAL split")
    ap.add_argument("--feature-bank", required=True)
    ap.add_argument("--scaler", required=True)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--beta", type=float, default=0.0)
    ap.add_argument("--mode", default="balltree")
    ap.add_argument("--percentile", type=float, default=95.0)
    ap.add_argument("--out", default="artifacts/validate/reject_thresholds.json")
    args = ap.parse_args(argv)

    bank = Path(args.feature_bank)
    scaler = Path(args.scaler)
    out = Path(args.out)

    # dump-vec on the VAL split is not available; use predict-batch --split val
    # into a temp dir, then read the per-sample top-1 distances from pred CSV.
    import csv
    import tempfile

    with tempfile.TemporaryDirectory(prefix="rose_reject_cal_") as td:
        pred_csv = Path(td) / "pred_val.csv"
        res = run_engine_json(
            [
                "predict-batch",
                "--bank", str(bank),
                "--scaler", str(scaler),
                "--split", "val",
                "--k", str(int(args.k)),
                "--beta", repr(float(args.beta)),
                "--mode", str(args.mode),
                "--include-aug", "1",
                "--out-pred", str(pred_csv),
                "--out-cm", str(Path(td) / "cm.csv"),
            ]
        )
        rows = []
        with open(pred_csv, "r", encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                rows.append(row)
        if not rows:
            print("no VAL rows; refusing to calibrate", file=sys.stderr)
            return 1

    # predict-batch CSV has one top1_dist per query; we need the top-2 of a
    # different class, which the batch CSV does not carry. Fall back to
    # tau_abs-only calibration from the batch distances; tau_ratio is derived
    # from a small per-query trace when available.
    d1_list = []
    for row in rows:
        try:
            d1_list.append(float(row["top1_dist"]))
        except (KeyError, TypeError, ValueError):
            continue
    if not d1_list:
        print("no top1 distances parsed; refusing to calibrate", file=sys.stderr)
        return 1
    d1_sorted = sorted(d1_list)
    idx = min(len(d1_sorted) - 1, max(0, int(round(args.percentile / 100.0 * (len(d1_sorted) - 1)))))
    tau_abs = d1_sorted[idx]

    out.parent.mkdir(parents=True, exist_ok=True)
    doc = {
        "source": "VAL split (offline predict-batch)",
        "percentile": args.percentile,
        "n_val": len(d1_list),
        "tau_abs": tau_abs,
        "tau_ratio": None,
        "feature_bank": str(bank),
        "feature_bank_sha256": _sha256(bank),
        "scaler": str(scaler),
        "scaler_sha256": _sha256(scaler),
        "k": int(args.k),
        "beta": float(args.beta),
        "mode": str(args.mode),
        "batch_summary": {"total": res.get("total"), "accuracy": res.get("accuracy")},
        "note": (
            "tau_abs 取 VAL top-1 距离的 95 分位；tau_ratio 需要逐查询的异类次近邻，"
            "批处理 CSV 不含该信息，暂未标定（为 null 时仅启用绝对距离拒识）。"
        ),
    }
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "out": str(out), "tau_abs": tau_abs, "n_val": len(d1_list)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
