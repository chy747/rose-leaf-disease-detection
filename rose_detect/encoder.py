"""ConvNeXt-Tiny supervised metric encoder (SPEC 4.1, 4.2, 7.2, 9).

This module owns the *deep* visual feature track of the rose-leaf disease
system:

* :class:`MetricEncoder` -- ``ConvNeXt-Tiny`` backbone (``features`` +
  ``avgpool`` + top ``LayerNorm2d``) followed by the projection neck
  ``Linear(768, 512) -> LayerNorm(512) -> GELU -> Dropout(0.2) -> Linear(512, 256)``
  and an L2 normalisation (eps = 1e-12).  The class has **no** classification
  head: no submodule is named ``classifier`` and no 1000-class or 5-class
  linear layer exists anywhere in the module or its ``state_dict``.
* :class:`FrozenConvNeXtBackbone` -- the frozen, classifier-free 768-d
  ablation baseline (``deep-frozen``).
* :class:`ArcFaceHead` -- *temporary* training-only angular-margin head with
  inverse-sqrt class balancing.  It is never saved to disk.
* :class:`SupConLoss` -- supervised contrastive loss (temperature 0.10).
* :func:`train_encoder` -- two-stage ``full`` fine-tuning (Stage A neck
  warm-up, Stage B partial unfreeze of ``features[4:]`` + ``top_norm`` with
  layered LR, cosine schedule, grad clipping and VAL cosine-NN early stopping)
  or the CPU-friendly ``neck-only`` fallback using cached 768-d backbone
  features.  On export the temporary ArcFace head is permanently stripped and
  the checkpoint / metadata / head-strip audit / training log are written.
* :func:`load_encoder`, :func:`encode_pil_image`, :func:`encode_uint8_array` --
  path-less inference API returning 256-d unit embeddings.
* :func:`extract_deep_features` -- offline ``FEATURE_BANK_BIN`` extraction for
  the ``deep-trained`` (256-d, track_id 3) and ``deep-frozen`` (768-d,
  track_id 2) tracks, including the five mandatory ``features_io`` audits.

Allowed imports from sibling modules (frozen contracts):
``rose_detect.data_governance.read_manifest`` / ``load_manifest_image``,
``rose_detect.preprocessing.preprocess_rgb``, ``rose_detect.features_io`` and
``rose_detect.constants``.
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import math
import os
import random
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple, Union

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from PIL import Image
from torchvision.models import ConvNeXt_Tiny_Weights, convnext_tiny

from .constants import (
    IMAGE_SIZE,
    NUM_CLASSES,
    SPLIT_CODE_BY_NAME,
    SPLIT_NAMES,
    SPLIT_TEST,
    SPLIT_TRAIN_AUG,
    SPLIT_TRAIN_ORIG,
    SPLIT_VAL,
    TRACK_DEEP_FROZEN,
    TRACK_DEEP_TRAINED,
)
from .features_io import (
    FeatureBankError,
    audit_feature_bank,
    sha256_file,
    write_feature_bank,
    write_json,
)
from .preprocessing import preprocess_file, preprocess_rgb

# ---------------------------------------------------------------------------
# Frozen constants (API contract)
# ---------------------------------------------------------------------------
BACKBONE_DIM = 768
EMBED_DIM = 256

IMAGENET_MEAN: Tuple[float, float, float] = (0.485, 0.456, 0.406)
IMAGENET_STD: Tuple[float, float, float] = (0.229, 0.224, 0.225)

FORBIDDEN_HEAD_TOKENS: Tuple[str, ...] = (
    "classifier",
    "arcface",
    "fc",
    "logits",
    "logit",
    "class_head",
    "classification_head",
)

#: Constants used by the exported artifacts
ENCODER_FORMAT = "ROSE_METRIC_ENCODER_V1"
ENCODER_VERSION = "1.0.0"
ENCODER_ARCH = "convnext_tiny"
CHECKPOINT_FILENAME = "metric_encoder_convnext_tiny.pt"
METADATA_FILENAME = "metric_encoder_metadata.json"
HEAD_STRIP_AUDIT_FILENAME = "head_strip_audit.json"
TRAIN_LOG_FILENAME = "train_log.json"

#: Hyper-parameters frozen by SPEC 4.2
ARCFACE_SCALE = 30.0
ARCFACE_MARGIN = 0.30
SUPCON_TEMPERATURE = 0.10
SUPCON_WEIGHT = 0.3
L2_EPS = 1e-12

#: Any tensor with one of these shapes would indicate a residual classifier head
#: (5-class ArcFace / 1000-class ImageNet head).
FORBIDDEN_TENSOR_SHAPES: Tuple[Tuple[int, ...], ...] = (
    (NUM_CLASSES, EMBED_DIM),
    (EMBED_DIM, NUM_CLASSES),
    (1000, BACKBONE_DIM),
    (BACKBONE_DIM, 1000),
)

#: Online training augmentation bounds (TRAIN only, SPEC 3.3 / 4.2)
AUG_HFLIP_P = 0.5
AUG_VFLIP_P = 0.5
AUG_ROTATION_DEG = 25.0
AUG_SCALE_MIN = 0.90
AUG_SCALE_MAX = 1.05
AUG_TRANSLATE_MAX = 0.03  # normalised [-1, 1] units (~3.4 px at 224)
AUG_BRIGHTNESS_DELTA = 0.12
AUG_CONTRAST_DELTA = 0.12
AUG_HUE_JITTER_MAX = 0.02  # HSV hue units (<= 0.02)

TRAIN_MODES = ("full", "neck-only")

_MEAN_STD_CACHE: Dict[Tuple[str, torch.dtype], Tuple[torch.Tensor, torch.Tensor]] = {}


# ---------------------------------------------------------------------------
# Pretrained ConvNeXt-Tiny loading (offline cache only, never downloads)
# ---------------------------------------------------------------------------
def _pretrained_weight_filename() -> str:
    return os.path.basename(ConvNeXt_Tiny_Weights.IMAGENET1K_V1.url)


def _candidate_pretrained_paths(filename: str) -> List[Path]:
    candidates: List[Path] = [Path(torch.hub.get_dir()) / "checkpoints" / filename]
    env_torch_home = os.environ.get("TORCH_HOME")
    if env_torch_home:
        candidates.append(Path(env_torch_home) / "hub" / "checkpoints" / filename)
    candidates.append(Path.home() / ".cache" / "torch" / "hub" / "checkpoints" / filename)
    seen = set()
    unique: List[Path] = []
    for cand in candidates:
        try:
            key = str(cand.resolve()).lower()
        except OSError:
            key = str(cand).lower()
        if key not in seen:
            seen.add(key)
            unique.append(cand)
    return unique


def _load_pretrained_convnext() -> nn.Module:
    """Load ``ConvNeXt-Tiny`` IMAGENET1K_V1 from the local torch hub cache.

    The system must work fully offline, so this helper *never* triggers a
    download: if the cached ``convnext_tiny-983f1562.pth`` cannot be found it
    raises :class:`FileNotFoundError` with the exact paths checked.
    """
    weights = ConvNeXt_Tiny_Weights.IMAGENET1K_V1
    filename = _pretrained_weight_filename()
    candidates = _candidate_pretrained_paths(filename)
    primary = candidates[0]
    if primary.is_file():
        # torchvision resolves the same cache path and reads the local file.
        return convnext_tiny(weights=weights)
    for cand in candidates[1:]:
        if cand.is_file():
            raw = torch.load(cand, map_location="cpu", weights_only=True)
            model = convnext_tiny(weights=None)
            model.load_state_dict(raw, strict=True)
            return model
    checked = "; ".join(str(c) for c in candidates)
    raise FileNotFoundError(
        "ConvNeXt-Tiny pretrained weights were not found in the local cache and "
        "offline mode refuses to download them. Expected "
        f"{filename} in one of: {checked}"
    )


def _new_convnext() -> nn.Module:
    return _load_pretrained_convnext()


# ---------------------------------------------------------------------------
# Small numerical helpers
# ---------------------------------------------------------------------------
def l2_normalize(x: torch.Tensor, eps: float = L2_EPS, dim: int = 1) -> torch.Tensor:
    """Row-wise L2 normalisation with zero-vector protection (no NaN)."""
    norm = torch.linalg.vector_norm(x, ord=2, dim=dim, keepdim=True)
    return x / norm.clamp_min(eps)


def _configure_inference_precision() -> None:
    """Disable TF32 for bit-stable fp32 inference (single vs batch diff < 1e-5)."""
    try:
        if torch.cuda.is_available():
            torch.backends.cudnn.allow_tf32 = False
            torch.backends.cuda.matmul.allow_tf32 = False
        torch.set_float32_matmul_precision("highest")
    except Exception:
        pass


def _imagenet_mean_std(device: torch.device, dtype: torch.dtype) -> Tuple[torch.Tensor, torch.Tensor]:
    key = (str(device), dtype)
    cached = _MEAN_STD_CACHE.get(key)
    if cached is None:
        mean = torch.tensor(IMAGENET_MEAN, dtype=dtype, device=device).view(1, 3, 1, 1)
        std = torch.tensor(IMAGENET_STD, dtype=dtype, device=device).view(1, 3, 1, 1)
        cached = (mean, std)
        _MEAN_STD_CACHE[key] = cached
    return cached


def _normalize_imagenet(x01: torch.Tensor) -> torch.Tensor:
    mean, std = _imagenet_mean_std(x01.device, x01.dtype)
    return (x01 - mean) / std


def _uint8_to_float01(batch_u8: torch.Tensor, device: torch.device) -> torch.Tensor:
    """``(B, 3, H, W)`` uint8 tensor -> ``(B, 3, H, W)`` float32 in [0, 1]."""
    t = batch_u8.to(device=device, dtype=torch.float32)
    return t.mul_(1.0 / 255.0)


def _uint8_numpy_batch_to_normalized(batch_np: np.ndarray, device: torch.device) -> torch.Tensor:
    """``(B, H, W, 3)`` uint8 numpy -> normalised ``(B, 3, H, W)`` float32 tensor."""
    arr = np.ascontiguousarray(batch_np)
    if not arr.flags.writeable:
        # torch.from_numpy warns on read-only buffers (e.g. np.asarray(PIL image)).
        arr = arr.copy()
    if arr.ndim != 4 or arr.shape[-1] != 3:
        raise ValueError(f"expected (B, H, W, 3) uint8 array, got shape {arr.shape}")
    t = torch.from_numpy(arr).to(device=device, dtype=torch.float32)
    t = t.permute(0, 3, 1, 2).contiguous().mul_(1.0 / 255.0)
    return _normalize_imagenet(t)


def _coerce_rgb_uint8(rgb_uint8: np.ndarray) -> np.ndarray:
    """Validate a single RGB image array and make it ``(224, 224, 3)`` uint8."""
    arr = np.asarray(rgb_uint8)
    if arr.ndim != 3 or arr.shape[2] != 3:
        raise ValueError(f"rgb_uint8 must have shape (H, W, 3), got {arr.shape}")
    if arr.dtype != np.uint8:
        if np.issubdtype(arr.dtype, np.floating):
            if not bool(np.isfinite(arr).all()):
                raise ValueError("rgb_uint8 contains NaN/Inf")
            arr = np.clip(arr, 0.0, 255.0).round().astype(np.uint8)
        else:
            arr = np.clip(arr, 0, 255).astype(np.uint8)
    if arr.shape[0] != IMAGE_SIZE or arr.shape[1] != IMAGE_SIZE:
        # Same whole-leaf bilinear resize as preprocessing.resize_whole_leaf.
        arr = np.asarray(
            Image.fromarray(arr).resize((IMAGE_SIZE, IMAGE_SIZE), Image.Resampling.BILINEAR),
            dtype=np.uint8,
        )
    return np.array(arr, dtype=np.uint8, order="C", copy=True)


# ---------------------------------------------------------------------------
# Temporary training-only losses
# ---------------------------------------------------------------------------
def compute_class_weights(class_counts: Sequence[int]) -> torch.Tensor:
    """Inverse-sqrt class frequency weights ``alpha_c ∝ N_c^{-0.5}``.

    The weights are normalised so that the mean over *present* classes is 1.0;
    classes with zero training samples receive weight 0.0.
    """
    counts = torch.as_tensor(list(class_counts), dtype=torch.float64).reshape(-1)
    if counts.numel() != NUM_CLASSES:
        raise ValueError(f"class_counts must have {NUM_CLASSES} entries, got {counts.numel()}")
    if bool((counts < 0).any()):
        raise ValueError("class_counts must be non-negative")
    weights = torch.zeros(NUM_CLASSES, dtype=torch.float64)
    present = counts > 0
    if bool(present.any()):
        raw = counts[present].pow(-0.5)
        weights[present] = raw / raw.mean()
    else:
        weights.fill_(1.0)
    return weights.to(torch.float32)


class ArcFaceHead(nn.Module):
    """Training-only additive angular margin head (never exported)."""

    def __init__(
        self,
        in_features: int = EMBED_DIM,
        num_classes: int = NUM_CLASSES,
        s: float = ARCFACE_SCALE,
        m: float = ARCFACE_MARGIN,
    ) -> None:
        super().__init__()
        if in_features <= 0 or num_classes <= 0:
            raise ValueError("in_features and num_classes must be positive")
        self.in_features = int(in_features)
        self.num_classes = int(num_classes)
        self.s = float(s)
        self.m = float(m)
        self.eps = 1e-7
        self.W = nn.Parameter(torch.empty(self.num_classes, self.in_features))
        nn.init.xavier_uniform_(self.W)

    def weight_norm(self) -> torch.Tensor:
        return F.normalize(self.W, p=2, dim=1, eps=L2_EPS)

    def cosine_matrix(self, embeddings: torch.Tensor) -> torch.Tensor:
        emb = F.normalize(embeddings, p=2, dim=1, eps=L2_EPS)
        return emb @ self.weight_norm().t()

    def forward(
        self,
        embeddings: torch.Tensor,
        labels: torch.Tensor,
        class_weights: Optional[torch.Tensor] = None,
    ) -> torch.Tensor:
        if embeddings.ndim != 2 or embeddings.shape[1] != self.in_features:
            raise ValueError(
                f"embeddings must have shape (B, {self.in_features}), got {tuple(embeddings.shape)}"
            )
        labels_long = labels.to(device=embeddings.device, dtype=torch.long).view(-1)
        if labels_long.numel() != embeddings.shape[0]:
            raise ValueError("labels length must match embeddings batch size")
        if bool((labels_long < 0).any()) or bool((labels_long >= self.num_classes).any()):
            raise ValueError("labels out of range for ArcFaceHead")
        cos = self.cosine_matrix(embeddings)
        # Guard acos against numerical out-of-range values (cos may exceed 1.0 by 1 ulp).
        cos_clamped = cos.clamp(-1.0 + self.eps, 1.0 - self.eps)
        theta = torch.acos(cos_clamped)
        target_cos = torch.cos(theta + self.m)
        logits = cos * self.s
        target_index = labels_long.unsqueeze(1)
        target_logits = target_cos.gather(1, target_index) * self.s
        logits = logits.scatter(1, target_index, target_logits)
        if class_weights is None:
            counts = torch.bincount(labels_long, minlength=self.num_classes).detach().cpu()
            class_weights = compute_class_weights(counts.tolist())
        cw = torch.as_tensor(class_weights, dtype=logits.dtype, device=logits.device).view(-1)
        if cw.numel() != self.num_classes:
            raise ValueError(f"class_weights must have {self.num_classes} entries, got {cw.numel()}")
        return F.cross_entropy(logits, labels_long, weight=cw)


def _differentiable_zero(tensor: torch.Tensor) -> torch.Tensor:
    """Return a zero scalar that keeps ``tensor`` in the autograd graph."""
    return tensor.sum() * 0.0 + 0.0


class SupConLoss(nn.Module):
    """Supervised contrastive loss (SupCon) with temperature ``tau`` (default 0.10)."""

    def __init__(self, temperature: float = SUPCON_TEMPERATURE) -> None:
        super().__init__()
        if temperature <= 0:
            raise ValueError("temperature must be positive")
        self.temperature = float(temperature)

    def forward(self, features: torch.Tensor, labels: torch.Tensor) -> torch.Tensor:
        if features.ndim != 2:
            raise ValueError("features must be a 2-D tensor [B, D]")
        if labels is None:
            raise ValueError("SupConLoss requires labels")
        labels = labels.to(device=features.device).view(-1)
        b = int(features.shape[0])
        if labels.numel() != b:
            raise ValueError("labels length must match features batch size")
        if b <= 1:
            # No other sample in the batch: differentiable zero.
            return _differentiable_zero(features)
        z = F.normalize(features, p=2, dim=1, eps=L2_EPS)
        sim = torch.matmul(z, z.t()) / self.temperature
        eye = torch.eye(b, dtype=torch.bool, device=features.device)
        sim = sim.masked_fill(eye, -1e9)
        log_prob = sim - torch.logsumexp(sim, dim=1, keepdim=True)
        pos_mask = (labels.unsqueeze(0) == labels.unsqueeze(1)) & (~eye)
        pos_counts = pos_mask.sum(dim=1)
        valid = pos_counts > 0
        if not bool(valid.any()):
            # Every sample is its own class: no positive pairs, differentiable zero.
            return _differentiable_zero(features)
        log_prob_valid = log_prob[valid]
        pos_valid = pos_mask[valid].to(dtype=features.dtype)
        denom = pos_counts[valid].to(dtype=features.dtype).unsqueeze(1)
        loss_per_row = -(pos_valid * log_prob_valid).sum(dim=1) / denom.squeeze(1)
        return loss_per_row.mean()


# ---------------------------------------------------------------------------
# Deployable encoder (permanently head-free)
# ---------------------------------------------------------------------------
class MetricEncoder(nn.Module):
    """ConvNeXt-Tiny backbone + projection neck -> 256-d unit embedding.

    ``state_dict`` contains *only* ``backbone.*``, ``top_norm.*`` and
    ``neck.*`` keys (``avgpool`` is parameter-free).
    """

    def __init__(self, pretrained: bool = True) -> None:
        super().__init__()
        base = _new_convnext() if pretrained else convnext_tiny(weights=None)
        self.backbone = base.features
        self.avgpool = base.avgpool
        self.top_norm = base.classifier[0]
        # Drop the ImageNet classifier (and Flatten) immediately.
        del base
        self.neck = nn.Sequential(
            nn.Linear(BACKBONE_DIM, 512),
            nn.LayerNorm(512),
            nn.GELU(),
            nn.Dropout(0.2),
            nn.Linear(512, EMBED_DIM),
        )

    def forward_backbone(self, x: torch.Tensor) -> torch.Tensor:
        x = self.backbone(x)
        x = self.avgpool(x)
        x = self.top_norm(x)
        return torch.flatten(x, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        feats = self.forward_backbone(x)
        emb = self.neck(feats)
        return l2_normalize(emb, eps=L2_EPS, dim=1)


class FrozenConvNeXtBackbone(nn.Module):
    """Classifier-free frozen ConvNeXt-Tiny baseline -> 768-d avgpool features."""

    def __init__(self, pretrained: bool = True) -> None:
        super().__init__()
        base = _new_convnext() if pretrained else convnext_tiny(weights=None)
        self.backbone = base.features
        self.avgpool = base.avgpool
        self.top_norm = base.classifier[0]
        del base
        for p in self.parameters():
            p.requires_grad_(False)
        self.eval()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.backbone(x)
        x = self.avgpool(x)
        x = self.top_norm(x)
        return torch.flatten(x, 1)


def build_metric_encoder(pretrained: bool = True) -> MetricEncoder:
    """Construct a :class:`MetricEncoder` (ConvNeXt-Tiny backbone + neck)."""
    return MetricEncoder(pretrained=pretrained)


def build_frozen_baseline(pretrained: bool = True) -> FrozenConvNeXtBackbone:
    """Construct a frozen, classifier-free 768-d ConvNeXt-Tiny baseline."""
    return FrozenConvNeXtBackbone(pretrained=pretrained)


# ---------------------------------------------------------------------------
# Head-strip auditing helpers
# ---------------------------------------------------------------------------
def _contains_tensor(obj: Any) -> bool:
    if torch.is_tensor(obj):
        return True
    if isinstance(obj, dict):
        return any(_contains_tensor(k) or _contains_tensor(v) for k, v in obj.items())
    if isinstance(obj, (list, tuple, set)):
        return any(_contains_tensor(v) for v in obj)
    return False


def audit_state_dict(state_dict: Dict[str, torch.Tensor], model: Optional[nn.Module] = None,
                      metadata: Any = None) -> Dict[str, Any]:
    """Static head-strip audit: forbidden keys, forbidden tensor shapes, forbidden modules."""
    checked_keys = [str(k) for k in state_dict.keys()]
    violations: List[Dict[str, str]] = []
    for key in checked_keys:
        low = key.lower()
        for token in FORBIDDEN_HEAD_TOKENS:
            if token in low:
                violations.append({"key": key, "token": token})
    violating_tensors: List[Dict[str, Any]] = []
    for key, value in state_dict.items():
        if torch.is_tensor(value) and tuple(value.shape) in FORBIDDEN_TENSOR_SHAPES:
            violating_tensors.append({"key": str(key), "shape": list(value.shape)})
    forbidden_modules: List[Dict[str, str]] = []
    if model is not None:
        for name, _mod in model.named_modules():
            low = name.lower()
            for token in FORBIDDEN_HEAD_TOKENS:
                if token in low:
                    forbidden_modules.append({"module": str(name), "token": token})
    metadata_has_tensor = _contains_tensor(metadata) if metadata is not None else False
    passed = not (violations or violating_tensors or forbidden_modules or metadata_has_tensor)
    return {
        "forbidden_tokens": list(FORBIDDEN_HEAD_TOKENS),
        "checked_keys": checked_keys,
        "violations": violations,
        "violating_tensors": violating_tensors,
        "forbidden_modules": forbidden_modules,
        "metadata_contains_tensor": bool(metadata_has_tensor),
        "forbidden_tensor_shapes": [list(s) for s in FORBIDDEN_TENSOR_SHAPES],
        "passed": bool(passed),
    }


def extract_state_dict_sha256(state_dict: Dict[str, torch.Tensor]) -> str:
    """Deterministic SHA-256 over sorted state_dict keys, dtypes, shapes and bytes."""
    h = hashlib.sha256()
    for key in sorted(state_dict.keys()):
        value = state_dict[key]
        h.update(str(key).encode("utf-8"))
        h.update(b"\x00")
        if torch.is_tensor(value):
            t = value.detach().cpu().contiguous()
            if t.dtype == torch.bfloat16:
                t = t.float()
            h.update(str(t.dtype).encode("ascii"))
            h.update(str(list(t.shape)).encode("ascii"))
            h.update(t.numpy().tobytes())
        else:
            h.update(repr(value).encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Device helpers
# ---------------------------------------------------------------------------
def _cuda_smoke_test(device: torch.device) -> None:
    """Real tensor multiplication smoke test (never trust ``is_available()`` alone)."""
    with torch.no_grad():
        a = torch.randn(16, 16, device=device)
        b = torch.randn(16, 16, device=device)
        c = torch.matmul(a, b)
        torch.cuda.synchronize(device)
        if not bool(torch.isfinite(c).all()):
            raise RuntimeError("CUDA smoke test produced non-finite values")


def estimate_vram_gb(train_mode: str, batch_size: int) -> float:
    """Conservative VRAM estimate (GB) for the ConvNeXt-Tiny encoder.

    Full fine-tuning of the 28M-parameter encoder with batch 32 needs roughly
    5-6 GB on consumer GPUs (weights + optimizer states + activations);
    neck-only training keeps the frozen backbone in inference mode and fits
    smaller cards. The formula is deliberately conservative so that a card
    below the estimate fails fast with an actionable message instead of
    dying with CUDA OOM mid-epoch.
    """
    canonical = "neck-only" if train_mode in ("neck-only", "neck_only") else "full"
    base = 2.2 if canonical == "neck-only" else 3.0
    per_sample = 0.085
    return base + per_sample * float(int(batch_size))


def check_vram(
    device: torch.device,
    train_mode: str,
    batch_size: int,
    progress: bool = True,
) -> Optional[float]:
    """Fail fast when the CUDA card cannot plausibly hold the training run.

    Returns the card's total VRAM in GB, or ``None`` on CPU / on lookup
    failure (never blocks training on a lookup error).
    """
    if device.type != "cuda":
        return None
    try:
        idx = device.index if device.index is not None else torch.cuda.current_device()
        total_gb = torch.cuda.get_device_properties(idx).total_memory / (1024 ** 3)
    except Exception:
        return None
    need_gb = estimate_vram_gb(train_mode, batch_size)
    canonical = "neck-only" if train_mode in ("neck-only", "neck_only") else "full"
    if total_gb + 0.25 < need_gb:
        msg = (
            f"GPU 显存不足：{total_gb:.1f} GB 可用，约需 {need_gb:.1f} GB "
            f"（train-mode={canonical}，batch-size={int(batch_size)}）。"
        )
        if canonical == "full":
            msg += (
                " 可选：① 训练参数改“仅训练投影头（neck-only）”；"
                "② 减小 batch-size（如 16）；③ 运行设备改 CPU。"
            )
            raise RuntimeError(msg)
        if progress:
            print("[train_encoder] ⚠ " + msg + " 建议减小 batch-size 或改用 CPU。", flush=True)
    elif progress and total_gb < need_gb + 0.5:
        print(
            f"[train_encoder] ⚠ 显存余量紧张：{total_gb:.1f} GB 可用，约需 {need_gb:.1f} GB；"
            "如出现 CUDA OOM 请减小 batch-size 或改用 neck-only。",
            flush=True,
        )
    return total_gb


def resolve_device(device: Union[str, torch.device, None] = "auto") -> torch.device:
    """Resolve ``auto|cpu|cuda|cuda:N`` with a real CUDA matmul smoke test."""
    if isinstance(device, torch.device):
        if device.type == "cuda":
            if not torch.cuda.is_available():
                raise RuntimeError("CUDA device requested but torch.cuda.is_available() is False")
            _cuda_smoke_test(device)
        return device
    if device is None:
        device = "auto"
    text = str(device).strip().lower()
    if text == "auto":
        if torch.cuda.is_available():
            try:
                dev = torch.device("cuda")
                _cuda_smoke_test(dev)
                return dev
            except Exception:
                return torch.device("cpu")
        return torch.device("cpu")
    if text == "cpu":
        return torch.device("cpu")
    if text == "cuda" or text.startswith("cuda:"):
        if not torch.cuda.is_available():
            raise RuntimeError(f"device '{device}' requested but CUDA is not available")
        try:
            dev = torch.device(text)
        except Exception as exc:  # invalid index etc.
            raise ValueError(f"invalid CUDA device specifier: {device!r}") from exc
        _cuda_smoke_test(dev)
        return dev
    raise ValueError(f"unsupported device: {device!r} (expected auto|cpu|cuda|cuda:N)")


def _seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    # Optional determinism / reproducibility guards for cuDNN.
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False


# ---------------------------------------------------------------------------
# Online augmentation (TRAIN only) -- pure torch, CPU & GPU
# ---------------------------------------------------------------------------
def _rgb_to_hsv_torch(rgb: torch.Tensor) -> torch.Tensor:
    """``(B, 3, H, W)`` RGB in [0, 1] -> ``(B, 3, H, W)`` HSV (H, S, V in [0, 1])."""
    r = rgb[:, 0]
    g = rgb[:, 1]
    b = rgb[:, 2]
    maxc = torch.maximum(torch.maximum(r, g), b)
    minc = torch.minimum(torch.minimum(r, g), b)
    delta = maxc - minc
    safe_delta = delta.clamp_min(1e-12)
    nz = delta > 1e-12
    r_max = (maxc == r) & nz
    g_max = (maxc == g) & (~r_max) & nz
    b_max = (~r_max) & (~g_max) & nz
    hue = torch.zeros_like(maxc)
    hue = torch.where(r_max, ((g - b) / safe_delta) % 6.0, hue)
    hue = torch.where(g_max, ((b - r) / safe_delta) + 2.0, hue)
    hue = torch.where(b_max, ((r - g) / safe_delta) + 4.0, hue)
    hue = (hue / 6.0) % 1.0
    sat = torch.where(maxc > 1e-12, delta / maxc.clamp_min(1e-12), torch.zeros_like(maxc))
    val = maxc
    return torch.stack([hue, sat, val], dim=1)


def _hsv_to_rgb_torch(hsv: torch.Tensor) -> torch.Tensor:
    """``(B, 3, H, W)`` HSV -> RGB in [0, 1]."""
    h = hsv[:, 0]
    s = hsv[:, 1]
    v = hsv[:, 2]
    h6 = h * 6.0
    i = torch.floor(h6).to(torch.int64) % 6
    f = h6 - torch.floor(h6)
    p = v * (1.0 - s)
    q = v * (1.0 - f * s)
    t = v * (1.0 - (1.0 - f) * s)
    r_table = torch.stack([v, q, p, p, t, v], dim=0)
    g_table = torch.stack([t, v, v, q, p, p], dim=0)
    b_table = torch.stack([p, p, t, v, v, q], dim=0)
    idx = i.unsqueeze(0)
    r = torch.gather(r_table, 0, idx).squeeze(0)
    g = torch.gather(g_table, 0, idx).squeeze(0)
    b = torch.gather(b_table, 0, idx).squeeze(0)
    return torch.stack([r, g, b], dim=1)


def _adjust_hue_batch(rgb: torch.Tensor, hue_shift: torch.Tensor) -> torch.Tensor:
    hsv = _rgb_to_hsv_torch(rgb)
    h = (hsv[:, 0] + hue_shift.view(-1, 1, 1)) % 1.0
    hsv = torch.stack([h, hsv[:, 1], hsv[:, 2]], dim=1)
    return _hsv_to_rgb_torch(hsv).clamp(0.0, 1.0)


def augment_batch(
    x01: torch.Tensor,
    generator: torch.Generator,
    *,
    rotation_deg: float = AUG_ROTATION_DEG,
    scale_min: float = AUG_SCALE_MIN,
    scale_max: float = AUG_SCALE_MAX,
    translate_max: float = AUG_TRANSLATE_MAX,
    brightness_delta: float = AUG_BRIGHTNESS_DELTA,
    contrast_delta: float = AUG_CONTRAST_DELTA,
    hue_max: float = AUG_HUE_JITTER_MAX,
) -> torch.Tensor:
    """Apply the SPEC 3.3/4.2 online TRAIN augmentation to a ``(B,3,H,W)`` [0,1] batch.

    * horizontal flip p=0.5, vertical flip p=0.5
    * rotation uniform in [-25, +25] deg with reflection padding (no black corners)
    * scale uniform in [0.90, 1.05], light translation in [-0.03, +0.03] normalised units
    * brightness +-12%, contrast +-12%
    * hue jitter uniform in [-0.02, +0.02] HSV hue units (tiny; no big hue shifts)
    """
    if x01.ndim != 4 or x01.shape[1] != 3:
        raise ValueError(f"expected (B, 3, H, W) tensor, got {tuple(x01.shape)}")
    b = int(x01.shape[0])
    device = x01.device
    dtype = x01.dtype

    # 1) random horizontal / vertical flips (p = 0.5 each)
    hflip = torch.rand(b, generator=generator, device=device) < AUG_HFLIP_P
    if bool(hflip.any()):
        x01 = torch.where(hflip.view(b, 1, 1, 1), x01.flip(-1), x01)
    vflip = torch.rand(b, generator=generator, device=device) < AUG_VFLIP_P
    if bool(vflip.any()):
        x01 = torch.where(vflip.view(b, 1, 1, 1), x01.flip(-2), x01)

    # 2) rotation + scale + translation via affine_grid/grid_sample (reflection padding)
    angle = (torch.rand(b, generator=generator, device=device, dtype=dtype) * 2.0 - 1.0) * (
        rotation_deg * math.pi / 180.0
    )
    scale = scale_min + torch.rand(b, generator=generator, device=device, dtype=dtype) * (
        scale_max - scale_min
    )
    tx = (torch.rand(b, generator=generator, device=device, dtype=dtype) * 2.0 - 1.0) * translate_max
    ty = (torch.rand(b, generator=generator, device=device, dtype=dtype) * 2.0 - 1.0) * translate_max
    cos = torch.cos(angle)
    sin = torch.sin(angle)
    inv_scale = 1.0 / scale
    # Inverse mapping: p = (1/s) R(-angle) (q - t)
    m00 = cos * inv_scale
    m01 = sin * inv_scale
    m10 = -sin * inv_scale
    m11 = cos * inv_scale
    theta = torch.zeros((b, 2, 3), device=device, dtype=dtype)
    theta[:, 0, 0] = m00
    theta[:, 0, 1] = m01
    theta[:, 0, 2] = -(m00 * tx + m01 * ty)
    theta[:, 1, 0] = m10
    theta[:, 1, 1] = m11
    theta[:, 1, 2] = -(m10 * tx + m11 * ty)
    grid = F.affine_grid(theta, list(x01.shape), align_corners=False)
    x01 = F.grid_sample(x01, grid, mode="bilinear", padding_mode="reflection", align_corners=False)
    x01 = x01.clamp(0.0, 1.0)

    # 3) colour jitter: brightness +-12%, contrast +-12%, hue <= 0.02
    brightness = 1.0 + (torch.rand(b, generator=generator, device=device, dtype=dtype) * 2.0 - 1.0) * brightness_delta
    contrast = 1.0 + (torch.rand(b, generator=generator, device=device, dtype=dtype) * 2.0 - 1.0) * contrast_delta
    hue = (torch.rand(b, generator=generator, device=device, dtype=dtype) * 2.0 - 1.0) * hue_max
    x01 = (x01 * brightness.view(b, 1, 1, 1)).clamp(0.0, 1.0)
    gray = x01.mean(dim=1, keepdim=True)
    x01 = ((x01 - gray) * contrast.view(b, 1, 1, 1) + gray).clamp(0.0, 1.0)
    x01 = _adjust_hue_batch(x01, hue)
    return x01


# ---------------------------------------------------------------------------
# Manifest / image helpers
# ---------------------------------------------------------------------------
def _parse_split_code(row: Dict[str, Any]) -> int:
    raw = row.get("split")
    if raw is None:
        raise ValueError("manifest row is missing the 'split' column")
    if isinstance(raw, (int, np.integer)):
        return int(raw)
    if isinstance(raw, float) and float(raw).is_integer():
        return int(raw)
    text = str(raw).strip()
    if text == "":
        raise ValueError("manifest row has an empty 'split' value")
    try:
        return int(text)
    except ValueError:
        pass
    key = text.lower().replace("-", "_").replace(" ", "_")
    if key in SPLIT_CODE_BY_NAME:
        return int(SPLIT_CODE_BY_NAME[key])
    raise ValueError(f"unknown split value: {raw!r}")


def _row_int(row: Dict[str, Any], key: str) -> int:
    raw = row.get(key)
    if raw is None:
        raise ValueError(f"manifest row is missing the '{key}' column")
    if isinstance(raw, (int, np.integer)):
        return int(raw)
    text = str(raw).strip()
    if text == "":
        raise ValueError(f"manifest row has an empty '{key}' value")
    try:
        return int(text)
    except ValueError as exc:
        raise ValueError(f"manifest column '{key}' must be an integer, got {raw!r}") from exc


def _split_manifest_rows(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Partition manifest rows and assert strict TRAIN / VAL / TEST separation."""
    train_rows: List[Dict[str, Any]] = []
    val_rows: List[Dict[str, Any]] = []
    test_rows: List[Dict[str, Any]] = []
    for row in rows:
        code = _parse_split_code(row)
        if code in (SPLIT_TRAIN_ORIG, SPLIT_TRAIN_AUG):
            train_rows.append(row)
        elif code == SPLIT_VAL:
            val_rows.append(row)
        elif code == SPLIT_TEST:
            test_rows.append(row)
        else:
            raise ValueError(
                f"unsupported split code {code} ({SPLIT_NAMES.get(code, 'UNKNOWN')}) in manifest"
            )
    train_ids = [_row_int(r, "sample_id") for r in train_rows]
    val_ids = [_row_int(r, "sample_id") for r in val_rows]
    test_ids = [_row_int(r, "sample_id") for r in test_rows]
    if len(set(train_ids + val_ids + test_ids)) != len(rows):
        raise ValueError("duplicate sample_id values in manifest")
    train_set, val_set, test_set = set(train_ids), set(val_ids), set(test_ids)
    # Explicit hard assertions: TEST never enters training or validation.
    assert train_set.isdisjoint(test_set), "TEST sample_id leaked into training rows"
    assert val_set.isdisjoint(test_set), "TEST sample_id leaked into validation rows"
    assert train_set.isdisjoint(val_set), "TRAIN/VAL sample_id overlap"
    return {
        "train_rows": train_rows,
        "val_rows": val_rows,
        "test_rows": test_rows,
        "train_ids": train_ids,
        "val_ids": val_ids,
        "test_ids": test_ids,
    }


def _load_manifest_rows(manifest_path: Union[str, Path]) -> List[Dict[str, Any]]:
    from .data_governance import read_manifest

    rows = read_manifest(str(manifest_path))
    if not isinstance(rows, (list, tuple)):
        rows = list(rows)
    return [dict(r) for r in rows]


def _load_manifest_image_uint8(dataset_root: Union[str, Path], row: Dict[str, Any]) -> np.ndarray:
    from .data_governance import load_manifest_image

    arr = np.asarray(load_manifest_image(str(dataset_root), row))
    if arr.ndim != 3 or arr.shape[2] != 3:
        raise ValueError(f"load_manifest_image returned unexpected shape {arr.shape}")
    # Always return a writable C-contiguous uint8 copy (PIL/np.asarray results may be read-only).
    return np.array(arr, dtype=np.uint8, order="C", copy=True)


def _prefetch_iter(loader, items: Sequence[Any], max_pending: int = 16, max_workers: Optional[int] = None) -> Iterator[Any]:
    """Order-preserving thread-pool prefetch iterator for image decoding."""
    n = len(items)
    if n == 0:
        return iter(())
    if max_workers is None:
        max_workers = min(8, max(2, os.cpu_count() or 4))
    workers = max(1, min(int(max_workers), n))
    pending_limit = max(workers, int(max_pending))

    def _gen() -> Iterator[Any]:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
            it = iter(items)
            pending: "deque[concurrent.futures.Future]" = deque()
            for item in it:
                pending.append(ex.submit(loader, item))
                if len(pending) >= pending_limit:
                    break
            while pending:
                fut = pending.popleft()
                result = fut.result()
                try:
                    nxt = next(it)
                    pending.append(ex.submit(loader, nxt))
                except StopIteration:
                    pass
                yield result

    return _gen()


def _preload_uint8_tensor(
    dataset_root: Union[str, Path],
    rows: Sequence[Dict[str, Any]],
    expected_shape: Tuple[int, int, int] = (IMAGE_SIZE, IMAGE_SIZE, 3),
) -> torch.Tensor:
    """Decode all rows into a contiguous ``(N, 3, H, W)`` uint8 CPU tensor."""
    from .data_governance import apply_augmentation

    n = len(rows)
    h, w, c = expected_shape
    out = torch.empty((n, 3, h, w), dtype=torch.uint8)
    if n == 0:
        return out
    unique_keys: List[str] = []
    seen = set()
    for row in rows:
        key = str(row["rel_image_key"]).strip().replace("\\", "/")
        if key not in seen:
            seen.add(key)
            unique_keys.append(key)
    workers = max(1, min(8, os.cpu_count() or 1))

    def _load_base(key: str) -> np.ndarray:
        return np.array(preprocess_file(Path(dataset_root) / key, size=h), dtype=np.uint8, order="C", copy=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        base_list = list(ex.map(_load_base, unique_keys))
    base_cache = dict(zip(unique_keys, base_list))

    def loader(row: Dict[str, Any]) -> np.ndarray:
        key = str(row["rel_image_key"]).strip().replace("\\", "/")
        arr = base_cache[key]
        tag_raw = row.get("aug_tag", 0)
        tag_text = "" if tag_raw is None else str(tag_raw).strip()
        tag = int(tag_text) if tag_text else 0
        if tag > 0:
            arr = apply_augmentation(arr, tag)
        return np.array(arr, dtype=np.uint8, order="C", copy=True)

    for i, arr in enumerate(_prefetch_iter(loader, rows, max_pending=16)):
        if arr.shape != (h, w, c):
            raise ValueError(f"expected image shape {(h, w, c)}, got {arr.shape}")
        out[i] = torch.from_numpy(arr).permute(2, 0, 1)
    return out


# ---------------------------------------------------------------------------
# Batch forward / evaluation helpers
# ---------------------------------------------------------------------------
def _batch_to_device_normalized(batch_u8: torch.Tensor, device: torch.device) -> torch.Tensor:
    x = _uint8_to_float01(batch_u8, device)
    return _normalize_imagenet(x)


def _forward_embeddings(
    model: nn.Module,
    images_u8: torch.Tensor,
    device: torch.device,
    batch_size: int = 64,
    mode: str = "embed",
) -> torch.Tensor:
    """Run eval/no-grad forward over an ``(N,3,H,W)`` uint8 tensor.

    ``mode`` is ``"embed"`` (``model(x)`` -> 256-d L2-normalised embeddings) or
    ``"backbone"`` (``model.forward_backbone(x)`` -> 768-d features).
    """
    model.eval()
    n = int(images_u8.shape[0])
    dim = EMBED_DIM if mode == "embed" else BACKBONE_DIM
    if n == 0:
        return torch.zeros((0, dim), dtype=torch.float32)
    chunks: List[torch.Tensor] = []
    with torch.inference_mode():
        for start in range(0, n, batch_size):
            batch_u8 = images_u8[start:start + batch_size]
            x = _batch_to_device_normalized(batch_u8, device)
            if mode == "embed":
                out = model(x)
            elif mode == "backbone":
                out = model.forward_backbone(x)
            else:
                raise ValueError(f"unknown forward mode: {mode}")
            chunks.append(out.detach().to("cpu", torch.float32))
    return torch.cat(chunks, dim=0).contiguous()


def _forward_cached_neck(
    model: MetricEncoder,
    features: torch.Tensor,
    device: torch.device,
    batch_size: int = 512,
) -> torch.Tensor:
    """Run eval/no-grad neck + L2 normalisation over cached 768-d features."""
    model.eval()
    n = int(features.shape[0])
    if n == 0:
        return torch.zeros((0, EMBED_DIM), dtype=torch.float32)
    chunks: List[torch.Tensor] = []
    with torch.inference_mode():
        for start in range(0, n, batch_size):
            x = features[start:start + batch_size].to(device=device, dtype=torch.float32)
            emb = l2_normalize(model.neck(x), eps=L2_EPS, dim=1)
            chunks.append(emb.detach().to("cpu", torch.float32))
    return torch.cat(chunks, dim=0).contiguous()


def _evaluate_embeddings(
    train_emb: torch.Tensor,
    train_labels: torch.Tensor,
    val_emb: torch.Tensor,
    val_labels: torch.Tensor,
    num_classes: int = NUM_CLASSES,
) -> Dict[str, Any]:
    """VAL cosine nearest-neighbour accuracy and inter/intra-class margin ratio.

    Definitions (identical to ``margin_ratio_definition`` in metadata):
      * ``val_acc``: for each VAL embedding, take its cosine nearest neighbour
        among all TRAIN embeddings (TRAIN_ORIG + TRAIN_AUG) and check the
        neighbour's label.
      * intra-class distance: mean over TRAIN samples of
        ``1 - cos(z_i, centroid_{y_i})`` (centroids are the L2-normalised mean
        of each class' TRAIN embeddings).
      * inter-class distance: mean over class pairs ``c < d`` of
        ``1 - cos(centroid_c, centroid_d)``.
      * ``margin_ratio = mean_inter_class_cosine_distance / max(intra, 1e-8)``.
    """
    tr = F.normalize(train_emb.to(torch.float32), p=2, dim=1, eps=L2_EPS)
    va = F.normalize(val_emb.to(torch.float32), p=2, dim=1, eps=L2_EPS)
    tr_labels = train_labels.to(torch.long).view(-1)
    va_labels = val_labels.to(torch.long).view(-1)
    if tr.shape[0] == 0 or va.shape[0] == 0:
        return {
            "val_acc": 0.0,
            "margin_ratio": 0.0,
            "mean_inter_class_cosine_distance": 0.0,
            "mean_intra_class_cosine_distance": 0.0,
        }
    sim = torch.matmul(va, tr.t())
    nn_idx = torch.argmax(sim, dim=1)
    preds = tr_labels[nn_idx]
    val_acc = float((preds == va_labels).to(torch.float32).mean().item())

    centroids: List[torch.Tensor] = []
    for c in range(num_classes):
        mask = tr_labels == c
        if bool(mask.any()):
            cent = tr[mask].mean(dim=0)
            cent = F.normalize(cent, p=2, dim=0, eps=L2_EPS)
            centroids.append(cent)
    if len(centroids) >= 2:
        cent_mat = torch.stack(centroids, dim=0)
        inter = 1.0 - torch.matmul(cent_mat, cent_mat.t())
        iu = torch.triu_indices(len(centroids), len(centroids), offset=1)
        inter_mean = float(inter[iu[0], iu[1]].mean().item())
    else:
        inter_mean = 0.0

    intra_parts: List[torch.Tensor] = []
    for c in range(num_classes):
        mask = tr_labels == c
        if bool(mask.any()):
            cent = F.normalize(tr[mask].mean(dim=0), p=2, dim=0, eps=L2_EPS)
            intra_parts.append(1.0 - torch.matmul(tr[mask], cent))
    intra_mean = float(torch.cat(intra_parts).mean().item()) if intra_parts else 0.0
    margin_ratio = float(inter_mean / max(intra_mean, 1e-8))
    return {
        "val_acc": float(val_acc),
        "margin_ratio": float(margin_ratio),
        "mean_inter_class_cosine_distance": float(inter_mean),
        "mean_intra_class_cosine_distance": float(intra_mean),
    }


# ---------------------------------------------------------------------------
# Training loops
# ---------------------------------------------------------------------------
def _set_requires_grad(module: nn.Module, flag: bool) -> None:
    for p in module.parameters():
        p.requires_grad_(bool(flag))


def _configure_backbone_frozen(model: MetricEncoder, frozen: bool) -> None:
    """Stage A: freeze features/avgpool/top_norm; Stage B: unfreeze features[4:] + top_norm."""
    if frozen:
        _set_requires_grad(model.backbone, False)
        _set_requires_grad(model.top_norm, False)
    else:
        _set_requires_grad(model.backbone, False)
        _set_requires_grad(model.backbone[4:], True)
        _set_requires_grad(model.top_norm, True)


def _trainable_params(model: MetricEncoder, arcface: ArcFaceHead) -> List[torch.nn.Parameter]:
    params: List[torch.nn.Parameter] = []
    for p in model.parameters():
        if p.requires_grad:
            params.append(p)
    for p in arcface.parameters():
        if p.requires_grad:
            params.append(p)
    return params


def _train_epoch_full(
    model: MetricEncoder,
    arcface: ArcFaceHead,
    supcon: SupConLoss,
    images_u8: torch.Tensor,
    labels: torch.Tensor,
    order: np.ndarray,
    optimizer: torch.optim.Optimizer,
    device: torch.device,
    batch_size: int,
    aug_generator: torch.Generator,
    class_weights: torch.Tensor,
    clip_grad_norm: Optional[float],
    use_augmentation: bool = True,
) -> Dict[str, float]:
    model.train()
    arcface.train()
    n = len(order)
    total_loss = 0.0
    total_arc = 0.0
    total_sup = 0.0
    seen = 0
    for start in range(0, n, batch_size):
        idx_np = order[start:start + batch_size]
        if idx_np.size == 0:
            continue
        idx = torch.from_numpy(np.ascontiguousarray(idx_np)).to(torch.long)
        batch_u8 = images_u8[idx]
        x = _uint8_to_float01(batch_u8, device)
        if use_augmentation:
            x = augment_batch(x, aug_generator)
        x = _normalize_imagenet(x)
        y = labels[idx].to(device=device, dtype=torch.long)
        emb = model(x)
        loss_arc = arcface(emb, y, class_weights=class_weights)
        loss_sup = supcon(emb, y)
        loss = loss_arc + SUPCON_WEIGHT * loss_sup
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        if clip_grad_norm is not None and clip_grad_norm > 0:
            torch.nn.utils.clip_grad_norm_(_trainable_params(model, arcface), float(clip_grad_norm))
        optimizer.step()
        bs = int(y.numel())
        total_loss += float(loss.item()) * bs
        total_arc += float(loss_arc.item()) * bs
        total_sup += float(loss_sup.item()) * bs
        seen += bs
    denom = max(1, seen)
    return {
        "loss": total_loss / denom,
        "arcface_loss": total_arc / denom,
        "supcon_loss": total_sup / denom,
    }


def _train_epoch_cached_neck(
    model: MetricEncoder,
    arcface: ArcFaceHead,
    supcon: SupConLoss,
    train_feats: torch.Tensor,
    labels: torch.Tensor,
    order: np.ndarray,
    optimizer: torch.optim.Optimizer,
    device: torch.device,
    batch_size: int,
    class_weights: torch.Tensor,
) -> Dict[str, float]:
    model.neck.train()
    arcface.train()
    n = len(order)
    total_loss = 0.0
    total_arc = 0.0
    total_sup = 0.0
    seen = 0
    for start in range(0, n, batch_size):
        idx_np = order[start:start + batch_size]
        if idx_np.size == 0:
            continue
        idx = torch.from_numpy(np.ascontiguousarray(idx_np)).to(torch.long)
        x = train_feats[idx].to(device=device, dtype=torch.float32)
        y = labels[idx].to(device=device, dtype=torch.long)
        emb = l2_normalize(model.neck(x), eps=L2_EPS, dim=1)
        loss_arc = arcface(emb, y, class_weights=class_weights)
        loss_sup = supcon(emb, y)
        loss = loss_arc + SUPCON_WEIGHT * loss_sup
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()
        bs = int(y.numel())
        total_loss += float(loss.item()) * bs
        total_arc += float(loss_arc.item()) * bs
        total_sup += float(loss_sup.item()) * bs
        seen += bs
    denom = max(1, seen)
    return {
        "loss": total_loss / denom,
        "arcface_loss": total_arc / denom,
        "supcon_loss": total_sup / denom,
    }


def _clone_state_dict(model: nn.Module) -> Dict[str, torch.Tensor]:
    return {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}


def _preprocess_metadata() -> Dict[str, Any]:
    return {
        "image_size": int(IMAGE_SIZE),
        "resize": "bilinear",
        "center_crop": False,
        "color": "RGB",
        "normalize_mean": list(IMAGENET_MEAN),
        "normalize_std": list(IMAGENET_STD),
    }


# ---------------------------------------------------------------------------
# Public training entry point
# ---------------------------------------------------------------------------
def train_encoder(
    dataset_root: Union[str, Path],
    manifest_path: Union[str, Path],
    out_dir: Union[str, Path],
    seed: int = 42,
    device: str = "auto",
    train_mode: str = "full",
    epochs_warmup: int = 5,
    epochs_finetune: int = 25,
    batch_size: int = 32,
    patience: int = 6,
    progress: bool = True,
) -> Dict[str, Any]:
    """Train the head-free ConvNeXt-Tiny metric encoder and export audited artifacts.

    Returns a dict describing the exported checkpoint, metadata, audit and log.
    """
    t_start = time.perf_counter()
    if train_mode not in TRAIN_MODES and train_mode != "neck_only":
        raise ValueError(f"train_mode must be one of {TRAIN_MODES}, got {train_mode!r}")
    canonical_mode = "neck-only" if train_mode in ("neck-only", "neck_only") else "full"
    epochs_warmup = int(epochs_warmup)
    epochs_finetune = int(epochs_finetune)
    batch_size = int(batch_size)
    patience = int(patience)
    if epochs_warmup < 0:
        raise ValueError("epochs_warmup must be >= 0")
    if epochs_finetune < 1:
        raise ValueError("epochs_finetune must be >= 1")
    if epochs_warmup + epochs_finetune < 1:
        raise ValueError("at least one epoch is required")
    if batch_size < 2:
        raise ValueError("batch_size must be >= 2 (SupCon requires at least 2 samples per batch)")
    if patience < 1:
        raise ValueError("patience must be >= 1")

    _seed_everything(int(seed))
    dev = resolve_device(device)
    if dev.type == "cuda":
        _cuda_smoke_test(dev)
        check_vram(dev, canonical_mode, batch_size, progress=progress)
    if progress:
        if dev.type == "cuda":
            try:
                idx = dev.index if dev.index is not None else torch.cuda.current_device()
                props = torch.cuda.get_device_properties(idx)
                print(
                    f"[train_encoder] device=cuda ({props.name}, {props.total_memory / (1024 ** 3):.1f} GB) "
                    f"requested={device!r}",
                    flush=True,
                )
            except Exception:
                print(f"[train_encoder] device=cuda requested={device!r}", flush=True)
        else:
            print(f"[train_encoder] device=cpu (CUDA unavailable or requested cpu) requested={device!r}", flush=True)

    rows = _load_manifest_rows(manifest_path)
    if not rows:
        raise ValueError(f"manifest is empty: {manifest_path}")
    split = _split_manifest_rows(rows)
    train_rows = split["train_rows"]
    val_rows = split["val_rows"]
    test_rows = split["test_rows"]
    if not train_rows:
        raise ValueError("manifest contains no TRAIN_ORIG/TRAIN_AUG rows")
    if not val_rows:
        raise ValueError("manifest contains no VAL rows (needed for early stopping)")

    train_labels = torch.tensor([_row_int(r, "label_id") for r in train_rows], dtype=torch.long)
    val_labels = torch.tensor([_row_int(r, "label_id") for r in val_rows], dtype=torch.long)
    for name, labels in (("TRAIN", train_labels), ("VAL", val_labels)):
        if bool((labels < 0).any()) or bool((labels >= NUM_CLASSES).any()):
            raise ValueError(f"{name} labels must be in 0..{NUM_CLASSES - 1}")
    class_counts = [int((train_labels == c).sum().item()) for c in range(NUM_CLASSES)]
    class_weights_base = compute_class_weights(class_counts)
    class_weights = class_weights_base.to(device=dev)

    out_path = Path(out_dir)
    models_dir = out_path / "models"
    cache_dir = out_path / "cache"
    models_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    # Deterministic shuffling / augmentation generators
    shuffle_rng = np.random.RandomState(int(seed) + 2024)
    aug_generator = torch.Generator(device=dev)
    aug_generator.manual_seed(int(seed) + 1337)

    # Preload TRAIN and VAL images (eval/no augmentation; deterministic manifest images).
    train_images_u8 = _preload_uint8_tensor(dataset_root, train_rows)
    val_images_u8 = _preload_uint8_tensor(dataset_root, val_rows)

    model = MetricEncoder(pretrained=True).to(dev)
    arcface = ArcFaceHead().to(dev)
    supcon = SupConLoss(SUPCON_TEMPERATURE)

    train_log: List[Dict[str, Any]] = []
    best_val_acc = -1.0
    best_margin_ratio = 0.0
    best_epoch = 0
    best_stage = ""
    best_state: Optional[Dict[str, torch.Tensor]] = None
    global_epoch = 0

    def _record(record: Dict[str, Any]) -> None:
        record.setdefault("train_rows", len(train_rows))
        record.setdefault("val_rows", len(val_rows))
        record.setdefault("test_rows_excluded", len(test_rows))
        train_log.append(record)
        if progress:
            print(
                "[train_encoder] stage={stage} epoch={epoch} loss={loss:.4f} "
                "arcface={arcface_loss:.4f} supcon={supcon_loss:.4f} "
                "val_acc={val_acc:.4f} margin_ratio={margin_ratio:.4f} "
                "lr_backbone={lr_backbone:.6g} lr_neck={lr_neck:.6g} elapsed={elapsed_sec:.2f}s ".format(
                    **record
                )
                + f"[rows train={len(train_rows)} val={len(val_rows)} test_excluded={len(test_rows)}]",
                flush=True,
            )

    if canonical_mode == "neck-only":
        # ------------------------------------------------------------------
        # CPU-friendly fallback: cache frozen 768-d backbone features first
        # ------------------------------------------------------------------
        _configure_backbone_frozen(model, frozen=True)
        train_feats = _forward_embeddings(
            model, train_images_u8, dev, batch_size=max(64, batch_size), mode="backbone"
        )
        val_feats = _forward_embeddings(
            model, val_images_u8, dev, batch_size=max(64, batch_size), mode="backbone"
        )
        # Release the raw images early (features are all we need from here on).
        del train_images_u8, val_images_u8
        torch.save(
            {
                "features": train_feats,
                "labels": train_labels.clone(),
                "sample_ids": torch.tensor(split["train_ids"], dtype=torch.long),
            },
            cache_dir / "neck_only_train_feats.pt",
        )
        torch.save(
            {
                "features": val_feats,
                "labels": val_labels.clone(),
                "sample_ids": torch.tensor(split["val_ids"], dtype=torch.long),
            },
            cache_dir / "neck_only_val_feats.pt",
        )

        if epochs_warmup > 0:
            for p in model.neck.parameters():
                p.requires_grad_(True)
            opt = torch.optim.AdamW(
                [
                    {"params": list(model.neck.parameters()), "lr": 1e-3},
                    {"params": list(arcface.parameters()), "lr": 1e-3},
                ],
                weight_decay=1e-4,
            )
            for stage_epoch in range(1, epochs_warmup + 1):
                ep_t0 = time.perf_counter()
                order = shuffle_rng.permutation(len(train_rows))
                stats = _train_epoch_cached_neck(
                    model, arcface, supcon, train_feats, train_labels, order, opt, dev,
                    batch_size, class_weights,
                )
                tr_emb = _forward_cached_neck(model, train_feats, dev)
                va_emb = _forward_cached_neck(model, val_feats, dev)
                metrics = _evaluate_embeddings(tr_emb, train_labels, va_emb, val_labels)
                global_epoch += 1
                _record(
                    {
                        "stage": "neck_only",
                        "epoch": global_epoch,
                        "stage_epoch": stage_epoch,
                        "loss": float(stats["loss"]),
                        "arcface_loss": float(stats["arcface_loss"]),
                        "supcon_loss": float(stats["supcon_loss"]),
                        "val_acc": float(metrics["val_acc"]),
                        "margin_ratio": float(metrics["margin_ratio"]),
                        "lr_backbone": 0.0,
                        "lr_neck": 1e-3,
                        "elapsed_sec": float(time.perf_counter() - ep_t0),
                        "mean_inter_class_cosine_distance": float(metrics["mean_inter_class_cosine_distance"]),
                        "mean_intra_class_cosine_distance": float(metrics["mean_intra_class_cosine_distance"]),
                    }
                )
                if metrics["val_acc"] > best_val_acc:
                    best_val_acc = float(metrics["val_acc"])
                    best_margin_ratio = float(metrics["margin_ratio"])
                    best_epoch = global_epoch
                    best_stage = "neck_only"
                    best_state = _clone_state_dict(model)

        if epochs_finetune > 0:
            opt = torch.optim.AdamW(
                [
                    {"params": list(model.neck.parameters()), "lr": 5e-4},
                    {"params": list(arcface.parameters()), "lr": 5e-4},
                ],
                weight_decay=1e-4,
            )
            scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs_finetune)
            no_improve = 0
            for stage_epoch in range(1, epochs_finetune + 1):
                ep_t0 = time.perf_counter()
                lr_neck = float(opt.param_groups[0]["lr"])
                order = shuffle_rng.permutation(len(train_rows))
                stats = _train_epoch_cached_neck(
                    model, arcface, supcon, train_feats, train_labels, order, opt, dev,
                    batch_size, class_weights,
                )
                tr_emb = _forward_cached_neck(model, train_feats, dev)
                va_emb = _forward_cached_neck(model, val_feats, dev)
                metrics = _evaluate_embeddings(tr_emb, train_labels, va_emb, val_labels)
                scheduler.step()
                global_epoch += 1
                _record(
                    {
                        "stage": "neck_only",
                        "epoch": global_epoch,
                        "stage_epoch": stage_epoch,
                        "loss": float(stats["loss"]),
                        "arcface_loss": float(stats["arcface_loss"]),
                        "supcon_loss": float(stats["supcon_loss"]),
                        "val_acc": float(metrics["val_acc"]),
                        "margin_ratio": float(metrics["margin_ratio"]),
                        "lr_backbone": 0.0,
                        "lr_neck": lr_neck,
                        "elapsed_sec": float(time.perf_counter() - ep_t0),
                        "mean_inter_class_cosine_distance": float(metrics["mean_inter_class_cosine_distance"]),
                        "mean_intra_class_cosine_distance": float(metrics["mean_intra_class_cosine_distance"]),
                    }
                )
                if metrics["val_acc"] > best_val_acc + 1e-12:
                    best_val_acc = float(metrics["val_acc"])
                    best_margin_ratio = float(metrics["margin_ratio"])
                    best_epoch = global_epoch
                    best_stage = "neck_only"
                    best_state = _clone_state_dict(model)
                    no_improve = 0
                else:
                    no_improve += 1
                if no_improve >= patience:
                    if progress:
                        print(
                            f"[train_encoder] early stopping at epoch {global_epoch} "
                            f"(no improvement for {no_improve} epochs, patience={patience})",
                            flush=True,
                        )
                    break
    else:
        # ------------------------------------------------------------------
        # Full two-stage fine-tuning (GPU main mode)
        # ------------------------------------------------------------------
        # Stage A: warm up neck + temporary ArcFace head with frozen backbone.
        _configure_backbone_frozen(model, frozen=True)
        for p in model.neck.parameters():
            p.requires_grad_(True)
        opt = torch.optim.AdamW(
            [
                {"params": list(model.neck.parameters()), "lr": 1e-3},
                {"params": list(arcface.parameters()), "lr": 1e-3},
            ],
            weight_decay=1e-4,
        )
        for stage_epoch in range(1, epochs_warmup + 1):
            ep_t0 = time.perf_counter()
            order = shuffle_rng.permutation(len(train_rows))
            stats = _train_epoch_full(
                model, arcface, supcon, train_images_u8, train_labels, order, opt, dev,
                batch_size, aug_generator, class_weights, clip_grad_norm=None,
            )
            tr_emb = _forward_embeddings(model, train_images_u8, dev, batch_size=max(64, batch_size))
            va_emb = _forward_embeddings(model, val_images_u8, dev, batch_size=max(64, batch_size))
            metrics = _evaluate_embeddings(tr_emb, train_labels, va_emb, val_labels)
            global_epoch += 1
            _record(
                {
                    "stage": "warmup",
                    "epoch": global_epoch,
                    "stage_epoch": stage_epoch,
                    "loss": float(stats["loss"]),
                    "arcface_loss": float(stats["arcface_loss"]),
                    "supcon_loss": float(stats["supcon_loss"]),
                    "val_acc": float(metrics["val_acc"]),
                    "margin_ratio": float(metrics["margin_ratio"]),
                    "lr_backbone": 0.0,
                    "lr_neck": 1e-3,
                    "elapsed_sec": float(time.perf_counter() - ep_t0),
                    "mean_inter_class_cosine_distance": float(metrics["mean_inter_class_cosine_distance"]),
                    "mean_intra_class_cosine_distance": float(metrics["mean_intra_class_cosine_distance"]),
                }
            )
            if metrics["val_acc"] > best_val_acc:
                best_val_acc = float(metrics["val_acc"])
                best_margin_ratio = float(metrics["margin_ratio"])
                best_epoch = global_epoch
                best_stage = "warmup"
                best_state = _clone_state_dict(model)

        # Stage B: unfreeze Stage-3/Stage-4 (features[4:]) + top_norm, layered LR.
        _configure_backbone_frozen(model, frozen=False)
        backbone_params = [p for p in list(model.backbone.parameters()) + list(model.top_norm.parameters()) if p.requires_grad]
        opt = torch.optim.AdamW(
            [
                {"params": backbone_params, "lr": 1e-4},
                {"params": list(model.neck.parameters()), "lr": 5e-4},
                {"params": list(arcface.parameters()), "lr": 5e-4},
            ],
            weight_decay=1e-4,
        )
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs_finetune)
        no_improve = 0
        for stage_epoch in range(1, epochs_finetune + 1):
            ep_t0 = time.perf_counter()
            lr_backbone = float(opt.param_groups[0]["lr"])
            lr_neck = float(opt.param_groups[1]["lr"])
            order = shuffle_rng.permutation(len(train_rows))
            stats = _train_epoch_full(
                model, arcface, supcon, train_images_u8, train_labels, order, opt, dev,
                batch_size, aug_generator, class_weights, clip_grad_norm=2.0,
            )
            tr_emb = _forward_embeddings(model, train_images_u8, dev, batch_size=max(64, batch_size))
            va_emb = _forward_embeddings(model, val_images_u8, dev, batch_size=max(64, batch_size))
            metrics = _evaluate_embeddings(tr_emb, train_labels, va_emb, val_labels)
            scheduler.step()
            global_epoch += 1
            _record(
                {
                    "stage": "finetune",
                    "epoch": global_epoch,
                    "stage_epoch": stage_epoch,
                    "loss": float(stats["loss"]),
                    "arcface_loss": float(stats["arcface_loss"]),
                    "supcon_loss": float(stats["supcon_loss"]),
                    "val_acc": float(metrics["val_acc"]),
                    "margin_ratio": float(metrics["margin_ratio"]),
                    "lr_backbone": lr_backbone,
                    "lr_neck": lr_neck,
                    "elapsed_sec": float(time.perf_counter() - ep_t0),
                    "mean_inter_class_cosine_distance": float(metrics["mean_inter_class_cosine_distance"]),
                    "mean_intra_class_cosine_distance": float(metrics["mean_intra_class_cosine_distance"]),
                }
            )
            if metrics["val_acc"] > best_val_acc + 1e-12:
                best_val_acc = float(metrics["val_acc"])
                best_margin_ratio = float(metrics["margin_ratio"])
                best_epoch = global_epoch
                best_stage = "finetune"
                best_state = _clone_state_dict(model)
                no_improve = 0
            else:
                no_improve += 1
            if no_improve >= patience:
                if progress:
                    print(
                        f"[train_encoder] early stopping at epoch {global_epoch} "
                        f"(no improvement for {no_improve} epochs, patience={patience})",
                        flush=True,
                    )
                break

    if best_state is None:
        raise RuntimeError("training produced no checkpoint (no epoch was executed)")

    # ------------------------------------------------------------------
    # Permanent head stripping + static compliance audit
    # ------------------------------------------------------------------
    model.to("cpu")
    model.load_state_dict(best_state)
    model.eval()
    # Drop the temporary head from memory; it is never exported.
    del arcface

    cpu_state = _clone_state_dict(model)
    num_backbone_params = int(
        sum(p.numel() for n, p in model.named_parameters() if n.startswith("backbone.") or n.startswith("top_norm."))
    )
    num_neck_params = int(sum(p.numel() for p in model.neck.parameters()))
    state_dict_sha = extract_state_dict_sha256(cpu_state)

    metadata: Dict[str, Any] = {
        "format": ENCODER_FORMAT,
        "arch": ENCODER_ARCH,
        "version": ENCODER_VERSION,
        "embedding_dim": int(EMBED_DIM),
        "backbone_dim": int(BACKBONE_DIM),
        "train_mode": canonical_mode,
        "device": str(dev),
        "seed": int(seed),
        "epochs_warmup": int(epochs_warmup),
        "epochs_finetune": int(epochs_finetune),
        "best_epoch": int(best_epoch),
        "best_stage": best_stage,
        "best_val_acc": float(best_val_acc),
        "best_val_margin_ratio": float(best_margin_ratio),
        "train_rows": int(len(train_rows)),
        "val_rows": int(len(val_rows)),
        "test_rows_excluded_from_training": int(len(test_rows)),
        "preprocess": _preprocess_metadata(),
        "num_backbone_params": num_backbone_params,
        "num_neck_params": num_neck_params,
        "num_params_total": int(num_backbone_params + num_neck_params),
        "checkpoint_sha256": "",
        "state_dict_sha256": state_dict_sha,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "train_class_counts": class_counts,
        "class_weights_alpha": [float(v) for v in class_weights_base.tolist()],
        "loss": {
            "arcface_scale": ARCFACE_SCALE,
            "arcface_margin": ARCFACE_MARGIN,
            "supcon_temperature": SUPCON_TEMPERATURE,
            "supcon_weight": SUPCON_WEIGHT,
        },
        "online_augmentation": {
            "applied_to": "TRAIN_ORIG+TRAIN_AUG only (full mode)",
            "hflip_p": AUG_HFLIP_P,
            "vflip_p": AUG_VFLIP_P,
            "rotation_deg": AUG_ROTATION_DEG,
            "rotation_fill": "reflect",
            "scale_min": AUG_SCALE_MIN,
            "scale_max": AUG_SCALE_MAX,
            "translate_max": AUG_TRANSLATE_MAX,
            "brightness_delta": AUG_BRIGHTNESS_DELTA,
            "contrast_delta": AUG_CONTRAST_DELTA,
            "hue_jitter_max": AUG_HUE_JITTER_MAX,
        },
        "early_stopping_patience": int(patience),
        "margin_ratio_definition": (
            "mean_inter_class_centroid_cosine_distance / max(mean_intra_class_cosine_distance_to_own_centroid, 1e-8)"
        ),
        "val_acc_definition": (
            "VAL cosine nearest-neighbour accuracy against all TRAIN embeddings (TRAIN_ORIG+TRAIN_AUG), no augmentation"
        ),
        "test_rows_used_for_training": False,
        "test_rows_used_for_early_stopping": False,
    }
    audit = audit_state_dict(cpu_state, model=model, metadata=metadata)
    if not audit["passed"]:
        raise RuntimeError(f"head-strip audit failed before export: {json.dumps(audit, ensure_ascii=False)}")
    if audit["violations"]:
        raise RuntimeError(f"forbidden head tokens found in state_dict: {audit['violations']}")
    if audit["violating_tensors"]:
        raise RuntimeError(f"forbidden classifier-shaped tensors found: {audit['violating_tensors']}")
    metadata["head_strip_audit"] = audit

    # Save the head-free checkpoint first, then hash it and write sidecars.
    ckpt_path = models_dir / CHECKPOINT_FILENAME
    payload = {
        "format": ENCODER_FORMAT,
        "version": ENCODER_VERSION,
        "arch": ENCODER_ARCH,
        "state_dict": cpu_state,
        "metadata": metadata,
    }
    torch.save(payload, ckpt_path)
    checkpoint_sha = sha256_file(ckpt_path)
    metadata["checkpoint_sha256"] = checkpoint_sha
    audit["checkpoint_sha256"] = checkpoint_sha
    metadata["head_strip_audit"] = audit

    metadata_path = models_dir / METADATA_FILENAME
    audit_path = models_dir / HEAD_STRIP_AUDIT_FILENAME
    train_log_path = models_dir / TRAIN_LOG_FILENAME
    write_json(metadata_path, metadata)
    write_json(audit_path, audit)
    write_json(train_log_path, train_log)

    elapsed_total = float(time.perf_counter() - t_start)
    if progress:
        print(
            f"[train_encoder] done mode={canonical_mode} device={dev} "
            f"best_epoch={best_epoch} best_val_acc={best_val_acc:.4f} "
            f"best_margin_ratio={best_margin_ratio:.4f} ckpt={ckpt_path} total={elapsed_total:.2f}s",
            flush=True,
        )
    return {
        "checkpoint": str(ckpt_path),
        "metadata_json": str(metadata_path),
        "audit_json": str(audit_path),
        "train_log_json": str(train_log_path),
        "metadata": metadata,
        "head_strip_audit": audit,
        "train_log": train_log,
        "best_epoch": int(best_epoch),
        "best_val_acc": float(best_val_acc),
        "best_val_margin_ratio": float(best_margin_ratio),
        "train_rows": int(len(train_rows)),
        "val_rows": int(len(val_rows)),
        "test_rows_excluded_from_training": int(len(test_rows)),
        "elapsed_sec": elapsed_total,
    }


# ---------------------------------------------------------------------------
# Loading + inference (path-less)
# ---------------------------------------------------------------------------
def load_encoder(encoder_ckpt: Union[str, Path], device: str = "auto") -> Dict[str, Any]:
    """Load a head-free METRIC_ENCODER_CKPT into a ready-to-use bundle.

    Returns ``{"model": MetricEncoder(eval), "device": torch.device,
    "metadata": dict, "sha256": str}``.
    """
    ckpt_path = Path(encoder_ckpt)
    if not ckpt_path.is_file():
        raise FileNotFoundError(f"metric encoder checkpoint not found: {ckpt_path}")
    dev = resolve_device(device)
    obj = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    if isinstance(obj, dict) and "state_dict" in obj:
        state_dict = obj["state_dict"]
        metadata = obj.get("metadata", {}) or {}
    elif isinstance(obj, dict):
        state_dict = obj
        metadata = {}
    else:
        raise ValueError(f"unrecognised checkpoint payload type: {type(obj).__name__}")
    if not isinstance(state_dict, dict) or not state_dict:
        raise ValueError("checkpoint contains no state_dict")
    fmt = metadata.get("format")
    if fmt is not None and fmt != ENCODER_FORMAT:
        raise ValueError(f"unsupported encoder format: {fmt!r} (expected {ENCODER_FORMAT!r})")
    arch = metadata.get("arch")
    if arch is not None and arch != ENCODER_ARCH:
        raise ValueError(f"unsupported encoder arch: {arch!r} (expected {ENCODER_ARCH!r})")
    if "embedding_dim" in metadata and int(metadata["embedding_dim"]) != EMBED_DIM:
        raise ValueError(f"unexpected embedding_dim: {metadata['embedding_dim']!r}")
    if "backbone_dim" in metadata and int(metadata["backbone_dim"]) != BACKBONE_DIM:
        raise ValueError(f"unexpected backbone_dim: {metadata['backbone_dim']!r}")
    audit = audit_state_dict(state_dict, metadata=metadata)
    if not audit["passed"]:
        raise ValueError(f"head-strip audit failed on load: {json.dumps(audit, ensure_ascii=False)}")

    model = MetricEncoder(pretrained=False)
    model.load_state_dict(state_dict, strict=True)
    model.to(dev)
    model.eval()
    _configure_inference_precision()
    sha = sha256_file(ckpt_path)
    expected_sha = metadata.get("checkpoint_sha256")
    if expected_sha and str(expected_sha) != sha:
        raise ValueError(
            f"checkpoint sha256 mismatch: metadata says {expected_sha}, file is {sha}"
        )
    metadata = dict(metadata)
    metadata["checkpoint_sha256"] = sha
    return {"model": model, "device": dev, "metadata": metadata, "sha256": sha}


def encode_uint8_array(bundle: Dict[str, Any], rgb_uint8: np.ndarray) -> np.ndarray:
    """Encode a decoded RGB uint8 array -> float32[256] unit vector (path-less)."""
    if not isinstance(bundle, dict) or "model" not in bundle:
        raise TypeError("bundle must be the dict returned by load_encoder()")
    model: nn.Module = bundle["model"]
    dev = bundle.get("device")
    if dev is None:
        try:
            dev = next(model.parameters()).device
        except StopIteration:
            dev = torch.device("cpu")
    dev = torch.device(dev)
    arr = _coerce_rgb_uint8(rgb_uint8)
    _configure_inference_precision()
    x = _uint8_numpy_batch_to_normalized(arr[None, ...], dev)
    model.eval()
    with torch.inference_mode():
        emb = model(x)
    out = emb[0].detach().to(device="cpu", dtype=torch.float32).numpy().astype(np.float32, copy=True)
    return out


def encode_pil_image(bundle: Dict[str, Any], pil_image: Image.Image) -> np.ndarray:
    """Encode a PIL image -> float32[256] unit vector.

    Paths / filenames are never accepted: the input must be an
    ``PIL.Image.Image``; preprocessing is the shared path-less
    ``preprocessing.preprocess_rgb``.
    """
    if isinstance(pil_image, (str, Path, bytes, bytearray)):
        raise TypeError("encode_pil_image expects a PIL.Image.Image, not a path or bytes")
    if not isinstance(pil_image, Image.Image):
        raise TypeError(f"encode_pil_image expects PIL.Image.Image, got {type(pil_image).__name__}")
    rgb = preprocess_rgb(pil_image, size=IMAGE_SIZE)
    return encode_uint8_array(bundle, rgb)


# ---------------------------------------------------------------------------
# Offline deep feature extraction (deep-trained 256-d / deep-frozen 768-d)
# ---------------------------------------------------------------------------
def _canonical_track(track: str) -> str:
    key = str(track).strip().lower().replace("_", "-")
    if key in ("deep-trained", "deep-trained256", "deep-trained-256"):
        return "deep-trained"
    if key in ("deep-frozen", "deep-frozen768", "deep-frozen-768"):
        return "deep-frozen"
    raise ValueError(f"track must be 'deep-trained' or 'deep-frozen', got {track!r}")


def extract_deep_features(
    dataset_root: Union[str, Path],
    manifest_path: Union[str, Path],
    track: str,
    out_dir: Union[str, Path],
    encoder_ckpt: Optional[Union[str, Path]] = None,
    device: str = "auto",
    batch_size: int = 32,
) -> Dict[str, Any]:
    """Extract deep features for every manifest row (manifest order preserved).

    ``deep-trained`` requires ``encoder_ckpt`` (head-free :class:`MetricEncoder`)
    and writes ``features_deep_trained256.bin`` (track_id 3, dim 256, unit norm).
    ``deep-frozen`` uses :class:`FrozenConvNeXtBackbone` and writes
    ``features_deep_frozen768.bin`` (track_id 2, dim 768, raw avgpool features).
    """
    t0 = time.perf_counter()
    canonical_track = _canonical_track(track)
    batch_size = int(batch_size)
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")
    rows = _load_manifest_rows(manifest_path)
    if not rows:
        raise ValueError(f"manifest is empty: {manifest_path}")
    sample_ids = [_row_int(r, "sample_id") for r in rows]
    labels = [_row_int(r, "label_id") for r in rows]
    splits = [_parse_split_code(r) for r in rows]
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    dev = resolve_device(device)
    _configure_inference_precision()

    if canonical_track == "deep-trained":
        if encoder_ckpt is None:
            raise ValueError("extract_deep_features(track='deep-trained') requires encoder_ckpt")
        bundle = load_encoder(encoder_ckpt, device=str(dev))
        model: nn.Module = bundle["model"]
        dim = EMBED_DIM
        track_id = TRACK_DEEP_TRAINED
        bank_name = "features_deep_trained256.bin"
        audit_name = "feature_audit_deep_trained.json"
        encoder_sha = bundle["sha256"]
        forward_mode = "embed"
    else:
        model = build_frozen_baseline(pretrained=True).to(dev).eval()
        dim = BACKBONE_DIM
        track_id = TRACK_DEEP_FROZEN
        bank_name = "features_deep_frozen768.bin"
        audit_name = "feature_audit_deep_frozen.json"
        encoder_sha = None
        forward_mode = "backbone"

    n = len(rows)
    feats_out = np.empty((n, dim), dtype=np.float32)
    from .data_governance import apply_augmentation

    unique_keys: List[str] = []
    seen_keys = set()
    for _row in rows:
        _key = str(_row["rel_image_key"]).strip().replace("\\", "/")
        if _key not in seen_keys:
            seen_keys.add(_key)
            unique_keys.append(_key)
    _workers = max(1, min(8, os.cpu_count() or 1))

    def _load_base(_k: str) -> np.ndarray:
        return np.ascontiguousarray(preprocess_file(Path(dataset_root) / _k, size=IMAGE_SIZE), dtype=np.uint8)

    with concurrent.futures.ThreadPoolExecutor(max_workers=_workers) as _ex:
        _base_list = list(_ex.map(_load_base, unique_keys))
    _base_cache = dict(zip(unique_keys, _base_list))

    def loader(row: Dict[str, Any]) -> np.ndarray:
        key = str(row["rel_image_key"]).strip().replace("\\", "/")
        arr = _base_cache[key]
        tag_raw = row.get("aug_tag", 0)
        tag_text = "" if tag_raw is None else str(tag_raw).strip()
        tag = int(tag_text) if tag_text else 0
        if tag > 0:
            arr = apply_augmentation(arr, tag)
        return np.array(arr, dtype=np.uint8, order="C", copy=True)
    batch: List[np.ndarray] = []
    cursor = 0

    def _flush(batch_images: List[np.ndarray]) -> None:
        nonlocal cursor
        if not batch_images:
            return
        arr = np.stack(batch_images, axis=0)
        x = _uint8_numpy_batch_to_normalized(arr, dev)
        with torch.inference_mode():
            if forward_mode == "embed":
                out = model(x)
            else:
                out = model(x)
        out_np = out.detach().to(device="cpu", dtype=torch.float32).numpy()
        k = out_np.shape[0]
        feats_out[cursor:cursor + k] = out_np
        cursor += k
        batch_images.clear()

    for arr in _prefetch_iter(loader, rows, max_pending=16):
        batch.append(arr)
        if len(batch) >= batch_size:
            _flush(batch)
    _flush(batch)
    if cursor != n:
        raise RuntimeError(f"internal error: encoded {cursor} rows but manifest has {n}")

    audit = audit_feature_bank(
        features=feats_out,
        sample_ids=sample_ids,
        labels=labels,
        splits=splits,
        expected_dim=dim,
        expected_sample_ids=sample_ids,
        track_id=track_id,
    )
    bank_path = out_path / bank_name
    audit_path = out_path / audit_name
    audit_payload = {
        "format": "ROSE_FEATURE_AUDIT_V1",
        "track": canonical_track,
        "track_name": "deep_trained" if canonical_track == "deep-trained" else "deep_frozen",
        "track_id": int(track_id),
        "feat_dim": int(dim),
        "num_samples": int(n),
        "out_bank": bank_name,
        "encoder_ckpt": str(encoder_ckpt) if encoder_ckpt is not None else None,
        "encoder_sha256": encoder_sha,
        "audit": audit,
        "passed": bool(audit["passed"]),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    write_json(audit_path, audit_payload)
    if not audit["passed"]:
        raise FeatureBankError(
            f"feature bank audit failed for track {canonical_track}: "
            f"{json.dumps(audit, ensure_ascii=False)}"
        )
    write_feature_bank(
        path=bank_path,
        sample_ids=sample_ids,
        features=feats_out,
        labels=labels,
        splits=splits,
        track_id=track_id,
    )
    elapsed = float(time.perf_counter() - t0)
    return {
        "track": canonical_track,
        "track_id": int(track_id),
        "out_bank": str(bank_path),
        "audit_json": str(audit_path),
        "audit": audit,
        "num_samples": int(n),
        "feat_dim": int(dim),
        "elapsed_sec": elapsed,
    }


__all__ = [
    "BACKBONE_DIM",
    "EMBED_DIM",
    "IMAGENET_MEAN",
    "IMAGENET_STD",
    "FORBIDDEN_HEAD_TOKENS",
    "ENCODER_FORMAT",
    "ENCODER_VERSION",
    "ENCODER_ARCH",
    "CHECKPOINT_FILENAME",
    "METADATA_FILENAME",
    "HEAD_STRIP_AUDIT_FILENAME",
    "TRAIN_LOG_FILENAME",
    "ARCFACE_SCALE",
    "ARCFACE_MARGIN",
    "SUPCON_TEMPERATURE",
    "SUPCON_WEIGHT",
    "MetricEncoder",
    "FrozenConvNeXtBackbone",
    "ArcFaceHead",
    "SupConLoss",
    "build_metric_encoder",
    "build_frozen_baseline",
    "train_encoder",
    "load_encoder",
    "encode_pil_image",
    "encode_uint8_array",
    "extract_deep_features",
    "extract_state_dict_sha256",
    "compute_class_weights",
    "audit_state_dict",
    "resolve_device",
    "l2_normalize",
]
