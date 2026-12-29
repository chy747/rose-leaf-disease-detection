#!/usr/bin/env python3
"""Unit tests for ``rose_detect.data_governance``.

Run with:
    python tests/test_data_governance.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
import tempfile
import unittest
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from rose_detect.constants import (  # noqa: E402
    EXCLUSION_COLUMNS,
    MANIFEST_COLUMNS,
)
from rose_detect.data_governance import (  # noqa: E402
    apply_augmentation,
    compute_dhash64,
    hamming_distance_hex,
    load_manifest_image,
    prepare_data,
    read_manifest,
    resolve_original_root,
)
from rose_detect.features_io import read_csv_dicts  # noqa: E402


ORIGINAL_DIR = "Original_Rose_leaf_Disease_Dataset"
CLASS_NAMES = [
    "Black Spot",
    "Downy Mildew",
    "Dry Leaf",
    "Healthy Leaf",
    "Insect Hole",
]


def make_noise(seed: int, size: int = 48) -> np.ndarray:
    rng = np.random.default_rng(int(seed))
    return rng.integers(0, 220, size=(size, size, 3), dtype=np.uint8)


def near_duplicate(arr: np.ndarray) -> np.ndarray:
    out = arr.copy()
    if out[0, 0, 0] < 255:
        out[0, 0, 0] = np.uint8(int(out[0, 0, 0]) + 1)
    else:
        out[0, 0, 0] = np.uint8(int(out[0, 0, 0]) - 1)
    return out


def save_image(path: Path, arr: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr.astype(np.uint8)).save(path, format="PNG")


def build_synthetic_dataset(dataset_root: Path) -> None:
    original_root = dataset_root / ORIGINAL_DIR

    # 30 regular valid images per class.  Class 0 has its first 3 images in
    # Test/Black Sport (the misspelled directory that must normalize to 0).
    for cid, cname in enumerate(CLASS_NAMES):
        for i in range(30):
            arr = make_noise(1000 + cid * 100 + i)
            if cid == 0:
                fname = f"black_spot_{i:03d}.png"
                if i < 3:
                    rel = f"Test/Black Sport/{fname}"
                else:
                    rel = f"Train/Black Spot/{fname}"
            else:
                fname = f"leaf_{cid}_{i:03d}.png"
                if i < 2:
                    rel = f"Test/{cname}/{fname}"
                else:
                    rel = f"Train/{cname}/{fname}"
            save_image(original_root / rel, arr)

    # P5 same-class near-duplicate pair (dHash hamming distance == 0).
    pair_base = make_noise(9001)
    save_image(
        original_root / "Train/Downy Mildew/homology_base.png", pair_base
    )
    save_image(
        original_root / "Train/Downy Mildew/homology_near.png",
        near_duplicate(pair_base),
    )

    # P5 cross-class near-duplicate pair: class 4 must lose to class 0.
    cross_base = make_noise(9002)
    save_image(
        original_root / "Train/Black Spot/p5_keep_class0.png", cross_base
    )
    save_image(
        original_root / "Train/Insect Hole/p5_drop_class4.png",
        near_duplicate(cross_base),
    )

    # P3 exact-content cross-label conflict (class 2 vs class 3).
    conflict_path = original_root / "Train/Dry Leaf/p3_conflict_dry.png"
    save_image(conflict_path, make_noise(9003))
    conflict_copy = (
        original_root / "Train/Healthy Leaf/p3_conflict_healthy.png"
    )
    conflict_copy.parent.mkdir(parents=True, exist_ok=True)
    conflict_copy.write_bytes(conflict_path.read_bytes())

    # P4 exact duplicate within class 3; lexicographically first is kept.
    dup_a = original_root / "Train/Healthy Leaf/p4_dup_a.png"
    dup_b = original_root / "Train/Healthy Leaf/p4_dup_b.png"
    save_image(dup_a, make_noise(9004))
    dup_b.write_bytes(dup_a.read_bytes())

    # P2 corrupt text disguised as an image and a zero-byte image.
    (original_root / "Train/Healthy Leaf/corrupt_text.png").write_bytes(
        b"this is plain text, not an image\n"
    )
    (original_root / "Test/Healthy Leaf/zero_bytes.png").write_bytes(b"")

    # P1 unmapped label directory.
    save_image(
        original_root / "Train/Unknown Weed/unknown_weed.png",
        make_noise(9005),
    )

    # Non-original subsets in the same parent directory must never be mixed in.
    save_image(
        dataset_root
        / "Precessed_Rose_Leaf_Dataset/Train/Black Spot/should_not_mix.png",
        make_noise(9101),
    )
    save_image(
        dataset_root
        / "Augmented_Train_Rose_Leaf_Dataset/Train/Black Spot/aug_should_not_mix.png",
        make_noise(9102),
    )


def snapshot_tree(root: Path) -> dict:
    snap = {}
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        data = path.read_bytes()
        snap[path.relative_to(root).as_posix()] = (
            len(data),
            hashlib.sha256(data).hexdigest(),
        )
    return snap


class DataGovernanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(
            prefix="rose_data_governance_test_"
        )
        cls.tmp = Path(cls._tmp.name)
        cls.dataset_root = cls.tmp / "ros"
        cls.original_root = cls.dataset_root / ORIGINAL_DIR
        build_synthetic_dataset(cls.dataset_root)

        cls.out_dir = cls.tmp / "out_main"
        cls.result = prepare_data(
            cls.dataset_root,
            cls.out_dir,
            seed=42,
            ratios=(0.7, 0.1, 0.2),
            aug_factor=5,
        )
        cls.manifest = read_manifest(cls.out_dir / "split_manifest.csv")
        cls.excluded = read_csv_dicts(cls.out_dir / "excluded_audit.csv")
        cls.originals = [
            r for r in cls.manifest if r["split"] != "TRAIN_AUG"
        ]
        with open(
            cls.out_dir / "accounting.json", "r", encoding="utf-8"
        ) as f:
            cls.accounting = json.load(f)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    # ------------------------------------------------------------------
    # Contract-level helpers
    # ------------------------------------------------------------------
    def _orig_by_suffix(self, suffix: str) -> dict:
        matches = [
            r
            for r in self.originals
            if r["rel_image_key"].endswith(suffix)
        ]
        self.assertEqual(
            len(matches), 1, f"expected one original ending with {suffix}"
        )
        return matches[0]

    def _excluded_by_suffix(self, suffix: str) -> dict:
        matches = [
            r
            for r in self.excluded
            if r["rel_image_key"].endswith(suffix)
        ]
        self.assertEqual(
            len(matches), 1, f"expected one exclusion ending with {suffix}"
        )
        return matches[0]

    # ------------------------------------------------------------------
    # Root resolution / manifest parsing
    # ------------------------------------------------------------------
    def test_resolve_original_root_modes_and_no_variant_fallback(self) -> None:
        self.assertEqual(
            resolve_original_root(self.dataset_root),
            self.original_root.resolve(),
        )
        self.assertEqual(
            resolve_original_root(self.original_root),
            self.original_root.resolve(),
        )

        direct = self.tmp / "direct_original"
        (direct / "Train").mkdir(parents=True, exist_ok=True)
        (direct / "Test").mkdir(parents=True, exist_ok=True)
        self.assertEqual(resolve_original_root(direct), direct.resolve())

        wrapper = self.tmp / "wrapper"
        nested = wrapper / "container" / ORIGINAL_DIR
        nested.mkdir(parents=True, exist_ok=True)
        self.assertEqual(resolve_original_root(wrapper), nested.resolve())

        ambiguous = self.tmp / "ambiguous_wrapper"
        (ambiguous / "a" / ORIGINAL_DIR).mkdir(parents=True, exist_ok=True)
        (ambiguous / "b" / ORIGINAL_DIR).mkdir(parents=True, exist_ok=True)
        with self.assertRaises(ValueError):
            resolve_original_root(ambiguous)

        only_variants = self.tmp / "only_variants"
        (only_variants / "Precessed_Rose_Leaf_Dataset/Train").mkdir(
            parents=True, exist_ok=True
        )
        (only_variants / "Precessed_Rose_Leaf_Dataset/Test").mkdir(
            parents=True, exist_ok=True
        )
        (only_variants / "Augmented_Train_Rose_Leaf_Dataset/Train").mkdir(
            parents=True, exist_ok=True
        )
        (only_variants / "Augmented_Train_Rose_Leaf_Dataset/Test").mkdir(
            parents=True, exist_ok=True
        )
        with self.assertRaises(ValueError):
            resolve_original_root(only_variants)

    def test_read_manifest_bom_crlf_and_keeps_strings(self) -> None:
        p = self.tmp / "external_manifest_probe.csv"
        p.write_bytes(
            (
                "\ufeffsample_id,display_id,split,label_id\r\n"
                " 7 , R00006 , TRAIN_ORIG , 0 \r\n"
                "8,A00000_1,TRAIN_AUG,0\r\n"
            ).encode("utf-8")
        )
        rows = read_manifest(p)
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            rows[0],
            {
                "sample_id": "7",
                "display_id": "R00006",
                "split": "TRAIN_ORIG",
                "label_id": "0",
            },
        )
        self.assertIsInstance(rows[0]["sample_id"], str)
        self.assertIsInstance(rows[0]["split"], str)
        self.assertEqual(rows[1]["split"], "TRAIN_AUG")
        for row in self.manifest:
            self.assertIsInstance(row["split"], str)
            self.assertIn(
                row["split"],
                {"TRAIN_ORIG", "VAL", "TEST", "TRAIN_AUG"},
            )

    # ------------------------------------------------------------------
    # Schema, encoding and accounting
    # ------------------------------------------------------------------
    def test_manifest_schema_and_utf8_lf_no_bom(self) -> None:
        manifest_raw = (self.out_dir / "split_manifest.csv").read_bytes()
        self.assertFalse(manifest_raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r\n", manifest_raw)
        with open(
            self.out_dir / "split_manifest.csv",
            "r",
            encoding="utf-8",
            newline="",
        ) as f:
            self.assertEqual(next(csv.reader(f)), MANIFEST_COLUMNS)

        excluded_raw = (
            self.out_dir / "excluded_audit.csv"
        ).read_bytes()
        self.assertFalse(excluded_raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r\n", excluded_raw)
        with open(
            self.out_dir / "excluded_audit.csv",
            "r",
            encoding="utf-8",
            newline="",
        ) as f:
            self.assertEqual(next(csv.reader(f)), EXCLUSION_COLUMNS)

        demo_raw = (
            self.out_dir / "demo_samples" / "demo_samples.csv"
        ).read_bytes()
        self.assertFalse(demo_raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r\n", demo_raw)
        with open(
            self.out_dir / "demo_samples" / "demo_samples.csv",
            "r",
            encoding="utf-8",
            newline="",
        ) as f:
            self.assertEqual(
                next(csv.reader(f)),
                [
                    "sample_id",
                    "display_id",
                    "label_id",
                    "label_en",
                    "label_zh",
                    "rel_image_key",
                    "demo_path",
                ],
            )

        accounting_raw = (
            self.out_dir / "accounting.json"
        ).read_bytes()
        self.assertFalse(accounting_raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r\n", accounting_raw)

        self.assertEqual(len(self.originals), 154)
        for row in self.manifest:
            self.assertNotIn("Precessed", row["rel_image_key"])
            self.assertNotIn("Augmented", row["rel_image_key"])

    def test_accounting_counts_and_conservation(self) -> None:
        acc = self.accounting
        self.assertTrue(acc["schema"])
        self.assertEqual(acc["seed"], 42)
        self.assertEqual(acc["ratios"], [0.7, 0.1, 0.2])
        self.assertEqual(acc["aug_factor"], 5)
        self.assertTrue(acc["conservation_asserted"])
        self.assertEqual(acc["val_aug_count"], 0)
        self.assertEqual(acc["test_aug_count"], 0)
        self.assertTrue(acc["aug_parents_all_train_orig"])
        self.assertEqual(acc["unmapped_excluded"], 1)

        expected_received = [31, 32, 31, 35, 31]
        expected_excluded = [0, 0, 1, 4, 1]
        expected_valid = [31, 32, 30, 31, 30]
        self.assertEqual(len(acc["per_class"]), 5)
        for cid in range(5):
            pc = acc["per_class"][cid]
            self.assertEqual(pc["label_id"], cid)
            self.assertEqual(pc["received"], expected_received[cid])
            self.assertEqual(pc["excluded"], expected_excluded[cid])
            self.assertEqual(
                pc["train_orig"] + pc["val"] + pc["test"],
                expected_valid[cid],
            )
            self.assertEqual(
                pc["received"] - pc["excluded"],
                pc["train_orig"] + pc["val"] + pc["test"],
            )
            self.assertTrue(pc["conservation_ok"])
            self.assertEqual(
                pc["total_with_aug"],
                pc["train_orig"]
                + pc["val"]
                + pc["test"]
                + pc["train_aug"],
            )

        self.assertEqual(acc["totals"]["received"], 160)
        self.assertEqual(acc["totals"]["excluded"], 6)
        self.assertEqual(acc["totals"]["manifest_rows"], len(self.manifest))
        self.assertEqual(
            acc["exclusion_reasons"],
            {
                "P1_UNMAPPED_LABEL": 1,
                "P2_CORRUPT_IMAGE": 2,
                "P3_SHA256_LABEL_CONFLICT": 2,
                "P4_SHA256_EXACT_DUP": 1,
                "P5_HOMOLOGY_LABEL_CONFLICT": 1,
            },
        )
        self.assertEqual(len(self.excluded), 7)
        self.assertEqual(acc["homology_groups_total"], 153)
        self.assertEqual(acc["homology_groups_multi"], 1)

        for name in (
            "split_manifest_csv",
            "excluded_audit_csv",
            "accounting_json",
            "demo_samples_dir",
            "demo_samples_csv",
        ):
            info = acc["outputs"][name]
            self.assertIsInstance(info["relative"], str)
            self.assertTrue(info["relative"])
            self.assertTrue(Path(info["absolute"]).is_absolute())
            self.assertTrue(Path(info["absolute"]).exists())

    # ------------------------------------------------------------------
    # Split, identity and train-only augmentation invariants
    # ------------------------------------------------------------------
    def test_sample_ids_display_ids_and_splits(self) -> None:
        ids = [int(r["sample_id"]) for r in self.manifest]
        self.assertEqual(ids, list(range(1, len(self.manifest) + 1)))
        self.assertEqual(len(set(ids)), len(ids))

        originals = [
            r for r in self.manifest if r["split"] != "TRAIN_AUG"
        ]
        augs = [r for r in self.manifest if r["split"] == "TRAIN_AUG"]
        self.assertEqual(len(originals), 154)
        self.assertEqual(
            originals,
            sorted(
                originals,
                key=lambda r: (int(r["label_id"]), r["rel_image_key"]),
            ),
        )

        for idx, row in enumerate(originals):
            self.assertEqual(int(row["sample_id"]), idx + 1)
            self.assertRegex(row["display_id"], r"^R\d{5}$")
            self.assertEqual(row["display_id"], f"R{idx:05d}")
            self.assertEqual(row["parent_orig_id"], "0")
            self.assertEqual(row["aug_tag"], "0")

        train_orig_ids = {
            int(r["sample_id"])
            for r in originals
            if r["split"] == "TRAIN_ORIG"
        }
        self.assertEqual(len(augs), 4 * len(train_orig_ids))
        for row in augs:
            self.assertRegex(row["display_id"], r"^A\d{5}_[1-4]$")
            self.assertIn(int(row["parent_orig_id"]), train_orig_ids)
            parent = next(
                r
                for r in originals
                if int(r["sample_id"]) == int(row["parent_orig_id"])
            )
            self.assertEqual(row["rel_image_key"], parent["rel_image_key"])
            self.assertEqual(row["sha256"], parent["sha256"])
            self.assertEqual(row["phash64"], parent["phash64"])
            self.assertEqual(
                row["homology_group_id"], parent["homology_group_id"]
            )
            self.assertEqual(
                row["display_id"],
                f"A{int(parent['sample_id']) - 1:05d}_{row['aug_tag']}",
            )

        for row in self.manifest:
            if row["split"] in ("VAL", "TEST"):
                self.assertEqual(row["aug_tag"], "0")
        for cid in range(5):
            rows_c = [
                r for r in originals if int(r["label_id"]) == cid
            ]
            val_c = sum(1 for r in rows_c if r["split"] == "VAL")
            test_c = sum(1 for r in rows_c if r["split"] == "TEST")
            train_c = sum(
                1 for r in rows_c if r["split"] == "TRAIN_ORIG"
            )
            total_c = len(rows_c)
            self.assertGreaterEqual(val_c, 1)
            self.assertGreaterEqual(test_c, 1)
            self.assertEqual(val_c, int(round(total_c * 0.1)))
            self.assertEqual(test_c, int(round(total_c * 0.2)))
            self.assertEqual(
                train_c, total_c - val_c - test_c
            )

        black_sport_rows = [
            r
            for r in originals
            if "Test/Black Sport/" in r["rel_image_key"]
        ]
        self.assertEqual(len(black_sport_rows), 3)
        for row in black_sport_rows:
            self.assertEqual(row["label_id"], "0")
            self.assertEqual(row["label_en"], "Black Spot")
            self.assertEqual(row["label_zh"], "黑斑病")

    def test_homology_groups_are_atomic_and_p5_conflict(self) -> None:
        base = self._orig_by_suffix("Train/Downy Mildew/homology_base.png")
        near = self._orig_by_suffix("Train/Downy Mildew/homology_near.png")
        self.assertEqual(
            base["homology_group_id"], near["homology_group_id"]
        )
        self.assertEqual(base["split"], near["split"])
        self.assertRegex(base["phash64"], r"^[0-9a-f]{16}$")
        self.assertLessEqual(
            hamming_distance_hex(base["phash64"], near["phash64"]), 4
        )

        groups = defaultdict(list)
        for row in self.originals:
            groups[row["homology_group_id"]].append(row)
        for gid, members in groups.items():
            splits = {m["split"] for m in members}
            self.assertEqual(
                len(splits), 1, f"group {gid} was split across {splits}"
            )
        self.assertEqual(
            len(groups[base["homology_group_id"]]), 2
        )
        self.assertTrue(all(int(gid) >= 1 for gid in groups))
        self.assertEqual(
            sorted(int(gid) for gid in groups),
            list(range(1, len(groups) + 1)),
        )

        keep = self._orig_by_suffix(
            "Train/Black Spot/p5_keep_class0.png"
        )
        self.assertEqual(keep["label_id"], "0")
        drop = self._excluded_by_suffix(
            "Train/Insect Hole/p5_drop_class4.png"
        )
        self.assertEqual(drop["exclude_reason"], "P5_HOMOLOGY_LABEL_CONFLICT")
        self.assertIn("homology_group_id=", drop["detail"])
        self.assertIn("conflicting_label_ids=[0, 4]", drop["detail"])
        self.assertIn("kept_label_id=0", drop["detail"])
        self.assertFalse(
            any(
                r["rel_image_key"].endswith("p5_drop_class4.png")
                for r in self.manifest
            )
        )

    def test_exclusion_priority_and_details(self) -> None:
        reasons = {r["exclude_reason"] for r in self.excluded}
        self.assertEqual(
            reasons,
            {
                "P1_UNMAPPED_LABEL",
                "P2_CORRUPT_IMAGE",
                "P3_SHA256_LABEL_CONFLICT",
                "P4_SHA256_EXACT_DUP",
                "P5_HOMOLOGY_LABEL_CONFLICT",
            },
        )

        p1 = self._excluded_by_suffix("unknown_weed.png")
        self.assertEqual(p1["exclude_reason"], "P1_UNMAPPED_LABEL")
        self.assertEqual(p1["raw_label"], "Unknown Weed")
        self.assertFalse(
            any(
                r["rel_image_key"].endswith("unknown_weed.png")
                for r in self.manifest
            )
        )

        p2_text = self._excluded_by_suffix("corrupt_text.png")
        p2_zero = self._excluded_by_suffix("zero_bytes.png")
        for row in (p2_text, p2_zero):
            self.assertEqual(row["exclude_reason"], "P2_CORRUPT_IMAGE")
            self.assertEqual(row["raw_label"], "Healthy Leaf")
            self.assertTrue(row["detail"])

        p3_dry = self._excluded_by_suffix("p3_conflict_dry.png")
        p3_healthy = self._excluded_by_suffix(
            "p3_conflict_healthy.png"
        )
        self.assertEqual(
            p3_dry["exclude_reason"], "P3_SHA256_LABEL_CONFLICT"
        )
        self.assertEqual(
            p3_healthy["exclude_reason"], "P3_SHA256_LABEL_CONFLICT"
        )
        self.assertIn("sha256=", p3_dry["detail"])
        self.assertIn("conflicting_label_ids=[2, 3]", p3_dry["detail"])
        self.assertEqual(p3_dry["detail"], p3_healthy["detail"])
        self.assertFalse(
            any(
                r["rel_image_key"].endswith("p3_conflict_")
                for r in self.manifest
            )
        )

        p4_b = self._excluded_by_suffix("p4_dup_b.png")
        p4_a = self._orig_by_suffix("p4_dup_a.png")
        self.assertEqual(p4_b["exclude_reason"], "P4_SHA256_EXACT_DUP")
        self.assertIn("kept=", p4_b["detail"])
        self.assertIn(p4_a["rel_image_key"], p4_b["detail"])

    # ------------------------------------------------------------------
    # Deterministic byte reproducibility
    # ------------------------------------------------------------------
    def test_two_runs_byte_identical(self) -> None:
        out = self.tmp / "repro_out"
        prepare_data(
            self.dataset_root,
            out,
            seed=42,
            ratios=(0.7, 0.1, 0.2),
            aug_factor=5,
        )
        snap1 = snapshot_tree(out)
        prepare_data(
            self.dataset_root,
            out,
            seed=42,
            ratios=(0.7, 0.1, 0.2),
            aug_factor=5,
        )
        snap2 = snapshot_tree(out)
        self.assertEqual(snap1, snap2)
        self.assertEqual(
            (out / "split_manifest.csv").read_bytes(),
            (self.out_dir / "split_manifest.csv").read_bytes(),
        )
        self.assertEqual(
            (out / "excluded_audit.csv").read_bytes(),
            (self.out_dir / "excluded_audit.csv").read_bytes(),
        )

    # ------------------------------------------------------------------
    # Image loading and augmentation
    # ------------------------------------------------------------------
    def test_load_manifest_image_and_augmentations(self) -> None:
        row = self._orig_by_suffix("leaf_1_000.png")
        base = load_manifest_image(self.dataset_root, row)
        self.assertEqual(base.shape, (224, 224, 3))
        self.assertEqual(base.dtype, np.uint8)
        base2 = load_manifest_image(self.dataset_root, row)
        self.assertTrue(np.array_equal(base, base2))

        variants = {}
        for tag in range(5):
            r = dict(row)
            r["aug_tag"] = str(tag)
            arr = load_manifest_image(self.dataset_root, r)
            self.assertEqual(arr.shape, (224, 224, 3))
            self.assertEqual(arr.dtype, np.uint8)
            variants[tag] = arr

        self.assertTrue(np.array_equal(variants[0], base))
        self.assertTrue(
            np.array_equal(variants[1], np.flip(base, axis=1))
        )
        self.assertTrue(
            np.array_equal(variants[2], np.flip(base, axis=0))
        )
        for tag in range(1, 5):
            self.assertFalse(np.array_equal(variants[tag], base))
        for a in range(1, 5):
            for b in range(a + 1, 5):
                self.assertFalse(
                    np.array_equal(variants[a], variants[b])
                )

        for tag in (3, 4):
            r = dict(row)
            r["aug_tag"] = str(tag)
            again = load_manifest_image(self.dataset_root, r)
            self.assertTrue(np.array_equal(variants[tag], again))

        src = base.copy()
        copy0 = apply_augmentation(src, 0)
        self.assertTrue(np.array_equal(copy0, src))
        self.assertFalse(np.shares_memory(copy0, src))

        # Reflect padding: rotating a bright gradient must not introduce black
        # corner fill (a black patch would drop min value to 0).
        bright = np.tile(
            np.linspace(100, 200, 48, dtype=np.uint8)[None, :, None],
            (48, 1, 3),
        )
        rot3 = apply_augmentation(bright, 3)
        self.assertEqual(rot3.shape, bright.shape)
        self.assertGreater(int(rot3.min()), 50)

    # ------------------------------------------------------------------
    # External split import and validation
    # ------------------------------------------------------------------
    def _build_external_rows(self):
        group_ids_by_class = defaultdict(list)
        for row in self.originals:
            group_ids_by_class[int(row["label_id"])].append(
                int(row["homology_group_id"])
            )
        split_by_gid = {}
        for cid in range(5):
            gids = sorted(set(group_ids_by_class[cid]))
            for j, gid in enumerate(gids):
                if j == 0:
                    split_by_gid[gid] = "TRAIN_ORIG"
                elif j == 1:
                    split_by_gid[gid] = "VAL"
                elif j == 2:
                    split_by_gid[gid] = "TEST"
                else:
                    split_by_gid[gid] = "TRAIN_ORIG"
        rows = [
            (
                r["rel_image_key"],
                split_by_gid[int(r["homology_group_id"])],
            )
            for r in self.originals
        ]
        return rows, split_by_gid

    def _write_external_csv(self, path: Path, rows, bom: bool = False):
        lines = ["image_key,split"]
        for key, split in rows:
            value = {
                "TRAIN_ORIG": "train_orig",
                "VAL": "VAL",
                "TEST": "Test",
            }[split]
            lines.append(f"{key},{value}")
        text = "\r\n".join(lines) + "\r\n"
        if bom:
            text = "\ufeff" + text
        path.write_bytes(text.encode("utf-8"))

    def test_external_split_valid_and_invalid(self) -> None:
        rows, split_by_gid = self._build_external_rows()
        ext_path = self.tmp / "external_split.csv"
        self._write_external_csv(ext_path, rows, bom=True)

        out_ext = self.tmp / "out_external"
        prepare_data(
            self.dataset_root,
            out_ext,
            external_split=ext_path,
            seed=42,
            ratios=(0.7, 0.1, 0.2),
            aug_factor=5,
        )
        ext_manifest = read_manifest(out_ext / "split_manifest.csv")
        ext_orig = [
            r for r in ext_manifest if r["split"] != "TRAIN_AUG"
        ]
        ext_aug = [
            r for r in ext_manifest if r["split"] == "TRAIN_AUG"
        ]
        self.assertEqual(len(ext_orig), len(self.originals))
        train_ids = set()
        for row in ext_orig:
            expected = split_by_gid[int(row["homology_group_id"])]
            self.assertEqual(row["split"], expected)
            if expected == "TRAIN_ORIG":
                train_ids.add(int(row["sample_id"]))
            if expected in ("VAL", "TEST"):
                self.assertEqual(row["aug_tag"], "0")
        for row in ext_aug:
            self.assertIn(int(row["parent_orig_id"]), train_ids)
        self.assertEqual(len(ext_aug), 4 * len(train_ids))
        with open(
            out_ext / "accounting.json", "r", encoding="utf-8"
        ) as f:
            ext_acc = json.load(f)
        for pc in ext_acc["per_class"]:
            self.assertEqual(
                pc["received"] - pc["excluded"],
                pc["train_orig"] + pc["val"] + pc["test"],
            )
            self.assertTrue(pc["conservation_ok"])
        self.assertEqual(ext_acc["val_aug_count"], 0)
        self.assertEqual(ext_acc["test_aug_count"], 0)
        self.assertTrue(ext_acc["aug_parents_all_train_orig"])

        # Find the same-class near-duplicate group and split its two members
        # into different sets -> must immediately raise ValueError.
        pair_group = int(
            self._orig_by_suffix(
                "Train/Downy Mildew/homology_base.png"
            )["homology_group_id"]
        )
        pair_keys = [
            r["rel_image_key"]
            for r in self.originals
            if int(r["homology_group_id"]) == pair_group
        ]
        self.assertEqual(len(pair_keys), 2)
        bad_rows = []
        flipped = False
        for key, split in rows:
            if key == pair_keys[1] and not flipped:
                bad_rows.append(
                    (
                        key,
                        "VAL" if split != "VAL" else "TEST",
                    )
                )
                flipped = True
            else:
                bad_rows.append((key, split))
        self.assertTrue(flipped)
        bad_path = self.tmp / "external_split_bad_cluster.csv"
        self._write_external_csv(bad_path, bad_rows)
        with self.assertRaisesRegex(ValueError, "homology group"):
            prepare_data(
                self.dataset_root,
                self.tmp / "out_bad_cluster",
                external_split=bad_path,
                aug_factor=5,
            )

        missing_path = self.tmp / "external_split_missing.csv"
        self._write_external_csv(missing_path, rows[:-1])
        with self.assertRaisesRegex(ValueError, "missing"):
            prepare_data(
                self.dataset_root,
                self.tmp / "out_missing",
                external_split=missing_path,
                aug_factor=5,
            )

        extra_path = self.tmp / "external_split_extra.csv"
        self._write_external_csv(
            extra_path, rows + [("extra/not_in_original.png", "TRAIN_ORIG")]
        )
        with self.assertRaisesRegex(ValueError, "extra or unknown"):
            prepare_data(
                self.dataset_root,
                self.tmp / "out_extra",
                external_split=extra_path,
                aug_factor=5,
            )

    # ------------------------------------------------------------------
    # Demo samples
    # ------------------------------------------------------------------
    def test_demo_samples_25_exist_and_readable(self) -> None:
        demo_csv = self.out_dir / "demo_samples" / "demo_samples.csv"
        demo_rows = read_csv_dicts(demo_csv)
        self.assertEqual(len(demo_rows), 25)
        self.assertEqual(Counter(r["label_id"] for r in demo_rows), Counter({str(i): 5 for i in range(5)}))

        for cid in range(5):
            expected = sorted(
                (
                    r
                    for r in self.originals
                    if int(r["label_id"]) == cid and r["split"] == "TEST"
                ),
                key=lambda r: int(r["sample_id"]),
            )[:5]
            got = [
                r
                for r in demo_rows
                if int(r["label_id"]) == cid
            ]
            self.assertEqual(
                [r["display_id"] for r in got],
                [r["display_id"] for r in expected],
            )

        for row in demo_rows:
            img_path = Path(row["demo_path"])
            self.assertTrue(img_path.is_absolute())
            self.assertIn("demo_samples", img_path.parts)
            self.assertEqual(img_path.name, row["display_id"] + ".jpg")
            self.assertTrue(img_path.is_file(), str(img_path))
            with Image.open(img_path) as im:
                self.assertEqual(im.format, "JPEG")
                self.assertEqual(im.size, (512, 512))
                im.load()

    # ------------------------------------------------------------------
    # Variant audit
    # ------------------------------------------------------------------
    def test_audit_variant_root_statuses(self) -> None:
        identical = self._orig_by_suffix(
            "Train/Black Spot/black_spot_003.png"
        )
        changed = self._orig_by_suffix(
            "Train/Black Spot/black_spot_004.png"
        )
        missing = self._orig_by_suffix(
            "Train/Black Spot/black_spot_005.png"
        )

        def root_relative(row):
            prefix = ORIGINAL_DIR + "/"
            self.assertTrue(row["rel_image_key"].startswith(prefix))
            return row["rel_image_key"][len(prefix) :]

        variant = self.tmp / "variant_audit"
        for row in (identical, changed):
            src = self.dataset_root / row["rel_image_key"]
            dst = variant / root_relative(row)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(src.read_bytes())

        # Alter the changed image's pixels.
        changed_dst = variant / root_relative(changed)
        with Image.open(changed_dst) as im:
            arr = np.asarray(im.convert("RGB")).copy()
        arr[0, 0, :] = (
            arr[0, 0, :].astype(np.int32) + 37
        ) % 256
        Image.fromarray(arr.astype(np.uint8)).save(
            changed_dst, format="PNG"
        )

        save_image(
            variant / "Train/Black Spot/extra_variant.png",
            make_noise(9999),
        )
        save_image(
            variant / "Train/Unknown Weed/variant_unknown.png",
            make_noise(9998),
        )

        out_variant = self.tmp / "out_variant"
        prepare_data(
            self.dataset_root,
            out_variant,
            audit_variant_root=variant,
            aug_factor=1,
        )
        vpath = out_variant / "variant_diff.csv"
        self.assertTrue(vpath.is_file())
        raw = vpath.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r\n", raw)
        with open(vpath, "r", encoding="utf-8", newline="") as f:
            self.assertEqual(
                next(csv.reader(f)),
                [
                    "rel_image_key",
                    "raw_label",
                    "label_id",
                    "variant_status",
                    "detail",
                ],
            )
        rows = read_csv_dicts(vpath)
        by_key = {r["rel_image_key"]: r for r in rows}

        ident_key = root_relative(identical)
        changed_key = root_relative(changed)
        missing_key = root_relative(missing)
        self.assertEqual(
            by_key[ident_key]["variant_status"], "present_identical"
        )
        self.assertEqual(
            by_key[changed_key]["variant_status"], "present_changed"
        )
        self.assertRegex(
            by_key[changed_key]["detail"], r"phash_hamming=(\d+|NA)"
        )
        self.assertEqual(
            by_key[missing_key]["variant_status"], "missing_in_variant"
        )
        self.assertEqual(
            by_key["Train/Black Spot/extra_variant.png"][
                "variant_status"
            ],
            "extra_in_variant",
        )
        unmapped_row = by_key[
            "Train/Unknown Weed/variant_unknown.png"
        ]
        self.assertEqual(
            unmapped_row["variant_status"], "unmapped_in_variant"
        )
        self.assertEqual(unmapped_row["raw_label"], "Unknown Weed")
        self.assertEqual(unmapped_row["label_id"], "-1")

        self.assertEqual(
            {r["variant_status"] for r in rows},
            {
                "present_identical",
                "present_changed",
                "missing_in_variant",
                "extra_in_variant",
                "unmapped_in_variant",
            },
        )
        with open(
            out_variant / "accounting.json", "r", encoding="utf-8"
        ) as f:
            v_acc = json.load(f)
        self.assertEqual(
            v_acc["outputs"]["variant_diff_csv"]["relative"],
            "variant_diff.csv",
        )
        self.assertTrue(
            Path(v_acc["outputs"]["variant_diff_csv"]["absolute"]).is_file()
        )

        # Top-level class-directory variant: filename+label fallback must find
        # the identical original under Train/Black Spot/.
        variant_top = self.tmp / "variant_top_level"
        top_dst = (
            variant_top
            / "Black Spot"
            / Path(root_relative(identical)).name
        )
        top_dst.parent.mkdir(parents=True, exist_ok=True)
        top_dst.write_bytes(
            (
                self.dataset_root / identical["rel_image_key"]
            ).read_bytes()
        )
        out_top = self.tmp / "out_variant_top"
        prepare_data(
            self.dataset_root,
            out_top,
            audit_variant_root=variant_top,
            aug_factor=1,
        )
        top_rows = read_csv_dicts(out_top / "variant_diff.csv")
        top_match = [
            r for r in top_rows if r["rel_image_key"] == ident_key
        ]
        self.assertEqual(len(top_match), 1)
        self.assertEqual(
            top_match[0]["variant_status"], "present_identical"
        )
        self.assertIn("variant_key=Black Spot/", top_match[0]["detail"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
