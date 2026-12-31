"""Code-level hardening tests (v1.3.0): strict CLI parsing + cm-from-csv."""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

BANK = REPO_ROOT / "artifacts" / "features" / "deep_trained" / "features_deep_trained256.bin"
SCALER = REPO_ROOT / "artifacts" / "validate" / "scaler.bin"


def _find_engine() -> Path | None:
    env = os.environ.get("ROSE_ENGINE")
    cands = []
    if env:
        cands.append(Path(env))
    cands.extend(
        [
            REPO_ROOT / "build" / "rose_engine.exe",
            REPO_ROOT / "build" / "rose_engine",
            REPO_ROOT / "artifacts" / "release" / "bin" / "win" / "rose_engine.exe",
            REPO_ROOT / "artifacts" / "release" / "bin" / "linux" / "rose_engine",
        ]
    )
    for c in cands:
        if c.is_file():
            return c
    return None


ENGINE = _find_engine()


def _run(args, timeout=120):
    proc = subprocess.run(
        [str(ENGINE), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        cwd=str(REPO_ROOT),
    )
    return proc


class StrictArgParsingTests(unittest.TestCase):
    def setUp(self) -> None:
        if ENGINE is None:
            self.skipTest("rose_engine binary not built")

    def test_rejects_leading_whitespace_and_plus_in_u32(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            for bad in (" 1", "+1", "1 ", "1x", "0x1"):
                proc = _run(
                    [
                        "predict-batch",
                        "--bank",
                        str(BANK),
                        "--k",
                        bad,
                        "--out-pred",
                        str(Path(td) / "p.csv"),
                        "--out-cm",
                        str(Path(td) / "c.csv"),
                    ]
                )
                self.assertNotEqual(proc.returncode, 0, msg=f"accepted --k {bad!r}")

    def test_rejects_empty_items_and_overflow_in_csv_lists(self) -> None:
        cases = [
            ("select-k", ["--bank", str(BANK), "--ks", "1,,3"]),
            ("select-k", ["--bank", str(BANK), "--ks", "1,"]),
            ("select-k", ["--bank", str(BANK), "--ks", ",1"]),
            ("select-k", ["--bank", str(BANK), "--betas", "0.0,,0.5"]),
            ("select-k", ["--bank", str(BANK), "--ks", ",".join(["1"] * 65)]),
            ("verify-equiv", ["--bank", str(BANK), "--modes", "linear,,balltree"]),
            ("verify-equiv", ["--bank", str(BANK), "--modes", "linear,balltree,"]),
            ("verify-equiv", ["--bank", str(BANK), "--beta", "0x1p0"]),
            ("verify-equiv", ["--bank", str(BANK), "--beta", " 0.5"]),
        ]
        for cmd, args in cases:
            proc = _run([cmd, *args])
            self.assertNotEqual(proc.returncode, 0, msg=f"accepted {cmd} {args}")
            doc = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertFalse(doc.get("ok"))

    def test_valid_lists_still_accepted(self) -> None:
        proc = _run(
            [
                "verify-equiv",
                "--bank",
                str(BANK),
                "--k",
                "1",
                "--beta",
                "0.0",
                "--modes",
                "linear,balltree",
                "--split",
                "test",
                "--scaler",
                str(SCALER),
            ]
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr[-300:])
        doc = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertTrue(doc["ok"])
        self.assertEqual(doc["differences"], 0)


class CmFromCsvTests(unittest.TestCase):
    def setUp(self) -> None:
        if ENGINE is None:
            self.skipTest("rose_engine binary not built")

    def test_synthetic_csv_rebuilds_matrix_and_misclassified(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            pred_csv = td / "pred.csv"
            pred_csv.write_text(
                "sample_id,display_id,split,true_label,true_label_zh,pred_label,pred_label_zh\n"
                "6,R00005,TEST,0,黑斑病,0,黑斑病\n"
                "7,R00006,TEST,1,霜霉病,2,干叶\n"
                "8,R00007,TEST,4,虫孔,3,健康叶\n"
                "bad,row,here,0,黑斑病,0,黑斑病\n"
                "9,R00008,TEST,9,黑斑病,0,黑斑病\n"
                "10,R00009,TEST,2,干叶,2,干叶\n",
                encoding="utf-8",
            )
            cm_out = td / "cm.csv"
            mis_out = td / "mis.csv"
            proc = _run(
                [
                    "cm-from-csv",
                    "--pred-csv",
                    str(pred_csv),
                    "--cm-out",
                    str(cm_out),
                    "--mis-out",
                    str(mis_out),
                    "--filter-pair",
                    "4,3",
                ]
            )
            # Malformed rows -> ok=false, status=ROSE_ERR_BAD_FORMAT(3), outputs still written.
            self.assertEqual(proc.returncode, 3)
            doc = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertFalse(doc["ok"])
            self.assertEqual(doc["valid_rows"], 4)
            self.assertEqual(doc["bad_rows"], 2)
            self.assertEqual(doc["total"], 4)
            self.assertEqual(doc["correct"], 2)
            self.assertEqual(doc["filter_pair"]["matched"], 1)
            self.assertEqual(doc["filter_pair"]["sample_ids"], [8])
            rows = list(csv.DictReader(cm_out.open(encoding="utf-8")))
            self.assertEqual(len(rows), 5)
            by_true = {int(r["true_label"]): r for r in rows}
            self.assertEqual(int(by_true[0]["pred_0"]), 1)
            self.assertEqual(int(by_true[1]["pred_2"]), 1)
            self.assertEqual(int(by_true[4]["pred_3"]), 1)
            self.assertEqual(int(by_true[2]["pred_2"]), 1)
            mis_text = mis_out.read_text(encoding="utf-8")
            self.assertIn("7,1,霜霉病,2,干叶", mis_text)
            self.assertIn("8,4,虫孔,3,健康叶", mis_text)
            self.assertNotIn("6,", mis_text)

    def test_rejects_missing_header_and_empty_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            bad = td / "bad.csv"
            bad.write_text("foo,bar\n1,2\n", encoding="utf-8")
            proc = _run(["cm-from-csv", "--pred-csv", str(bad), "--cm-out", str(td / "c.csv")])
            self.assertNotEqual(proc.returncode, 0)
            empty = td / "empty.csv"
            empty.write_text("sample_id,true_id,pred_id\n", encoding="utf-8")
            proc = _run(["cm-from-csv", "--pred-csv", str(empty), "--cm-out", str(td / "c2.csv")])
            self.assertNotEqual(proc.returncode, 0)

    def test_real_predict_batch_output_roundtrip(self) -> None:
        if not BANK.is_file() or not SCALER.is_file():
            self.skipTest("feature bank/scaler not present")
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            pred_csv = td / "pred.csv"
            cm1 = td / "cm1.csv"
            proc = _run(
                [
                    "predict-batch",
                    "--bank",
                    str(BANK),
                    "--split",
                    "test",
                    "--k",
                    "1",
                    "--beta",
                    "0.0",
                    "--mode",
                    "balltree",
                    "--scaler",
                    str(SCALER),
                    "--out-pred",
                    str(pred_csv),
                    "--out-cm",
                    str(cm1),
                ]
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr[-300:])
            cm2 = td / "cm2.csv"
            mis = td / "mis.csv"
            proc = _run(
                [
                    "cm-from-csv",
                    "--pred-csv",
                    str(pred_csv),
                    "--cm-out",
                    str(cm2),
                    "--mis-out",
                    str(mis),
                    "--filter-pair",
                    "4,3",
                ]
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr[-300:])
            doc = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertEqual(doc["valid_rows"], 490)
            self.assertEqual(doc["total"], 490)
            self.assertEqual(doc["correct"], 489)
            self.assertEqual(doc["bad_rows"], 0)
            self.assertEqual(doc["filter_pair"]["sample_ids"], [2423])
            self.assertEqual(cm1.read_text(encoding="utf-8"), cm2.read_text(encoding="utf-8"))
            self.assertEqual(len(mis.read_text(encoding="utf-8").strip().splitlines()), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)