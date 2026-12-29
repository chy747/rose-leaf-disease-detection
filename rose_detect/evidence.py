"""Evidence export: native C11 tests, A-E acceptance, trace, figures, compliance audits."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from .constants import NUM_CLASSES
from .engine import EngineError, run_engine, run_engine_json
from .features_io import sha256_file, write_json

BANNED_DEEP_LIBS = ("sklearn", "scikit-learn", "faiss", "annoy", "hnswlib")
FORBIDDEN_HEAD_TOKENS = (
    "classifier",
    "arcface",
    "fc",
    "logits",
    "logit",
    "class_head",
    "classification_head",
)
FORBIDDEN_TENSOR_SHAPES = (
    (5, 256),
    (256, 5),
    (1000, 768),
    (768, 1000),
    (5, 512),
    (512, 5),
    (5, 768),
    (768, 5),
)
HARDCODED_PATH_PATTERNS = (
    r"[A-Za-z]:\\Users\\",
    r"[A-Za-z]:/Users/",
    r"/home/[A-Za-z0-9_.-]+/",
    r"/mnt/[a-z]/",
)


def _write_text_lf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace("\r\n", "\n"))
        if not text.endswith("\n"):
            f.write("\n")


def audit_encoder_checkpoint(ckpt_path: Path) -> Dict[str, Any]:
    """Static audit of a METRIC_ENCODER_CKPT: zero classifier/ArcFace parameters."""
    import torch

    obj = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    state_dict = obj.get("state_dict", obj) if isinstance(obj, dict) else {}
    metadata = obj.get("metadata", {}) if isinstance(obj, dict) else {}
    keys = list(state_dict.keys())
    violations = [
        k for k in keys if any(tok in k.lower() for tok in FORBIDDEN_HEAD_TOKENS)
    ]
    shape_violations: List[Dict[str, Any]] = []
    tensor_shapes: Dict[str, List[int]] = {}
    n_params = 0
    has_nonfinite = False
    for k, v in state_dict.items():
        if hasattr(v, "shape"):
            shape = [int(x) for x in v.shape]
            tensor_shapes[k] = shape
            n_params += int(v.numel())
            if tuple(shape) in FORBIDDEN_TENSOR_SHAPES:
                shape_violations.append({"key": k, "shape": shape})
            try:
                if not bool(torch.isfinite(v).all()):
                    has_nonfinite = True
            except Exception:
                pass
    passed = (not violations) and (not shape_violations) and (not has_nonfinite)
    return {
        "checkpoint": str(ckpt_path),
        "sha256": sha256_file(ckpt_path),
        "format": (obj.get("format") if isinstance(obj, dict) else None),
        "arch": (obj.get("arch") if isinstance(obj, dict) else None),
        "keys_count": len(keys),
        "keys": keys,
        "forbidden_tokens": list(FORBIDDEN_HEAD_TOKENS),
        "forbidden_token_violations": violations,
        "forbidden_tensor_shapes": [list(s) for s in FORBIDDEN_TENSOR_SHAPES],
        "shape_violations": shape_violations,
        "has_nonfinite_tensors": has_nonfinite,
        "parameter_count": n_params,
        "metadata_summary": {
            "format": metadata.get("format"),
            "arch": metadata.get("arch"),
            "embedding_dim": metadata.get("embedding_dim"),
            "backbone_dim": metadata.get("backbone_dim"),
            "train_mode": metadata.get("train_mode"),
            "seed": metadata.get("seed"),
            "best_epoch": metadata.get("best_epoch"),
            "best_val_acc": metadata.get("best_val_acc"),
            "checkpoint_sha256": metadata.get("checkpoint_sha256"),
            "test_rows_used_for_training": metadata.get("test_rows_used_for_training"),
            "test_rows_used_for_early_stopping": metadata.get("test_rows_used_for_early_stopping"),
        },
        "passed": bool(passed),
    }


def audit_source_compliance(repo_root: Optional[Path] = None) -> Dict[str, Any]:
    root = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parent.parent
    py_files = [
        p
        for p in root.rglob("*.py")
        if not any(part in ("__pycache__", ".venv", "build", "artifacts", ".git") for part in p.parts)
    ]
    banned_imports: List[Dict[str, Any]] = []
    hardcoded_paths: List[Dict[str, Any]] = []
    import_re = re.compile(r"^\s*(?:import|from)\s+([A-Za-z_][A-Za-z0-9_.]*)", re.MULTILINE)
    path_res = [re.compile(pat) for pat in HARDCODED_PATH_PATTERNS]
    for p in py_files:
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in import_re.finditer(text):
            mod = m.group(1).split(".")[0]
            if mod in BANNED_DEEP_LIBS:
                banned_imports.append({"file": str(p), "module": mod, "line": text[: m.start()].count("\n") + 1})
        for lineno, line in enumerate(text.splitlines(), start=1):
            for pat in path_res:
                if pat.search(line):
                    hardcoded_paths.append({"file": str(p), "line": lineno, "text": line.strip()[:200]})
                    break
    # scan C sources too
    c_files = list(root.glob("c/**/*.c")) + list(root.glob("c/**/*.h"))
    for p in c_files:
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            for pat in path_res:
                if pat.search(line):
                    hardcoded_paths.append({"file": str(p), "line": lineno, "text": line.strip()[:200]})
                    break
    return {
        "repo_root": str(root),
        "python_files_scanned": [str(p) for p in py_files],
        "banned_imports_checked": list(BANNED_DEEP_LIBS),
        "banned_import_hits": banned_imports,
        "hardcoded_path_hits": hardcoded_paths,
        "precedence_note": "C11 rose_engine owns all indexing/retrieval/voting; Python only orchestrates.",
        "passed": len(banned_imports) == 0 and len(hardcoded_paths) == 0,
    }


def _discover(repo_root: Path, rel: str) -> Optional[Path]:
    p = repo_root / rel
    return p if p.is_file() else None


def export_evidence(
    out_dir: Path,
    deep_trained_bank: Optional[Path] = None,
    sample_id: Optional[int] = None,
    e_dist: float = 2.0,
    engine: Optional[str] = None,
    exp1_summary: Optional[Path] = None,
    bench_json: Optional[Path] = None,
    pred_one_json: Optional[Path] = None,
    image_path: Optional[Path] = None,
    encoder_ckpt: Optional[Path] = None,
    scaler: Optional[Path] = None,
    repo_root: Optional[Path] = None,
) -> Dict[str, Any]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    root = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parent.parent
    t0 = time.time()
    generated: List[str] = []

    # 1) native test-ds
    proc = run_engine(["test-ds"], engine=engine)
    ds_text = proc.stdout_text if hasattr(proc, "stdout_text") else proc.stdout.decode("utf-8", errors="replace")
    ds_path = out / "c11_test_ds.json"
    _write_text_lf(ds_path, ds_text)
    ds = json.loads(ds_text)
    generated.append(str(ds_path))
    if not ds.get("ok") or ds.get("summary", {}).get("failed", 1) != 0:
        raise EngineError("test-ds reported failures", stdout=ds_text)

    # 2) native test-ae with trace
    ae_text = run_engine(["test-ae", "--e-dist", repr(float(e_dist)), "--trace"], engine=engine).stdout_text
    ae_path = out / "c11_test_ae.json"
    _write_text_lf(ae_path, ae_text)
    ae = json.loads(ae_text)
    generated.append(str(ae_path))
    ae_std = ae
    if abs(float(e_dist) - 2.0) > 1e-12:
        ae2_text = run_engine(["test-ae", "--e-dist", "2.0"], engine=engine).stdout_text
        ae2_path = out / "c11_test_ae_e2.0.json"
        _write_text_lf(ae2_path, ae2_text)
        ae_std = json.loads(ae2_text)
        generated.append(str(ae2_path))

    # 3) trace-one + dump-vec
    trace_summary = None
    trace_path = None
    dump_hash_path = None
    dump_scan_path = None
    if deep_trained_bank is not None and sample_id is not None:
        trace_path = out / "trace_one.json"
        trace_args = [
            "trace-one",
            "--bank",
            str(deep_trained_bank),
            "--sample-id",
            str(int(sample_id)),
            "--k",
            "5",
            "--beta",
            "0.5",
            "--mode",
            "balltree",
            "--out",
            str(trace_path),
        ]
        if scaler is not None:
            trace_args += ["--scaler", str(scaler)]
        trace_summary = run_engine_json(trace_args, engine=engine)
        generated.append(str(trace_path))
        dump_hash_path = out / "dump_vec_hash.json"
        dump_scan_path = out / "dump_vec_scan.json"
        dh = run_engine_json(
            ["dump-vec", "--bank", str(deep_trained_bank), "--sample-id", str(int(sample_id)), "--lookup", "hash"],
            engine=engine,
        )
        write_json(dump_hash_path, dh)
        dscan = run_engine_json(
            ["dump-vec", "--bank", str(deep_trained_bank), "--sample-id", str(int(sample_id)), "--lookup", "scan"],
            engine=engine,
        )
        write_json(dump_scan_path, dscan)
        generated.extend([str(dump_hash_path), str(dump_scan_path)])

    # 4) figures
    figures: Dict[str, Any] = {}
    from . import plots

    figures["fig1_system_flow"] = str(
        plots.plot_system_flow(out / "fig1_system_flow.png", data={"original_total": 2458, "aug_factor": 5})
    )
    snaps = ds.get("snapshots", {})
    figures["figS1_balltree_state"] = str(
        plots.plot_balltree_state(
            snaps.get("s1_balltree_before", {}),
            snaps.get("s1_balltree_after_insert", {}),
            out / "figS1_balltree_state.png",
        )
    )
    figures["figS2_heap_state"] = str(plots.plot_heap_state(ae_std, out / "figS2_heap_state.png"))
    figures["figA1_ae_flow"] = str(plots.plot_ae_flow(ae_std, out / "figA1_ae_flow.png"))

    # optional exp1 figures
    exp1_path = Path(exp1_summary) if exp1_summary is not None else _discover(root, "artifacts/exp1/exp1_summary.json")
    if exp1_path is not None and exp1_path.is_file():
        exp1 = json.loads(exp1_path.read_text(encoding="utf-8"))
        figures["fig_exp1_accuracy"] = str(
            plots.plot_exp1_accuracy(exp1, out / "fig_exp1_accuracy.png")
        )
        tracks = {t.get("track"): t for t in exp1.get("tracks", [])}
        if "traditional" in tracks and "deep_trained" in tracks:
            figures["fig_confusion_pair"] = str(
                plots.plot_confusion_pair(
                    tracks["traditional"]["confusion_matrix"],
                    tracks["deep_trained"]["confusion_matrix"],
                    out / "fig_confusion_pair.png",
                )
            )

    # optional exp2 figure
    bench_path = Path(bench_json) if bench_json is not None else _discover(root, "artifacts/exp2/bench.json")
    if bench_path is not None and bench_path.is_file():
        bench = json.loads(bench_path.read_text(encoding="utf-8"))
        figures["fig2_exp2_bench"] = str(plots.plot_exp2_bench(bench, out / "fig2_exp2_bench.png"))

    # optional single prediction figure
    pred_path = Path(pred_one_json) if pred_one_json is not None else _discover(root, "artifacts/predict_one/pred_one.json")
    if pred_path is not None and pred_path.is_file():
        pred_doc = json.loads(pred_path.read_text(encoding="utf-8"))
        pred = pred_doc.get("prediction", pred_doc)
        img = image_path if image_path is not None else Path(pred_doc.get("image", ""))
        if str(img) and Path(img).is_file():
            figures["fig3_single_prediction"] = str(
                plots.plot_single_prediction(pred, str(img), out / "fig3_single_prediction.png")
            )

    for p in figures.values():
        generated.append(str(p))

    # 5) head-strip static audit
    ckpt_path = Path(encoder_ckpt) if encoder_ckpt is not None else None
    if ckpt_path is None:
        for rel in (
            "artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt",
            "artifacts/models/metric_encoder_convnext_tiny.pt",
        ):
            cand = _discover(root, rel)
            if cand is not None:
                ckpt_path = cand
                break
    head_audit = None
    if ckpt_path is not None and ckpt_path.is_file():
        head_audit = audit_encoder_checkpoint(ckpt_path)
        head_audit_path = out / "head_strip_static_audit.json"
        write_json(head_audit_path, head_audit)
        generated.append(str(head_audit_path))

    # 6) source compliance audit
    src_audit = audit_source_compliance(root)
    src_audit_path = out / "source_compliance_audit.json"
    write_json(src_audit_path, src_audit)
    generated.append(str(src_audit_path))

    # 7) index
    # The index file cannot contain its own final sha256 (writing the hash changes
    # the bytes), so it is listed separately as self_record and never inside files[].
    index_path = out / "evidence_index.json"
    file_index = []
    for p in generated:
        pp = Path(p)
        if pp.is_file() and pp.resolve() != index_path.resolve():
            file_index.append({"path": str(pp), "bytes": pp.stat().st_size, "sha256": sha256_file(pp)})
    index = {
        "export_evidence": True,
        "out_dir": str(out),
        "elapsed_sec": round(time.time() - t0, 2),
        "c11_test_ds_summary": ds.get("summary"),
        "c11_test_ae_e_dist": e_dist,
        "c11_test_ae_k3_pred_label": ae.get("k3", {}).get("pred_label"),
        "c11_test_ae_k3_pred_zh": ae.get("k3", {}).get("pred_zh"),
        "c11_test_ae_k1_pred_label": ae.get("k1", {}).get("pred_label"),
        "c11_test_ae_variant_e15_pred_label": ae.get("variants", {}).get("e_dist_1.5", {}).get("k3", {}).get("pred_label"),
        "trace_one_summary": trace_summary,
        "trace_one_json": str(trace_path) if trace_path else None,
        "dump_vec_hash_json": str(dump_hash_path) if dump_hash_path else None,
        "dump_vec_scan_json": str(dump_scan_path) if dump_scan_path else None,
        "figures": figures,
        "head_strip_static_audit": {
            "path": str(out / "head_strip_static_audit.json") if head_audit else None,
            "passed": (head_audit or {}).get("passed"),
        },
        "source_compliance_audit": {
            "path": str(src_audit_path),
            "passed": src_audit.get("passed"),
        },
        "files": file_index,
        "self_record": {
            "path": str(index_path),
            "note": "evidence_index.json is excluded from files[] because a file cannot embed its own final sha256",
        },
    }
    write_json(index_path, index)
    return index
