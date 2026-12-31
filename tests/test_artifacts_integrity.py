"""Read-only integrity gate for archived artifacts and the delivery dashboard.

Run with:
    python tests\\test_artifacts_integrity.py

Every test only reads repository files (or runs the CLI in help/version modes)
and never writes into the repository. ``sys.dont_write_bytecode`` is set before
importing ``rose_detect`` and child processes inherit ``PYTHONDONTWRITEBYTECODE``
so no ``__pycache__`` directories are created.
"""
from __future__ import annotations

import sys

# Keep importing the package under test from writing __pycache__ into the repo.
sys.dont_write_bytecode = True

import hashlib
import html
import json
import os
import re
import subprocess
import time
import unittest
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from rose_detect import __version__ as ROSE_VERSION  # noqa: E402
from rose_detect.report import SECTION_ORDER  # noqa: E402

EXPECTED_SUBCOMMANDS = (
    "prepare-data",
    "train-encoder",
    "extract-features",
    "validate",
    "exp1-features",
    "exp2-structures",
    "predict-one",
    "predict-batch",
    "export-evidence",
)
EMBEDDED_DOCS = (
    "docs/OPTIMIZATION_REPORT.md",
    "docs/CRITIC_REPORT.md",
    "docs/CRITIC_REPORT_OPTIMIZATION.md",
    "docs/DELIVERY_RECORD.md",
)
DETERMINISTIC_BENCH_FIELDS = (
    "total_dist_calcs",
    "avg_dist_calcs",
    "nodes_visited",
    "nodes_pruned",
    "points_pruned_annular",
    "prune_rate",
)
AVX2_PROBE_PATHS = (
    "artifacts/optimization/avx2_opt_in/avx2_opt_in_probe.json",
    "artifacts/optimization/avx2_opt_in_wsl/avx2_opt_in_probe.json",
)


class ArtifactsIntegrityTests(unittest.TestCase):
    maxDiff = 2000

    def _load_json(self, rel_path: str) -> Any:
        path = REPO / rel_path
        self.assertTrue(
            path.is_file(),
            msg=f"required artifact missing: {rel_path} ({path})",
        )
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            self.fail(f"artifact is not valid JSON: {rel_path}: {exc}")

    def _dict_field(self, doc: Any, key: str, label: str) -> dict:
        self.assertIsInstance(doc, dict, msg=f"{label}: expected a JSON object")
        self.assertIn(key, doc, msg=f"{label}: missing key {key!r}")
        value = doc[key]
        self.assertIsInstance(
            value, dict, msg=f"{label}.{key}: expected a JSON object"
        )
        return value

    def _run_cli(self, *args: str) -> subprocess.CompletedProcess:
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return subprocess.run(
            [sys.executable, "-m", "rose_detect", *args],
            cwd=str(REPO),
            env=env,
            capture_output=True,
            timeout=60,
        )

    def test_all_artifacts_json_parse(self) -> None:
        artifacts_dir = REPO / "artifacts"
        self.assertTrue(
            artifacts_dir.is_dir(), msg=f"artifacts directory missing: {artifacts_dir}"
        )
        paths = sorted(p for p in artifacts_dir.rglob("*.json") if p.is_file())
        self.assertGreaterEqual(
            len(paths),
            58,
            msg=f"expected at least 58 artifacts/**/*.json files, found {len(paths)}",
        )
        started = time.perf_counter()
        for path in paths:
            rel = path.relative_to(REPO).as_posix()
            try:
                json.loads(path.read_text(encoding="utf-8"))
            except Exception as exc:  # noqa: BLE001 - report exact file + error
                self.fail(f"failed to parse JSON artifact {rel}: {exc!r}")
        elapsed = time.perf_counter() - started
        print(
            f"[test_all_artifacts_json_parse] parsed {len(paths)} JSON files "
            f"under artifacts/ in {elapsed:.4f}s",
            flush=True,
        )

    def test_dashboard_matches_build_log(self) -> None:
        log = self._load_json("artifacts/logs/build_report.log")
        self.assertIsInstance(
            log, dict, msg="artifacts/logs/build_report.log must contain a JSON object"
        )
        dashboard_path = REPO / "artifacts" / "report" / "dashboard.html"
        self.assertTrue(
            dashboard_path.is_file(), msg=f"dashboard missing: {dashboard_path}"
        )
        raw = dashboard_path.read_bytes()
        text = raw.decode("utf-8")

        self.assertEqual(
            log.get("bytes"),
            len(raw),
            msg=(
                f"build_report.log bytes={log.get('bytes')!r} != "
                f"dashboard.html size {len(raw)}"
            ),
        )
        self.assertEqual(
            log.get("sha256"),
            hashlib.sha256(raw).hexdigest(),
            msg="build_report.log sha256 does not match artifacts/report/dashboard.html",
        )
        self.assertIs(
            log.get("ok"), True, msg="build_report.log ok must be True"
        )
        self.assertEqual(
            log.get("sections"),
            list(SECTION_ORDER),
            msg=(
                "build_report.log sections must equal "
                "rose_detect.report.SECTION_ORDER"
            ),
        )
        self.assertEqual(
            len(log.get("sections") or []),
            10,
            msg="dashboard must contain exactly 10 sections",
        )
        section_ids = re.findall(r'<section id="([^"]+)"', text)
        self.assertEqual(
            section_ids,
            list(SECTION_ORDER),
            msg=(
                f"dashboard <section id> sequence {section_ids!r} != "
                f"SECTION_ORDER {list(SECTION_ORDER)!r}"
            ),
        )
        self.assertEqual(
            log.get("images_embedded"),
            33,
            msg=(
                f"build_report.log images_embedded={log.get('images_embedded')!r}, "
                "expected 33"
            ),
        )
        image_srcs = re.findall(r'src="data:image/[A-Za-z0-9.+-]+;base64,', text)
        self.assertEqual(
            len(image_srcs),
            33,
            msg=f"dashboard embeds {len(image_srcs)} data:image src attributes, expected 33",
        )

        lower_text = text.lower()
        self.assertNotIn(
            "http://",
            lower_text,
            msg="dashboard HTML must contain no literal http:// URL",
        )
        self.assertNotIn(
            "https://",
            lower_text,
            msg="dashboard HTML must contain no literal https:// URL",
        )
        self.assertNotIn(
            "<script src=",
            text,
            msg="dashboard HTML must contain no external <script src=...>",
        )
        self.assertNotIn(
            '<link rel="stylesheet"',
            text,
            msg='dashboard HTML must contain no external <link rel="stylesheet">',
        )
        self.assertNotIn(
            b"\r\n",
            raw,
            msg="dashboard.html must use LF line endings (no CRLF bytes)",
        )
        self.assertTrue(
            raw.startswith(b"<!DOCTYPE html>"),
            msg="dashboard.html must start with <!DOCTYPE html>",
        )

    def test_embedded_docs_match_disk(self) -> None:
        dashboard_path = REPO / "artifacts" / "report" / "dashboard.html"
        self.assertTrue(
            dashboard_path.is_file(), msg=f"dashboard missing: {dashboard_path}"
        )
        text = dashboard_path.read_text(encoding="utf-8")
        for rel in EMBEDDED_DOCS:
            disk_path = REPO / rel
            self.assertTrue(
                disk_path.is_file(), msg=f"embedded doc missing on disk: {rel}"
            )
            disk = disk_path.read_text(encoding="utf-8")
            pattern = re.compile(
                r"<details[^>]*><summary>"
                + re.escape(rel)
                + r'[^<]*</summary><pre class="code-block">(.*?)</pre>',
                re.S,
            )
            matches = pattern.findall(text)
            self.assertEqual(
                len(matches),
                1,
                msg=(
                    f"expected exactly 1 embedded <details> block for {rel}, "
                    f"found {len(matches)}"
                ),
            )
            embedded = html.unescape(matches[0])
            self.assertEqual(
                len(embedded),
                len(disk),
                msg=(
                    f"embedded doc {rel} length {len(embedded)} != "
                    f"disk length {len(disk)}"
                ),
            )
            self.assertEqual(
                embedded,
                disk,
                msg=f"embedded doc {rel} differs from disk copy",
            )

    def test_cli_version_help_and_leaf_size(self) -> None:
        proc = self._run_cli("--version")
        stdout = proc.stdout.decode("utf-8")
        stderr = proc.stderr.decode("utf-8")
        self.assertEqual(
            proc.returncode,
            0,
            msg=f"rose_detect --version exit={proc.returncode} stderr={stderr!r}",
        )
        self.assertIn(
            f"rose-detect {ROSE_VERSION}",
            stdout,
            msg=f"rose_detect --version stdout={stdout!r}",
        )

        proc = self._run_cli("--help")
        stdout = proc.stdout.decode("utf-8")
        stderr = proc.stderr.decode("utf-8")
        self.assertEqual(
            proc.returncode,
            0,
            msg=f"rose_detect --help exit={proc.returncode} stderr={stderr!r}",
        )
        self.assertEqual(
            len(EXPECTED_SUBCOMMANDS),
            9,
            msg="expected exactly 9 CLI subcommands",
        )
        for name in EXPECTED_SUBCOMMANDS:
            self.assertIn(
                name,
                stdout,
                msg=(
                    f"rose_detect --help output missing subcommand {name!r}; "
                    f"stdout={stdout!r}"
                ),
            )

        proc = self._run_cli("predict-one", "--help")
        stdout = proc.stdout.decode("utf-8")
        stderr = proc.stderr.decode("utf-8")
        self.assertEqual(
            proc.returncode,
            0,
            msg=(
                f"rose_detect predict-one --help exit={proc.returncode} "
                f"stderr={stderr!r}"
            ),
        )
        self.assertIn(
            "--leaf-size",
            stdout,
            msg=f"rose_detect predict-one --help missing --leaf-size; stdout={stdout!r}",
        )

    def test_optimization_numbers_consistent(self) -> None:
        bench = self._load_json("artifacts/exp2/bench.json")
        bench_before = self._load_json(
            "artifacts/optimization/bench_before_distance_unroll.json"
        )
        gate = self._dict_field(bench, "equivalence_gate", "artifacts/exp2/bench.json")
        self.assertIs(
            gate.get("passed"),
            True,
            msg="artifacts/exp2/bench.json equivalence_gate.passed must be True",
        )
        self.assertEqual(
            gate.get("samples_checked"),
            490,
            msg="artifacts/exp2/bench.json equivalence_gate.samples_checked must be 490",
        )
        self.assertEqual(
            gate.get("differences"),
            0,
            msg="artifacts/exp2/bench.json equivalence_gate.differences must be 0",
        )
        self.assertEqual(
            gate.get("max_distance_diff"),
            0,
            msg="artifacts/exp2/bench.json equivalence_gate.max_distance_diff must be 0",
        )

        after_main = self._dict_field(
            bench, "main_experiment", "artifacts/exp2/bench.json"
        )
        before_main = self._dict_field(
            bench_before,
            "main_experiment",
            "artifacts/optimization/bench_before_distance_unroll.json",
        )
        for mode in ("linear", "balltree"):
            after_mode = self._dict_field(
                after_main, mode, "artifacts/exp2/bench.json main_experiment"
            )
            before_mode = self._dict_field(
                before_main,
                mode,
                "artifacts/optimization/bench_before_distance_unroll.json main_experiment",
            )
            median_after = after_mode.get("median_ms")
            median_before = before_mode.get("median_ms")
            self.assertIsInstance(
                median_after,
                (int, float),
                msg=f"exp2/bench.json {mode}.median_ms must be numeric, got {median_after!r}",
            )
            self.assertIsInstance(
                median_before,
                (int, float),
                msg=(
                    f"bench_before_distance_unroll.json {mode}.median_ms must be "
                    f"numeric, got {median_before!r}"
                ),
            )
            self.assertGreater(
                median_after,
                0,
                msg=f"exp2/bench.json {mode}.median_ms must be > 0, got {median_after!r}",
            )
            self.assertGreater(
                median_before,
                0,
                msg=(
                    f"bench_before_distance_unroll.json {mode}.median_ms must be > 0, "
                    f"got {median_before!r}"
                ),
            )
            self.assertLess(
                median_after,
                median_before,
                msg=(
                    f"{mode}.median_ms after optimization ({median_after!r}) must be "
                    f"less than before ({median_before!r})"
                ),
            )
            for field in DETERMINISTIC_BENCH_FIELDS:
                self.assertIn(
                    field,
                    before_mode,
                    msg=f"bench_before_distance_unroll.json {mode} missing {field!r}",
                )
                self.assertIn(
                    field,
                    after_mode,
                    msg=f"exp2/bench.json {mode} missing {field!r}",
                )
                self.assertEqual(
                    after_mode[field],
                    before_mode[field],
                    msg=(
                        f"{mode}.{field} changed between before and after optimization: "
                        f"{before_mode[field]!r} -> {after_mode[field]!r}"
                    ),
                )

        self.assertEqual(
            bench["main_experiment"]["balltree"]["avg_dist_calcs"],
            703.361224489796,
            msg=(
                "artifacts/exp2/bench.json main_experiment.balltree.avg_dist_calcs "
                "must equal 703.361224489796"
            ),
        )

        sweep = self._load_json("artifacts/optimization/leaf_size_sweep.json")
        rows = sweep.get("rows") if isinstance(sweep, dict) else None
        self.assertIsInstance(
            rows,
            list,
            msg="artifacts/optimization/leaf_size_sweep.json rows must be a list",
        )
        self.assertEqual(
            len(rows),
            6,
            msg=f"leaf_size_sweep.json must have 6 rows, got {len(rows)}",
        )
        leaf_sizes = [
            row.get("leaf_size") if isinstance(row, dict) else None for row in rows
        ]
        self.assertEqual(
            leaf_sizes,
            [4, 8, 16, 32, 64, 128],
            msg=(
                f"leaf_size_sweep.json row leaf_sizes={leaf_sizes!r}, "
                "expected [4, 8, 16, 32, 64, 128]"
            ),
        )
        for row in rows:
            label = row.get("leaf_size") if isinstance(row, dict) else row
            gate_row = row.get("equivalence_gate") if isinstance(row, dict) else None
            self.assertIsInstance(
                gate_row,
                dict,
                msg=(
                    f"leaf_size_sweep.json row leaf_size={label!r} "
                    "missing equivalence_gate object"
                ),
            )
            self.assertIs(
                gate_row.get("passed"),
                True,
                msg=(
                    f"leaf_size_sweep.json leaf_size={label!r} "
                    "equivalence_gate.passed must be True"
                ),
            )
        self.assertEqual(
            sweep.get("fastest_leaf_size_observed"),
            64,
            msg=(
                "leaf_size_sweep.json fastest_leaf_size_observed="
                f"{sweep.get('fastest_leaf_size_observed')!r}, expected 64"
            ),
        )

        tta = self._load_json("artifacts/optimization/tta_ensemble_probe.json")
        conclusions = self._dict_field(
            tta, "conclusions", "artifacts/optimization/tta_ensemble_probe.json"
        )
        for key in (
            "tta_improved_accuracy",
            "distance_fusion_improved_accuracy",
            "feature_concat_improved_accuracy",
        ):
            self.assertIn(
                key,
                conclusions,
                msg=f"tta_ensemble_probe.json conclusions missing {key!r}",
            )
            self.assertIs(
                conclusions[key],
                False,
                msg=(
                    f"tta_ensemble_probe.json conclusions.{key} must be False, "
                    f"got {conclusions[key]!r}"
                ),
            )
        for collection in (
            "tta_variants",
            "distance_fusion",
            "feature_concat_fusion",
        ):
            variants = tta.get(collection)
            self.assertIsInstance(
                variants,
                list,
                msg=f"tta_ensemble_probe.json {collection} must be a list",
            )
            self.assertTrue(
                len(variants) > 0,
                msg=f"tta_ensemble_probe.json {collection} must not be empty",
            )
            for idx, variant in enumerate(variants):
                self.assertIsInstance(
                    variant,
                    dict,
                    msg=f"tta_ensemble_probe.json {collection}[{idx}] must be an object",
                )
                correct = variant.get("correct")
                self.assertIsInstance(
                    correct,
                    int,
                    msg=(
                        f"tta_ensemble_probe.json {collection}[{idx}].correct "
                        f"must be an int, got {correct!r}"
                    ),
                )
                self.assertLessEqual(
                    correct,
                    489,
                    msg=(
                        f"tta_ensemble_probe.json {collection}[{idx}] correct="
                        f"{correct} exceeds 489 (baseline single-view is 489/490)"
                    ),
                )

        channels_last = self._load_json(
            "artifacts/optimization/channels_last_probe.json"
        )
        cl_conclusions = self._dict_field(
            channels_last,
            "conclusions",
            "artifacts/optimization/channels_last_probe.json",
        )
        self.assertIs(
            cl_conclusions.get("channels_last_faster_on_both_batch_sizes"),
            False,
            msg=(
                "channels_last_probe.json "
                "conclusions.channels_last_faster_on_both_batch_sizes must be False"
            ),
        )

        for rel in AVX2_PROBE_PATHS:
            probe = self._load_json(rel)
            comparison = self._dict_field(probe, "comparison", rel)
            self.assertIs(
                comparison.get("deterministic_counters_equal"),
                True,
                msg=f"{rel} comparison.deterministic_counters_equal must be True",
            )
            self.assertIs(
                comparison.get("both_equivalence_gates_passed"),
                True,
                msg=f"{rel} comparison.both_equivalence_gates_passed must be True",
            )
            for key in (
                "linear_speedup_default_over_avx2",
                "balltree_speedup_default_over_avx2",
            ):
                value = comparison.get(key)
                self.assertIsInstance(
                    value,
                    (int, float),
                    msg=f"{rel} comparison.{key} must be numeric, got {value!r}",
                )
                self.assertGreater(
                    value,
                    1.0,
                    msg=f"{rel} comparison.{key}={value!r} must be > 1.0",
                )

    def test_evidence_index_hashes(self) -> None:
        rel = "artifacts/evidence/evidence_index.json"
        index = self._load_json(rel)
        self.assertIsInstance(index, dict, msg=f"{rel} must contain a JSON object")
        self.assertIn("self_record", index, msg=f"{rel} missing self_record")
        self.assertIsInstance(
            index["self_record"],
            dict,
            msg=f"{rel} self_record must be a JSON object",
        )
        self.assertTrue(
            index["self_record"], msg=f"{rel} self_record must not be empty"
        )
        files = index.get("files")
        self.assertIsInstance(files, list, msg=f"{rel} files must be a list")
        self.assertTrue(len(files) > 0, msg=f"{rel} files must not be empty")
        for idx, entry in enumerate(files):
            self.assertIsInstance(
                entry, dict, msg=f"{rel} files[{idx}] must be a JSON object"
            )
            raw_path = entry.get("path")
            self.assertIsInstance(
                raw_path,
                str,
                msg=f"{rel} files[{idx}].path must be a string, got {raw_path!r}",
            )
            self.assertTrue(
                raw_path, msg=f"{rel} files[{idx}].path must not be empty"
            )
            posix_rel = raw_path.replace("\\", "/")
            self.assertNotEqual(
                Path(posix_rel).name,
                "evidence_index.json",
                msg=(
                    f"{rel} files[] must not include evidence_index.json itself "
                    f"(entry {idx}: {raw_path})"
                ),
            )
            disk_path = REPO / posix_rel
            self.assertTrue(
                disk_path.is_file(),
                msg=(
                    f"{rel} files[{idx}] path missing on disk: "
                    f"{raw_path} -> {disk_path}"
                ),
            )
            data = disk_path.read_bytes()
            self.assertEqual(
                len(data),
                entry.get("bytes"),
                msg=(
                    f"{rel} files[{idx}] bytes mismatch for {raw_path}: "
                    f"index={entry.get('bytes')!r} disk={len(data)}"
                ),
            )
            self.assertEqual(
                hashlib.sha256(data).hexdigest(),
                entry.get("sha256"),
                msg=f"{rel} files[{idx}] sha256 mismatch for {raw_path}",
            )
        self.assertEqual(
            index.get("c11_test_ds_summary"),
            {"total": 34, "passed": 34, "failed": 0},
            msg=(
                "evidence_index.json c11_test_ds_summary must be "
                "{'total': 34, 'passed': 34, 'failed': 0}"
            ),
        )

    def test_dist_status_if_present(self) -> None:
        rel = "artifacts/dist/dist_status.json"
        path = REPO / "artifacts" / "dist" / "dist_status.json"
        if not path.is_file():
            self.skipTest(f"optional artifact not present: {rel}")
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            self.fail(f"{rel} is not valid JSON: {exc}")
        self.assertIsInstance(doc, dict, msg=f"{rel} must contain a JSON object")
        repo_root = REPO.resolve()
        for key in ("windows", "wsl"):
            self.assertIn(key, doc, msg=f"{rel} missing top-level key {key!r}")
            entry = doc[key]
            self.assertIsInstance(
                entry, dict, msg=f"{rel} {key} must be a JSON object"
            )
            dist_dir_raw = entry.get("dist_dir")
            self.assertIsInstance(
                dist_dir_raw,
                str,
                msg=f"{rel} {key}.dist_dir must be a string, got {dist_dir_raw!r}",
            )
            self.assertTrue(
                dist_dir_raw.strip(),
                msg=f"{rel} {key}.dist_dir must not be empty",
            )
            dist_path = Path(dist_dir_raw)
            if dist_path.is_absolute() or dist_dir_raw.startswith(("/", "\\")):
                # On Windows a POSIX-absolute path (e.g. the WSL dist dir) is
                # not reported as absolute by Path(); resolve it directly
                # instead of joining it onto the repository root.
                resolved = dist_path.resolve()
            else:
                resolved = (REPO / dist_path).resolve()
            inside_repo = resolved == repo_root or repo_root in resolved.parents
            self.assertFalse(
                inside_repo,
                msg=(
                    f"{rel} {key}.dist_dir must be outside the repository, "
                    f"resolved to {resolved} (repo root {repo_root})"
                ),
            )
            pipeline = entry.get("pipeline")
            if isinstance(pipeline, dict) and "passed" in pipeline:
                pipeline_passed = pipeline.get("passed")
            elif "pipeline_passed" in entry:
                pipeline_passed = entry.get("pipeline_passed")
            else:
                pipeline_passed = None
            self.assertIs(
                pipeline_passed,
                True,
                msg=(
                    f"{rel} {key}.pipeline.passed (or {key}.pipeline_passed) "
                    f"must be True, got {pipeline_passed!r}"
                ),
            )
            if "acceptance" in entry:
                acceptance = entry["acceptance"]
                if isinstance(acceptance, dict):
                    self.assertIs(
                        acceptance.get("passed"),
                        True,
                        msg=(
                            f"{rel} {key}.acceptance.passed must be True, "
                            f"got {acceptance.get('passed')!r}"
                        ),
                    )
                else:
                    self.fail(
                        f"{rel} {key}.acceptance must be a JSON object with "
                        f"'passed', got {type(acceptance).__name__}"
                    )


if __name__ == "__main__":
    started = time.perf_counter()
    program = unittest.main(verbosity=2, exit=False)
    elapsed = time.perf_counter() - started
    result = program.result
    print(
        f"[test_artifacts_integrity] tests={result.testsRun} "
        f"failures={len(result.failures)} errors={len(result.errors)} "
        f"skipped={len(result.skipped)} elapsed={elapsed:.4f}s",
        flush=True,
    )
    sys.exit(0 if result.wasSuccessful() else 1)
