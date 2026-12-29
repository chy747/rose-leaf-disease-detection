#!/usr/bin/env python3
"""A/B evaluation of the optional AVX2 distance kernel.

Builds TWO native C11 engines from the same repository sources:

* ``default``: no extra macro (pure ISO C11 scalar kernel, the shipped default).
* ``avx2``: ``-DROSE_ENABLE_AVX2_KERNEL=1`` (opt-in x86-64 AVX2 kernel).

Both binaries are written into ``--out-dir`` (never into the repository build
directory), then run through the real native test-suite, the full TEST
equivalence gate and the official 3-trial benchmark. All raw JSON outputs are
kept in ``--out-dir`` and summarized in ``avx2_opt_in_probe.json``.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent


def sha256_file(path: Path) -> str:
    import hashlib

    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_cmd(cmd: Sequence[Any], timeout: float = 600.0) -> Dict[str, Any]:
    t0 = time.time()
    proc = subprocess.run(
        [str(c) for c in cmd],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return {
        "cmd": [str(c) for c in cmd],
        "returncode": int(proc.returncode),
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "elapsed_sec": round(time.time() - t0, 3),
    }


def compile_engine(repo: Path, out_path: Path, extra_cflags: Sequence[str], is_windows: bool) -> Dict[str, Any]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    srcs = sorted((repo / "c" / "src").glob("*.c"))
    main_src = repo / "c" / "cli" / "rose_engine_main.c"
    cmd: List[str] = [
        "gcc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Wvla", "-Werror",
    ]
    if is_windows:
        cmd.append("-D__USE_MINGW_ANSI_STDIO=1")
    cmd += ["-finput-charset=UTF-8", "-fexec-charset=UTF-8", f"-I{repo / 'c' / 'include'}"]
    cmd += list(extra_cflags)
    cmd += [str(p) for p in srcs] + [str(main_src), "-o", str(out_path)]
    if not is_windows:
        cmd.append("-lm")
    res = run_cmd(cmd)
    if res["returncode"] != 0:
        raise RuntimeError(f"compile failed: {res}")
    return res


def run_engine_checks(exe: Path, bank: Path, scaler: Path, out_dir: Path, tag: str) -> Dict[str, Any]:
    version = run_cmd([exe, "version"], timeout=60)
    test_ds = run_cmd([exe, "test-ds"], timeout=120)
    test_ae = run_cmd([exe, "test-ae", "--e-dist", "2.0", "--trace"], timeout=120)
    verify = run_cmd(
        [
            exe, "verify-equiv", "--bank", bank, "--scaler", scaler,
            "--k", "1", "--beta", "0.0", "--modes", "linear,balltree,fullsort", "--split", "test",
        ],
        timeout=300,
    )
    bench_out = out_dir / f"bench_{tag}.json"
    bench = run_cmd(
        [
            exe, "bench", "--bank", bank, "--scaler", scaler, "--k", "1", "--beta", "0.0",
            "--leaf-size", "16", "--trials", "3", "--sizes", "500", "--out", bench_out,
        ],
        timeout=600,
    )
    version_j = json.loads(version["stdout"]) if version["returncode"] == 0 else None
    ds_j = json.loads(test_ds["stdout"]) if test_ds["returncode"] == 0 else None
    ae_j = json.loads(test_ae["stdout"]) if test_ae["returncode"] == 0 else None
    verify_j = json.loads(verify["stdout"]) if verify["returncode"] == 0 else None
    bench_j = json.loads(bench_out.read_text(encoding="utf-8")) if bench_out.is_file() else None
    main = (bench_j or {}).get("main_experiment", {})
    return {
        "engine_path": str(exe),
        "engine_bytes": exe.stat().st_size if exe.is_file() else None,
        "engine_sha256": sha256_file(exe) if exe.is_file() else None,
        "version": version_j,
        "test_ds_summary": (ds_j or {}).get("summary"),
        "test_ae": {
            "k3_pred_label": (ae_j or {}).get("k3", {}).get("pred_label"),
            "k3_pred_zh": (ae_j or {}).get("k3", {}).get("pred_zh"),
            "k1_pred_label": (ae_j or {}).get("k1", {}).get("pred_label"),
            "variant_e15_pred_label": (ae_j or {}).get("variants", {}).get("e_dist_1.5", {}).get("k3", {}).get("pred_label"),
            "variant_e15_tie_break_level": (ae_j or {}).get("variants", {}).get("e_dist_1.5", {}).get("k3", {}).get("tie_break_level"),
        },
        "verify_equiv": {
            "samples_checked": (verify_j or {}).get("samples_checked"),
            "differences": (verify_j or {}).get("differences"),
            "prediction_mismatches": (verify_j or {}).get("prediction_mismatches"),
            "topk_mismatches": (verify_j or {}).get("topk_mismatches"),
            "max_distance_diff": (verify_j or {}).get("max_distance_diff"),
            "tolerance": (verify_j or {}).get("tolerance"),
        },
        "bench_json": str(bench_out),
        "bench": {
            "linear_median_ms": (main.get("linear") or {}).get("median_ms"),
            "linear_trials_ms": (main.get("linear") or {}).get("trials_ms"),
            "balltree_median_ms": (main.get("balltree") or {}).get("median_ms"),
            "balltree_trials_ms": (main.get("balltree") or {}).get("trials_ms"),
            "linear_avg_dist_calcs": (main.get("linear") or {}).get("avg_dist_calcs"),
            "balltree_avg_dist_calcs": (main.get("balltree") or {}).get("avg_dist_calcs"),
            "balltree_nodes_visited": (main.get("balltree") or {}).get("nodes_visited"),
            "balltree_nodes_pruned": (main.get("balltree") or {}).get("nodes_pruned"),
            "balltree_points_pruned_annular": (main.get("balltree") or {}).get("points_pruned_annular"),
            "balltree_prune_rate": (main.get("balltree") or {}).get("prune_rate"),
            "speedup_linear_over_balltree": (
                (main.get("linear") or {}).get("median_ms", 0.0) / (main.get("balltree") or {}).get("median_ms", 0.0)
                if (main.get("balltree") or {}).get("median_ms")
                else None
            ),
            "index_build_ms": (bench_j or {}).get("index_build_ms"),
            "equivalence_gate": (bench_j or {}).get("equivalence_gate"),
        },
        "exit_codes": {
            "version": version["returncode"],
            "test_ds": test_ds["returncode"],
            "test_ae": test_ae["returncode"],
            "verify_equiv": verify["returncode"],
            "bench": bench["returncode"],
        },
    }


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AVX2 opt-in kernel A/B probe")
    ap.add_argument("--repo-root", default=str(REPO_ROOT))
    ap.add_argument("--artifacts", default="artifacts")
    ap.add_argument("--out-dir", default=None)
    args = ap.parse_args(argv)

    repo = Path(args.repo_root).resolve()
    artifacts = Path(args.artifacts)
    out_dir = Path(args.out_dir) if args.out_dir else artifacts / "optimization" / "avx2_opt_in"
    out_dir.mkdir(parents=True, exist_ok=True)
    is_windows = os.name == "nt"
    suffix = ".exe" if is_windows else ""
    bank = artifacts / "features" / "deep_trained" / "features_deep_trained256.bin"
    scaler = artifacts / "validate" / "scaler.bin"

    print(f"[avx2-probe] repo={repo} out_dir={out_dir}", flush=True)
    default_exe = out_dir / f"rose_engine_default{suffix}"
    avx2_exe = out_dir / f"rose_engine_avx2{suffix}"
    compile_default = compile_engine(repo, default_exe, [], is_windows)
    compile_avx2 = compile_engine(repo, avx2_exe, ["-DROSE_ENABLE_AVX2_KERNEL=1"], is_windows)
    print(f"[avx2-probe] compiled default exit={compile_default['returncode']} avx2 exit={compile_avx2['returncode']}", flush=True)

    default_res = run_engine_checks(default_exe, bank, scaler, out_dir, "default")
    avx2_res = run_engine_checks(avx2_exe, bank, scaler, out_dir, "avx2")
    print(
        "[avx2-probe] default linear=%.3f ms balltree=%.3f ms | avx2 linear=%.3f ms balltree=%.3f ms"
        % (
            default_res["bench"]["linear_median_ms"],
            default_res["bench"]["balltree_median_ms"],
            avx2_res["bench"]["linear_median_ms"],
            avx2_res["bench"]["balltree_median_ms"],
        ),
        flush=True,
    )

    det_keys = [
        "linear_avg_dist_calcs",
        "balltree_avg_dist_calcs",
        "balltree_nodes_visited",
        "balltree_nodes_pruned",
        "balltree_points_pruned_annular",
        "balltree_prune_rate",
    ]
    det_equal = all(default_res["bench"][k] == avx2_res["bench"][k] for k in det_keys)
    both_gates = bool(
        default_res["bench"]["equivalence_gate"].get("passed")
        and avx2_res["bench"]["equivalence_gate"].get("passed")
        and default_res["verify_equiv"]["differences"] == 0
        and avx2_res["verify_equiv"]["differences"] == 0
        and default_res["verify_equiv"]["max_distance_diff"] == 0
        and avx2_res["verify_equiv"]["max_distance_diff"] == 0
    )
    linear_gain = default_res["bench"]["linear_median_ms"] / avx2_res["bench"]["linear_median_ms"]
    balltree_gain = default_res["bench"]["balltree_median_ms"] / avx2_res["bench"]["balltree_median_ms"]
    summary = {
        "experiment": "avx2_opt_in_probe",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "repo_root": str(repo),
        "out_dir": str(out_dir),
        "platform": sys.platform,
        "is_windows": bool(is_windows),
        "macro": "ROSE_ENABLE_AVX2_KERNEL=1",
        "default_has_no_extra_macro": True,
        "compile": {
            "default": {
                "cmd": compile_default["cmd"],
                "returncode": compile_default["returncode"],
                "stderr": compile_default["stderr"],
            },
            "avx2_opt_in": {
                "cmd": compile_avx2["cmd"],
                "returncode": compile_avx2["returncode"],
                "stderr": compile_avx2["stderr"],
            },
        },
        "gcc_version": run_cmd(["gcc", "--version"])["stdout"].splitlines()[0] if run_cmd(["gcc", "--version"])["stdout"] else "",
        "default": default_res,
        "avx2_opt_in": avx2_res,
        "comparison": {
            "linear_speedup_default_over_avx2": linear_gain,
            "balltree_speedup_default_over_avx2": balltree_gain,
            "deterministic_counters_equal": det_equal,
            "deterministic_keys": det_keys,
            "both_equivalence_gates_passed": both_gates,
        },
        "conclusion": (
            "AVX2 opt-in kernel is bit-equivalent (0 diffs) and faster; keep default build pure ISO C11, "
            "enable only via -DROSE_ENABLE_AVX2_KERNEL=1"
            if (det_equal and both_gates and linear_gain > 1.0 and balltree_gain > 1.0)
            else "review required"
        ),
    }
    out_json = out_dir / "avx2_opt_in_probe.json"
    with open(out_json, "w", encoding="utf-8", newline="\n") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"[avx2-probe] wrote {out_json} ({out_json.stat().st_size} bytes)", flush=True)
    print(
        json.dumps(
            {
                "ok": True,
                "default_linear_ms": default_res["bench"]["linear_median_ms"],
                "default_balltree_ms": default_res["bench"]["balltree_median_ms"],
                "avx2_linear_ms": avx2_res["bench"]["linear_median_ms"],
                "avx2_balltree_ms": avx2_res["bench"]["balltree_median_ms"],
                "linear_speedup": linear_gain,
                "balltree_speedup": balltree_gain,
                "deterministic_counters_equal": det_equal,
                "both_equivalence_gates_passed": both_gates,
                "out_json": str(out_json),
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
