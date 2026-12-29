"""Traditional 64-dimensional rose-leaf visual features (SPEC section 4.3).

Pure pixel computation: no path, filename, label or split is ever accepted or
inspected by the feature extractor.  ``extract_traditional_features`` takes a
``uint8`` RGB array of shape ``(H, W, 3)`` (normally ``224 x 224 x 3`` from
``rose_detect.preprocessing``) and returns a deterministic ``float32[64]``
vector laid out in the fixed order declared by ``FEATURE_GROUPS``:

=============  ====  ==========================================================
group          dims  contents
=============  ====  ==========================================================
hsv_hist       24    H 12 bins over [0, 360) + S 6 bins [0, 1] + V 6 bins [0, 1]
lab_pathology  14    CIE-Lab L*/a*/b* (mean, std, skewness) = 9;
                       ExG mean/std = 2; dark-spot / yellow-brown / purple-red
                       pixel ratios = 3
glcm            10    d=1 then d=3, each: contrast, dissimilarity,
                       homogeneity, energy, correlation (average of 4 directions)
lbp             10    rotation-invariant uniform LBP (P=8, R=1) 10-bin histogram
edge_hole        6    Sobel gradient mean/std/90th pct, strong-edge ratio,
                       Laplacian variance, high-contrast jump ratio
=============  ====  ==========================================================

Every component is finite; no ``NaN`` / ``Inf`` can be produced by any branch.
"""
from __future__ import annotations

import math
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Tuple, Union

import numpy as np

from . import features_io
from .constants import SPLIT_CODE_BY_NAME, TRACK_TRADITIONAL
from .constants import TRADITIONAL_DIM as _CONST_TRADITIONAL_DIM
from .preprocessing import preprocess_file

#: Fixed group order and dimensions (SPEC 4.3).  Sum must equal 64.
FEATURE_GROUPS: List[Tuple[str, int]] = [
    ("hsv_hist", 24),
    ("lab_pathology", 14),
    ("glcm", 10),
    ("lbp", 10),
    ("edge_hole", 6),
]

#: Total traditional feature dimension.
TRADITIONAL_DIM: int = 64

if sum(dim for _, dim in FEATURE_GROUPS) != TRADITIONAL_DIM:
    raise RuntimeError("FEATURE_GROUPS dimensions do not sum to TRADITIONAL_DIM")
if _CONST_TRADITIONAL_DIM != TRADITIONAL_DIM:
    raise RuntimeError("TRADITIONAL_DIM disagrees with constants.TRADITIONAL_DIM")

# Luma weights used by GLCM, LBP and the edge/hole group (BT.601 / JPEG Y).
_LUMA_R = 0.299
_LUMA_G = 0.587
_LUMA_B = 0.114

# HSV histogram layout.
_HUE_BINS = 12
_SAT_BINS = 6
_VAL_BINS = 6

# CIE-Lab D65 reference white and sRGB inverse-gamma / Lab transfer constants.
_D65_XN = 0.95047
_D65_YN = 1.0
_D65_ZN = 1.08883
_LAB_EPS = 216.0 / 24389.0  # (6/29)^3
_LAB_SLOPE = 1.0 / (3.0 * (6.0 / 29.0) ** 2)
_LAB_OFFSET = 4.0 / 29.0
_SKEW_EPS = 1e-12

# GLCM configuration.
_GLCM_LEVELS = 32
_GLCM_DISTANCES = (1, 3)
_GLCM_OFFSETS = ((0, 1), (1, 1), (1, 0), (-1, 1))
_GLCM_CORR_EPS = 1e-12

# LBP configuration: clockwise order starting at the top-left neighbour.
_LBP_OFFSETS = (
    (-1, -1),
    (-1, 0),
    (-1, 1),
    (0, 1),
    (1, 1),
    (1, 0),
    (1, -1),
    (0, -1),
)

# Sobel normalization constant (sum of positive kernel weights = 8).
_SOBEL_NORM = 8.0
# Laplacian absolute-response threshold for "high-contrast local jump".
_LAPLACIAN_JUMP_THRESHOLD = 0.15


def _validate_rgb(rgb_uint8: np.ndarray) -> np.ndarray:
    """Validate a uint8 RGB image array and return a contiguous view/copy."""
    if not isinstance(rgb_uint8, np.ndarray):
        raise ValueError(
            f"rgb_uint8 must be a numpy.ndarray, got {type(rgb_uint8).__name__}"
        )
    if rgb_uint8.dtype != np.uint8:
        raise ValueError(f"rgb_uint8 must have dtype uint8, got {rgb_uint8.dtype}")
    if rgb_uint8.ndim != 3 or rgb_uint8.shape[2] != 3:
        raise ValueError(f"rgb_uint8 must have shape (H, W, 3), got {rgb_uint8.shape}")
    if rgb_uint8.shape[0] < 4 or rgb_uint8.shape[1] < 4:
        raise ValueError(
            f"rgb_uint8 must be at least 4x4 pixels, got {rgb_uint8.shape[:2]}"
        )
    return np.ascontiguousarray(rgb_uint8)


def _rgb_to_hsv(rgb_f: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vectorized RGB (float64 in [0, 1]) -> H (degrees [0, 360]), S [0, 1], V [0, 1].

    Achromatic pixels (delta == 0) get H = 0 and S = 0.  Hue is never wrapped
    back to 0 at 360 degrees: if rounding ever produced 360.0 the histogram
    binning clips it into the last hue bin, as required by the spec.
    """
    r = rgb_f[..., 0]
    g = rgb_f[..., 1]
    b = rgb_f[..., 2]
    cmax = np.max(rgb_f, axis=2)
    cmin = np.min(rgb_f, axis=2)
    delta = cmax - cmin
    v = cmax
    s = np.zeros_like(v, dtype=np.float64)
    nz = v > 0.0
    s[nz] = delta[nz] / v[nz]
    h = np.zeros_like(v, dtype=np.float64)
    dpos = delta > 0.0
    rmask = dpos & (cmax == r)
    gmask = dpos & (cmax == g) & ~rmask
    bmask = dpos & (cmax == b) & ~rmask & ~gmask
    h[rmask] = 60.0 * np.mod((g[rmask] - b[rmask]) / delta[rmask], 6.0)
    h[gmask] = 60.0 * (((b[gmask] - r[gmask]) / delta[gmask]) + 2.0)
    h[bmask] = 60.0 * (((r[bmask] - g[bmask]) / delta[bmask]) + 4.0)
    h = np.clip(h, 0.0, 360.0)
    return h, s, v


def _histogram_normalized(
    values: np.ndarray, num_bins: int, low: float, high: float
) -> np.ndarray:
    """Normalized histogram over ``[low, high)``; ``high`` maps to last bin."""
    scaled = (values - low) / (high - low) * float(num_bins)
    idx = np.floor(scaled).astype(np.int64)
    idx = np.clip(idx, 0, num_bins - 1)
    counts = np.bincount(idx.ravel(), minlength=num_bins).astype(np.float64)
    total = float(counts.sum())
    if total <= 0.0:
        return np.zeros(num_bins, dtype=np.float64)
    return counts / total


def _srgb_to_linear(c: np.ndarray) -> np.ndarray:
    """Standard sRGB inverse gamma for float channels in [0, 1]."""
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _lab_f(t: np.ndarray) -> np.ndarray:
    """CIE-Lab cube-root transfer ``f(t)`` with linear toe at ``(6/29)^3``."""
    return np.where(t > _LAB_EPS, np.cbrt(t), t * _LAB_SLOPE + _LAB_OFFSET)


def _moments(x: np.ndarray) -> Tuple[float, float, float]:
    """Population mean, std (ddof=0) and skewness (m3 / sigma^3).

    When ``sigma < 1e-12`` the skewness is defined as ``0.0`` so constant
    channels never yield ``NaN``.
    """
    xf = np.asarray(x, dtype=np.float64)
    mean = float(np.mean(xf))
    diff = xf - mean
    var = float(np.mean(diff * diff))
    std = math.sqrt(max(var, 0.0))
    if std < _SKEW_EPS:
        skew = 0.0
    else:
        skew = float(np.mean(diff * diff * diff) / (std ** 3))
    return mean, std, skew


def _lab_pathology_features(
    rgb_u8: np.ndarray,
    rgb_f: np.ndarray,
    h: np.ndarray,
    s: np.ndarray,
    v: np.ndarray,
) -> np.ndarray:
    """14-dim CIE-Lab colour moments and pathology indices.

    sRGB inverse gamma (threshold 0.04045) -> XYZ (D65, Xn=0.95047,
    Yn=1.0, Zn=1.08883) -> L* clipped to [0, 100], a*/b* clipped to
    [-128, 127].  For each of L*, a*, b* the population mean, population
    standard deviation (ddof=0) and population skewness (third central moment
    / sigma^3, defined as 0 when sigma < 1e-12) are emitted.  Layout:
    ``[L_mean, L_std, L_skew, a_mean, a_std, a_skew, b_mean, b_std, b_skew,
    ExG_mean, ExG_std, dark_ratio, yellow_brown_ratio, purple_ratio]`` where

    * ``ExG = (2G - R - B) / 255``;
    * ``dark_ratio``       = fraction of pixels with ``V < 0.25``;
    * ``yellow_brown_ratio`` = fraction with ``H in [15, 65] deg and S > 0.20``;
    * ``purple_ratio``     = fraction with ``a* > 7.0``.
    """
    lin = _srgb_to_linear(rgb_f)
    r_lin = lin[..., 0]
    g_lin = lin[..., 1]
    b_lin = lin[..., 2]
    x = 0.4124564 * r_lin + 0.3575761 * g_lin + 0.1804375 * b_lin
    y = 0.2126729 * r_lin + 0.7151522 * g_lin + 0.0721750 * b_lin
    z = 0.0193339 * r_lin + 0.1191920 * g_lin + 0.9503041 * b_lin

    fx = _lab_f(x / _D65_XN)
    fy = _lab_f(y / _D65_YN)
    fz = _lab_f(z / _D65_ZN)
    l_star = 116.0 * fy - 16.0
    a_star = 500.0 * (fx - fy)
    b_star = 200.0 * (fy - fz)
    # Honour the declared ranges against floating-point coefficient rounding
    # (the D65 row sums to 1.0000001 so pure white evaluates to 100.000008).
    l_star = np.clip(l_star, 0.0, 100.0)
    a_star = np.clip(a_star, -128.0, 127.0)
    b_star = np.clip(b_star, -128.0, 127.0)

    out: List[float] = []
    for channel in (l_star, a_star, b_star):
        mean, std, skew = _moments(channel)
        out.extend((mean, std, skew))

    r255 = rgb_u8[..., 0].astype(np.float64)
    g255 = rgb_u8[..., 1].astype(np.float64)
    b255 = rgb_u8[..., 2].astype(np.float64)
    exg = (2.0 * g255 - r255 - b255) / 255.0
    exg_mean = float(np.mean(exg))
    exg_std = float(np.std(exg))

    dark_ratio = float(np.mean(v < 0.25))
    yellow_brown_ratio = float(
        np.mean((h >= 15.0) & (h <= 65.0) & (s > 0.20))
    )
    purple_ratio = float(np.mean(a_star > 7.0))
    out.extend((exg_mean, exg_std, dark_ratio, yellow_brown_ratio, purple_ratio))
    return np.asarray(out, dtype=np.float64)


def _gray_from_rgb_u8(rgb_u8: np.ndarray) -> np.ndarray:
    """BT.601 luma ``0.299 R + 0.587 G + 0.114 B`` in float64 [0, 255]."""
    return (
        _LUMA_R * rgb_u8[..., 0].astype(np.float64)
        + _LUMA_G * rgb_u8[..., 1].astype(np.float64)
        + _LUMA_B * rgb_u8[..., 2].astype(np.float64)
    )


def _glcm_metrics(p: np.ndarray) -> Tuple[float, float, float, float, float]:
    """Five Haralick metrics of one normalized joint probability matrix ``p``.

    * ``contrast``      = sum_ij (i-j)^2 P(i,j)
    * ``dissimilarity`` = sum_ij |i-j| P(i,j)
    * ``homogeneity``   = sum_ij P(i,j) / (1 + (i-j)^2)
    * ``energy``        = sqrt(sum_ij P(i,j)^2)   (square root of ASM)
    * ``correlation``   = cov(i,j) / (sigma_i * sigma_j); defined as ``0.0``
      when ``sigma_i * sigma_j < 1e-12`` (constant images never produce NaN).
    """
    idx = np.arange(p.shape[0], dtype=np.float64)
    row_marg = p.sum(axis=1)
    col_marg = p.sum(axis=0)
    mu_i = float(np.dot(idx, row_marg))
    mu_j = float(np.dot(idx, col_marg))
    var_i = float(np.dot((idx - mu_i) ** 2, row_marg))
    var_j = float(np.dot((idx - mu_j) ** 2, col_marg))
    sigma_i = math.sqrt(max(var_i, 0.0))
    sigma_j = math.sqrt(max(var_j, 0.0))
    diff = idx[:, None] - idx[None, :]
    diff2 = diff * diff
    contrast = float(np.sum(diff2 * p))
    dissimilarity = float(np.sum(np.abs(diff) * p))
    homogeneity = float(np.sum(p / (1.0 + diff2)))
    energy = math.sqrt(float(np.sum(p * p)))
    if sigma_i * sigma_j < _GLCM_CORR_EPS:
        correlation = 0.0
    else:
        cov = float(
            np.sum(((idx[:, None] - mu_i) * (idx[None, :] - mu_j)) * p)
        )
        correlation = cov / (sigma_i * sigma_j)
    return contrast, dissimilarity, homogeneity, energy, correlation


def _glcm_features(gray: np.ndarray) -> np.ndarray:
    """10-dim multi-scale rotation-invariant GLCM features.

    Gray is quantized to 32 levels with
    ``q = clip((gray.astype(int32) * 32) // 256, 0, 31)``.
    For each distance ``d in (1, 3)`` the four offsets
    ``(0,1), (1,1), (1,0), (-1,1)`` scaled by ``d`` are evaluated, each GLCM
    is normalized to sum 1, the five metrics are computed per direction and
    averaged over the four directions.  Output order is d=1's five metrics
    followed by d=3's five metrics.
    """
    q = np.clip(
        (gray.astype(np.int32) * _GLCM_LEVELS) // 256,
        0,
        _GLCM_LEVELS - 1,
    ).astype(np.int64)
    h, w = q.shape
    out: List[float] = []
    for d in _GLCM_DISTANCES:
        acc = np.zeros(5, dtype=np.float64)
        for dr0, dc0 in _GLCM_OFFSETS:
            dr = dr0 * d
            dc = dc0 * d
            r0 = max(0, -dr)
            r1 = h - max(0, dr)
            c0 = max(0, -dc)
            c1 = w - max(0, dc)
            a = q[r0:r1, c0:c1]
            b = q[r0 + dr : r1 + dr, c0 + dc : c1 + dc]
            codes = a * _GLCM_LEVELS + b
            counts = np.bincount(
                codes.ravel(), minlength=_GLCM_LEVELS * _GLCM_LEVELS
            )
            total = float(counts.sum())
            if total <= 0.0:
                # Only possible for images smaller than 4x4, which are rejected.
                raise RuntimeError("empty GLCM pair set")
            p = counts.astype(np.float64).reshape(_GLCM_LEVELS, _GLCM_LEVELS)
            p /= total
            acc += np.asarray(_glcm_metrics(p), dtype=np.float64)
        acc /= float(len(_GLCM_OFFSETS))
        out.extend(acc.tolist())
    return np.asarray(out, dtype=np.float64)


def _lbp_uniform_histogram(gray: np.ndarray) -> np.ndarray:
    """10-bin rotation-invariant uniform LBP histogram (P=8, R=1).

    Only interior pixels ``1..H-2, 1..W-2`` are used.  The eight neighbours
    are visited clockwise starting at the top-left one (see ``_LBP_OFFSETS``)
    and each neighbour is coded ``1`` when ``neighbour >= center`` else ``0``.
    A pattern is uniform when the number of circular 0/1 transitions is
    ``<= 2``; uniform patterns enter bins ``0..8`` equal to their number of
    ones, and non-uniform patterns enter bin ``9``.  The histogram is
    normalized to sum to 1.
    """
    h, w = gray.shape
    center = gray[1:-1, 1:-1]
    bits = np.empty((8, h - 2, w - 2), dtype=np.uint8)
    for k, (dr, dc) in enumerate(_LBP_OFFSETS):
        bits[k] = (
            gray[1 + dr : h - 1 + dr, 1 + dc : w - 1 + dc] >= center
        ).astype(np.uint8)
    ones = bits.sum(axis=0, dtype=np.int32)
    transitions = np.zeros_like(ones)
    for k in range(8):
        transitions += (bits[k] != bits[(k + 1) % 8]).astype(np.int32)
    codes = np.where(transitions <= 2, ones, 9).astype(np.int64)
    counts = np.bincount(codes.ravel(), minlength=10).astype(np.float64)
    return counts / float(counts.sum())


def _edge_hole_features(gray: np.ndarray) -> np.ndarray:
    """6-dim Sobel / Laplacian edge and insect-hole morphology features.

    ``gray`` is normalized to ``[0, 1]`` as ``g = gray / 255.0``.  Sobel
    kernels (3x3) are::

        Gx = [[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]]
        Gy = [[-1, -2, -1], [0, 0, 0], [1, 2, 1]]

    applied with edge-replicated padding and normalized by ``8.0`` (the sum
    of the positive kernel weights), i.e.
    ``magnitude = sqrt(Gx^2 + Gy^2) / 8.0``.  The Laplacian kernel is the
    (4-neighbour) ``4*center - up - down - left - right`` response on the
    same padded ``[0, 1]`` gray image (unnormalized).  Output order:
    ``[mag_mean, mag_std, mag_p90, strong_edge_ratio, laplacian_var,
    high_contrast_jump_ratio]`` where ``strong_edge_ratio`` is the fraction
    of pixels with ``magnitude > mag_mean + mag_std`` and
    ``high_contrast_jump_ratio`` is the fraction with ``|Laplacian| > 0.15``.
    """
    g = gray / 255.0
    p = np.pad(g, 1, mode="edge")
    gx = (
        (p[:-2, 2:] - p[:-2, :-2])
        + 2.0 * (p[1:-1, 2:] - p[1:-1, :-2])
        + (p[2:, 2:] - p[2:, :-2])
    )
    gy = (
        (p[2:, :-2] - p[:-2, :-2])
        + 2.0 * (p[2:, 1:-1] - p[:-2, 1:-1])
        + (p[2:, 2:] - p[:-2, 2:])
    )
    mag = np.sqrt(gx * gx + gy * gy) / _SOBEL_NORM
    mag_mean = float(np.mean(mag))
    mag_std = float(np.std(mag))
    mag_p90 = float(np.percentile(mag, 90))
    strong_edge_ratio = float(np.mean(mag > (mag_mean + mag_std)))
    lap = (
        4.0 * p[1:-1, 1:-1]
        - p[:-2, 1:-1]
        - p[2:, 1:-1]
        - p[1:-1, :-2]
        - p[1:-1, 2:]
    )
    laplacian_var = float(np.var(lap))
    high_contrast_jump_ratio = float(
        np.mean(np.abs(lap) > _LAPLACIAN_JUMP_THRESHOLD)
    )
    return np.asarray(
        [
            mag_mean,
            mag_std,
            mag_p90,
            strong_edge_ratio,
            laplacian_var,
            high_contrast_jump_ratio,
        ],
        dtype=np.float64,
    )


def extract_traditional_features(rgb_uint8: np.ndarray) -> np.ndarray:
    """Extract the deterministic 64-dim traditional feature vector.

    Parameters
    ----------
    rgb_uint8:
        ``numpy.ndarray`` of dtype ``uint8`` and shape ``(H, W, 3)``, RGB
        order (normally ``(224, 224, 3)`` from the unified preprocessing).
        Must be at least 4x4 pixels so all GLCM offsets are defined.
        Paths, filenames and labels are never accepted.

    Returns
    -------
    numpy.ndarray
        ``float32`` array of shape ``(64,)`` with groups in the order of
        ``FEATURE_GROUPS``: hsv_hist[24], lab_pathology[14], glcm[10],
        lbp[10], edge_hole[6].  All entries are finite.

    Raises
    ------
    ValueError
        If the input is not a uint8 ``(H, W, 3)`` array with ``H, W >= 4``.
    """
    rgb = _validate_rgb(rgb_uint8)
    rgb_f = rgb.astype(np.float64) / 255.0

    # A. HSV colour histogram (24 dims).
    h, s, v = _rgb_to_hsv(rgb_f)
    hsv_hist = np.concatenate(
        [
            _histogram_normalized(h, _HUE_BINS, 0.0, 360.0),
            _histogram_normalized(s, _SAT_BINS, 0.0, 1.0),
            _histogram_normalized(v, _VAL_BINS, 0.0, 1.0),
        ]
    )

    # B. CIE-Lab colour moments and pathology indices (14 dims).
    lab_pathology = _lab_pathology_features(rgb, rgb_f, h, s, v)

    # Shared float64 BT.601 gray in [0, 255] for groups C, D and E.
    gray = _gray_from_rgb_u8(rgb)

    # C. Multi-scale rotation-invariant GLCM texture (10 dims).
    glcm = _glcm_features(gray)

    # D. Rotation-invariant uniform LBP (10 dims).
    lbp = _lbp_uniform_histogram(gray)

    # E. Edge and insect-hole gradient morphology (6 dims).
    edge_hole = _edge_hole_features(gray)

    feat = np.concatenate(
        [hsv_hist, lab_pathology, glcm, lbp, edge_hole]
    ).astype(np.float32)
    if feat.shape != (TRADITIONAL_DIM,):
        raise RuntimeError(f"internal error: feature shape {feat.shape}")
    if not np.all(np.isfinite(feat)):
        raise RuntimeError("internal error: non-finite traditional feature value")
    return feat


def _parse_int_field(row: Dict[str, Any], key: str) -> int:
    if key not in row:
        raise ValueError(f"manifest row missing required column {key!r}")
    val = row[key]
    if isinstance(val, (bool, np.bool_)):
        raise ValueError(f"manifest field {key!r} must be an integer, got {val!r}")
    if isinstance(val, (int, np.integer)):
        return int(val)
    if isinstance(val, (float, np.floating)):
        if not math.isfinite(float(val)) or not float(val).is_integer():
            raise ValueError(f"manifest field {key!r} must be an integer, got {val!r}")
        return int(val)
    text = str(val).strip()
    try:
        return int(text)
    except ValueError as exc:
        raise ValueError(
            f"manifest field {key!r} must be an integer, got {val!r}"
        ) from exc


def _parse_split_field(row: Dict[str, Any]) -> int:
    if "split" not in row:
        raise ValueError("manifest row missing required column 'split'")
    val = row["split"]
    if isinstance(val, str):
        text = val.strip()
        key = text.lower()
        if key in SPLIT_CODE_BY_NAME:
            return int(SPLIT_CODE_BY_NAME[key])
        try:
            return int(text)
        except ValueError as exc:
            raise ValueError(
                f"unrecognized manifest split value: {val!r}"
            ) from exc
    return _parse_int_field(row, "split")


def extract_traditional_bank(
    dataset_root: Union[str, Path],
    manifest_path: Union[str, Path],
    out_dir: Union[str, Path],
    batch_size: int = 64,
) -> Dict[str, Any]:
    """Extract the 64-dim traditional feature bank for every manifest row.

    Reads all rows (TRAIN_ORIG / VAL / TEST / TRAIN_AUG) in manifest order via
    ``rose_detect.data_governance.read_manifest`` and obtains each non-path
    dependent ``224x224x3`` uint8 RGB image via
    ``rose_detect.data_governance.load_manifest_image(dataset_root, row)``.

    Writes:
      * ``out_dir/feature_audit_traditional.json`` -- result of
        ``features_io.audit_feature_bank(..., expected_dim=64,
        expected_sample_ids=..., track_id=1)``;
      * ``out_dir/features_traditional64.bin`` -- ``FEATURE_BANK_BIN``
        written through ``features_io.write_feature_bank(..., track_id=1)``.

    Raises ``RuntimeError`` if the quality audit does not pass (after writing
    the audit JSON, before writing the bank).

    Returns
    -------
    dict
        ``{"out_bank": str, "audit_json": str, "audit": dict,
        "num_samples": int, "feat_dim": 64, "elapsed_sec": float}``.
    """
    if isinstance(batch_size, (bool, np.bool_)) or not isinstance(
        batch_size, (int, np.integer)
    ):
        raise ValueError(f"batch_size must be a positive integer, got {batch_size!r}")
    batch_size = int(batch_size)
    if batch_size < 1:
        raise ValueError(f"batch_size must be >= 1, got {batch_size}")

    # Lazy import so pure feature extraction works independently of the
    # data-governance module while still using its frozen interface.
    from . import data_governance

    manifest_p = Path(manifest_path)
    if not manifest_p.exists():
        raise FileNotFoundError(f"manifest not found: {manifest_p}")
    out_dir_p = Path(out_dir)
    out_dir_p.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    rows = list(data_governance.read_manifest(manifest_p))
    if len(rows) == 0:
        raise ValueError(f"manifest contains no rows: {manifest_p}")

    sample_ids: List[int] = []
    labels: List[int] = []
    splits: List[int] = []
    feature_batches: List[np.ndarray] = []

    # Decode each unique source image once (TRAIN_AUG rows reuse their parent's
    # image and only differ by the deterministic in-memory augmentation).
    unique_keys: List[str] = []
    seen_keys = set()
    for row in rows:
        key = str(row["rel_image_key"]).strip().replace("\\", "/")
        if key not in seen_keys:
            seen_keys.add(key)
            unique_keys.append(key)
    workers = max(1, min(8, os.cpu_count() or 1))

    def _load_base(key: str) -> np.ndarray:
        return np.ascontiguousarray(preprocess_file(Path(dataset_root) / key, size=224), dtype=np.uint8)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        base_list = list(pool.map(_load_base, unique_keys))
    base_cache = dict(zip(unique_keys, base_list))

    def _row_image(row: Dict[str, Any]) -> np.ndarray:
        key = str(row["rel_image_key"]).strip().replace("\\", "/")
        arr = base_cache[key]
        tag_raw = row.get("aug_tag", 0)
        tag_text = "" if tag_raw is None else str(tag_raw).strip()
        tag = int(tag_text) if tag_text else 0
        if tag > 0:
            arr = data_governance.apply_augmentation(arr, tag)
        return np.ascontiguousarray(arr, dtype=np.uint8)

    def _row_feature(row: Dict[str, Any]) -> np.ndarray:
        return extract_traditional_features(_row_image(row))

    with ThreadPoolExecutor(max_workers=workers) as pool:
        all_feats = list(pool.map(_row_feature, rows))

    for row in rows:
        sample_ids.append(_parse_int_field(row, "sample_id"))
        labels.append(_parse_int_field(row, "label_id"))
        splits.append(_parse_split_field(row))

    for start in range(0, len(rows), batch_size):
        batch_feats = all_feats[start : start + batch_size]
        feature_batches.append(np.stack(batch_feats, axis=0).astype(np.float32, copy=False))

    features = (
        feature_batches[0]
        if len(feature_batches) == 1
        else np.concatenate(feature_batches, axis=0).astype(np.float32, copy=False)
    )

    audit = features_io.audit_feature_bank(
        features,
        sample_ids,
        labels,
        splits,
        expected_dim=TRADITIONAL_DIM,
        expected_sample_ids=sample_ids,
        track_id=TRACK_TRADITIONAL,
    )
    audit_json_path = out_dir_p / "feature_audit_traditional.json"
    features_io.write_json(audit_json_path, audit)
    if not bool(audit.get("passed", False)):
        failed = [c for c in audit.get("checks", []) if not c.get("passed", False)]
        raise RuntimeError(f"traditional feature bank audit failed: {failed}")

    out_bank_path = out_dir_p / "features_traditional64.bin"
    features_io.write_feature_bank(
        out_bank_path,
        sample_ids,
        features,
        labels,
        splits,
        track_id=TRACK_TRADITIONAL,
    )
    elapsed_sec = float(time.perf_counter() - t0)
    return {
        "out_bank": str(out_bank_path),
        "audit_json": str(audit_json_path),
        "audit": audit,
        "num_samples": int(features.shape[0]),
        "feat_dim": int(features.shape[1]),
        "elapsed_sec": elapsed_sec,
    }


__all__ = [
    "FEATURE_GROUPS",
    "TRADITIONAL_DIM",
    "extract_traditional_features",
    "extract_traditional_bank",
]
