"""Frozen constants and label mappings for the rose leaf disease system.

Every module in ``rose_detect`` and the C11 engine ``rose_engine`` share these
values.  Labels are always resolved by name (never by directory iteration order).
"""
from __future__ import annotations

from typing import Dict, List, Optional

NUM_CLASSES = 5

# id, standard English name, Chinese name, reference original-image count
CLASS_SPECS: List[Dict[str, object]] = [
    {"id": 0, "en": "Black Spot", "zh": "黑斑病", "reference_orig": 335},
    {"id": 1, "en": "Downy Mildew", "zh": "霜霉病", "reference_orig": 316},
    {"id": 2, "en": "Dry Leaf", "zh": "干叶", "reference_orig": 712},
    {"id": 3, "en": "Healthy Leaf", "zh": "健康叶", "reference_orig": 668},
    {"id": 4, "en": "Insect Hole", "zh": "虫孔", "reference_orig": 427},
]

EN_NAMES: List[str] = [str(s["en"]) for s in CLASS_SPECS]
ZH_NAMES: List[str] = [str(s["zh"]) for s in CLASS_SPECS]
REFERENCE_ORIG_COUNTS: List[int] = [int(s["reference_orig"]) for s in CLASS_SPECS]

# Case-insensitive aliases.  "Black Sport" is the spelling used by the dataset's
# Test/ directory for Black Spot; it must map to class 0.
LABEL_ALIASES: Dict[str, int] = {
    "black spot": 0,
    "black sport": 0,
    "downy mildew": 1,
    "dry leaf": 2,
    "healthy leaf": 3,
    "insect hole": 4,
}


def normalize_label(raw: Optional[str]) -> Optional[int]:
    """Map a raw directory/file label string to a class id (0..4) or None."""
    if raw is None:
        return None
    key = str(raw).strip().lower().replace("_", " ").replace("-", " ")
    key = " ".join(key.split())
    return LABEL_ALIASES.get(key)


def label_en(label_id: int) -> str:
    if 0 <= label_id < NUM_CLASSES:
        return EN_NAMES[label_id]
    return "UNKNOWN"


def label_zh(label_id: int) -> str:
    if 0 <= label_id < NUM_CLASSES:
        return ZH_NAMES[label_id]
    return "未知"


# Split codes (must match RoseSplit in c/include/rose_types.h)
SPLIT_TRAIN_ORIG = 0
SPLIT_VAL = 1
SPLIT_TEST = 2
SPLIT_TRAIN_AUG = 3
SPLIT_ONLINE = 255

SPLIT_NAMES: Dict[int, str] = {
    SPLIT_TRAIN_ORIG: "TRAIN_ORIG",
    SPLIT_VAL: "VAL",
    SPLIT_TEST: "TEST",
    SPLIT_TRAIN_AUG: "TRAIN_AUG",
    SPLIT_ONLINE: "ONLINE",
}
SPLIT_CODE_BY_NAME: Dict[str, int] = {
    "train_orig": SPLIT_TRAIN_ORIG,
    "train": SPLIT_TRAIN_ORIG,
    "val": SPLIT_VAL,
    "test": SPLIT_TEST,
    "train_aug": SPLIT_TRAIN_AUG,
    "online": SPLIT_ONLINE,
}


def split_name(code: int) -> str:
    return SPLIT_NAMES.get(int(code), f"UNKNOWN_{code}")


# Track ids (must match FEATURE_BANK_BIN header track_id)
TRACK_TRADITIONAL = 1
TRACK_DEEP_FROZEN = 2
TRACK_DEEP_TRAINED = 3
TRACK_NAMES: Dict[int, str] = {
    TRACK_TRADITIONAL: "traditional",
    TRACK_DEEP_FROZEN: "deep_frozen",
    TRACK_DEEP_TRAINED: "deep_trained",
}
TRACK_DIMS: Dict[int, int] = {
    TRACK_TRADITIONAL: 64,
    TRACK_DEEP_FROZEN: 768,
    TRACK_DEEP_TRAINED: 256,
}
TRACK_ID_BY_NAME: Dict[str, int] = {v: k for k, v in TRACK_NAMES.items()}

FEATURE_BANK_MAGIC = b"ROSEFEAT"
FEATURE_BANK_VERSION = 2
FEATURE_BANK_DTYPE_FLOAT32 = 1
QUERY_VEC_MAGIC = b"ROSEQRY1"
SCALER_MAGIC = b"ROSESCAL"
SCALER_VERSION = 2

CONVNEXT_DIM = 768
METRIC_DIM = 256
TRADITIONAL_DIM = 64
IMAGE_SIZE = 224

DEFAULT_SEED = 42
DEFAULT_RATIOS = (0.7, 0.1, 0.2)
DEFAULT_AUG_FACTOR = 5

MANIFEST_COLUMNS = [
    "sample_id",
    "display_id",
    "parent_orig_id",
    "rel_image_key",
    "label_id",
    "label_en",
    "label_zh",
    "split",
    "aug_tag",
    "sha256",
    "phash64",
    "homology_group_id",
]

EXCLUSION_COLUMNS = ["rel_image_key", "raw_label", "exclude_reason", "detail"]

PRED_COLUMNS = [
    "sample_id",
    "display_id",
    "split",
    "true_label",
    "true_label_zh",
    "pred_label",
    "pred_label_zh",
    "is_correct",
    "k_used",
    "beta_used",
    "retrieval_mode",
    "top1_neighbor_id",
    "top1_dist",
    "score_0",
    "score_1",
    "score_2",
    "score_3",
    "score_4",
    "votes_0",
    "votes_1",
    "votes_2",
    "votes_3",
    "votes_4",
    "tie_break_level",
    "dist_evals",
]

# Retrieval mode ids (must match RoseRetrievalMode in rose_types.h)
MODE_LINEAR_HEAP = 0
MODE_BALLTREE_HEAP = 1
MODE_LINEAR_FULLSORT = 2
MODE_NAMES = {
    MODE_LINEAR_HEAP: "linear",
    MODE_BALLTREE_HEAP: "balltree",
    MODE_LINEAR_FULLSORT: "fullsort",
}
MODE_ID_BY_NAME = {
    "linear": MODE_LINEAR_HEAP,
    "linear_heap": MODE_LINEAR_HEAP,
    "balltree": MODE_BALLTREE_HEAP,
    "balltree_heap": MODE_BALLTREE_HEAP,
    "fullsort": MODE_LINEAR_FULLSORT,
    "linear_fullsort": MODE_LINEAR_FULLSORT,
}
