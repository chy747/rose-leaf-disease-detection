#!/usr/bin/env python3
"""Collect the status of the isolated Windows and WSL distributions into one JSON.

Reads each distribution's ``dist_manifest.json`` and ``run/pipeline_summary.json``
(plus optional acceptance report/log paths) and writes
``artifacts/dist/dist_status.json`` for the offline HTML report and final
delivery record.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional


def _read_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _python_version(exe: str) -> Optional[str]:
    path = exe
    if os.name != "nt" and re.match(r"^[A-Za-z]:\\", exe):
        # Allow collecting a Windows distribution from WSL via /mnt/<drive>/...
        path = "/mnt/" + exe[0].lower() + "/" + exe[3:].replace("\\", "/")
    try:
        proc = subprocess.run(
            [path, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        return (proc.stdout or proc.stderr).strip() or None
    except Exception as exc:
        return f"unavailable: {type(exc).__name__}: {exc}"


def _dist_entry(
    dist_dir: Path,
    repo_root: Path,
    acceptance_log: Optional[Path],
) -> Dict[str, Any]:
    dist_dir = dist_dir.resolve()
    entry: Dict[str, Any] = {
        "dist_dir": str(dist_dir),
        "exists": dist_dir.is_dir(),
        "isolated_from_repo": not str(dist_dir).lower().startswith(str(repo_root.resolve()).lower()),
    }
    manifest_path = dist_dir / "dist_manifest.json"
    if not manifest_path.is_file():
        entry["manifest_found"] = False
        return entry
    entry["manifest_found"] = True
    manifest = _read_json(manifest_path)
    entry["manifest_path"] = str(manifest_path)
    entry["version"] = manifest.get("version")
    entry["built_at"] = manifest.get("built_at")
    entry["platform"] = manifest.get("platform")
    iso = manifest.get("isolation", {})
    eng = manifest.get("engine", {})
    entry["runtime_python"] = iso.get("runtime_python")
    entry["runtime_python_version"] = iso.get("runtime_python_version") or _python_version(
        str(iso.get("runtime_python") or "")
    )
    entry["engine_path"] = eng.get("path")
    entry["engine_bytes"] = eng.get("bytes")
    entry["engine_sha256"] = eng.get("sha256")
    entry["package_files_count"] = manifest.get("package_files_count")
    entry["build_selfcheck_passed"] = (manifest.get("self_checks") or {}).get("passed")
    entry["pretrained_weights"] = manifest.get("pretrained_weights")

    pipeline_path = dist_dir / "run" / "pipeline_summary.json"
    if pipeline_path.is_file():
        ps = _read_json(pipeline_path)
        res = ps.get("results", {})
        entry["pipeline_summary_path"] = str(pipeline_path)
        entry["pipeline_passed"] = ps.get("passed")
        entry["dataset_root"] = ps.get("dataset_root")
        entry["config"] = ps.get("config")
        entry["steps_count"] = len(ps.get("steps", []))
        entry["all_steps_exit_zero"] = all(s.get("returncode") == 0 for s in ps.get("steps", []))
        entry["pipeline"] = {
            "accounting_totals": res.get("accounting_totals"),
            "train_encoder": res.get("train_encoder"),
            "validate_best": res.get("validate_best"),
            "exp1_tracks": res.get("exp1_tracks"),
            "exp2_bench": res.get("exp2_bench"),
            "predict_one": res.get("predict_one"),
            "predict_batch": res.get("predict_batch"),
            "evidence_index": res.get("evidence_index"),
            "artifact_files": res.get("artifact_files"),
        }
    else:
        entry["pipeline_summary_path"] = None
        entry["pipeline_passed"] = None

    acc_json = dist_dir / "run" / "artifacts" / "acceptance" / "acceptance_report.json"
    if acc_json.is_file():
        acc = _read_json(acc_json)
        entry["acceptance"] = {
            "passed": acc.get("passed"),
            "passed_count": acc.get("passed_count"),
            "total": acc.get("total"),
            "failed_count": acc.get("failed_count"),
            "timestamp": acc.get("timestamp"),
            "report_path": str(acc_json),
        }
    else:
        entry["acceptance"] = {"passed": None, "report_path": str(acc_json)}
    entry["acceptance_log"] = str(acceptance_log) if acceptance_log else None
    return entry


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build artifacts/dist/dist_status.json")
    ap.add_argument("--repo-root", default=".")
    ap.add_argument("--out", default="artifacts/dist/dist_status.json")
    ap.add_argument("--windows-dist", required=True)
    ap.add_argument("--wsl-dist", required=True)
    ap.add_argument("--windows-acceptance-log", default=None)
    ap.add_argument("--wsl-acceptance-log", default=None)
    args = ap.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    out_path = Path(args.out)
    win = _dist_entry(
        Path(args.windows_dist),
        repo_root,
        Path(args.windows_acceptance_log) if args.windows_acceptance_log else None,
    )
    wsl = _dist_entry(
        Path(args.wsl_dist),
        repo_root,
        Path(args.wsl_acceptance_log) if args.wsl_acceptance_log else None,
    )
    summary = {
        "both_dist_exist": bool(win.get("exists") and wsl.get("exists")),
        "both_isolated_from_repo": bool(
            win.get("isolated_from_repo") and wsl.get("isolated_from_repo")
        ),
        "both_build_selfcheck_passed": bool(
            win.get("build_selfcheck_passed") and wsl.get("build_selfcheck_passed")
        ),
        "both_pipeline_passed": bool(
            win.get("pipeline_passed") and wsl.get("pipeline_passed")
        ),
        "both_acceptance_passed": bool(
            (win.get("acceptance") or {}).get("passed")
            and (wsl.get("acceptance") or {}).get("passed")
        ),
    }
    status = {
        "schema": "rose_detect.dist_status.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "repo_root": str(repo_root),
        "windows": win,
        "wsl": wsl,
        "summary": summary,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(status, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps({"ok": True, "out": str(out_path), "summary": summary}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
