#!/usr/bin/env python3
"""Run the full training + testing pipeline inside an isolated distribution.

The distribution is the one created by ``scripts/build_dist.py``: the launcher
``rose-detect.cmd`` / ``rose-detect.sh`` runs ``python -I bootstrap.py`` and
forces ``ROSE_ENGINE`` to ``<dist>/engine/rose_engine[.exe]``.
This script invokes exactly the same
``runtime_python -I bootstrap.py <subcommand> ...`` entry point for every step,
routes all outputs to ``<dist>/run/artifacts`` and writes a complete
``<dist>/run/pipeline_summary.json`` with every command, exit code, elapsed
time and parsed key metrics.

Usage::

    python scripts/run_dist_pipeline.py --dist-dir <DIST_DIR> \
        --dataset-root "<DATASET_ROOT>" --device cuda --train-mode full
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def run_step(
    seq: int,
    name: str,
    runtime_python: str,
    bootstrap: Path,
    args: Sequence[Any],
    log_dir: Path,
    timeout: float,
) -> Dict[str, Any]:
    log_dir.mkdir(parents=True, exist_ok=True)
    stdout_path = log_dir / f"{seq:02d}_{name}.out"
    stderr_path = log_dir / f"{seq:02d}_{name}.err"
    cmd = [runtime_python, "-I", str(bootstrap)] + [str(a) for a in args]
    print(f"[dist-pipeline] step {seq:02d} {name}: {' '.join(cmd)}", flush=True)
    t0 = time.time()
    with open(stdout_path, "w", encoding="utf-8", newline="\n") as fo, open(
        stderr_path, "w", encoding="utf-8", newline="\n"
    ) as fe:
        proc = subprocess.run(cmd, stdout=fo, stderr=fe, timeout=timeout)
    elapsed = time.time() - t0
    record = {
        "seq": seq,
        "name": name,
        "cmd": cmd,
        "returncode": int(proc.returncode),
        "elapsed_sec": round(elapsed, 3),
        "stdout_log": str(stdout_path),
        "stderr_log": str(stderr_path),
        "stdout_bytes": stdout_path.stat().st_size if stdout_path.is_file() else 0,
        "stderr_bytes": stderr_path.stat().st_size if stderr_path.is_file() else 0,
    }
    print(f"[dist-pipeline] step {seq:02d} {name}: exit={proc.returncode} elapsed={elapsed:.1f}s", flush=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"step {seq:02d} {name} failed with exit {proc.returncode}; see {stderr_path} / {stdout_path}"
        )
    return record


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Run full pipeline inside an isolated dist directory")
    ap.add_argument("--dist-dir", required=True)
    ap.add_argument("--dataset-root", required=True)
    ap.add_argument("--device", default="cuda", choices=["auto", "cpu", "cuda"])
    ap.add_argument("--train-mode", default="full", choices=["full", "neck-only"])
    ap.add_argument("--epochs-warmup", type=int, default=5)
    ap.add_argument("--epochs-finetune", type=int, default=25)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--extract-batch-size", type=int, default=64)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--patience", type=int, default=6)
    ap.add_argument("--run-dir-name", default="run")
    ap.add_argument("--timeout-per-step", type=float, default=7200.0)
    args = ap.parse_args(argv)

    dist_dir = Path(args.dist_dir).resolve()
    manifest_path = dist_dir / "dist_manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"dist manifest not found: {manifest_path}")
    manifest = read_json(manifest_path)
    runtime_python = str(manifest["isolation"]["runtime_python"])
    bootstrap = Path(manifest["isolation"]["bootstrap"])
    dataset_root = Path(args.dataset_root).resolve()
    if not dataset_root.is_dir():
        raise SystemExit(f"dataset root not found: {dataset_root}")

    run_root = dist_dir / args.run_dir_name
    artifacts = run_root / "artifacts"
    logs = run_root / "logs"
    artifacts.mkdir(parents=True, exist_ok=True)
    logs.mkdir(parents=True, exist_ok=True)

    steps: List[Dict[str, Any]] = []
    seq = 0

    def step(name: str, step_args: Sequence[Any], timeout: Optional[float] = None) -> Dict[str, Any]:
        nonlocal seq
        seq += 1
        rec = run_step(
            seq,
            name,
            runtime_python,
            bootstrap,
            step_args,
            logs,
            args.timeout_per_step if timeout is None else timeout,
        )
        steps.append(rec)
        return rec

    print(f"[dist-pipeline] dist_dir={dist_dir}", flush=True)
    print(f"[dist-pipeline] runtime_python={runtime_python}", flush=True)
    print(f"[dist-pipeline] dataset_root={dataset_root}", flush=True)
    print(f"[dist-pipeline] artifacts={artifacts}", flush=True)

    # 1) data governance + train-only 5x augmentation
    step(
        "prepare_data",
        [
            "prepare-data",
            "--dataset-root", str(dataset_root),
            "--out-dir", str(artifacts / "work_data"),
            "--seed", str(args.seed),
            "--ratios", "0.7", "0.1", "0.2",
            "--aug-factor", "5",
        ],
    )
    manifest_csv = artifacts / "work_data" / "split_manifest.csv"

    # 2) train encoder (full GPU or CPU neck-only fallback)
    step(
        "train_encoder",
        [
            "train-encoder",
            "--dataset-root", str(dataset_root),
            "--manifest", str(manifest_csv),
            "--out-dir", str(artifacts / "train_encoder"),
            "--seed", str(args.seed),
            "--device", args.device,
            "--train-mode", args.train_mode,
            "--epochs-warmup", str(args.epochs_warmup),
            "--epochs-finetune", str(args.epochs_finetune),
            "--batch-size", str(args.batch_size),
            "--patience", str(args.patience),
        ],
    )
    ckpt = artifacts / "train_encoder" / "models" / "metric_encoder_convnext_tiny.pt"

    # 3) three feature tracks
    step(
        "extract_features",
        [
            "extract-features",
            "--dataset-root", str(dataset_root),
            "--manifest", str(manifest_csv),
            "--track", "all",
            "--out-dir", str(artifacts / "features"),
            "--encoder-ckpt", str(ckpt),
            "--device", args.device,
            "--batch-size", str(args.extract_batch_size),
        ],
    )

    # 4) VAL selection
    step(
        "validate",
        [
            "validate",
            "--feature-bank", str(artifacts / "features" / "deep_trained" / "features_deep_trained256.bin"),
            "--k-grid", "1", "3", "5", "7", "9", "11", "15",
            "--beta-grid", "0.0", "0.5",
            "--out-dir", str(artifacts / "validate"),
        ],
    )
    val_summary = read_json(artifacts / "validate" / "validate_summary.json")
    best = val_summary["best"]
    k_star = int(best["k"])
    beta_star = float(best["beta"])

    # 5) experiment 1
    step(
        "exp1_features",
        [
            "exp1-features",
            "--trad-bank", str(artifacts / "features" / "traditional" / "features_traditional64.bin"),
            "--deep-frozen-bank", str(artifacts / "features" / "deep_frozen" / "features_deep_frozen768.bin"),
            "--deep-trained-bank", str(artifacts / "features" / "deep_trained" / "features_deep_trained256.bin"),
            "--k", str(k_star),
            "--beta", repr(beta_star),
            "--out-dir", str(artifacts / "exp1"),
        ],
    )

    # 6) experiment 2
    step(
        "exp2_structures",
        [
            "exp2-structures",
            "--deep-trained-bank", str(artifacts / "features" / "deep_trained" / "features_deep_trained256.bin"),
            "--k", str(k_star),
            "--beta", repr(beta_star),
            "--leaf-size", "16",
            "--out-dir", str(artifacts / "exp2"),
        ],
    )

    # 7) pick first TEST row (sorted by sample_id) for predict-one / evidence
    manifest_rows = []
    import csv

    with open(manifest_csv, "r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            manifest_rows.append(row)
    test_rows = sorted(
        [r for r in manifest_rows if str(r["split"]).strip().upper() == "TEST"],
        key=lambda r: int(r["sample_id"]),
    )
    if not test_rows:
        raise RuntimeError(f"no TEST rows in {manifest_csv}")
    first_test = test_rows[0]
    first_test_image = dataset_root / str(first_test["rel_image_key"])
    if not first_test_image.is_file():
        raise RuntimeError(f"first TEST image not found: {first_test_image}")
    scaler = artifacts / "validate" / "scaler.bin"

    step(
        "predict_one",
        [
            "predict-one",
            "--image", str(first_test_image),
            "--encoder-ckpt", str(ckpt),
            "--train-bank", str(artifacts / "features" / "deep_trained" / "features_deep_trained256.bin"),
            "--scaler", str(scaler),
            "--k", str(k_star),
            "--beta", repr(beta_star),
            "--retrieval-mode", "balltree",
            "--leaf-size", "16",
            "--compare-modes",
            "--trace-out", str(artifacts / "predict_one" / "trace_one.json"),
            "--figure-out", str(artifacts / "predict_one" / "fig3_single_prediction.png"),
            "--out-json", str(artifacts / "predict_one" / "pred_one.json"),
        ],
    )

    step(
        "predict_batch",
        [
            "predict-batch",
            "--feature-bank", str(artifacts / "features" / "deep_trained" / "features_deep_trained256.bin"),
            "--manifest", str(manifest_csv),
            "--k", str(k_star),
            "--beta", repr(beta_star),
            "--retrieval-mode", "balltree",
            "--out-dir", str(artifacts / "predict_batch"),
            "--filter-pair", "4,3",
            "--verify-online-subset", "20",
            "--dataset-root", str(dataset_root),
            "--encoder-ckpt", str(ckpt),
        ],
    )

    step(
        "export_evidence",
        [
            "export-evidence",
            "--out-dir", str(artifacts / "evidence"),
            "--deep-trained-bank", str(artifacts / "features" / "deep_trained" / "features_deep_trained256.bin"),
            "--sample-id", str(int(first_test["sample_id"])),
            "--e-dist", "2.0",
            "--exp1-summary", str(artifacts / "exp1" / "exp1_summary.json"),
            "--bench-json", str(artifacts / "exp2" / "bench.json"),
            "--pred-one-json", str(artifacts / "predict_one" / "pred_one.json"),
            "--image", str(first_test_image),
            "--encoder-ckpt", str(ckpt),
            "--scaler", str(scaler),
        ],
    )

    # ---- parsed summary -------------------------------------------------
    accounting = read_json(artifacts / "work_data" / "accounting.json")
    metadata = read_json(artifacts / "train_encoder" / "models" / "metric_encoder_metadata.json")
    exp1 = read_json(artifacts / "exp1" / "exp1_summary.json")
    bench = read_json(artifacts / "exp2" / "bench.json")
    verify = read_json(artifacts / "exp2" / "verify_equiv.json")
    pred_one = read_json(artifacts / "predict_one" / "pred_one.json")
    pred_batch = read_json(artifacts / "predict_batch" / "predict_batch.json")
    evidence_index = read_json(artifacts / "evidence" / "evidence_index.json")
    main = bench["main_experiment"]

    summary = {
        "schema": "rose_detect.dist_pipeline.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dist_dir": str(dist_dir),
        "runtime_python": runtime_python,
        "dataset_root": str(dataset_root),
        "artifacts_dir": str(artifacts),
        "logs_dir": str(logs),
        "config": {
            "device": args.device,
            "train_mode": args.train_mode,
            "epochs_warmup": args.epochs_warmup,
            "epochs_finetune": args.epochs_finetune,
            "batch_size": args.batch_size,
            "extract_batch_size": args.extract_batch_size,
            "seed": args.seed,
            "patience": args.patience,
        },
        "steps": steps,
        "results": {
            "accounting_totals": accounting.get("totals"),
            "accounting_exclusion_reasons": accounting.get("exclusion_reasons"),
            "train_encoder": {
                "best_epoch": metadata.get("best_epoch"),
                "best_val_acc": metadata.get("best_val_acc"),
                "best_val_margin_ratio": metadata.get("best_val_margin_ratio"),
                "num_params_total": metadata.get("num_params_total"),
                "train_rows": metadata.get("train_rows"),
                "val_rows": metadata.get("val_rows"),
                "test_rows_excluded_from_training": metadata.get("test_rows_excluded_from_training"),
                "checkpoint_sha256": metadata.get("checkpoint_sha256"),
            },
            "validate_best": best,
            "exp1_tracks": [
                {
                    "track": t.get("track"),
                    "feat_dim": t.get("feat_dim"),
                    "include_aug": t.get("include_aug"),
                    "correct": t.get("correct"),
                    "total": t.get("total"),
                    "accuracy": t.get("accuracy"),
                    "macro_recall": t.get("macro_recall"),
                }
                for t in exp1.get("tracks", [])
            ],
            "exp2_bench": {
                "linear_median_ms": main["linear"]["median_ms"],
                "balltree_median_ms": main["balltree"]["median_ms"],
                "speedup_linear_over_balltree": main["linear"]["median_ms"] / main["balltree"]["median_ms"],
                "linear_avg_dist_calcs": main["linear"]["avg_dist_calcs"],
                "balltree_avg_dist_calcs": main["balltree"]["avg_dist_calcs"],
                "balltree_prune_rate": main["balltree"]["prune_rate"],
                "equivalence_gate": bench.get("equivalence_gate"),
                "verify_equiv_differences": verify.get("differences"),
                "verify_equiv_samples": verify.get("samples_checked"),
                "verify_equiv_max_distance_diff": verify.get("max_distance_diff"),
            },
            "predict_one": {
                "pred_label": pred_one.get("prediction", {}).get("pred_label"),
                "pred_zh": pred_one.get("prediction", {}).get("pred_zh"),
                "k_used": pred_one.get("prediction", {}).get("k_used"),
                "beta": pred_one.get("prediction", {}).get("beta"),
                "top1_sample_id": (
                    pred_one.get("prediction", {}).get("neighbors", [{}])[0].get("sample_id")
                    if pred_one.get("prediction", {}).get("neighbors")
                    else None
                ),
                "top1_dist": (
                    pred_one.get("prediction", {}).get("neighbors", [{}])[0].get("dist")
                    if pred_one.get("prediction", {}).get("neighbors")
                    else None
                ),
                "compare_modes": pred_one.get("prediction", {}).get("compare_modes"),
            },
            "predict_batch": {
                "total": pred_batch.get("total"),
                "correct": pred_batch.get("correct"),
                "accuracy": pred_batch.get("accuracy"),
                "confusion_matrix": pred_batch.get("confusion_matrix"),
                "row_totals": pred_batch.get("row_totals"),
            },
            "evidence_index": {
                "test_ds_summary": evidence_index.get("c11_test_ds_summary"),
                "test_ae_k3_pred_zh": evidence_index.get("c11_test_ae_k3_pred_zh"),
                "test_ae_k1_pred_label": evidence_index.get("c11_test_ae_k1_pred_label"),
                "trace_one_steps": (evidence_index.get("trace_one_summary") or {}).get("steps_count"),
                "head_strip_passed": (evidence_index.get("head_strip_static_audit") or {}).get("passed"),
                "source_compliance_passed": (evidence_index.get("source_compliance_audit") or {}).get("passed"),
                "files_count": len(evidence_index.get("files", [])),
            },
            "artifact_files": {
                "json_count": len(list(artifacts.rglob("*.json"))),
                "csv_count": len(list(artifacts.rglob("*.csv"))),
                "total_bytes": sum(p.stat().st_size for p in artifacts.rglob("*") if p.is_file()),
            },
        },
        "passed": bool(
            all(s["returncode"] == 0 for s in steps)
            and bench.get("equivalence_gate", {}).get("passed")
            and verify.get("differences") == 0
            and pred_batch.get("total") == 490
        ),
    }
    summary_path = run_root / "pipeline_summary.json"
    with open(summary_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"[dist-pipeline] wrote {summary_path} ({summary_path.stat().st_size} bytes)", flush=True)
    print(
        json.dumps(
            {
                "ok": True,
                "passed": summary["passed"],
                "pipeline_summary": str(summary_path),
                "test_accuracy": summary["results"]["predict_batch"]["accuracy"],
                "predict_batch_correct": summary["results"]["predict_batch"]["correct"],
                "predict_batch_total": summary["results"]["predict_batch"]["total"],
                "exp2_linear_ms": summary["results"]["exp2_bench"]["linear_median_ms"],
                "exp2_balltree_ms": summary["results"]["exp2_bench"]["balltree_median_ms"],
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
