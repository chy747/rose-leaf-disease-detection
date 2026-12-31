"""Dataset governance, exclusion auditing, homology grouping and train-only augmentation.

This module implements the data-governance contract in ``docs/SPEC.md`` chapter 3:

* only ``Original_Rose_leaf_Disease_Dataset`` is ingested (never ``Precessed`` or
  ``Augmented``);
* the misspelled ``Black Sport`` directory is normalized to class ``0``;
* exclusions are mutually exclusive in the strict order P1 -> P5;
* 64-bit perceptual-hash (pHash, 2-D DCT) homology groups are indivisible atoms of the stratified split;
* only ``TRAIN_ORIG`` images receive deterministic offline augmentation;
* every output is UTF-8, LF, without BOM and byte-reproducible for a fixed seed.

Paths are only used to read image bytes.  After decoding, no path or filename is
part of any image computation.
"""
from __future__ import annotations

import csv
import hashlib
import math
import os
import random
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np
from PIL import Image, ImageEnhance

from .constants import (
    DEFAULT_AUG_FACTOR,
    DEFAULT_RATIOS,
    DEFAULT_SEED,
    EXCLUSION_COLUMNS,
    MANIFEST_COLUMNS,
    NUM_CLASSES,
    SPLIT_TEST,
    SPLIT_TRAIN_AUG,
    SPLIT_TRAIN_ORIG,
    SPLIT_VAL,
    label_en,
    label_zh,
    normalize_label,
    split_name,
)
from .features_io import write_csv, write_json
from .preprocessing import decode_rgb_image, preprocess_file


ORIGINAL_DATASET_DIR_NAME = "Original_Rose_leaf_Disease_Dataset"
IMAGE_EXTENSIONS: Set[str] = {
    ".jpg",
    ".jpeg",
    ".png",
    ".bmp",
    ".webp",
    ".tif",
    ".tiff",
}

MANIFEST_SPLIT_TRAIN_ORIG = split_name(SPLIT_TRAIN_ORIG)
MANIFEST_SPLIT_VAL = split_name(SPLIT_VAL)
MANIFEST_SPLIT_TEST = split_name(SPLIT_TEST)
MANIFEST_SPLIT_TRAIN_AUG = split_name(SPLIT_TRAIN_AUG)

AUGMENT_SEED = 42
HOMOLOGY_HAMMING_THRESHOLD = 4
HOMOLOGY_PIXEL_MAE_THRESHOLD = 12.0
HOMOLOGY_THUMB_SIZE = 32
DEMO_IMAGE_SIZE = 512
DEMO_PER_CLASS = 5
ACCOUNTING_SCHEMA = "rose_detect.data_governance.accounting.v1"

EXCLUSION_REASON_NAMES: Tuple[str, ...] = (
    "P1_UNMAPPED_LABEL",
    "P2_CORRUPT_IMAGE",
    "P3_SHA256_LABEL_CONFLICT",
    "P4_SHA256_EXACT_DUP",
    "P5_HOMOLOGY_LABEL_CONFLICT",
)


# ---------------------------------------------------------------------------
# Root resolution and manifest I/O
# ---------------------------------------------------------------------------
def resolve_original_root(dataset_root: Any) -> Path:
    """Resolve the authoritative original-image root.

    Resolution order:
      1. ``<dataset_root>/Original_Rose_leaf_Disease_Dataset``;
      2. ``dataset_root`` itself when it directly contains ``Train`` and ``Test``
         **and** its directory name is ``Original_Rose_leaf_Disease_Dataset``
         (or a name that does not look like a variant set, e.g. ``ros``);
      3. the unique descendant directory containing
         ``Original_Rose_leaf_Disease_Dataset``.

    ``Precessed_*`` / ``Augmented_*`` / ``*_Augmented_*`` variant directories
    are never accepted, even when they happen to contain ``Train`` and ``Test``.
    If none of these matches, ``ValueError`` is raised.
    """
    root = Path(dataset_root)
    if not root.exists():
        raise ValueError(f"dataset_root does not exist: {root}")
    if not root.is_dir():
        raise ValueError(f"dataset_root is not a directory: {root}")
    root = root.resolve()

    direct_original = root / ORIGINAL_DATASET_DIR_NAME
    if direct_original.is_dir():
        return direct_original

    direct_child_names = {p.name.lower() for p in root.iterdir() if p.is_dir()}
    if "train" in direct_child_names and "test" in direct_child_names:
        if not is_variant_dataset_name(root.name):
            return root

    matches: List[Path] = []
    for dirpath, dirnames, _filenames in os.walk(root):
        dirnames.sort()
        for name in dirnames:
            if name == ORIGINAL_DATASET_DIR_NAME:
                matches.append((Path(dirpath) / name).resolve())
        # Do not walk inside a candidate original root; only locate candidates.
        dirnames[:] = [d for d in dirnames if d != ORIGINAL_DATASET_DIR_NAME]

    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        listed = ", ".join(str(p) for p in matches)
        raise ValueError(
            f"multiple {ORIGINAL_DATASET_DIR_NAME} candidates found under {root}: {listed}"
        )
    raise ValueError(
        f"cannot locate {ORIGINAL_DATASET_DIR_NAME} under {root}; "
        "Precessed/Augmented subsets are never used as fallback"
    )


def is_variant_dataset_name(name: str) -> bool:
    """Return True for the derived/variant dataset folder names.

    ``Augmented_Train_Rose_Leaf_Dataset`` and ``Precessed_Rose_Leaf_Dataset``
    (and case variants such as ``precessed_*`` / ``augmented_*``) must never be
    accepted as the authoritative original-image root.
    """
    text = str(name or "").strip().lower()
    if not text:
        return False
    if text.startswith("augmented") or text.startswith("precessed") or text.startswith("processed"):
        return True
    if "augmented" in text or "precessed" in text:
        return True
    return False


def read_manifest(manifest_path: Any) -> List[Dict[str, str]]:
    """Read a manifest CSV (UTF-8 with optional BOM, CRLF or LF).

    All values are trimmed and kept as strings; in particular ``split`` remains
    a string such as ``"TRAIN_ORIG"`` and numeric columns are not converted.
    """
    path = Path(manifest_path)
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            return []
        source_fields = list(reader.fieldnames)
        clean_fields = [
            name.strip() if isinstance(name, str) else name for name in source_fields
        ]
        rows: List[Dict[str, str]] = []
        for raw in reader:
            row: Dict[str, str] = {}
            for source_name, clean_name in zip(source_fields, clean_fields):
                value = raw.get(source_name)
                row[str(clean_name)] = "" if value is None else str(value).strip()
            if not any(row.values()):
                continue
            rows.append(row)
        return rows


# ---------------------------------------------------------------------------
# Perceptual hashing and deterministic augmentation
# ---------------------------------------------------------------------------
def _dct_matrix(n: int) -> np.ndarray:
    """Orthonormal DCT-II matrix of size n x n."""
    k = np.arange(n, dtype=np.float64)[:, None]
    i = np.arange(n, dtype=np.float64)[None, :]
    mat = np.cos(np.pi * (2.0 * i + 1.0) * k / (2.0 * n))
    mat[0, :] *= math.sqrt(1.0 / n)
    mat[1:, :] *= math.sqrt(2.0 / n)
    return mat


_DCT32 = _dct_matrix(32)


def _collect_prefix_neighbors(prefix: int, max_bits: int, out: List[int]) -> None:
    """Collect all 16-bit integers within ``max_bits`` Hamming distance of ``prefix``."""
    out.append(prefix)
    if max_bits <= 0:
        return
    bits = [1 << b for b in range(16)]
    if max_bits >= 1:
        for a in bits:
            out.append(prefix ^ a)
    if max_bits >= 2:
        for a in range(16):
            for b in range(a + 1, 16):
                out.append(prefix ^ bits[a] ^ bits[b])
    if max_bits >= 3:
        for a in range(16):
            for b in range(a + 1, 16):
                for c in range(b + 1, 16):
                    out.append(prefix ^ bits[a] ^ bits[b] ^ bits[c])
    if max_bits >= 4:
        for a in range(16):
            for b in range(a + 1, 16):
                for c in range(b + 1, 16):
                    for d in range(c + 1, 16):
                        out.append(prefix ^ bits[a] ^ bits[b] ^ bits[c] ^ bits[d])


def compute_phash64(rgb: np.ndarray) -> str:
    """Return the 64-bit perceptual hash (pHash) of an RGB image as 16 lowercase hex digits.

    The image is converted to grayscale, resized to 32x32 (bilinear), transformed
    with an orthonormal 2-D DCT-II, the 8x8 low-frequency block (excluding DC)
    is compared against its median, and the 64 comparison bits are packed MSB first.
    """
    arr = np.asarray(rgb)
    if arr.ndim != 3 or arr.shape[2] != 3:
        raise ValueError(f"rgb must have shape (H, W, 3), got {arr.shape}")
    if arr.dtype != np.uint8:
        arr = np.clip(arr, 0, 255).astype(np.uint8)
    gray = Image.fromarray(arr, "RGB").convert("L").resize(
        (32, 32), Image.Resampling.BILINEAR
    )
    a = np.asarray(gray, dtype=np.float64)
    coeff = _DCT32 @ a @ _DCT32.T
    low = coeff[:8, :8].reshape(-1)
    median = float(np.median(low[1:]))
    bits = low > median
    value = 0
    for bit in bits:
        value = (value << 1) | int(bool(bit))
    return f"{value:016x}"


def compute_dhash64(rgb: np.ndarray) -> str:
    """Backward-compatible name for :func:`compute_phash64` (64-bit perceptual hash)."""
    return compute_phash64(rgb)


# "phash64" in the manifest is the 16-hex-digit 64-bit perceptual hash (DCT pHash).
phash64 = compute_phash64


def hamming_distance_hex(a: str, b: str) -> int:
    """Hamming distance between two 16-hex-digit perceptual hashes."""
    return (int(str(a), 16) ^ int(str(b), 16)).bit_count()


def _rotate_reflect(arr: np.ndarray, angle_deg: float) -> np.ndarray:
    """Rotate an RGB uint8 image with reflected borders and center crop."""
    h, w = arr.shape[:2]
    theta = math.radians(abs(float(angle_deg)))
    cos_t = math.cos(theta)
    sin_t = math.sin(theta)
    margin_x = int(
        math.ceil(max(0.0, (w / 2.0) * cos_t + (h / 2.0) * sin_t - (w / 2.0)))
    )
    margin_y = int(
        math.ceil(max(0.0, (h / 2.0) * cos_t + (w / 2.0) * sin_t - (h / 2.0)))
    )
    margin = max(2, margin_x + 2, margin_y + 2)
    # np.pad(mode="reflect") mirrors edge pixels; it never introduces black fill.
    padded = np.pad(
        arr,
        pad_width=((margin, margin), (margin, margin), (0, 0)),
        mode="reflect",
    )
    rotated = Image.fromarray(padded, "RGB").rotate(
        float(angle_deg),
        resample=Image.Resampling.BILINEAR,
        expand=False,
    )
    cropped = rotated.crop((margin, margin, margin + w, margin + h))
    return np.ascontiguousarray(np.asarray(cropped, dtype=np.uint8))


def apply_augmentation(rgb: np.ndarray, aug_tag: int) -> np.ndarray:
    """Apply deterministic offline augmentation.

    ``aug_tag`` semantics (fixed seed 42; no random state is used):
      0 / other : return a copy of the input;
      1          : horizontal flip;
      2          : vertical flip;
      3          : +15 degree rotation (reflect padding) + brightness +10%;
      4          : -15 degree rotation (reflect padding) + contrast +10%.

    Returns a contiguous uint8 ``(H, W, 3)`` RGB array.
    """
    arr = np.asarray(rgb)
    if arr.ndim != 3 or arr.shape[2] != 3:
        raise ValueError(f"rgb must have shape (H, W, 3), got {arr.shape}")
    if arr.dtype != np.uint8:
        arr = np.clip(arr, 0, 255).astype(np.uint8)
    else:
        arr = arr.copy()

    tag = int(aug_tag)
    if tag == 1:
        return np.ascontiguousarray(np.flip(arr, axis=1))
    if tag == 2:
        return np.ascontiguousarray(np.flip(arr, axis=0))
    if tag in (3, 4):
        angle = 15.0 if tag == 3 else -15.0
        rotated = _rotate_reflect(arr, angle)
        img = Image.fromarray(rotated, "RGB")
        if tag == 3:
            img = ImageEnhance.Brightness(img).enhance(1.10)
        else:
            img = ImageEnhance.Contrast(img).enhance(1.10)
        return np.ascontiguousarray(np.asarray(img, dtype=np.uint8))
    return np.ascontiguousarray(arr)


def load_manifest_image(
    dataset_root: Any, row: Dict[str, Any], image_size: int = 224
) -> np.ndarray:
    """Load one manifest row as a path-less uint8 RGB ``(size, size, 3)`` array.

    The file is read from ``Path(dataset_root) / row["rel_image_key"]`` through
    the unified preprocessing function.  For rows with ``aug_tag > 0``, the
    augmentation is applied in memory; no separate augmented file is needed.
    """
    key = str(row["rel_image_key"]).strip().replace("\\", "/")
    path = Path(dataset_root) / key
    arr = preprocess_file(path, size=int(image_size))
    tag_raw = row.get("aug_tag", 0)
    tag_text = "" if tag_raw is None else str(tag_raw).strip()
    tag = int(tag_text) if tag_text else 0
    if tag > 0:
        arr = apply_augmentation(arr, tag)
    return np.ascontiguousarray(arr, dtype=np.uint8)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------
def _find_image_files(root: Path) -> List[Path]:
    files = [
        p
        for p in root.rglob("*")
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    ]
    files.sort(key=lambda p: p.relative_to(root).as_posix())
    return files


def _extract_raw_label(rel_key: str) -> str:
    """Extract the class directory name from a root-relative POSIX path.

    The first directory immediately after a case-insensitive ``Train``/``Test``
    component wins; otherwise the immediate parent directory is used.
    """
    parts = rel_key.replace("\\", "/").split("/")
    dirs = parts[:-1]
    for idx, part in enumerate(dirs):
        if part.lower() in ("train", "test"):
            if idx + 1 < len(dirs):
                return dirs[idx + 1]
            break
    return dirs[-1] if dirs else ""


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _normalize_ratios(ratios: Sequence[float]) -> Tuple[float, float, float]:
    values = tuple(float(x) for x in ratios)
    if len(values) != 3:
        raise ValueError(f"ratios must have exactly 3 values, got {ratios!r}")
    if any(x < 0.0 for x in values):
        raise ValueError(f"ratios must be non-negative, got {ratios!r}")
    if sum(values) <= 0.0:
        raise ValueError(f"ratios sum must be positive, got {ratios!r}")
    return values  # type: ignore[return-value]


def _normalize_filename(name: str) -> str:
    return " ".join(name.replace("_", " ").strip().lower().split())


def _sanitize_detail(text: str) -> str:
    """Remove non-deterministic object addresses from error details."""
    return re.sub(r"0x[0-9a-fA-F]+", "0x0", str(text))


def _assign_default_splits(
    clusters: List[Dict[str, Any]],
    label_id: int,
    seed: int,
    ratios: Tuple[float, float, float],
) -> None:
    """Assign TRAIN_ORIG / VAL / TEST atomically per homology cluster."""
    if not clusters:
        return

    rng = random.Random(int(seed) + int(label_id))
    ordered = sorted(clusters, key=lambda item: item["min_key"])
    rng.shuffle(ordered)

    total = sum(len(item["members"]) for item in ordered)
    target_val = int(round(total * ratios[1]))
    target_test = int(round(total * ratios[2]))

    # When at least three clusters exist, give VAL, TEST and TRAIN each at least
    # one cluster.  A single cluster is indivisible, so its whole size moves.
    need_three = len(ordered) >= 3
    if need_three:
        target_val = max(1, target_val)
        target_test = max(1, target_test)
        while target_val + target_test > max(1, total - 1) and (
            target_val > 1 or target_test > 1
        ):
            if target_test >= target_val and target_test > 1:
                target_test -= 1
            elif target_val > 1:
                target_val -= 1
            else:
                break

    remaining = list(ordered)

    def take_clusters(
        target: int, cluster_cap: int
    ) -> List[Dict[str, Any]]:
        """Take deterministic clusters, avoiding avoidable overshoot.

        The randomized order still decides which clusters are eligible; when
        the next cluster would overshoot the target we first look ahead for a
        smaller cluster that fits.  If none fits, atomicity wins and the next
        cluster is taken whole.
        """
        picked: List[Dict[str, Any]] = []
        count = 0
        while remaining and len(picked) < cluster_cap and count < target:
            chosen_idx = 0
            for idx, candidate in enumerate(remaining):
                if count + len(candidate["members"]) <= target:
                    chosen_idx = idx
                    break
            item = remaining.pop(chosen_idx)
            picked.append(item)
            count += len(item["members"])
        return picked

    if len(ordered) == 1:
        # A single indivisible cluster cannot populate all three splits; keep it
        # in TRAIN_ORIG rather than starving training.
        for rec in ordered[0]["members"]:
            rec["split"] = MANIFEST_SPLIT_TRAIN_ORIG
        return
    val_cluster_cap = (
        len(ordered) - 2 if need_three else max(0, len(ordered) - 1)
    )
    val_clusters = take_clusters(target_val, val_cluster_cap)

    test_cluster_cap = max(0, len(remaining) - 1)
    test_clusters = take_clusters(target_test, test_cluster_cap)

    train_clusters = remaining
    for item in val_clusters:
        for rec in item["members"]:
            rec["split"] = MANIFEST_SPLIT_VAL
    for item in test_clusters:
        for rec in item["members"]:
            rec["split"] = MANIFEST_SPLIT_TEST
    for item in train_clusters:
        for rec in item["members"]:
            rec["split"] = MANIFEST_SPLIT_TRAIN_ORIG


def _read_external_split(
    external_split: Any,
    valid_keys: Set[str],
    original_prefix: str,
) -> Dict[str, str]:
    path = Path(external_split)
    if not path.exists():
        raise ValueError(f"external_split file does not exist: {path}")
    if not path.is_file():
        raise ValueError(f"external_split is not a file: {path}")

    allowed_values = {
        "train": MANIFEST_SPLIT_TRAIN_ORIG,
        "train_orig": MANIFEST_SPLIT_TRAIN_ORIG,
        "val": MANIFEST_SPLIT_VAL,
        "test": MANIFEST_SPLIT_TEST,
    }

    # Accept both dataset-root-relative keys and original-root-relative keys.
    key_alias: Dict[str, str] = {key: key for key in valid_keys}
    if original_prefix:
        prefix = original_prefix.strip("/") + "/"
        for key in sorted(valid_keys):
            if key.startswith(prefix):
                suffix = key[len(prefix) :]
                key_alias.setdefault(suffix, key)

    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError(f"external_split has no header row: {path}")
        headers = {
            str(name).strip().lower(): name
            for name in reader.fieldnames
            if name is not None
        }
        key_column: Optional[str] = None
        for candidate in ("rel_image_key", "image_key", "image_path", "rel_path"):
            if candidate in headers:
                key_column = headers[candidate]
                break
        if key_column is None:
            raise ValueError(
                "external_split must contain one of: "
                "rel_image_key, image_key, image_path, rel_path"
            )
        if "split" not in headers:
            raise ValueError("external_split must contain a 'split' column")
        split_column = headers["split"]

        assigned: Dict[str, str] = {}
        for line_no, raw in enumerate(reader, start=2):
            raw_key = raw.get(key_column)
            raw_split = raw.get(split_column)
            if (
                (raw_key is None or not str(raw_key).strip())
                and (raw_split is None or not str(raw_split).strip())
            ):
                continue
            key = str(raw_key or "").strip().replace("\\", "/")
            while key.startswith("./"):
                key = key[2:]
            if not key:
                raise ValueError(f"empty image key in external_split at line {line_no}")
            canonical = key_alias.get(key, key)
            if canonical not in valid_keys:
                raise ValueError(
                    f"extra or unknown image key in external_split at line "
                    f"{line_no}: {key}"
                )
            if canonical in assigned:
                raise ValueError(
                    f"duplicate image key in external_split at line {line_no}: {key}"
                )
            split_raw = str(raw_split or "").strip()
            split_key = split_raw.lower()
            if split_key not in allowed_values:
                raise ValueError(
                    f"unsupported split value in external_split at line "
                    f"{line_no}: {split_raw!r}"
                )
            assigned[canonical] = allowed_values[split_key]

    missing = sorted(valid_keys - set(assigned.keys()))
    if missing:
        preview = ", ".join(missing[:5])
        raise ValueError(
            f"external_split is missing {len(missing)} valid original image(s): "
            f"{preview}"
        )
    return assigned


def _audit_variant(
    variant_root: Any,
    original_records: List[Dict[str, Any]],
) -> List[List[Any]]:
    """Compare a variant root against the original source images.

    Exact root-relative keys are matched first.  For a variant laid out as
    top-level class directories (or with class-directory spelling/underscore
    differences), an unmatched mapped file falls back to a canonical
    ``(label_id, normalized_filename)`` match against unmatched originals.
    """
    vroot = Path(variant_root)
    if not vroot.exists():
        raise ValueError(f"audit_variant_root does not exist: {vroot}")
    if not vroot.is_dir():
        raise ValueError(f"audit_variant_root is not a directory: {vroot}")
    vroot = vroot.resolve()

    orig_map: Dict[str, Dict[str, Any]] = {}
    for rec in original_records:
        orig_map[rec["raw_rel_key"]] = {
            "path": rec["abs_path"],
            "raw_label": rec["raw_label"],
            "label_id": rec["label_id"],
            "sha256": rec.get("sha256"),
            "phash64": rec.get("phash64"),
        }

    variant_map: Dict[str, Dict[str, Any]] = {}
    for path in _find_image_files(vroot):
        rel = path.relative_to(vroot).as_posix()
        raw_label = _extract_raw_label(rel)
        variant_map[rel] = {
            "path": path,
            "key": rel,
            "raw_label": raw_label,
            "label_id": normalize_label(raw_label),
            "sha256": _sha256_file(path),
            "phash64": None,
            "phash_error": None,
        }

    def get_original_sha(rec: Dict[str, Any]) -> str:
        if rec["sha256"] is None:
            rec["sha256"] = _sha256_file(rec["path"])
        return str(rec["sha256"])

    def get_original_phash(rec: Dict[str, Any]) -> Optional[str]:
        if rec["phash64"] is None:
            try:
                img = decode_rgb_image(rec["path"].read_bytes(), min_size=16)
                rec["phash64"] = compute_phash64(np.asarray(img, dtype=np.uint8))
            except Exception:
                rec["phash64"] = None
        return rec["phash64"]

    def get_variant_phash(rec: Dict[str, Any]) -> Optional[str]:
        if rec["phash64"] is None and rec["phash_error"] is None:
            try:
                img = decode_rgb_image(rec["path"].read_bytes(), min_size=16)
                rec["phash64"] = compute_phash64(np.asarray(img, dtype=np.uint8))
            except Exception as exc:
                rec["phash_error"] = str(exc)
        return rec["phash64"]

    matched_orig: Set[str] = set()
    matched_var: Set[str] = set()
    rows: List[List[Any]] = []

    # Unmapped variant files are classified before matching.
    for vkey in sorted(variant_map):
        vrec = variant_map[vkey]
        if vrec["label_id"] is None:
            rows.append(
                [
                    vkey,
                    vrec["raw_label"],
                    -1,
                    "unmapped_in_variant",
                    f"normalize_label({vrec['raw_label']!r}) returned None; "
                    f"variant_sha256={vrec['sha256']}",
                ]
            )
            matched_var.add(vkey)
            if vkey in orig_map:
                matched_orig.add(vkey)

    # Exact root-relative key matches.
    for vkey in sorted(variant_map):
        if vkey in matched_var:
            continue
        if vkey not in orig_map:
            continue
        orec = orig_map[vkey]
        vrec = variant_map[vkey]
        matched_orig.add(vkey)
        matched_var.add(vkey)
        osha = get_original_sha(orec)
        vsha = vrec["sha256"]
        out_label = orec["label_id"] if orec["label_id"] is not None else -1
        out_raw = orec["raw_label"]
        if osha == vsha:
            rows.append([vkey, out_raw, out_label, "present_identical", f"sha256={osha}"])
        else:
            op = get_original_phash(orec)
            vp = get_variant_phash(vrec)
            hdist = (
                str(hamming_distance_hex(op, vp))
                if op is not None and vp is not None
                else "NA"
            )
            detail = (
                f"original_sha256={osha}; variant_sha256={vsha}; "
                f"phash_hamming={hdist}"
            )
            if vrec["phash_error"]:
                detail += f"; variant_decode_error={vrec['phash_error']}"
            rows.append([vkey, out_raw, out_label, "present_changed", detail])

    # Canonical fallback for top-level class-dir variant layouts or filename
    # underscore/space differences.
    unmatched_orig_by_canon: Dict[Tuple[int, str], List[str]] = defaultdict(list)
    for okey, orec in orig_map.items():
        if okey in matched_orig or orec["label_id"] is None:
            continue
        canon = (int(orec["label_id"]), _normalize_filename(okey.split("/")[-1]))
        unmatched_orig_by_canon[canon].append(okey)
    for keys in unmatched_orig_by_canon.values():
        keys.sort()

    for vkey in sorted(variant_map):
        if vkey in matched_var:
            continue
        # Variant files under Train/Test must match strict root-relative keys;
        # this keeps cross-subset moves visible as missing + extra rows.
        first_component = vkey.split("/", 1)[0].lower()
        if first_component in ("train", "test"):
            continue
        vrec = variant_map[vkey]
        if vrec["label_id"] is None:
            continue
        canon = (
            int(vrec["label_id"]),
            _normalize_filename(vkey.split("/")[-1]),
        )
        candidates = unmatched_orig_by_canon.get(canon, [])
        if not candidates:
            continue
        chosen: str
        if len(candidates) == 1:
            chosen = candidates[0]
        else:
            same_sha = [
                ok
                for ok in candidates
                if get_original_sha(orig_map[ok]) == vrec["sha256"]
            ]
            if same_sha:
                chosen = same_sha[0]
            else:
                vp = get_variant_phash(vrec)
                best_score: Optional[Tuple[int, str]] = None
                best_key = candidates[0]
                for ok in candidates:
                    op = get_original_phash(orig_map[ok])
                    if vp is not None and op is not None:
                        dist = hamming_distance_hex(op, vp)
                    else:
                        dist = 10**9
                    score = (dist, ok)
                    if best_score is None or score < best_score:
                        best_score = score
                        best_key = ok
                chosen = best_key
        candidates.remove(chosen)
        matched_orig.add(chosen)
        matched_var.add(vkey)
        orec = orig_map[chosen]
        osha = get_original_sha(orec)
        vsha = vrec["sha256"]
        out_label = orec["label_id"] if orec["label_id"] is not None else -1
        out_raw = orec["raw_label"]
        if osha == vsha:
            detail = f"sha256={osha}; original_key={chosen}; variant_key={vkey}"
            rows.append(
                [chosen, out_raw, out_label, "present_identical", detail]
            )
        else:
            op = get_original_phash(orec)
            vp = get_variant_phash(vrec)
            hdist = (
                str(hamming_distance_hex(op, vp))
                if op is not None and vp is not None
                else "NA"
            )
            detail = (
                f"original_sha256={osha}; variant_sha256={vsha}; "
                f"phash_hamming={hdist}; original_key={chosen}; "
                f"variant_key={vkey}"
            )
            if vrec["phash_error"]:
                detail += f"; variant_decode_error={vrec['phash_error']}"
            rows.append([chosen, out_raw, out_label, "present_changed", detail])

    # Remaining variant files are extras; remaining originals are missing.
    for vkey in sorted(variant_map):
        if vkey in matched_var:
            continue
        vrec = variant_map[vkey]
        rows.append(
            [
                vkey,
                vrec["raw_label"],
                vrec["label_id"] if vrec["label_id"] is not None else -1,
                "extra_in_variant",
                f"variant_sha256={vrec['sha256']}; "
                f"size={vrec['path'].stat().st_size}",
            ]
        )

    for okey in sorted(orig_map):
        if okey in matched_orig:
            continue
        orec = orig_map[okey]
        rows.append(
            [
                okey,
                orec["raw_label"],
                orec["label_id"] if orec["label_id"] is not None else -1,
                "missing_in_variant",
                f"original_sha256={get_original_sha(orec)}",
            ]
        )

    rows.sort(key=lambda row: (str(row[0]), str(row[3])))
    return rows


# ---------------------------------------------------------------------------
# Main governance pipeline
# ---------------------------------------------------------------------------
def prepare_data(
    dataset_root: Any,
    out_dir: Any,
    external_split: Any = None,
    audit_variant_root: Any = None,
    seed: int = DEFAULT_SEED,
    ratios: Sequence[float] = DEFAULT_RATIOS,
    aug_factor: int = DEFAULT_AUG_FACTOR,
    progress: bool = False,
) -> Dict[str, Any]:
    """Run the complete data-governance pipeline and write all artifacts."""
    aug_factor = int(aug_factor)
    if aug_factor < 1 or aug_factor > 5:
        raise ValueError(
            f"aug_factor must be in 1..5 (4 deterministic augmentation tags), "
            f"got {aug_factor}"
        )
    ratios_tuple = _normalize_ratios(ratios)
    seed = int(seed)

    root_abs = Path(dataset_root)
    original_root = resolve_original_root(root_abs)
    root_abs = root_abs.resolve()
    original_root = original_root.resolve()
    out_abs = Path(out_dir).resolve()
    out_abs.mkdir(parents=True, exist_ok=True)

    def _say(msg: str) -> None:
        if progress:
            # Progress goes to stderr so the CLI's JSON stdout stays parseable.
            print(f"[prepare_data] {msg}", file=sys.stderr, flush=True)

    _say(f"dataset_root={root_abs}")
    _say(f"original_root={original_root}")

    original_prefix = ""
    try:
        original_prefix = original_root.relative_to(root_abs).as_posix()
    except ValueError:
        original_prefix = ""

    received = [0] * NUM_CLASSES
    excluded = [0] * NUM_CLASSES
    exclusions: List[Dict[str, Any]] = []
    unmapped_excluded = 0
    all_originals: List[Dict[str, Any]] = []
    p2_candidates: List[Dict[str, Any]] = []

    # ---- Scan originals: P1 -> P2 -------------------------------------
    _say("stage 1/7 scanning original images (P1 label -> P2 decode/pHash)")
    _scan_total = 0
    for path in _find_image_files(original_root):
        _scan_total += 1
        if progress and _scan_total % 250 == 0:
            _say(f"  scanned {_scan_total} images ...")
        raw_rel_key = path.relative_to(original_root).as_posix()
        try:
            rel_image_key = path.relative_to(root_abs).as_posix()
        except ValueError:
            rel_image_key = (
                f"{original_root.name}/{raw_rel_key}"
                if original_root.name
                else raw_rel_key
            )

        raw_label = _extract_raw_label(raw_rel_key)
        label_id = normalize_label(raw_label)
        rec: Dict[str, Any] = {
            "abs_path": path,
            "raw_rel_key": raw_rel_key,
            "rel_image_key": rel_image_key,
            "raw_label": raw_label,
            "label_id": label_id,
            "exclude_reason": None,
            "exclude_detail": "",
            "sha256": None,
            "phash64": None,
            "homology_group_id": None,
            "split": None,
            "sample_id": None,
            "display_id": None,
        }
        all_originals.append(rec)

        if label_id is None:
            unmapped_excluded += 1
            rec["exclude_reason"] = "P1_UNMAPPED_LABEL"
            rec["exclude_detail"] = f"normalize_label({raw_label!r}) returned None"
            exclusions.append(rec)
            continue

        received[label_id] += 1
        try:
            data = path.read_bytes()
        except OSError as exc:
            rec["exclude_reason"] = "P2_CORRUPT_IMAGE"
            rec["exclude_detail"] = f"read failed: {exc}"
            exclusions.append(rec)
            excluded[label_id] += 1
            continue

        rec["sha256"] = hashlib.sha256(data).hexdigest()
        try:
            pil_img = decode_rgb_image(data, min_size=16)
            rec["phash64"] = compute_phash64(
                np.asarray(pil_img, dtype=np.uint8)
            )
            rec["_thumb32"] = np.asarray(
                pil_img.resize(
                    (HOMOLOGY_THUMB_SIZE, HOMOLOGY_THUMB_SIZE),
                    Image.Resampling.BILINEAR,
                ),
                dtype=np.uint8,
            )
        except Exception as exc:
            rec["exclude_reason"] = "P2_CORRUPT_IMAGE"
            rec["exclude_detail"] = _sanitize_detail(
                f"decode failed: {type(exc).__name__}: {exc}"
            )
            exclusions.append(rec)
            excluded[label_id] += 1
            continue

        p2_candidates.append(rec)

    _say(f"stage 2/7 P1-P2 done: received={sum(received)} excluded={sum(excluded)} p2_candidates={len(p2_candidates)}")

    # ---- P3: SHA-256 label conflict (exclude all copies) ---------------
    by_sha: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for rec in p2_candidates:
        by_sha[str(rec["sha256"])].append(rec)

    for sha in sorted(by_sha):
        group = by_sha[sha]
        label_ids = sorted({int(r["label_id"]) for r in group})
        if len(label_ids) > 1:
            detail = (
                f"sha256={sha}; conflicting_label_ids={label_ids}"
            )
            for rec in sorted(group, key=lambda r: r["rel_image_key"]):
                rec["exclude_reason"] = "P3_SHA256_LABEL_CONFLICT"
                rec["exclude_detail"] = detail
                exclusions.append(rec)
                excluded[int(rec["label_id"])] += 1

    after_p3 = [
        rec for rec in p2_candidates if rec["exclude_reason"] is None
    ]
    _say(f"stage 3/7 P3 done: after_p3={len(after_p3)}")

    # ---- P4: same-label exact duplicate, keep lexicographic first -------
    by_label_sha: Dict[Tuple[int, str], List[Dict[str, Any]]] = defaultdict(list)
    for rec in after_p3:
        by_label_sha[(int(rec["label_id"]), str(rec["sha256"]))].append(rec)

    for key in sorted(by_label_sha):
        group = sorted(
            by_label_sha[key], key=lambda r: str(r["rel_image_key"])
        )
        if len(group) <= 1:
            continue
        kept = group[0]
        detail = f"kept={kept['rel_image_key']}"
        for rec in group[1:]:
            rec["exclude_reason"] = "P4_SHA256_EXACT_DUP"
            rec["exclude_detail"] = detail
            exclusions.append(rec)
            excluded[int(rec["label_id"])] += 1

    after_p4 = [
        rec for rec in after_p3 if rec["exclude_reason"] is None
    ]
    _say(f"stage 4/7 P4 done: after_p4={len(after_p4)}")

    # ---- P5: dHash homology clustering (union-find) ---------------------
    _say(f"stage 5/7 P5 homology clustering over {len(after_p4)} images (O(n^2) worst case)")
    n_pre = len(after_p4)
    parent = list(range(n_pre))
    hashes = [int(str(rec["phash64"]), 16) for rec in after_p4]

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra = find(a)
        rb = find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    # Two images can only be near-duplicates if their 64-bit pHashes are within
    # HOMOLOGY_HAMMING_THRESHOLD bits.  Instead of testing all n(n-1)/2 pairs,
    # bucket by a coarse key (first 16 bits) and probe the 3x3 neighborhood of
    # keys that can possibly share <=4 differing bits in the first 16 bits.
    # This is an exact pruning: pairs with a larger prefix difference cannot
    # have total Hamming distance <= threshold.
    from collections import defaultdict as _dd

    buckets: Dict[int, List[int]] = _dd(list)
    for idx, h in enumerate(hashes):
        buckets[h >> 48].append(idx)
    _prefix_candidates = 0
    for i in range(n_pre):
        hi = hashes[i]
        prefix = hi >> 48
        # Enumerate prefixes within Hamming distance <= threshold of `prefix`.
        # 16-bit space: C(16,0)+C(16,1)+C(16,2)+C(16,3)+C(16,4) = 1+16+120+560+1820 = 2517
        # neighbours worst case, but only non-empty buckets are probed.
        neigh: List[int] = []
        _collect_prefix_neighbors(prefix, HOMOLOGY_HAMMING_THRESHOLD, neigh)
        cand_ids: List[int] = []
        for npfx in neigh:
            for j in buckets.get(npfx, ()):
                if j > i:
                    cand_ids.append(j)
        _prefix_candidates += len(cand_ids)
        thumb_i = after_p4[i].get("_thumb32")
        for j in cand_ids:
            if (hi ^ hashes[j]).bit_count() > HOMOLOGY_HAMMING_THRESHOLD:
                continue
            # Pixel-level confirmation: a 64-bit pHash over white-background rose
            # leaves can collide between visually unrelated images; a true
            # near-duplicate must also agree at 32x32 RGB (MAE <= threshold).
            thumb_j = after_p4[j].get("_thumb32")
            if thumb_i is not None and thumb_j is not None:
                mae = float(
                    np.mean(
                        np.abs(
                            thumb_i.astype(np.float32)
                            - thumb_j.astype(np.float32)
                        )
                    )
                )
                if mae > HOMOLOGY_PIXEL_MAE_THRESHOLD:
                    continue
            union(i, j)
        if progress and (i + 1) % 500 == 0:
            _say(f"  homology scan {i + 1}/{n_pre} (candidates={_prefix_candidates}) ...")
    _say(f"  homology candidate pairs checked={_prefix_candidates} (vs {n_pre * (n_pre - 1) // 2} brute-force)")
    for rec in after_p4:
        rec.pop("_thumb32", None)

    raw_clusters: Dict[int, List[int]] = defaultdict(list)
    for i in range(n_pre):
        raw_clusters[find(i)].append(i)

    cluster_infos: List[Dict[str, Any]] = []
    for indices in raw_clusters.values():
        members = [after_p4[i] for i in indices]
        counts = Counter(int(m["label_id"]) for m in members)
        min_key_by_label: Dict[int, str] = {}
        for member in members:
            lid = int(member["label_id"])
            key = str(member["rel_image_key"])
            if lid not in min_key_by_label or key < min_key_by_label[lid]:
                min_key_by_label[lid] = key
        winner = min(
            counts.keys(),
            key=lambda lid: (-counts[lid], lid, min_key_by_label[lid]),
        )
        retained = [m for m in members if int(m["label_id"]) == winner]
        cluster_infos.append(
            {
                "members": members,
                "retained": retained,
                "counts": counts,
                "winner": winner,
            }
        )

    # Final homology_group_id numbering: 1..G ordered by the minimum
    # rel_image_key in each P2-P4 homology cluster (before P5 label filtering).
    cluster_infos.sort(
        key=lambda info: min(
            str(m["rel_image_key"]) for m in info["members"]
        )
    )

    final_clusters: List[List[Dict[str, Any]]] = []
    for group_id, info in enumerate(cluster_infos, start=1):
        for member in info["retained"]:
            member["homology_group_id"] = group_id
        final_clusters.append(info["retained"])

        counts: Counter = info["counts"]
        if len(counts) > 1:
            conflict_labels = sorted(int(x) for x in counts.keys())
            counts_text = ",".join(
                f"{lid}:{int(counts[lid])}" for lid in conflict_labels
            )
            detail = (
                f"homology_group_id={group_id}; "
                f"conflicting_label_ids={conflict_labels}; "
                f"kept_label_id={info['winner']}; "
                f"cluster_label_counts={{{counts_text}}}"
            )
            for member in info["members"]:
                if int(member["label_id"]) != info["winner"]:
                    member["exclude_reason"] = "P5_HOMOLOGY_LABEL_CONFLICT"
                    member["exclude_detail"] = detail
                    exclusions.append(member)
                    excluded[int(member["label_id"])] += 1

    valid_originals = [
        rec for rec in after_p4 if rec["exclude_reason"] is None
    ]
    # Post-P5 invariant: each final homology group contains exactly one class.
    for members in final_clusters:
        labels_in_group = {int(m["label_id"]) for m in members}
        if len(labels_in_group) != 1:
            raise AssertionError(
                f"homology group retains multiple labels: {sorted(labels_in_group)}"
            )

    # ---- Stable sample numbering ---------------------------------------
    valid_sorted = sorted(
        valid_originals,
        key=lambda r: (int(r["label_id"]), str(r["rel_image_key"])),
    )
    for idx, rec in enumerate(valid_sorted, start=0):
        rec["sample_id"] = idx + 1
        rec["display_id"] = f"R{idx:05d}"

    valid_keys = {str(rec["rel_image_key"]) for rec in valid_sorted}

    # ---- Stratified split (homology clusters are atomic) ----------------
    _say(
        f"stage 6/7 stratified 7:1:2 split over {len(final_clusters)} "
        f"homology clusters (valid originals={len(valid_sorted)})"
    )
    if external_split is not None and str(external_split) != "":
        ext_assignment = _read_external_split(
            external_split, valid_keys, original_prefix
        )
        for rec in valid_sorted:
            rec["split"] = ext_assignment[str(rec["rel_image_key"])]
        for members in final_clusters:
            splits_in_group = {str(m["split"]) for m in members}
            if len(splits_in_group) != 1:
                gid = members[0]["homology_group_id"]
                raise ValueError(
                    f"external_split splits homology group {gid} across "
                    f"{sorted(splits_in_group)}"
                )
    else:
        clusters_by_label: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
        for members in final_clusters:
            lid = int(members[0]["label_id"])
            clusters_by_label[lid].append(
                {
                    "group_id": members[0]["homology_group_id"],
                    "members": members,
                    "min_key": min(str(m["rel_image_key"]) for m in members),
                }
            )
        for lid in range(NUM_CLASSES):
            _assign_default_splits(
                clusters_by_label.get(lid, []),
                lid,
                seed,
                ratios_tuple,
            )

    # ---- Build manifest rows (originals first, then train-only aug) ------
    manifest_rows: List[Dict[str, Any]] = []
    parent_by_id: Dict[int, Dict[str, Any]] = {}
    for rec in valid_sorted:
        sid = int(rec["sample_id"])
        parent_by_id[sid] = rec
        manifest_rows.append(
            {
                "sample_id": sid,
                "display_id": rec["display_id"],
                "parent_orig_id": 0,
                "rel_image_key": rec["rel_image_key"],
                "label_id": int(rec["label_id"]),
                "label_en": label_en(int(rec["label_id"])),
                "label_zh": label_zh(int(rec["label_id"])),
                "split": rec["split"],
                "aug_tag": 0,
                "sha256": rec["sha256"],
                "phash64": rec["phash64"],
                "homology_group_id": int(rec["homology_group_id"]),
            }
        )

    next_sample_id = len(valid_sorted) + 1
    for rec in valid_sorted:
        if rec["split"] != MANIFEST_SPLIT_TRAIN_ORIG:
            continue
        orig_idx = int(rec["sample_id"]) - 1
        for tag in range(1, aug_factor):
            manifest_rows.append(
                {
                    "sample_id": next_sample_id,
                    "display_id": f"A{orig_idx:05d}_{tag}",
                    "parent_orig_id": int(rec["sample_id"]),
                    "rel_image_key": rec["rel_image_key"],
                    "label_id": int(rec["label_id"]),
                    "label_en": label_en(int(rec["label_id"])),
                    "label_zh": label_zh(int(rec["label_id"])),
                    "split": MANIFEST_SPLIT_TRAIN_AUG,
                    "aug_tag": tag,
                    "sha256": rec["sha256"],
                    "phash64": rec["phash64"],
                    "homology_group_id": int(rec["homology_group_id"]),
                }
            )
            next_sample_id += 1

    # ---- Hard audit assertions ------------------------------------------
    aug_rows = [
        row for row in manifest_rows if row["split"] == MANIFEST_SPLIT_TRAIN_AUG
    ]
    val_aug_count = sum(
        1
        for row in manifest_rows
        if row["split"] == MANIFEST_SPLIT_VAL and int(row["aug_tag"]) > 0
    )
    test_aug_count = sum(
        1
        for row in manifest_rows
        if row["split"] == MANIFEST_SPLIT_TEST and int(row["aug_tag"]) > 0
    )
    aug_parents_all_train_orig = all(
        int(row["parent_orig_id"]) in parent_by_id
        and parent_by_id[int(row["parent_orig_id"])]["split"]
        == MANIFEST_SPLIT_TRAIN_ORIG
        for row in aug_rows
    )
    if val_aug_count != 0:
        raise AssertionError(f"VAL must have zero augmented rows, got {val_aug_count}")
    if test_aug_count != 0:
        raise AssertionError(
            f"TEST must have zero augmented rows, got {test_aug_count}"
        )
    if not aug_parents_all_train_orig:
        raise AssertionError(
            "every TRAIN_AUG row must have a parent with split TRAIN_ORIG"
        )

    per_class: List[Dict[str, Any]] = []
    for cid in range(NUM_CLASSES):
        train_c = sum(
            1
            for r in valid_sorted
            if int(r["label_id"]) == cid
            and r["split"] == MANIFEST_SPLIT_TRAIN_ORIG
        )
        val_c = sum(
            1
            for r in valid_sorted
            if int(r["label_id"]) == cid
            and r["split"] == MANIFEST_SPLIT_VAL
        )
        test_c = sum(
            1
            for r in valid_sorted
            if int(r["label_id"]) == cid
            and r["split"] == MANIFEST_SPLIT_TEST
        )
        aug_c = sum(
            1 for r in aug_rows if int(r["label_id"]) == cid
        )
        valid_c = train_c + val_c + test_c
        conservation_ok = (
            received[cid] - excluded[cid] == valid_c
        )
        if not conservation_ok:
            raise AssertionError(
                f"accounting conservation failed for class {cid}: "
                f"received={received[cid]} excluded={excluded[cid]} "
                f"valid={valid_c}"
            )
        per_class.append(
            {
                "label_id": cid,
                "label_en": label_en(cid),
                "label_zh": label_zh(cid),
                "received": int(received[cid]),
                "excluded": int(excluded[cid]),
                "train_orig": int(train_c),
                "val": int(val_c),
                "test": int(test_c),
                "train_aug": int(aug_c),
                "total_with_aug": int(valid_c + aug_c),
                "conservation_ok": bool(conservation_ok),
            }
        )

    # ---- Write CSV artifacts --------------------------------------------
    _say(
        f"stage 7/7 writing manifest/audit/demo artifacts to {out_abs} "
        f"(rows={len(manifest_rows)}, excluded={len(exclusions)})"
    )
    manifest_path = out_abs / "split_manifest.csv"
    excluded_path = out_abs / "excluded_audit.csv"
    accounting_path = out_abs / "accounting.json"
    demo_dir = out_abs / "demo_samples"
    demo_csv_path = demo_dir / "demo_samples.csv"

    write_csv(
        manifest_path,
        MANIFEST_COLUMNS,
        [
            [row[col] for col in MANIFEST_COLUMNS]
            for row in manifest_rows
        ],
    )

    exclusions_sorted = sorted(
        exclusions,
        key=lambda r: (str(r["rel_image_key"]), str(r["exclude_reason"])),
    )
    write_csv(
        excluded_path,
        EXCLUSION_COLUMNS,
        [
            [
                rec["rel_image_key"],
                rec["raw_label"],
                rec["exclude_reason"],
                rec["exclude_detail"],
            ]
            for rec in exclusions_sorted
        ],
    )

    # ---- Demo samples: first 5 TEST originals per class ---------------
    if demo_dir.exists():
        shutil.rmtree(demo_dir)
    demo_dir.mkdir(parents=True, exist_ok=True)
    demo_rows: List[List[Any]] = []
    for cid in range(NUM_CLASSES):
        test_rows = sorted(
            [
                r
                for r in valid_sorted
                if int(r["label_id"]) == cid and r["split"] == MANIFEST_SPLIT_TEST
            ],
            key=lambda r: int(r["sample_id"]),
        )[:DEMO_PER_CLASS]
        class_dir = label_en(cid).replace(" ", "_")
        for rec in test_rows:
            display_id = str(rec["display_id"])
            demo_rel = f"demo_samples/{class_dir}/{display_id}.jpg"
            demo_abs = out_abs / demo_rel
            demo_abs.parent.mkdir(parents=True, exist_ok=True)
            arr = load_manifest_image(
                root_abs, rec, image_size=DEMO_IMAGE_SIZE
            )
            Image.fromarray(arr, "RGB").save(
                demo_abs, format="JPEG", quality=92
            )
            demo_rows.append(
                [
                    int(rec["sample_id"]),
                    display_id,
                    int(rec["label_id"]),
                    label_en(cid),
                    label_zh(cid),
                    rec["rel_image_key"],
                    str(demo_abs),
                ]
            )
    write_csv(
        demo_csv_path,
        [
            "sample_id",
            "display_id",
            "label_id",
            "label_en",
            "label_zh",
            "rel_image_key",
            "demo_path",
        ],
        demo_rows,
    )

    # ---- Optional variant diff audit -----------------------------------
    variant_csv_path: Optional[Path] = None
    if audit_variant_root is not None and str(audit_variant_root) != "":
        variant_rows = _audit_variant(audit_variant_root, all_originals)
        variant_csv_path = out_abs / "variant_diff.csv"
        write_csv(
            variant_csv_path,
            [
                "rel_image_key",
                "raw_label",
                "label_id",
                "variant_status",
                "detail",
            ],
            variant_rows,
        )
    else:
        stale_variant = out_abs / "variant_diff.csv"
        if stale_variant.exists():
            stale_variant.unlink()

    # ---- Accounting JSON ------------------------------------------------
    reason_counts = {name: 0 for name in EXCLUSION_REASON_NAMES}
    for rec in exclusions:
        reason = str(rec["exclude_reason"])
        reason_counts[reason] = reason_counts.get(reason, 0) + 1

    output_specs: List[Tuple[str, str, Path]] = [
        ("split_manifest_csv", "split_manifest.csv", manifest_path),
        ("excluded_audit_csv", "excluded_audit.csv", excluded_path),
        ("accounting_json", "accounting.json", accounting_path),
        ("demo_samples_dir", "demo_samples", demo_dir),
        ("demo_samples_csv", "demo_samples/demo_samples.csv", demo_csv_path),
    ]
    if variant_csv_path is not None:
        output_specs.append(
            ("variant_diff_csv", "variant_diff.csv", variant_csv_path)
        )
    outputs: Dict[str, Dict[str, str]] = {
        name: {"relative": rel, "absolute": str(path.resolve())}
        for name, rel, path in output_specs
    }
    output_files = {
        name: info["relative"] for name, info in outputs.items()
    }
    output_paths = {
        name: info["absolute"] for name, info in outputs.items()
    }

    accounting: Dict[str, Any] = {
        "schema": ACCOUNTING_SCHEMA,
        "seed": int(seed),
        "ratios": [float(x) for x in ratios_tuple],
        "aug_factor": int(aug_factor),
        "per_class": per_class,
        "totals": {
            "received": int(sum(received)),
            "excluded": int(sum(excluded)),
            "train_orig": int(sum(x["train_orig"] for x in per_class)),
            "val": int(sum(x["val"] for x in per_class)),
            "test": int(sum(x["test"] for x in per_class)),
            "train_aug": int(len(aug_rows)),
            "manifest_rows": int(len(manifest_rows)),
        },
        "unmapped_excluded": int(unmapped_excluded),
        "exclusion_reasons": reason_counts,
        "conservation_asserted": True,
        "val_aug_count": int(val_aug_count),
        "test_aug_count": int(test_aug_count),
        "aug_parents_all_train_orig": bool(aug_parents_all_train_orig),
        "homology_groups_total": int(len(final_clusters)),
        "homology_groups_multi": int(
            sum(1 for members in final_clusters if len(members) > 1)
        ),
        "homology_criteria": {
            "hash": "pHash64: 32x32 grayscale 2-D DCT-II, 8x8 low-frequency block, median threshold",
            "hamming_threshold": int(HOMOLOGY_HAMMING_THRESHOLD),
            "pixel_mae_threshold": float(HOMOLOGY_PIXEL_MAE_THRESHOLD),
            "pixel_thumb_size": int(HOMOLOGY_THUMB_SIZE),
            "note": (
                "Hamming<=4 coarse filter + 32x32 RGB MAE<=12 confirmation to avoid "
                "false single-linkage chains on white-background leaf images"
            ),
        },
        "dataset_root": str(root_abs),
        "original_root": str(original_root),
        "out_dir": str(out_abs),
        "outputs": outputs,
        "output_files": output_files,
        "output_paths": output_paths,
    }
    write_json(accounting_path, accounting)
    return accounting


__all__ = [
    "resolve_original_root",
    "is_variant_dataset_name",
    "read_manifest",
    "apply_augmentation",
    "load_manifest_image",
    "prepare_data",
    "compute_phash64",
    "compute_dhash64",
    "phash64",
    "hamming_distance_hex",
]
