"""Automated acceptance / red-team verification matrix (SPEC 11.2).

Usage:
  python scripts/acceptance_check.py --dataset-root <DATASET_ROOT> --artifacts artifacts
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rose_detect.constants import (  # noqa: E402
    MANIFEST_COLUMNS,
    NUM_CLASSES,
    label_en,
    label_zh,
)
from rose_detect.data_governance import read_manifest  # noqa: E402
from rose_detect.evidence import (  # noqa: E402
    audit_encoder_checkpoint,
    audit_source_compliance,
)
from rose_detect.features_io import (  # noqa: E402
    audit_feature_bank,
    read_feature_bank,
    read_csv_dicts,
    sha256_file,
    write_json,
)
from rose_detect.predict import predict_one  # noqa: E402


def check_item(results: List[Dict[str, Any]], name: str, passed: bool, detail: str, evidence: Any = None) -> None:
    results.append(
        {
            "name": name,
            "passed": bool(passed),
            "detail": detail,
            "evidence": evidence,
        }
    )
    print(f"[{'PASS' if passed else 'FAIL'}] {name}: {detail}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-root", required=True)
    ap.add_argument("--artifacts", default="artifacts")
    ap.add_argument("--out-dir", default=None)
    args = ap.parse_args()

    artifacts = Path(args.artifacts)
    out_dir = Path(args.out_dir) if args.out_dir else artifacts / "acceptance"
    out_dir.mkdir(parents=True, exist_ok=True)
    dataset_root = Path(args.dataset_root)

    results: List[Dict[str, Any]] = []

    # ------------------------------------------------------------------ 1. data accounting
    accounting = json.loads((artifacts / "work_data" / "accounting.json").read_text(encoding="utf-8"))
    manifest = read_manifest(artifacts / "work_data" / "split_manifest.csv")
    per_class = {int(c["label_id"]): c for c in accounting["per_class"]}
    conservation_ok = all(
        int(per_class[c]["received"]) - int(per_class[c]["excluded"])
        == int(per_class[c]["train_orig"]) + int(per_class[c]["val"]) + int(per_class[c]["test"])
        for c in range(NUM_CLASSES)
    )
    black_sport = [r for r in manifest if "Test/Black Sport/" in r["rel_image_key"]]
    black_sport_ok = len(black_sport) > 0 and all(int(r["label_id"]) == 0 for r in black_sport)
    val_test_aug = [r for r in manifest if r["split"] in ("VAL", "TEST") and int(r["aug_tag"]) > 0]
    orig_by_id = {int(r["sample_id"]): r for r in manifest if r["split"] != "TRAIN_AUG"}
    aug_parents_ok = all(
        orig_by_id.get(int(r["parent_orig_id"]), {}).get("split") == "TRAIN_ORIG"
        for r in manifest
        if r["split"] == "TRAIN_AUG"
    )
    # homology atomicity
    groups = defaultdict(set)
    for r in manifest:
        if r["split"] != "TRAIN_AUG":
            groups[r["homology_group_id"]].add(r["split"])
    homology_atomic = all(len(v) == 1 for v in groups.values())
    ids = [int(r["sample_id"]) for r in manifest]
    ids_contiguous = sorted(ids) == list(range(1, len(ids) + 1))
    columns_ok = list(manifest[0].keys()) == MANIFEST_COLUMNS
    aug_count = sum(1 for r in manifest if r["split"] == "TRAIN_AUG")
    train_orig_count = sum(1 for r in manifest if r["split"] == "TRAIN_ORIG")
    passed_1 = (
        conservation_ok
        and accounting.get("conservation_asserted") is True
        and black_sport_ok
        and len(val_test_aug) == 0
        and aug_parents_ok
        and homology_atomic
        and ids_contiguous
        and columns_ok
        and aug_count == 4 * train_orig_count
        and int(per_class[0]["received"]) == 335
        and int(per_class[1]["received"]) == 316
        and int(per_class[2]["received"]) == 712
        and int(per_class[3]["received"]) == 668
        and int(per_class[4]["received"]) == 427
    )
    check_item(
        results,
        "data_accounting_conservation_typo_and_train_only_aug",
        passed_1,
        f"received={accounting['totals']['received']} excluded={accounting['totals']['excluded']} "
        f"train_orig={accounting['totals']['train_orig']} val={accounting['totals']['val']} "
        f"test={accounting['totals']['test']} train_aug={accounting['totals']['train_aug']}; "
        f"black_sport_rows={len(black_sport)} all_label0={black_sport_ok}; val/test_aug={len(val_test_aug)}; "
        f"homology_atomic={homology_atomic}; excluded_reasons={accounting['exclusion_reasons']}",
        {
            "totals": accounting["totals"],
            "exclusion_reasons": accounting["exclusion_reasons"],
            "per_class": accounting["per_class"],
        },
    )

    # ------------------------------------------------------------------ 2. feature bank consistency
    manifest_ids = np.array([int(r["sample_id"]) for r in manifest], dtype=np.uint32)
    manifest_labels = np.array([int(r["label_id"]) for r in manifest], dtype=np.int8)
    manifest_splits = []
    split_map = {"TRAIN_ORIG": 0, "VAL": 1, "TEST": 2, "TRAIN_AUG": 3}
    for r in manifest:
        manifest_splits.append(split_map[r["split"]])
    manifest_splits_arr = np.array(manifest_splits, dtype=np.uint8)
    bank_specs = [
        ("traditional", artifacts / "features" / "traditional" / "features_traditional64.bin", 1, 64),
        ("deep_frozen", artifacts / "features" / "deep_frozen" / "features_deep_frozen768.bin", 2, 768),
        ("deep_trained", artifacts / "features" / "deep_trained" / "features_deep_trained256.bin", 3, 256),
    ]
    bank_details = []
    bank_ok = True
    banks: Dict[str, Dict[str, Any]] = {}
    for name, path, track_id, dim in bank_specs:
        b = read_feature_bank(path)
        banks[name] = b
        audit = audit_feature_bank(
            b["features"], b["sample_ids"], b["labels"], b["splits"], dim,
            expected_sample_ids=manifest_ids, track_id=track_id,
        )
        ok = (
            b["track_id"] == track_id
            and b["feat_dim"] == dim
            and b["num_samples"] == len(manifest)
            and np.array_equal(b["sample_ids"], manifest_ids)
            and np.array_equal(b["labels"], manifest_labels)
            and np.array_equal(b["splits"], manifest_splits_arr)
            and audit["passed"]
        )
        bank_details.append({"track": name, "track_id": b["track_id"], "dim": b["feat_dim"],
                              "n": b["num_samples"], "audit_passed": audit["passed"], "ok": bool(ok)})
        bank_ok = bank_ok and bool(ok)
    check_item(
        results,
        "feature_banks_binary_audit_and_manifest_alignment",
        bank_ok,
        f"3 tracks match manifest exactly (n={len(manifest)}): " + ", ".join(
            f"{d['track']}:track_id={d['track_id']},dim={d['dim']},audit={d['audit_passed']}" for d in bank_details
        ),
        bank_details,
    )

    # ------------------------------------------------------------------ 3. head-strip & source compliance
    ckpt_path = artifacts / "train_encoder" / "models" / "metric_encoder_convnext_tiny.pt"
    head_audit = audit_encoder_checkpoint(ckpt_path)
    write_json(out_dir / "head_strip_static_audit.json", head_audit)
    src_audit = audit_source_compliance(ROOT)
    write_json(out_dir / "source_compliance_audit.json", src_audit)
    check_item(
        results,
        "encoder_head_strip_and_source_compliance",
        bool(head_audit["passed"]) and bool(src_audit["passed"]),
        f"checkpoint keys={head_audit['keys_count']} violations={head_audit['forbidden_token_violations']} "
        f"shape_violations={head_audit['shape_violations']} params={head_audit['parameter_count']}; "
        f"banned_imports={src_audit['banned_import_hits']} hardcoded_paths={len(src_audit['hardcoded_path_hits'])}",
        {"head_strip": {k: head_audit[k] for k in ("passed", "keys_count", "forbidden_token_violations",
                                                     "shape_violations", "parameter_count", "sha256")},
         "source_compliance": {k: src_audit[k] for k in ("passed", "banned_import_hits", "hardcoded_path_hits")}},
    )

    # ------------------------------------------------------------------ 4. validate / best params
    validate = json.loads((artifacts / "validate" / "validate_summary.json").read_text(encoding="utf-8"))
    best = validate.get("best", {})
    k_star = int(best.get("k", 5))
    beta_star = float(best.get("beta", 0.0))
    scaler_path = artifacts / "validate" / "scaler.bin"
    validate_ok = (
        validate.get("grid_size") == 14
        and k_star in (1, 3, 5, 7, 9, 11, 15)
        and beta_star in (0.0, 0.5)
        and scaler_path.is_file()
    )
    check_item(
        results,
        "val_grid_selection",
        validate_ok,
        f"best K*={k_star}, beta*={beta_star}, grid_size={validate.get('grid_size')}, "
        f"val_acc={best.get('accuracy')}, val_macro_recall={best.get('macro_recall')}",
        best,
    )

    # ------------------------------------------------------------------ 5. path-leakage rename adversarial test
    test_rows = [r for r in manifest if r["split"] == "TEST"]
    probe_row = sorted(test_rows, key=lambda r: int(r["sample_id"]))[0]
    src_path = dataset_root / probe_row["rel_image_key"]
    raw_bytes = src_path.read_bytes()
    with tempfile.TemporaryDirectory(prefix="rose_rename_attack_") as td:
        td_path = Path(td)
        decoy1 = td_path / "Insect_Hole_FAKE_Black_Spot.jpg"
        decoy2 = td_path / "Healthy_Leaf_100pct.jpg"
        decoy1.write_bytes(raw_bytes)
        decoy2.write_bytes(raw_bytes)
        common = dict(
            encoder_ckpt=str(ckpt_path),
            train_bank=str(banks["deep_trained"]["path"])
            if "path" in banks["deep_trained"]
            else str(artifacts / "features" / "deep_trained" / "features_deep_trained256.bin"),
            scaler=str(scaler_path),
            k=k_star,
            beta=beta_star,
            retrieval_mode="balltree",
            engine=None,
        )
        p0 = predict_one(src_path, **common)
        p1 = predict_one(decoy1, **common)
        p2 = predict_one(decoy2, **common)

        def vec(p):
            return np.asarray(p["query_vector"], dtype=np.float32)

        def pred(p):
            return p["prediction"]

        diffs = [
            float(np.max(np.abs(vec(p0) - vec(p1)))),
            float(np.max(np.abs(vec(p0) - vec(p2)))),
        ]
        same_pred = (
            pred(p0)["pred_label"] == pred(p1)["pred_label"] == pred(p2)["pred_label"]
        )
        same_nbrs = (
            [(n["sample_id"], n["dist"]) for n in pred(p0)["neighbors"]]
            == [(n["sample_id"], n["dist"]) for n in pred(p1)["neighbors"]]
            == [(n["sample_id"], n["dist"]) for n in pred(p2)["neighbors"]]
        )
        same_scores = (
            pred(p0)["scores"] == pred(p1)["scores"] == pred(p2)["scores"]
            and pred(p0)["votes"] == pred(p1)["votes"] == pred(p2)["votes"]
        )
        passed_rename = max(diffs) <= 1e-6 and same_pred and same_nbrs and same_scores
        rename_doc = {
            "source_sample_id": int(probe_row["sample_id"]),
            "source_rel_image_key": probe_row["rel_image_key"],
            "original_file": str(src_path),
            "decoy_files": [str(decoy1), str(decoy2)],
            "max_abs_feature_diff": max(diffs),
            "same_pred_label": same_pred,
            "same_topk_neighbors": same_nbrs,
            "same_scores_and_votes": same_scores,
            "pred_label": pred(p0)["pred_label"],
            "pred_zh": pred(p0)["pred_zh"],
            "passed": bool(passed_rename),
        }
        write_json(out_dir / "path_leak_rename_test.json", rename_doc)
        check_item(
            results,
            "path_leakage_rename_attack",
            passed_rename,
            f"sample {probe_row['sample_id']} ({probe_row['rel_image_key']}) copied to decoys "
            f"{decoy1.name}, {decoy2.name}: max_feature_diff={max(diffs):.3e}, same_pred={same_pred}, "
            f"same_topk={same_nbrs}, same_scores={same_scores}, pred={pred(p0)['pred_label']} {pred(p0)['pred_zh']}",
            rename_doc,
        )

    # ------------------------------------------------------------------ 6. C11 test-ds / test-ae
    ds = json.loads((artifacts / "evidence" / "c11_test_ds.json").read_text(encoding="utf-8"))
    ae = json.loads((artifacts / "evidence" / "c11_test_ae.json").read_text(encoding="utf-8"))
    ae_std = ae
    if abs(float(ae.get("e_dist", 2.0)) - 2.0) > 1e-12:
        ae_std = json.loads((artifacts / "evidence" / "c11_test_ae_e2.0.json").read_text(encoding="utf-8"))
    c_ok = (
        ds.get("ok") is True
        and ds.get("summary", {}).get("failed") == 0
        and ds.get("summary", {}).get("total", 0) >= 30
        and ae_std.get("k3", {}).get("pred_label") == 1
        and ae_std.get("k3", {}).get("pred_zh") == "霜霉病"
        and ae_std.get("k1", {}).get("pred_label") == 3
        and ae_std.get("variants", {}).get("e_dist_1.5", {}).get("k3", {}).get("pred_label") == 1
        and ae_std.get("variants", {}).get("e_dist_1.5", {}).get("k3", {}).get("tie_break_level") == 3
    )
    check_item(
        results,
        "c11_test_ds_and_test_ae",
        c_ok,
        f"test-ds total={ds.get('summary', {}).get('total')} failed={ds.get('summary', {}).get('failed')}; "
        f"test-ae K=3 -> {ae_std.get('k3', {}).get('pred_label')} {ae_std.get('k3', {}).get('pred_zh')}, "
        f"K=1 -> {ae_std.get('k1', {}).get('pred_label')}, e-dist=1.5 K=3 -> "
        f"{ae_std.get('variants', {}).get('e_dist_1.5', {}).get('k3', {}).get('pred_label')} "
        f"level={ae_std.get('variants', {}).get('e_dist_1.5', {}).get('k3', {}).get('tie_break_level')}",
        {"test_ds_summary": ds.get("summary")},
    )

    # ------------------------------------------------------------------ 7. exp2 equivalence gate
    veq = json.loads((artifacts / "exp2" / "verify_equiv.json").read_text(encoding="utf-8"))
    bench = json.loads((artifacts / "exp2" / "bench.json").read_text(encoding="utf-8"))
    eq_ok = (
        veq.get("ok") is True
        and veq.get("samples_checked") == len(test_rows)
        and veq.get("differences") == 0
        and veq.get("prediction_mismatches") == 0
        and veq.get("topk_mismatches") == 0
        and float(veq.get("max_distance_diff", 1.0)) <= 1e-9
        and veq.get("lookup_check", {}).get("seq_vs_hash_mismatches") == 0
        and bench.get("equivalence_gate", {}).get("passed") is True
        and len(bench.get("main_experiment", {}).get("linear", {}).get("trials_ms", [])) == 3
        and len(bench.get("main_experiment", {}).get("balltree", {}).get("trials_ms", [])) == 3
        and len(bench.get("scaling", [])) >= 4
    )
    check_item(
        results,
        "exp2_equivalence_and_native_bench",
        eq_ok,
        f"verify-equiv samples={veq.get('samples_checked')} diffs={veq.get('differences')} "
        f"max_dist_diff={veq.get('max_distance_diff')} lookup_mismatch="
        f"{veq.get('lookup_check', {}).get('seq_vs_hash_mismatches')}; "
        f"bench linear_median={bench.get('main_experiment', {}).get('linear', {}).get('median_ms'):.3f}ms "
        f"balltree_median={bench.get('main_experiment', {}).get('balltree', {}).get('median_ms'):.3f}ms "
        f"linear_avg_dist={bench.get('main_experiment', {}).get('linear', {}).get('avg_dist_calcs'):.1f} "
        f"balltree_avg_dist={bench.get('main_experiment', {}).get('balltree', {}).get('avg_dist_calcs'):.1f} "
        f"scaling_ns={[s.get('n_train') for s in bench.get('scaling', [])]}",
        {"verify_equiv": {k: veq.get(k) for k in ("samples_checked", "differences", "prediction_mismatches",
                                                    "topk_mismatches", "max_distance_diff", "lookup_check")}},
    )

    # ------------------------------------------------------------------ 8. confusion matrix & graph closure
    cmv = json.loads((artifacts / "predict_batch" / "cm_verification.json").read_text(encoding="utf-8"))
    graph = json.loads((artifacts / "predict_batch" / "confusion_graph.json").read_text(encoding="utf-8"))
    pb = json.loads((artifacts / "predict_batch" / "predict_batch.json").read_text(encoding="utf-8"))
    cm = np.array(pb["confusion_matrix"], dtype=int)
    edge_weight_sum = sum(int(e["weight"]) for e in graph.get("edges", []))
    cm_ok = (
        cmv.get("passed") is True
        and cmv.get("checks", {}).get("row_totals_match_manifest_test") is True
        and graph.get("conservation_ok") is True
        and int(graph.get("total_misclassified", -1)) == int(cm.sum() - np.trace(cm))
        and edge_weight_sum == int(graph.get("total_misclassified", -2))
    )
    check_item(
        results,
        "confusion_matrix_and_confusion_graph_closure",
        cm_ok,
        f"test_total={cm.sum()} correct={int(np.trace(cm))} accuracy={cm.sum() and (np.trace(cm)/cm.sum()):.6f} "
        f"graph_edges={graph.get('num_edges')} graph_misclassified={graph.get('total_misclassified')} "
        f"edge_weight_sum={edge_weight_sum} conservation={graph.get('conservation_ok')}",
        {"cm_verification": cmv},
    )

    # ------------------------------------------------------------------ 9. online/offline consistency
    oo_path = artifacts / "predict_batch" / "online_offline_consistency.json"
    oo = json.loads(oo_path.read_text(encoding="utf-8")) if oo_path.is_file() else {}
    rows_oo = oo.get("rows", [])
    oo_ok = (
        oo.get("passed") is True
        and len(rows_oo) >= 20
        and all(r["feature_ok"] and r["topk_match"] and r["pred_match"] for r in rows_oo)
    )
    check_item(
        results,
        "online_offline_consistency_min20",
        oo_ok,
        f"samples={len(rows_oo)} max_feature_diff="
        f"{max((r['feature_max_abs_diff'] for r in rows_oo), default=float('nan')):.3e} "
        f"all_topk_match={all(r['topk_match'] for r in rows_oo) if rows_oo else False} "
        f"all_pred_match={all(r['pred_match'] for r in rows_oo) if rows_oo else False}",
        {"online_offline_summary": {k: oo.get(k) for k in ("samples_checked", "feature_tolerance", "passed")}},
    )

    # ------------------------------------------------------------------ 10. exp1 training gain
    exp1 = json.loads((artifacts / "exp1" / "exp1_summary.json").read_text(encoding="utf-8"))
    tracks = {t["track"]: t for t in exp1.get("tracks", [])}
    exp1_ok = all(
        t in tracks for t in ("traditional", "deep_frozen", "deep_trained", "deep_trained_orig_only")
    ) and tracks.get("deep_trained", {}).get("accuracy", 0) >= tracks.get("traditional", {}).get("accuracy", 1)
    exp1_detail = "; ".join(
        f"{t}: total={tracks[t]['total']} correct={tracks[t]['correct']} acc={tracks[t]['accuracy']:.6f} macro_recall={tracks[t]['macro_recall']:.6f}"
        for t in tracks
    )
    check_item(
        results,
        "exp1_feature_comparison_and_train_gain",
        exp1_ok,
        exp1_detail,
        {"flip_counts": exp1.get("flip_counts")},
    )

    # ------------------------------------------------------------------ 11. figures 300 dpi
    fig_checks = []
    fig_ok = True
    for p in sorted((artifacts / "evidence").glob("*.png")) + sorted((artifacts / "exp1" / "figures").glob("*.png")) + sorted(
        (artifacts / "exp2" / "figures").glob("*.png")
    ) + sorted((artifacts / "predict_one").glob("*.png")):
        try:
            with Image.open(p) as im:
                dpi = im.info.get("dpi", (0, 0))
                ok = im.width > 500 and im.height > 300 and abs(float(dpi[0]) - 300.0) <= 1.0 and p.stat().st_size > 5000
                fig_checks.append({"path": str(p), "size": [im.width, im.height], "dpi": [float(dpi[0]), float(dpi[1])],
                                    "bytes": p.stat().st_size, "ok": bool(ok)})
                fig_ok = fig_ok and bool(ok)
        except Exception as exc:
            fig_ok = False
            fig_checks.append({"path": str(p), "ok": False, "error": str(exc)})
    check_item(
        results,
        "figures_300dpi_non_empty",
        fig_ok and len(fig_checks) >= 8,
        f"checked {len(fig_checks)} PNGs, all 300 dpi and non-empty={fig_ok}",
        fig_checks,
    )

    report = {
        "acceptance_matrix": "SPEC 11.2",
        "artifacts": str(artifacts),
        "dataset_root": str(dataset_root),
        "python": sys.version,
        "passed": all(r["passed"] for r in results),
        "total": len(results),
        "passed_count": sum(1 for r in results if r["passed"]),
        "failed_count": sum(1 for r in results if not r["passed"]),
        "items": results,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    write_json(out_dir / "acceptance_report.json", report)
    print(json.dumps({"passed": report["passed"], "total": report["total"],
                       "passed_count": report["passed_count"], "failed_count": report["failed_count"]},
                      ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
