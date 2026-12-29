"""Unit tests for rose_detect.traditional (SPEC 4.3, 64-dim traditional features).

Run directly with::

    python tests/test_traditional.py
"""
from __future__ import annotations

import csv
import hashlib
import importlib
import json
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rose_detect import constants, features_io
from rose_detect.preprocessing import preprocess_file
from rose_detect.traditional import (
    FEATURE_GROUPS,
    TRADITIONAL_DIM,
    extract_traditional_bank,
    extract_traditional_features,
)

H = 224
W = 224


def _make_images():
    """Deterministic synthetic 224x224 RGB images covering the required cases."""
    images = {}
    images["white"] = np.full((H, W, 3), 255, dtype=np.uint8)
    images["black"] = np.zeros((H, W, 3), dtype=np.uint8)
    images["pure_green"] = np.full((H, W, 3), (0, 255, 0), dtype=np.uint8)

    green = np.empty((H, W, 3), dtype=np.uint8)
    green[...] = np.array((32, 160, 40), dtype=np.uint8)
    # Deterministic leaf-vein-like texture.
    for x in range(0, W, 16):
        green[:, x : x + 2] = np.array((60, 190, 60), dtype=np.uint8)
    for y in range(0, H, 32):
        green[y : y + 1, :] = np.array((70, 200, 70), dtype=np.uint8)
    images["green"] = green

    dry = np.empty((H, W, 3), dtype=np.uint8)
    dry[...] = np.array((205, 180, 60), dtype=np.uint8)
    dry[::7, :] = np.array((170, 120, 30), dtype=np.uint8)
    images["dry_yellow"] = dry

    yy, xx = np.ogrid[:H, :W]
    spot = green.copy()
    spot[(yy - 112) ** 2 + (xx - 112) ** 2 <= 30 ** 2] = np.array((15, 10, 10), dtype=np.uint8)
    images["black_spot"] = spot

    hole = green.copy()
    hole[(yy - 112) ** 2 + (xx - 112) ** 2 <= 18 ** 2] = np.array((255, 255, 255), dtype=np.uint8)
    images["white_hole"] = hole
    return images


def _ensure_data_governance():
    """Use the real data_governance if present, else a frozen-interface stub.

    ``rose_detect/data_governance.py`` is owned by another worker and may not
    exist yet; the stub implements exactly the frozen interface
    ``read_manifest(manifest_path) -> list[dict]`` and
    ``load_manifest_image(dataset_root, row) -> uint8 (224, 224, 3)``.
    """
    try:
        mod = importlib.import_module("rose_detect.data_governance")
        return mod, False
    except ModuleNotFoundError as exc:
        if exc.name != "rose_detect.data_governance":
            raise
    mod = types.ModuleType("rose_detect.data_governance")

    def read_manifest(manifest_path):
        with open(manifest_path, "r", encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    def load_manifest_image(dataset_root, row):
        return preprocess_file(Path(dataset_root) / row["rel_image_key"])

    mod.read_manifest = read_manifest
    mod.load_manifest_image = load_manifest_image
    sys.modules["rose_detect.data_governance"] = mod
    import rose_detect

    setattr(rose_detect, "data_governance", mod)
    return mod, True


def _build_synthetic_dataset(base_dir: Path):
    """Create 4 images + a manifest covering TRAIN_ORIG/VAL/TEST/TRAIN_AUG."""
    images = _make_images()
    dataset_root = base_dir / "dataset"
    rows = [
        {
            "sample_id": 1001,
            "display_id": "1001",
            "parent_orig_id": 1001,
            "rel_image_key": "TRAIN_ORIG/Healthy Leaf/healthy_1.png",
            "label_id": 3,
            "label_en": constants.EN_NAMES[3],
            "label_zh": constants.ZH_NAMES[3],
            "split": "TRAIN_ORIG",
            "aug_tag": "",
            "sha256": hashlib.sha256(b"sample-1001").hexdigest(),
            "phash64": "0000000000001001",
            "homology_group_id": "hg1001",
            "image": images["green"],
        },
        {
            "sample_id": 1002,
            "display_id": "1002",
            "parent_orig_id": 1002,
            "rel_image_key": "VAL/Black Spot/spot_1.png",
            "label_id": 0,
            "label_en": constants.EN_NAMES[0],
            "label_zh": constants.ZH_NAMES[0],
            "split": "VAL",
            "aug_tag": "",
            "sha256": hashlib.sha256(b"sample-1002").hexdigest(),
            "phash64": "0000000000001002",
            "homology_group_id": "hg1002",
            "image": images["black_spot"],
        },
        {
            "sample_id": 1003,
            "display_id": "1003",
            "parent_orig_id": 1003,
            "rel_image_key": "TEST/Dry Leaf/dry_1.png",
            "label_id": 2,
            "label_en": constants.EN_NAMES[2],
            "label_zh": constants.ZH_NAMES[2],
            "split": "TEST",
            "aug_tag": "",
            "sha256": hashlib.sha256(b"sample-1003").hexdigest(),
            "phash64": "0000000000001003",
            "homology_group_id": "hg1003",
            "image": images["dry_yellow"],
        },
        {
            "sample_id": 1004,
            "display_id": "1004_aug1",
            "parent_orig_id": 1001,
            "rel_image_key": "TRAIN_AUG/Insect Hole/hole_1.png",
            "label_id": 4,
            "label_en": constants.EN_NAMES[4],
            "label_zh": constants.ZH_NAMES[4],
            "split": "TRAIN_AUG",
            "aug_tag": "4",
            "sha256": hashlib.sha256(b"sample-1004").hexdigest(),
            "phash64": "0000000000001004",
            "homology_group_id": "hg1001",
            "image": images["white_hole"],
        },
    ]
    for row in rows:
        img_path = dataset_root / row["rel_image_key"]
        img_path.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(row["image"], mode="RGB").save(img_path)

    manifest_path = base_dir / "manifest.csv"
    with open(manifest_path, "w", encoding="utf-8", newline="\n") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(constants.MANIFEST_COLUMNS)
        for row in rows:
            writer.writerow([row[col] for col in constants.MANIFEST_COLUMNS])
    manifest_raw = manifest_path.read_bytes()
    if manifest_raw.startswith(b"\xef\xbb\xbf") or b"\r\n" in manifest_raw:
        raise AssertionError("synthetic manifest must be UTF-8 LF without BOM")
    return dataset_root, manifest_path, rows


class TraditionalFeatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.images = _make_images()
        cls.features = {
            name: extract_traditional_features(arr) for name, arr in cls.images.items()
        }

    # ------------------------------------------------------------------ layout
    def test_feature_groups_contract(self):
        self.assertEqual(
            FEATURE_GROUPS,
            [
                ("hsv_hist", 24),
                ("lab_pathology", 14),
                ("glcm", 10),
                ("lbp", 10),
                ("edge_hole", 6),
            ],
        )
        self.assertEqual(sum(dim for _, dim in FEATURE_GROUPS), 64)
        self.assertEqual(TRADITIONAL_DIM, 64)
        self.assertEqual(TRADITIONAL_DIM, constants.TRADITIONAL_DIM)
        self.assertEqual(
            [dim for _, dim in FEATURE_GROUPS],
            [24 + 0, 14, 10, 10, 6],
        )

    def test_output_dtype_shape_finite(self):
        for name, feat in self.features.items():
            with self.subTest(image=name):
                self.assertEqual(feat.dtype, np.float32)
                self.assertEqual(feat.shape, (64,))
                self.assertTrue(np.all(np.isfinite(feat)))

    def test_input_not_mutated(self):
        arr = self.images["green"]
        before = arr.copy()
        extract_traditional_features(arr)
        np.testing.assert_array_equal(arr, before)

    # ---------------------------------------------------------------- HSV / LBP
    def test_hsv_histograms_normalized(self):
        for name, feat in self.features.items():
            with self.subTest(image=name):
                f = feat.astype(np.float64)
                h_hist = f[0:12]
                s_hist = f[12:18]
                v_hist = f[18:24]
                self.assertAlmostEqual(float(h_hist.sum()), 1.0, places=6)
                self.assertAlmostEqual(float(s_hist.sum()), 1.0, places=6)
                self.assertAlmostEqual(float(v_hist.sum()), 1.0, places=6)
                for part in (h_hist, s_hist, v_hist):
                    self.assertTrue(np.all(part >= 0.0))
        # Pure green: H=120 deg -> bin 4, S=1 -> bin 5, V=1 -> bin 5.
        g = self.features["pure_green"].astype(np.float64)
        self.assertAlmostEqual(float(g[4]), 1.0, places=6)
        self.assertAlmostEqual(float(g[12 + 5]), 1.0, places=6)
        self.assertAlmostEqual(float(g[18 + 5]), 1.0, places=6)
        # Pure white: S=0 -> S bin 0, V=1 -> V bin 5.
        w = self.features["white"].astype(np.float64)
        self.assertAlmostEqual(float(w[12]), 1.0, places=6)
        self.assertAlmostEqual(float(w[18 + 5]), 1.0, places=6)
        # Pure black: V=0 -> V bin 0.
        k = self.features["black"].astype(np.float64)
        self.assertAlmostEqual(float(k[18]), 1.0, places=6)

    def test_lbp_histogram_normalized(self):
        for name, feat in self.features.items():
            with self.subTest(image=name):
                lbp = feat[48:58].astype(np.float64)
                self.assertAlmostEqual(float(lbp.sum()), 1.0, places=6)
                self.assertTrue(np.all(lbp >= 0.0))
        # Constant images: all neighbours equal center -> 8 ones, uniform -> bin 8.
        for name in ("white", "black"):
            lbp = self.features[name][48:58].astype(np.float64)
            self.assertAlmostEqual(float(lbp[8]), 1.0, places=6)
            self.assertEqual(float(lbp[:8].sum()), 0.0)
            self.assertEqual(float(lbp[9]), 0.0)

    # ----------------------------------------------------------------- CIE-Lab
    def test_white_and_black_lab(self):
        w = self.features["white"].astype(np.float64)
        k = self.features["black"].astype(np.float64)
        # White: L* ~= 100, a* ~= 0, b* ~= 0.
        self.assertAlmostEqual(float(w[24]), 100.0, delta=1e-2)
        self.assertAlmostEqual(float(w[27]), 0.0, delta=1e-3)
        self.assertAlmostEqual(float(w[30]), 0.0, delta=1e-3)
        # Black: L* ~= 0, a* ~= 0, b* ~= 0.
        self.assertAlmostEqual(float(k[24]), 0.0, delta=1e-4)
        self.assertAlmostEqual(float(k[27]), 0.0, delta=1e-4)
        self.assertAlmostEqual(float(k[30]), 0.0, delta=1e-4)
        # Constant images have zero std / skewness.
        for idx in (25, 26, 28, 29, 31, 32):
            self.assertAlmostEqual(float(w[idx]), 0.0, delta=1e-6)
            self.assertAlmostEqual(float(k[idx]), 0.0, delta=1e-6)
        # Pure green: a* strongly negative, L* in (0, 100).
        g = self.features["pure_green"].astype(np.float64)
        self.assertGreater(float(g[24]), 0.0)
        self.assertLess(float(g[24]), 100.0)
        self.assertLess(float(g[27]), -10.0)
        # Declared CIE-Lab ranges for every synthetic image.
        for name, feat in self.features.items():
            with self.subTest(image=name):
                f = feat.astype(np.float64)
                self.assertGreaterEqual(float(f[24]), 0.0)
                self.assertLessEqual(float(f[24]), 100.0)
                self.assertGreaterEqual(float(f[27]), -128.0)
                self.assertLessEqual(float(f[27]), 127.0)
                self.assertGreaterEqual(float(f[30]), -128.0)
                self.assertLessEqual(float(f[30]), 127.0)

    def test_pathology_ratios(self):
        w = self.features["white"].astype(np.float64)
        k = self.features["black"].astype(np.float64)
        pure_green = self.features["pure_green"].astype(np.float64)
        dry = self.features["dry_yellow"].astype(np.float64)
        # Index layout inside the 14-dim group: 0..8 Lab moments,
        # 9 ExG mean, 10 ExG std, 11 dark, 12 yellow-brown, 13 purple.
        # Pure black: V < 0.25 for every pixel -> dark ratio == 1.
        self.assertAlmostEqual(float(k[24 + 11]), 1.0, places=6)
        # Pure white: V == 1 -> dark ratio 0, no yellow-brown, a* ~= 0.
        self.assertAlmostEqual(float(w[24 + 11]), 0.0, places=6)
        self.assertAlmostEqual(float(w[24 + 12]), 0.0, places=6)
        self.assertAlmostEqual(float(w[24 + 13]), 0.0, places=6)
        # Pure green: H=120 not in [15, 65]; a* < 0 -> purple ratio 0.
        self.assertAlmostEqual(float(pure_green[24 + 12]), 0.0, places=6)
        self.assertAlmostEqual(float(pure_green[24 + 13]), 0.0, places=6)
        self.assertAlmostEqual(float(pure_green[24 + 11]), 0.0, places=6)
        # Dry yellow: H in [15, 65] and S > 0.20 for every pixel; no dark pixels.
        self.assertAlmostEqual(float(dry[24 + 12]), 1.0, places=6)
        self.assertAlmostEqual(float(dry[24 + 11]), 0.0, places=6)
        # ExG: pure green positive, pure black/white zero.
        self.assertGreater(float(pure_green[24 + 9]), 0.5)
        self.assertAlmostEqual(float(w[24 + 9]), 0.0, places=6)
        self.assertAlmostEqual(float(k[24 + 9]), 0.0, places=6)
        # Black spot image: dark ratio strictly between 0 and 1.
        spot = self.features["black_spot"].astype(np.float64)
        self.assertGreater(float(spot[24 + 11]), 0.0)
        self.assertLess(float(spot[24 + 11]), 1.0)

    # -------------------------------------------------------------------- GLCM
    def test_constant_images_glcm_lbp_edge(self):
        for name in ("white", "black"):
            with self.subTest(image=name):
                f = self.features[name].astype(np.float64)
                for offset in (38, 43):
                    self.assertAlmostEqual(float(f[offset + 0]), 0.0, places=6)  # contrast
                    self.assertAlmostEqual(float(f[offset + 1]), 0.0, places=6)  # dissimilarity
                    self.assertAlmostEqual(float(f[offset + 2]), 1.0, places=6)  # homogeneity
                    self.assertAlmostEqual(float(f[offset + 3]), 1.0, places=6)  # energy
                    self.assertAlmostEqual(float(f[offset + 4]), 0.0, places=6)  # correlation
                # Edge / hole group is all zero on flat images.
                np.testing.assert_allclose(f[58:64], np.zeros(6), atol=1e-9)

    def test_glcm_range_sanity(self):
        for name, feat in self.features.items():
            with self.subTest(image=name):
                f = feat.astype(np.float64)
                for offset in (38, 43):
                    contrast, dissimilarity, homogeneity, energy, corr = f[
                        offset : offset + 5
                    ]
                    self.assertGreaterEqual(float(contrast), 0.0)
                    self.assertGreaterEqual(float(dissimilarity), 0.0)
                    self.assertGreater(float(homogeneity), 0.0)
                    self.assertLessEqual(float(homogeneity), 1.0 + 1e-6)
                    self.assertGreater(float(energy), 0.0)
                    self.assertLessEqual(float(energy), 1.0 + 1e-6)
                    self.assertLessEqual(abs(float(corr)), 1.0 + 1e-6)

    # --------------------------------------------------------- edge / hole
    def test_edge_hole_ranges(self):
        for name, feat in self.features.items():
            with self.subTest(image=name):
                f = feat.astype(np.float64)
                mag_mean, mag_std, p90, strong, lap_var, jump = f[58:64]
                self.assertGreaterEqual(float(mag_mean), 0.0)
                self.assertGreaterEqual(float(mag_std), 0.0)
                self.assertGreaterEqual(float(p90), 0.0)
                self.assertGreaterEqual(float(strong), 0.0)
                self.assertLessEqual(float(strong), 1.0)
                self.assertGreaterEqual(float(lap_var), 0.0)
                self.assertGreaterEqual(float(jump), 0.0)
                self.assertLessEqual(float(jump), 1.0)
        # White hole on green must produce a stronger edge signal than plain green.
        self.assertGreater(
            float(self.features["white_hole"][58]),
            float(self.features["green"][58]),
        )
        self.assertGreater(
            float(self.features["white_hole"][62]),
            float(self.features["green"][62]),
        )

    # ------------------------------------------------------------- determinism
    def test_determinism_same_content_different_names_and_subprocess(self):
        arr = self.images["green"]
        expected = extract_traditional_features(arr)
        expected_hex = expected.tobytes().hex()
        with tempfile.TemporaryDirectory() as tmp:
            p1 = Path(tmp) / "healthy_leaf.png"
            p2 = Path(tmp) / "Black Spot - deceptive name.png"
            Image.fromarray(arr, mode="RGB").save(p1)
            Image.fromarray(arr, mode="RGB").save(p2)
            arr1 = np.asarray(Image.open(p1).convert("RGB"), dtype=np.uint8)
            arr2 = np.asarray(Image.open(p2).convert("RGB"), dtype=np.uint8)
            np.testing.assert_array_equal(arr1, arr2)
            f1 = extract_traditional_features(arr1)
            f2 = extract_traditional_features(arr2)
            self.assertEqual(f1.tobytes().hex(), expected_hex)
            self.assertEqual(f2.tobytes().hex(), expected_hex)

            code = (
                "import sys, numpy as np\n"
                "from PIL import Image\n"
                f"sys.path.insert(0, {str(ROOT)!r})\n"
                "from rose_detect.traditional import extract_traditional_features\n"
                "arr = np.asarray(Image.open(sys.argv[1]).convert('RGB'), dtype=np.uint8)\n"
                "sys.stdout.write(extract_traditional_features(arr).tobytes().hex())\n"
            )
            proc = subprocess.run(
                [sys.executable, "-c", code, str(p2)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                cwd=str(ROOT),
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertEqual(proc.stdout.strip(), expected_hex)

    def test_flip_and_rotation_sanity(self):
        for name in ("green", "dry_yellow", "black_spot", "white_hole"):
            arr = self.images[name]
            base = self.features[name]
            with self.subTest(image=name, transform="fliplr"):
                flipped = extract_traditional_features(
                    np.ascontiguousarray(arr[:, ::-1, :])
                )
                np.testing.assert_allclose(base, flipped, rtol=0.0, atol=1e-5)
            with self.subTest(image=name, transform="rot90"):
                rotated = extract_traditional_features(
                    np.ascontiguousarray(np.rot90(arr, 1))
                )
                np.testing.assert_allclose(base, rotated, rtol=0.0, atol=1e-5)

    # -------------------------------------------------------------- validation
    def test_input_validation(self):
        white = self.images["white"]
        bad_inputs = [
            white.astype(np.float32),
            white.astype(np.float64),
            white.astype(np.int32),
            white.astype(np.bool_),
            np.zeros((H, W), dtype=np.uint8),
            np.zeros((H, W, 4), dtype=np.uint8),
            np.zeros((H, W, 1), dtype=np.uint8),
            np.zeros((3, 3, 3), dtype=np.uint8),
            np.zeros((0, 0, 3), dtype=np.uint8),
            [[0, 0, 0]],
            None,
        ]
        for bad in bad_inputs:
            with self.subTest(kind=type(bad).__name__):
                with self.assertRaises(ValueError):
                    extract_traditional_features(bad)

    # --------------------------------------------------------- feature bank IO
    def test_bank_end_to_end(self):
        dg, _using_real = _ensure_data_governance()
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            dataset_root, manifest_path, rows = _build_synthetic_dataset(base)
            out_dir = base / "nested" / "out"
            self.assertFalse(out_dir.exists())

            result = extract_traditional_bank(
                dataset_root, manifest_path, out_dir, batch_size=2
            )
            self.assertIsInstance(result, dict)
            for key in (
                "out_bank",
                "audit_json",
                "audit",
                "num_samples",
                "feat_dim",
                "elapsed_sec",
            ):
                self.assertIn(key, result)
            self.assertEqual(Path(result["out_bank"]), out_dir / "features_traditional64.bin")
            self.assertEqual(
                Path(result["audit_json"]), out_dir / "feature_audit_traditional.json"
            )
            self.assertEqual(result["num_samples"], len(rows))
            self.assertEqual(result["feat_dim"], 64)
            self.assertGreaterEqual(result["elapsed_sec"], 0.0)
            self.assertIsInstance(result["audit"], dict)
            self.assertTrue(result["audit"]["passed"])
            self.assertEqual(len(result["audit"]["checks"]), 5)

            # Audit JSON: UTF-8 LF, no BOM, equals returned audit.
            audit_raw = Path(result["audit_json"]).read_bytes()
            self.assertFalse(audit_raw.startswith(b"\xef\xbb\xbf"))
            self.assertNotIn(b"\r\n", audit_raw)
            self.assertTrue(audit_raw.endswith(b"\n"))
            self.assertEqual(
                json.loads(audit_raw.decode("utf-8")), result["audit"]
            )

            # Binary bank round-trip.
            bank = features_io.read_feature_bank(result["out_bank"])
            self.assertEqual(bank["track_id"], 1)
            self.assertEqual(bank["num_samples"], 4)
            self.assertEqual(bank["feat_dim"], 64)
            self.assertEqual(bank["sample_ids"].tolist(), [1001, 1002, 1003, 1004])
            self.assertEqual(bank["labels"].tolist(), [3, 0, 2, 4])
            self.assertEqual(bank["splits"].tolist(), [0, 1, 2, 3])
            self.assertEqual(bank["features"].dtype, np.float32)
            self.assertTrue(np.all(np.isfinite(bank["features"])))
            expected = np.stack(
                [
                    extract_traditional_features(
                        dg.load_manifest_image(dataset_root, row)
                    )
                    for row in rows
                ],
                axis=0,
            )
            np.testing.assert_array_equal(bank["features"], expected)

            # Same content, different batch size -> bitwise identical artifacts.
            out_dir_b1 = base / "nested" / "out_b1"
            result_b1 = extract_traditional_bank(
                dataset_root, manifest_path, out_dir_b1, batch_size=1
            )
            self.assertEqual(
                Path(result["out_bank"]).read_bytes(),
                Path(result_b1["out_bank"]).read_bytes(),
            )
            self.assertEqual(
                Path(result["audit_json"]).read_bytes(),
                Path(result_b1["audit_json"]).read_bytes(),
            )

    def test_bank_audit_failure_raises(self):
        _ensure_data_governance()
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            dataset_root, manifest_path, _rows = _build_synthetic_dataset(base)
            out_dir = base / "fail_out"
            forced = {
                "passed": False,
                "checks": [{"name": "forced_failure", "passed": False, "detail": "forced"}],
            }
            with mock.patch(
                "rose_detect.features_io.audit_feature_bank", return_value=forced
            ):
                with self.assertRaises(RuntimeError):
                    extract_traditional_bank(
                        dataset_root, manifest_path, out_dir, batch_size=4
                    )
            self.assertTrue((out_dir / "feature_audit_traditional.json").exists())
            self.assertFalse((out_dir / "features_traditional64.bin").exists())

    def test_bank_rejects_bad_batch_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            dataset_root, manifest_path, _rows = _build_synthetic_dataset(base)
            for bad in (0, -1, True, 1.5, "4"):
                with self.subTest(batch_size=bad):
                    with self.assertRaises(ValueError):
                        extract_traditional_bank(
                            dataset_root, manifest_path, base / "o", batch_size=bad
                        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
