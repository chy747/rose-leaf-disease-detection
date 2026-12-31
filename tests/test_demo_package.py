"""Tests for scripts/build_demo_package.py (zero-dependency Windows demo zip)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SCRIPT = REPO_ROOT / "scripts" / "build_demo_package.py"
SPEC = importlib.util.spec_from_file_location("build_demo_package", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
bdp = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bdp)


def make_bank(path: Path, n: int = 6, d: int = 256) -> None:
    header = b"ROSEFEAT" + struct.pack("<6I", 2, 3, n, d, 1, 0)
    header = header.ljust(64, b"\x00")
    ids = struct.pack(f"<{n}I", *range(1, n + 1))
    feats = b"".join(struct.pack(f"<{d}f", *([float(i + 1)] * d)) for i in range(n))
    labels = struct.pack(f"<{n}b", *[i % 5 for i in range(n)])
    splits = struct.pack(f"<{n}B", *([0, 1, 2, 3, 2, 2]))
    path.write_bytes(header + ids + feats + labels + splits)


class DemoPackageUnitTests(unittest.TestCase):
    def test_parse_bank_and_query_bin_header(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bank_path = Path(td) / "bank.bin"
            make_bank(bank_path)
            bank = bdp.parse_bank(bank_path)
            self.assertEqual(bank["n"], 6)
            self.assertEqual(bank["d"], 256)
            self.assertEqual(list(bank["splits"]), [0, 1, 2, 3, 2, 2])
            rows = bdp.pick_test_rows(bank, 2)
            self.assertEqual(rows, [2, 4])
            qb = bdp.query_bin_bytes(bank, rows[0])
            self.assertEqual(qb[:8], b"ROSEQRY1")
            dim, dtype = struct.unpack("<II", qb[8:16])
            self.assertEqual(dim, 256)
            self.assertEqual(dtype, 1)
            self.assertEqual(len(qb), 16 + 256 * 4)
            first = struct.unpack("<f", qb[16:20])[0]
            self.assertAlmostEqual(first, 3.0)

    def test_build_package_structure_and_checksums(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            engine = tmp / "rose_engine.exe"
            engine.write_bytes(b"MZ" + b"\x00" * 62)
            bank_path = tmp / "bank.bin"
            make_bank(bank_path)
            scaler = tmp / "scaler.bin"
            scaler.write_bytes(b"ROSESCAL" + b"\x00" * 56)
            out = tmp / "rose-demo-win64-test.zip"
            res = bdp.build_demo_package(
                repo_root=REPO_ROOT,
                out_path=out,
                engine_path=engine,
                bank_path=bank_path,
                scaler_path=scaler,
                query_count=2,
            )
            self.assertTrue(res["ok"])
            self.assertTrue(out.is_file())
            self.assertEqual(len(res["query_files"]), 2)
            with zipfile.ZipFile(out) as zf:
                names = set(zf.namelist())
                for req in (
                    "rose_engine.exe",
                    "artifacts/features_deep_trained256.bin",
                    "artifacts/validate/scaler.bin",
                    "queries/queries_index.csv",
                    "01_test_ds.bat",
                    "02_test_ae.bat",
                    "03_predict_batch.bat",
                    "04_predict_one.bat",
                    "05_verify_equiv.bat",
                    "06_graph_analyze.bat",
                    "07_cm_from_csv.bat",
                    "使用说明_看这里.txt",
                    "VERSION_INFO.txt",
                    "SHA256SUMS.txt",
                ):
                    self.assertIn(req, names)
                sums = zf.read("SHA256SUMS.txt").decode("utf-8").splitlines()
                for line in sums:
                    digest, name = line.split("  ", 1)
                    self.assertEqual(hashlib.sha256(zf.read(name)).hexdigest(), digest)
                self.assertIn(b"predict-one", zf.read("04_predict_one.bat"))
                self.assertIn(b"ROSEQRY1", zf.read(res["query_files"][0])[:8])
            meta = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
            self.assertEqual(meta["sha256"], res["sha256"])


if __name__ == "__main__":
    unittest.main(verbosity=2)