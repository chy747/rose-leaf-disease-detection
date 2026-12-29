"""Binary and text persistence helpers (little-endian IEEE-754, UTF-8 LF, no BOM).

Formats implemented here exactly mirror the C11 engine (c/include/rose_bank.h and
c/include/rose_scaler.h):
  * FEATURE_BANK_BIN : 64-byte header + uint32 sample_ids + float32 features + int8 labels + uint8 splits
  * QUERY_VEC_BIN    : 16-byte header + float32 vec
  * SCALER_BIN       : 40-byte header + double mean/inv_std/fisher_weight + uint32 train_class_counts[5]
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import struct
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Union

import numpy as np

from .constants import (
    FEATURE_BANK_DTYPE_FLOAT32,
    FEATURE_BANK_MAGIC,
    FEATURE_BANK_VERSION,
    NUM_CLASSES,
    QUERY_VEC_MAGIC,
    SCALER_MAGIC,
    SCALER_VERSION,
    TRACK_DIMS,
)


class FeatureBankError(ValueError):
    """Raised on malformed binary payloads or failed feature-bank audits."""


BANK_HEADER = struct.Struct("<8sIIIII36s")
SCALER_HEADER = struct.Struct("<8sIIddII")
QUERY_HEADER = struct.Struct("<8sII")
assert BANK_HEADER.size == 64
assert SCALER_HEADER.size == 40
assert QUERY_HEADER.size == 16


# ---------------------------------------------------------------------------
# Binary : FEATURE_BANK_BIN
# ---------------------------------------------------------------------------
def write_feature_bank(
    path: Union[str, Path],
    sample_ids: Sequence[int],
    features: np.ndarray,
    labels: Sequence[int],
    splits: Sequence[int],
    track_id: int,
) -> Path:
    sample_ids_arr = np.asarray(sample_ids, dtype=np.uint32).reshape(-1)
    feats = np.asarray(features, dtype=np.float32)
    labels_arr = np.asarray(labels, dtype=np.int8).reshape(-1)
    splits_arr = np.asarray(splits, dtype=np.uint8).reshape(-1)
    if feats.ndim != 2:
        raise FeatureBankError("features must be a 2-D array [n, dim]")
    n, d = feats.shape
    if n == 0 or d == 0:
        raise FeatureBankError("features must be non-empty")
    if not (len(sample_ids_arr) == len(labels_arr) == len(splits_arr) == n):
        raise FeatureBankError("sample_ids / features / labels / splits length mismatch")
    if track_id not in TRACK_DIMS:
        raise FeatureBankError(f"unknown track_id {track_id}")
    if d != TRACK_DIMS[track_id]:
        raise FeatureBankError(f"track_id {track_id} expects dim {TRACK_DIMS[track_id]}, got {d}")
    header = BANK_HEADER.pack(
        FEATURE_BANK_MAGIC,
        FEATURE_BANK_VERSION,
        int(track_id),
        int(n),
        int(d),
        FEATURE_BANK_DTYPE_FLOAT32,
        b"\x00" * 36,
    )
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(header)
        f.write(sample_ids_arr.astype("<u4").tobytes(order="C"))
        f.write(feats.astype("<f4").tobytes(order="C"))
        f.write(labels_arr.astype("i1").tobytes(order="C"))
        f.write(splits_arr.astype("u1").tobytes(order="C"))
    return out_path


def read_feature_bank(path: Union[str, Path]) -> Dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise FeatureBankError(f"feature bank not found: {p}")
    raw = p.read_bytes()
    if len(raw) < BANK_HEADER.size:
        raise FeatureBankError("truncated feature bank header")
    magic, version, track_id, n, d, dtype, _reserved = BANK_HEADER.unpack_from(raw, 0)
    if magic != FEATURE_BANK_MAGIC:
        raise FeatureBankError(f"bad feature bank magic: {magic!r}")
    if version != FEATURE_BANK_VERSION:
        raise FeatureBankError(f"unsupported feature bank version: {version}")
    if dtype != FEATURE_BANK_DTYPE_FLOAT32:
        raise FeatureBankError(f"unsupported dtype: {dtype}")
    if n == 0 or d == 0:
        raise FeatureBankError("empty feature bank")
    if track_id not in TRACK_DIMS:
        raise FeatureBankError(f"unknown track_id {track_id}")
    if d != TRACK_DIMS[track_id]:
        raise FeatureBankError(f"track_id {track_id} expects dim {TRACK_DIMS[track_id]}, got {d}")
    expected = BANK_HEADER.size + 4 * n + 4 * n * d + n + n
    if len(raw) != expected:
        raise FeatureBankError(f"feature bank size mismatch: got {len(raw)}, expected {expected}")
    off = BANK_HEADER.size
    sample_ids = np.frombuffer(raw, dtype="<u4", count=n, offset=off).copy()
    off += 4 * n
    features = np.frombuffer(raw, dtype="<f4", count=n * d, offset=off).reshape(n, d).copy()
    off += 4 * n * d
    labels = np.frombuffer(raw, dtype="i1", count=n, offset=off).copy()
    off += n
    splits = np.frombuffer(raw, dtype="u1", count=n, offset=off).copy()
    return {
        "magic": magic,
        "version": version,
        "track_id": track_id,
        "num_samples": n,
        "feat_dim": d,
        "dtype": dtype,
        "sample_ids": sample_ids,
        "features": features,
        "labels": labels,
        "splits": splits,
        "file_bytes": len(raw),
    }


# ---------------------------------------------------------------------------
# Binary : QUERY_VEC_BIN
# ---------------------------------------------------------------------------
def write_query_vec(path: Union[str, Path], vec: np.ndarray) -> Path:
    v = np.asarray(vec, dtype=np.float32).reshape(-1)
    header = QUERY_HEADER.pack(QUERY_VEC_MAGIC, int(v.size), 1)
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(header)
        f.write(v.astype("<f4").tobytes(order="C"))
    return out_path


def write_query_vec_bytes(vec: np.ndarray) -> bytes:
    v = np.asarray(vec, dtype=np.float32).reshape(-1)
    return QUERY_HEADER.pack(QUERY_VEC_MAGIC, int(v.size), 1) + v.astype("<f4").tobytes(order="C")


def read_query_vec(path_or_bytes: Union[str, Path, bytes]) -> np.ndarray:
    raw = path_or_bytes if isinstance(path_or_bytes, (bytes, bytearray)) else Path(path_or_bytes).read_bytes()
    if len(raw) < QUERY_HEADER.size:
        raise FeatureBankError("truncated query vector header")
    magic, dim, dtype = QUERY_HEADER.unpack_from(raw, 0)
    if magic != QUERY_VEC_MAGIC:
        raise FeatureBankError(f"bad query magic: {magic!r}")
    if dtype != 1:
        raise FeatureBankError(f"unsupported query dtype: {dtype}")
    if len(raw) != QUERY_HEADER.size + 4 * dim:
        raise FeatureBankError("query vector payload size mismatch")
    return np.frombuffer(raw, dtype="<f4", count=dim, offset=QUERY_HEADER.size).copy()


# ---------------------------------------------------------------------------
# Binary : SCALER_BIN
# ---------------------------------------------------------------------------
def write_scaler_bin(
    path: Union[str, Path],
    mean: Sequence[float],
    inv_std: Sequence[float],
    fisher_weight: Sequence[float],
    train_class_counts: Sequence[int],
    eps_std: float = 1e-8,
    fisher_gamma: float = 0.25,
    enable_fisher: int = 1,
    l2_norm: int = 1,
) -> Path:
    mean_a = np.asarray(mean, dtype="<f8").reshape(-1)
    inv_a = np.asarray(inv_std, dtype="<f8").reshape(-1)
    fw_a = np.asarray(fisher_weight, dtype="<f8").reshape(-1)
    cc_a = np.asarray(train_class_counts, dtype="<u4").reshape(-1)
    d = len(mean_a)
    if len(inv_a) != d or len(fw_a) != d:
        raise FeatureBankError("scaler arrays length mismatch")
    if len(cc_a) != NUM_CLASSES:
        raise FeatureBankError("train_class_counts must have 5 entries")
    header = SCALER_HEADER.pack(
        SCALER_MAGIC, SCALER_VERSION, int(d), float(eps_std), float(fisher_gamma), int(enable_fisher), int(l2_norm)
    )
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(header)
        f.write(mean_a.tobytes(order="C"))
        f.write(inv_a.tobytes(order="C"))
        f.write(fw_a.tobytes(order="C"))
        f.write(cc_a.tobytes(order="C"))
    return out_path


def read_scaler_bin(path: Union[str, Path]) -> Dict[str, Any]:
    raw = Path(path).read_bytes()
    if len(raw) < SCALER_HEADER.size:
        raise FeatureBankError("truncated scaler header")
    magic, version, d, eps_std, fisher_gamma, enable_fisher, l2_norm = SCALER_HEADER.unpack_from(raw, 0)
    if magic != SCALER_MAGIC:
        raise FeatureBankError(f"bad scaler magic: {magic!r}")
    if version != SCALER_VERSION:
        raise FeatureBankError(f"unsupported scaler version: {version}")
    expected = SCALER_HEADER.size + 8 * d * 3 + 4 * NUM_CLASSES
    if len(raw) != expected:
        raise FeatureBankError(f"scaler size mismatch: got {len(raw)}, expected {expected}")
    off = SCALER_HEADER.size
    mean = np.frombuffer(raw, dtype="<f8", count=d, offset=off).copy()
    off += 8 * d
    inv_std = np.frombuffer(raw, dtype="<f8", count=d, offset=off).copy()
    off += 8 * d
    fisher_weight = np.frombuffer(raw, dtype="<f8", count=d, offset=off).copy()
    off += 8 * d
    train_class_counts = np.frombuffer(raw, dtype="<u4", count=NUM_CLASSES, offset=off).copy()
    return {
        "version": version,
        "feat_dim": d,
        "eps_std": eps_std,
        "fisher_gamma": fisher_gamma,
        "enable_fisher": enable_fisher,
        "l2_norm": l2_norm,
        "mean": mean,
        "inv_std": inv_std,
        "fisher_weight": fisher_weight,
        "train_class_counts": train_class_counts,
    }


def apply_scaler_like_c(
    vec: np.ndarray, scaler: Dict[str, Any]
) -> np.ndarray:
    """Reference Python implementation of rose_scaler_transform_one (for tests)."""
    x = np.asarray(vec, dtype=np.float64).reshape(-1)
    mean = np.asarray(scaler["mean"], dtype=np.float64)
    inv_std = np.asarray(scaler["inv_std"], dtype=np.float64)
    w = np.asarray(scaler["fisher_weight"], dtype=np.float64)
    d = scaler["feat_dim"]
    if x.size != d:
        raise FeatureBankError("dim mismatch in apply_scaler_like_c")
    if int(scaler.get("enable_fisher", 1)) != 0:
        ww = w
    else:
        ww = np.ones(d, dtype=np.float64)
    z = np.zeros(d, dtype=np.float64)
    for j in range(d):
        if inv_std[j] == 0.0:
            z[j] = 0.0
        else:
            z[j] = (x[j] - mean[j]) * inv_std[j]
    zp = z * ww
    norm = math.sqrt(float(np.sum(zp * zp)))
    if norm < 1e-12:
        norm = 1e-12
    return (zp / norm).astype(np.float32)


# ---------------------------------------------------------------------------
# Generic text helpers
# ---------------------------------------------------------------------------
def sha256_file(path: Union[str, Path]) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_csv(path: Union[str, Path], header: Sequence[str], rows: Iterable[Sequence[Any]]) -> Path:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(list(header))
        for row in rows:
            writer.writerow(list(row))
    return out_path


def read_csv_dicts(path: Union[str, Path]) -> List[Dict[str, str]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_json(path: Union[str, Path], obj: Any) -> Path:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, indent=2)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
        f.write("\n")
    return out_path


def read_json(path: Union[str, Path]) -> Any:
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def audit_feature_bank(
    features: np.ndarray,
    sample_ids: Sequence[int],
    labels: Sequence[int],
    splits: Sequence[int],
    expected_dim: int,
    expected_sample_ids: Optional[Sequence[int]] = None,
    track_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Five mandatory quality audits before writing a FEATURE_BANK_BIN."""
    feats = np.asarray(features, dtype=np.float32)
    ids = np.asarray(sample_ids, dtype=np.uint32).reshape(-1)
    checks: List[Dict[str, Any]] = []

    if expected_sample_ids is not None:
        exp = np.asarray(expected_sample_ids, dtype=np.uint32).reshape(-1)
        row_ok = bool(feats.shape[0] == exp.size and ids.size == exp.size and np.array_equal(ids, exp))
        row_detail = f"rows={feats.shape[0]} expected_rows={exp.size}"
    else:
        row_ok = bool(feats.shape[0] == ids.size)
        row_detail = f"rows={feats.shape[0]} sample_ids={ids.size}"
    checks.append({"name": "row_count_matches_manifest", "passed": row_ok, "detail": row_detail})

    unique_ok = bool(np.unique(ids).size == ids.size)
    checks.append(
        {"name": "sample_id_unique", "passed": unique_ok, "detail": f"unique={np.unique(ids).size} total={ids.size}"}
    )

    dim_ok = bool(feats.ndim == 2 and feats.shape[1] == expected_dim)
    checks.append(
        {"name": "dim_matches_nominal", "passed": dim_ok, "detail": f"dim={feats.shape[1] if feats.ndim == 2 else None} expected={expected_dim}"}
    )

    finite_ok = bool(np.isfinite(feats).all())
    checks.append(
        {"name": "no_nan_or_inf", "passed": finite_ok, "detail": f"nan={int(np.isnan(feats).sum())} inf={int(np.isinf(feats).sum())}"}
    )

    norms = np.sqrt(np.sum(feats.astype(np.float64) ** 2, axis=1))
    zero_ok = bool(np.all(norms > 1e-8))
    detail = f"min_norm={float(norms.min()) if norms.size else float('nan'):.6f} max_norm={float(norms.max()) if norms.size else float('nan'):.6f}"
    if track_id == 3:
        unit_ok = bool(np.all(norms >= 0.999) and np.all(norms <= 1.001))
        zero_ok = zero_ok and unit_ok
        detail += f" unit_range_ok={unit_ok}"
    checks.append({"name": "no_zero_norm_rows", "passed": zero_ok, "detail": detail})

    passed = all(c["passed"] for c in checks)
    return {"passed": passed, "checks": checks}
