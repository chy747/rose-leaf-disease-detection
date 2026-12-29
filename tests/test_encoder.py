"""Unit tests for rose_detect.encoder (SPEC 4.1, 4.2, 7.2, 9, 11.2).

Run directly with::

    python tests/test_encoder.py

The tests cover:
  1. pretrained MetricEncoder structure / shape / dtype / unit-norm / head-free state_dict
  2. all-zero input L2Normalize numerical safety (no NaN)
  3. ArcFaceHead & SupConLoss finiteness, backward, gradients and edge cases
  4. online TRAIN augmentation constraints (reflect padding, bounded colour jitter)
  5. synthetic end-to-end train_encoder(neck-only) export + load_encoder + path independence
  6. synthetic train_encoder(full) two-stage CPU run (stage A warmup + stage B finetune)
  7. extract_deep_features deep-trained (256-d) & deep-frozen (768-d) + feature-bank audit
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import torch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rose_detect import constants, features_io
from rose_detect import encoder as encoder_mod
from rose_detect.data_governance import load_manifest_image, read_manifest
from rose_detect.encoder import (
    BACKBONE_DIM,
    EMBED_DIM,
    FORBIDDEN_HEAD_TOKENS,
    IMAGENET_MEAN,
    IMAGENET_STD,
    ArcFaceHead,
    FrozenConvNeXtBackbone,
    MetricEncoder,
    SupConLoss,
    augment_batch,
    build_frozen_baseline,
    build_metric_encoder,
    compute_class_weights,
    encode_pil_image,
    encode_uint8_array,
    extract_deep_features,
    extract_state_dict_sha256,
    load_encoder,
    l2_normalize,
    train_encoder,
)

REQUIRED_TRAIN_LOG_KEYS = {
    "stage",
    "epoch",
    "loss",
    "arcface_loss",
    "supcon_loss",
    "val_acc",
    "margin_ratio",
    "lr_backbone",
    "lr_neck",
    "elapsed_sec",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _collect_tensor_shapes(obj: Any) -> List[Tuple[int, ...]]:
    shapes: List[Tuple[int, ...]] = []
    if torch.is_tensor(obj):
        shapes.append(tuple(obj.shape))
    elif isinstance(obj, dict):
        for key, value in obj.items():
            shapes.extend(_collect_tensor_shapes(key))
            shapes.extend(_collect_tensor_shapes(value))
    elif isinstance(obj, (list, tuple, set)):
        for value in obj:
            shapes.extend(_collect_tensor_shapes(value))
    return shapes


def _contains_tensor(obj: Any) -> bool:
    if torch.is_tensor(obj):
        return True
    if isinstance(obj, dict):
        return any(_contains_tensor(k) or _contains_tensor(v) for k, v in obj.items())
    if isinstance(obj, (list, tuple, set)):
        return any(_contains_tensor(v) for v in obj)
    return False


def _make_synthetic_dataset(base_dir: Path) -> Tuple[Path, Path, List[Dict[str, Any]]]:
    """5 classes x 3 images (64x64 RGB) + 4 deterministic TRAIN_AUG rows per TRAIN_ORIG.

    Layout: 5 TRAIN_ORIG, 5 VAL, 5 TEST, 20 TRAIN_AUG = 35 manifest rows.
    ``rel_image_key`` is relative to ``dataset_root``; TRAIN_AUG rows share the
    parent original path and carry numeric ``aug_tag`` 1..4 (as produced by
    ``data_governance.prepare_data``).
    """
    dataset_root = base_dir / "dataset"
    dataset_root.mkdir(parents=True, exist_ok=True)
    rng = np.random.RandomState(1234)
    colors = [(45, 25, 25), (140, 40, 120), (190, 160, 50), (40, 170, 50), (90, 120, 160)]
    rows: List[Dict[str, Any]] = []
    sid = 1
    for cls in range(5):
        for j in range(3):
            img = np.zeros((64, 64, 3), dtype=np.uint8)
            img[...] = colors[cls]
            noise = rng.randint(0, 40, size=(64, 64, 3), dtype=np.uint8)
            img = np.clip(img.astype(np.int16) + noise.astype(np.int16), 0, 255).astype(np.uint8)
            img[10:30, 10:30] = np.array(colors[(cls + 1) % 5], dtype=np.uint8)
            img[40:55, 35:50] = np.array(colors[(cls + 2) % 5], dtype=np.uint8)
            rel = f"images/class_{cls}/img_{j}.png"
            path = dataset_root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(img).save(path)
            if j == 0:
                split, tag = "TRAIN_ORIG", "0"
            elif j == 1:
                split, tag = "VAL", "0"
            else:
                split, tag = "TEST", "0"
            rows.append(
                {
                    "sample_id": sid,
                    "display_id": f"R{sid:05d}",
                    "parent_orig_id": 0,
                    "rel_image_key": rel,
                    "label_id": cls,
                    "label_en": constants.EN_NAMES[cls],
                    "label_zh": constants.ZH_NAMES[cls],
                    "split": split,
                    "aug_tag": tag,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "phash64": f"{sid:016x}",
                    "homology_group_id": f"hg{cls}_{j}",
                }
            )
            sid += 1
    originals = list(rows)
    for row in originals:
        if row["split"] != "TRAIN_ORIG":
            continue
        for tag in range(1, 5):
            rows.append(
                {
                    **row,
                    "sample_id": sid,
                    "display_id": f"A{int(row['sample_id']):05d}_{tag}",
                    "parent_orig_id": row["sample_id"],
                    "split": "TRAIN_AUG",
                    "aug_tag": str(tag),
                }
            )
            sid += 1
    manifest_path = base_dir / "manifest.csv"
    with open(manifest_path, "w", encoding="utf-8", newline="\n") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(constants.MANIFEST_COLUMNS)
        for row in rows:
            writer.writerow([row[col] for col in constants.MANIFEST_COLUMNS])
    return dataset_root, manifest_path, rows


# ---------------------------------------------------------------------------
# 1. MetricEncoder structure / output contract
# ---------------------------------------------------------------------------
def test_metric_encoder_structure_and_output():
    assert BACKBONE_DIM == 768
    assert EMBED_DIM == 256
    assert IMAGENET_MEAN == (0.485, 0.456, 0.406)
    assert IMAGENET_STD == (0.229, 0.224, 0.225)
    assert FORBIDDEN_HEAD_TOKENS == (
        "classifier",
        "arcface",
        "fc",
        "logits",
        "logit",
        "class_head",
        "classification_head",
    )

    model = build_metric_encoder(pretrained=True)
    assert isinstance(model, MetricEncoder)
    assert isinstance(model.backbone, torch.nn.Sequential)
    assert hasattr(model, "avgpool")
    assert hasattr(model, "top_norm")
    assert isinstance(model.neck, torch.nn.Sequential)
    assert len(model.neck) == 5
    assert isinstance(model.neck[0], torch.nn.Linear)
    assert (model.neck[0].in_features, model.neck[0].out_features) == (768, 512)
    assert isinstance(model.neck[4], torch.nn.Linear)
    assert (model.neck[4].in_features, model.neck[4].out_features) == (512, 256)
    assert isinstance(model.neck[3], torch.nn.Dropout)
    assert abs(float(model.neck[3].p) - 0.2) < 1e-12

    # No classifier-like submodule anywhere
    for name, _mod in model.named_modules():
        low = name.lower()
        for token in FORBIDDEN_HEAD_TOKENS:
            assert token not in low, f"forbidden token {token!r} in module name {name!r}"

    # No 1000-class linear layer in parameters or modules
    for name, param in model.named_parameters():
        low = name.lower()
        for token in FORBIDDEN_HEAD_TOKENS:
            assert token not in low, f"forbidden token {token!r} in parameter name {name!r}"
        assert tuple(param.shape) not in ((1000, 768), (768, 1000), (5, 256), (256, 5))
    linear_shapes = [(m.in_features, m.out_features) for m in model.modules() if isinstance(m, torch.nn.Linear)]
    assert (768, 512) in linear_shapes
    assert (512, 256) in linear_shapes
    assert all(out_features != 1000 for _, out_features in linear_shapes)

    state_dict = model.state_dict()
    assert len(state_dict) > 100
    for key in state_dict:
        low = key.lower()
        for token in FORBIDDEN_HEAD_TOKENS:
            assert token not in low, f"forbidden token {token!r} in state_dict key {key!r}"
    roots = {key.split(".")[0] for key in state_dict}
    assert roots <= {"backbone", "avgpool", "top_norm", "neck"}, f"unexpected state_dict roots: {roots}"

    total_params = sum(p.numel() for p in model.parameters())
    assert 27_000_000 <= total_params <= 30_000_000, f"unexpected parameter count {total_params}"
    # ConvNeXt-Tiny backbone (without 1000-class layer) + 768->512->256 neck
    assert total_params == 28_346_208

    model.eval()
    x = torch.randn(2, 3, 224, 224)
    with torch.no_grad():
        out = model(x)
        backbone_feats = model.forward_backbone(x)
    assert out.shape == (2, 256)
    assert out.dtype == torch.float32
    assert torch.isfinite(out).all()
    norms = torch.linalg.vector_norm(out, ord=2, dim=1)
    assert bool((norms >= 0.999).all()) and bool((norms <= 1.001).all()), f"norms={norms.tolist()}"
    assert backbone_feats.shape == (2, 768)
    assert backbone_feats.dtype == torch.float32
    assert torch.isfinite(backbone_feats).all()

    # Deterministic state_dict hash helper
    sha1 = extract_state_dict_sha256(state_dict)
    sha2 = extract_state_dict_sha256(state_dict)
    assert isinstance(sha1, str) and len(sha1) == 64 and sha1 == sha2

    # pretrained=False also builds a valid head-free model
    model_no_pre = build_metric_encoder(pretrained=False)
    assert sum(p.numel() for p in model_no_pre.parameters()) == total_params
    model_no_pre.eval()
    with torch.no_grad():
        out_no_pre = model_no_pre(x)
    assert out_no_pre.shape == (2, 256) and torch.isfinite(out_no_pre).all()


# ---------------------------------------------------------------------------
# 2. All-zero input numerical safety
# ---------------------------------------------------------------------------
def test_zero_input_no_nan():
    z = torch.zeros(2, 256)
    n = l2_normalize(z)
    assert torch.isfinite(n).all()
    assert float(n.abs().max()) == 0.0

    z_grad = torch.zeros(2, 256, requires_grad=True)
    l2_normalize(z_grad).sum().backward()
    assert z_grad.grad is not None and torch.isfinite(z_grad.grad).all()

    model = build_metric_encoder(pretrained=True).eval()
    zero_img = torch.zeros(2, 3, 224, 224)
    with torch.no_grad():
        out = model(zero_img)
        bb = model.forward_backbone(zero_img)
    assert torch.isfinite(out).all(), "NaN/Inf on all-zero input"
    assert torch.isfinite(bb).all()
    assert out.shape == (2, 256)
    norms = torch.linalg.vector_norm(out, ord=2, dim=1)
    assert bool((norms >= 0.999).all()) and bool((norms <= 1.001).all())


# ---------------------------------------------------------------------------
# 3. ArcFaceHead & SupConLoss
# ---------------------------------------------------------------------------
def test_arcface_and_supcon_losses():
    torch.manual_seed(0)
    arc = ArcFaceHead()
    assert arc.in_features == 256
    assert arc.num_classes == 5
    assert abs(arc.s - 30.0) < 1e-12
    assert abs(arc.m - 0.30) < 1e-12
    assert isinstance(arc.W, torch.nn.Parameter)
    assert tuple(arc.W.shape) == (5, 256)

    sup = SupConLoss()
    assert abs(sup.temperature - 0.10) < 1e-12

    # inverse-sqrt class weights, mean 1
    cw = compute_class_weights([4, 16, 4, 4, 4])
    assert cw.shape == (5,)
    assert abs(float(cw.mean()) - 1.0) < 1e-5
    assert bool((cw > 0).all())
    assert abs(float(cw[0] / cw[1]) - 2.0) < 1e-5  # (4^-0.5)/(16^-0.5) = 2

    emb = torch.randn(16, 256, requires_grad=True)
    labels = torch.tensor([0, 1, 2, 3, 4] * 3 + [0], dtype=torch.long)
    loss_arc = arc(emb, labels, class_weights=cw)
    loss_sup = sup(emb, labels)
    assert torch.isfinite(loss_arc), f"ArcFace loss not finite: {loss_arc}"
    assert torch.isfinite(loss_sup), f"SupCon loss not finite: {loss_sup}"
    assert float(loss_sup.detach()) > 0.0
    total = loss_arc + 0.3 * loss_sup
    total.backward()
    assert emb.grad is not None and torch.isfinite(emb.grad).all()
    assert float(emb.grad.abs().sum()) > 0.0
    assert arc.W.grad is not None and torch.isfinite(arc.W.grad).all()
    assert float(arc.W.grad.abs().sum()) > 0.0

    # class_weights=None path (computed from batch labels)
    arc.zero_grad(set_to_none=True)
    emb.grad = None
    loss_arc_none = arc(emb, labels)
    assert torch.isfinite(loss_arc_none)
    loss_arc_none.backward()
    assert emb.grad is not None and torch.isfinite(emb.grad).all()

    # acos boundary: all identical embeddings -> cosine == 1 clamped, finite loss + grads
    arc2 = ArcFaceHead()
    emb_dup = torch.ones(6, 256, requires_grad=True)
    l_dup = arc2(emb_dup, torch.tensor([0, 0, 1, 1, 2, 2]))
    assert torch.isfinite(l_dup)
    l_dup.backward()
    assert torch.isfinite(emb_dup.grad).all()
    assert torch.isfinite(arc2.W.grad).all()

    # SupCon all-unique labels: differentiable zero
    f_np = torch.randn(4, 256, requires_grad=True)
    l_np = sup(f_np, torch.tensor([0, 1, 2, 3]))
    assert float(l_np.detach()) == 0.0
    assert l_np.requires_grad
    l_np.backward()
    assert torch.isfinite(f_np.grad).all()
    assert float(f_np.grad.abs().max()) == 0.0

    # SupCon single sample: differentiable zero
    f_one = torch.randn(1, 256, requires_grad=True)
    l_one = sup(f_one, torch.tensor([0]))
    assert float(l_one.detach()) == 0.0 and l_one.requires_grad
    l_one.backward()
    assert torch.isfinite(f_one.grad).all()

    # SupCon known-value check: 2 same-class duplicate vectors + 1 orthogonal singleton.
    # loss = log(1 + exp(-1/tau)) = log(1 + exp(-10)) for the two valid rows.
    e = torch.zeros(3, 8)
    e[0, 0] = 1.0
    e[1, 0] = 1.0
    e[2, 1] = 1.0
    e.requires_grad_(True)
    l_val = sup(e, torch.tensor([0, 0, 1]))
    expected = float(torch.log1p(torch.exp(torch.tensor(-10.0))))
    assert abs(float(l_val.detach()) - expected) < 1e-6, f"{float(l_val.detach())} vs {expected}"
    l_val.backward()
    assert torch.isfinite(e.grad).all()

    # SupCon identical same-class samples only -> loss == 0
    same = torch.ones(2, 8, requires_grad=True)
    l_same = sup(same, torch.tensor([1, 1]))
    assert abs(float(l_same.detach())) < 1e-6


# ---------------------------------------------------------------------------
# 4. Online augmentation constraints
# ---------------------------------------------------------------------------
def test_online_augmentation_constraints():
    torch.manual_seed(0)
    x = torch.rand(8, 3, 64, 64)
    g1 = torch.Generator().manual_seed(42)
    g2 = torch.Generator().manual_seed(42)
    a1 = augment_batch(x, g1)
    a2 = augment_batch(x, g2)
    assert a1.shape == x.shape
    assert torch.isfinite(a1).all()
    assert float(a1.min()) >= 0.0 and float(a1.max()) <= 1.0
    assert torch.equal(a1, a2), "augmentation must be deterministic for a fixed generator seed"

    # Reflection padding (not zero fill): a constant mid-gray image must stay mid-gray
    # (no black corners introduced by rotation).
    const = torch.full((4, 3, 32, 32), 0.5)
    aug_const = augment_batch(const, torch.Generator().manual_seed(7))
    assert float(aug_const.min()) > 0.35, f"possible black corner: min={float(aug_const.min())}"
    assert float(aug_const.max()) < 0.65

    # Hue jitter bound <= 0.02: pure red stays overwhelmingly red-dominant.
    red = torch.zeros(1, 3, 8, 8)
    red[:, 0] = 1.0
    shifted = encoder_mod._adjust_hue_batch(red, torch.tensor([0.02]))
    assert shifted.shape == red.shape and torch.isfinite(shifted).all()
    assert float(shifted[0, 0].mean()) > 0.9, "hue shift too large"
    assert float(shifted.min()) >= 0.0 and float(shifted.max()) <= 1.0

    # HSV roundtrip matches torch reference values.
    rgb = torch.rand(2, 3, 16, 16)
    roundtrip = encoder_mod._hsv_to_rgb_torch(encoder_mod._rgb_to_hsv_torch(rgb))
    assert float((rgb - roundtrip).abs().max()) < 1e-5


# ---------------------------------------------------------------------------
# 5. train_encoder(neck-only) end-to-end on a tiny synthetic dataset
# ---------------------------------------------------------------------------
def test_train_encoder_neck_only_export_and_inference():
    with tempfile.TemporaryDirectory(prefix="rose_enc_neck_") as td:
        base = Path(td)
        dataset_root, manifest_path, rows = _make_synthetic_dataset(base)
        out_dir = base / "work"

        result = train_encoder(
            dataset_root,
            manifest_path,
            out_dir,
            seed=42,
            train_mode="neck-only",
            epochs_warmup=1,
            epochs_finetune=1,
            batch_size=8,
            progress=False,
        )

        models_dir = out_dir / "models"
        ckpt_path = models_dir / "metric_encoder_convnext_tiny.pt"
        metadata_path = models_dir / "metric_encoder_metadata.json"
        audit_path = models_dir / "head_strip_audit.json"
        log_path = models_dir / "train_log.json"
        for artifact in (ckpt_path, metadata_path, audit_path, log_path):
            assert artifact.is_file(), f"missing artifact: {artifact}"

        # ---------------- metadata contract ----------------
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        assert metadata["format"] == "ROSE_METRIC_ENCODER_V1"
        assert metadata["arch"] == "convnext_tiny"
        assert metadata["version"] == "1.0.0"
        assert metadata["embedding_dim"] == 256
        assert metadata["backbone_dim"] == 768
        assert metadata["train_mode"] == "neck-only"
        assert metadata["seed"] == 42
        assert metadata["epochs_warmup"] == 1
        assert metadata["epochs_finetune"] == 1
        assert metadata["train_rows"] == 25
        assert metadata["val_rows"] == 5
        assert metadata["test_rows_excluded_from_training"] == 5
        assert metadata["train_rows"] + metadata["val_rows"] + metadata["test_rows_excluded_from_training"] == len(rows)
        assert metadata["test_rows_used_for_training"] is False
        assert metadata["test_rows_used_for_early_stopping"] is False
        assert metadata["preprocess"] == {
            "image_size": 224,
            "resize": "bilinear",
            "center_crop": False,
            "color": "RGB",
            "normalize_mean": [0.485, 0.456, 0.406],
            "normalize_std": [0.229, 0.224, 0.225],
        }
        assert metadata["num_backbone_params"] > 27_000_000
        assert metadata["num_neck_params"] == 526_080
        assert metadata["num_params_total"] == metadata["num_backbone_params"] + metadata["num_neck_params"]
        assert metadata["checkpoint_sha256"] == features_io.sha256_file(ckpt_path)
        assert isinstance(metadata["created_at"], str) and len(metadata["created_at"]) > 0
        assert metadata["head_strip_audit"]["passed"] is True
        assert metadata["head_strip_audit"]["violations"] == []
        assert metadata["head_strip_audit"]["forbidden_tokens"] == list(FORBIDDEN_HEAD_TOKENS)
        assert metadata["head_strip_audit"]["checked_keys"] == list(torch.load(ckpt_path, map_location="cpu", weights_only=True)["state_dict"].keys())
        assert 1 <= metadata["best_epoch"] <= 2
        assert 0.0 <= metadata["best_val_acc"] <= 1.0
        assert math.isfinite(metadata["best_val_margin_ratio"])
        assert not _contains_tensor(metadata), "metadata must never contain tensors / head weights"

        # ---------------- head-strip audit json ----------------
        audit = json.loads(audit_path.read_text(encoding="utf-8"))
        assert audit["passed"] is True
        assert audit["violations"] == []
        assert audit["forbidden_tokens"] == list(FORBIDDEN_HEAD_TOKENS)
        assert audit["violating_tensors"] == []
        assert audit["forbidden_modules"] == []
        assert audit["metadata_contains_tensor"] is False
        assert audit["checkpoint_sha256"] == metadata["checkpoint_sha256"]

        # ---------------- checkpoint static inspection ----------------
        payload = torch.load(ckpt_path, map_location="cpu", weights_only=True)
        assert payload["format"] == "ROSE_METRIC_ENCODER_V1"
        sd = payload["state_dict"]
        assert isinstance(sd, dict) and len(sd) == len(audit["checked_keys"])
        assert set(sd.keys()) == set(audit["checked_keys"])
        for key in sd:
            low = key.lower()
            for token in FORBIDDEN_HEAD_TOKENS:
                assert token not in low, f"forbidden token {token!r} in saved key {key!r}"
        # No 5-class ArcFace weights (or 1000-class head) anywhere in the checkpoint.
        all_shapes = _collect_tensor_shapes(payload)
        assert (5, 256) not in all_shapes
        assert (256, 5) not in all_shapes
        assert (1000, 768) not in all_shapes
        assert (768, 1000) not in all_shapes
        assert not _contains_tensor(payload.get("metadata", {}))
        saved_params = sum(t.numel() for t in sd.values() if torch.is_tensor(t))
        assert saved_params == metadata["num_params_total"]

        # ---------------- load_encoder bundle ----------------
        bundle = load_encoder(ckpt_path, device="auto")
        assert set(bundle.keys()) >= {"model", "device", "metadata", "sha256"}
        assert isinstance(bundle["model"], MetricEncoder)
        assert bundle["model"].training is False
        assert isinstance(bundle["device"], torch.device)
        assert bundle["sha256"] == features_io.sha256_file(ckpt_path)
        assert bundle["metadata"]["format"] == "ROSE_METRIC_ENCODER_V1"
        assert bundle["metadata"]["embedding_dim"] == 256
        assert bundle["metadata"]["checkpoint_sha256"] == bundle["sha256"]

        sample_path = dataset_root / rows[0]["rel_image_key"]
        with Image.open(sample_path) as im:
            im.load()
            pil_ref = im.convert("RGB").copy()
        vec = encode_pil_image(bundle, pil_ref)
        assert isinstance(vec, np.ndarray)
        assert vec.shape == (256,)
        assert vec.dtype == np.float32
        assert np.isfinite(vec).all()
        norm = float(np.linalg.norm(vec))
        assert 0.999 <= norm <= 1.001, f"embedding norm {norm} outside [0.999, 1.001]"

        vec_arr = encode_uint8_array(bundle, np.asarray(pil_ref, dtype=np.uint8))
        assert vec_arr.shape == (256,) and vec_arr.dtype == np.float32
        assert float(np.max(np.abs(vec - vec_arr))) < 1e-6

        # Path independence: identical bytes copied to deceptive names / directories.
        raw_bytes = sample_path.read_bytes()
        deceptive_paths = [
            base / "deceptive" / "Dry Leaf" / "black_spot.png",
            base / "deceptive" / "Healthy Leaf" / "insect_hole_copy.png",
            base / "other" / "renamed.png",
        ]
        for p in deceptive_paths:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw_bytes)
            with Image.open(p) as im:
                im.load()
                v = encode_pil_image(bundle, im.convert("RGB"))
            assert float(np.max(np.abs(v - vec))) < 1e-6, f"path-dependent output for {p}"
            assert np.array_equal(v, vec) or float(np.max(np.abs(v - vec))) < 1e-6

        # Only PIL images are accepted (no path strings).
        try:
            encode_pil_image(bundle, str(sample_path))
            raise AssertionError("encode_pil_image must reject path strings")
        except TypeError:
            pass

        # CPU bundle also works (cross-device compatibility).
        bundle_cpu = load_encoder(ckpt_path, device="cpu")
        assert bundle_cpu["device"].type == "cpu"
        vec_cpu = encode_pil_image(bundle_cpu, pil_ref)
        assert vec_cpu.shape == (256,) and vec_cpu.dtype == np.float32
        assert 0.999 <= float(np.linalg.norm(vec_cpu)) <= 1.001

        # ---------------- train_log contract ----------------
        log = json.loads(log_path.read_text(encoding="utf-8"))
        assert isinstance(log, list) and len(log) == 2
        for record in log:
            assert REQUIRED_TRAIN_LOG_KEYS <= set(record.keys())
            assert record["stage"] == "neck_only"
            assert math.isfinite(record["loss"])
            assert math.isfinite(record["arcface_loss"])
            assert math.isfinite(record["supcon_loss"])
            assert 0.0 <= record["val_acc"] <= 1.0
            assert math.isfinite(record["margin_ratio"])
            assert record["lr_backbone"] == 0.0
            assert record["elapsed_sec"] >= 0.0
        assert [r["epoch"] for r in log] == [1, 2]
        assert abs(log[0]["lr_neck"] - 1e-3) < 1e-12
        assert abs(log[1]["lr_neck"] - 5e-4) < 1e-12

        # TEST samples never entered training or validation caches.
        test_ids = {int(r["sample_id"]) for r in rows if r["split"] == "TEST"}
        train_ids = {int(r["sample_id"]) for r in rows if r["split"] in ("TRAIN_ORIG", "TRAIN_AUG")}
        val_ids = {int(r["sample_id"]) for r in rows if r["split"] == "VAL"}
        cache_dir = out_dir / "cache"
        train_cache = torch.load(cache_dir / "neck_only_train_feats.pt", map_location="cpu", weights_only=True)
        val_cache = torch.load(cache_dir / "neck_only_val_feats.pt", map_location="cpu", weights_only=True)
        assert train_cache["features"].shape == (25, 768)
        assert val_cache["features"].shape == (5, 768)
        cache_train_ids = {int(x) for x in train_cache["sample_ids"].tolist()}
        cache_val_ids = {int(x) for x in val_cache["sample_ids"].tolist()}
        assert cache_train_ids == train_ids
        assert cache_val_ids == val_ids
        assert cache_train_ids.isdisjoint(test_ids)
        assert cache_val_ids.isdisjoint(test_ids)

        # Return value mirrors metadata.
        assert result["train_rows"] == 25
        assert result["val_rows"] == 5
        assert result["test_rows_excluded_from_training"] == 5
        assert result["best_epoch"] == metadata["best_epoch"]
        assert result["best_val_acc"] == metadata["best_val_acc"]
        assert result["head_strip_audit"]["passed"] is True


# ---------------------------------------------------------------------------
# 6. train_encoder(full) two-stage CPU run on a tiny synthetic dataset
# ---------------------------------------------------------------------------
def test_train_encoder_full_mode_cpu():
    with tempfile.TemporaryDirectory(prefix="rose_enc_full_") as td:
        base = Path(td)
        dataset_root, manifest_path, rows = _make_synthetic_dataset(base)
        out_dir = base / "work"
        result = train_encoder(
            dataset_root,
            manifest_path,
            out_dir,
            seed=42,
            device="cpu",
            train_mode="full",
            epochs_warmup=1,
            epochs_finetune=1,
            batch_size=8,
            progress=False,
        )
        models_dir = out_dir / "models"
        log = json.loads((models_dir / "train_log.json").read_text(encoding="utf-8"))
        assert [r["stage"] for r in log] == ["warmup", "finetune"]
        assert REQUIRED_TRAIN_LOG_KEYS <= set(log[0].keys())
        assert log[0]["lr_backbone"] == 0.0
        assert abs(log[0]["lr_neck"] - 1e-3) < 1e-12
        assert abs(log[1]["lr_backbone"] - 1e-4) < 1e-12
        assert abs(log[1]["lr_neck"] - 5e-4) < 1e-12
        metadata = json.loads((models_dir / "metric_encoder_metadata.json").read_text(encoding="utf-8"))
        assert metadata["train_mode"] == "full"
        assert metadata["device"] == "cpu"
        assert metadata["train_rows"] == 25
        assert metadata["val_rows"] == 5
        assert metadata["test_rows_excluded_from_training"] == 5
        assert result["head_strip_audit"]["passed"] is True
        # Stage A only trains the neck; Stage B unfreezes features[4:] + top_norm.
        bundle = load_encoder(result["checkpoint"], device="cpu")
        with Image.open(dataset_root / rows[0]["rel_image_key"]) as im:
            im.load()
            vec = encode_pil_image(bundle, im.convert("RGB"))
        assert vec.shape == (256,) and vec.dtype == np.float32
        assert 0.999 <= float(np.linalg.norm(vec)) <= 1.001


# ---------------------------------------------------------------------------
# 7. extract_deep_features: deep-trained 256-d and deep-frozen 768-d
# ---------------------------------------------------------------------------
def test_extract_deep_features_feature_banks():
    with tempfile.TemporaryDirectory(prefix="rose_enc_extract_") as td:
        base = Path(td)
        dataset_root, manifest_path, rows = _make_synthetic_dataset(base)
        parsed_rows = read_manifest(manifest_path)
        assert len(parsed_rows) == len(rows)
        assert parsed_rows[0]["split"] == "TRAIN_ORIG"

        # Tiny neck-only encoder trained on CPU for the deep-trained track.
        train_res = train_encoder(
            dataset_root,
            manifest_path,
            base / "train_work",
            seed=42,
            device="cpu",
            train_mode="neck-only",
            epochs_warmup=1,
            epochs_finetune=1,
            batch_size=8,
            progress=False,
        )
        ckpt = train_res["checkpoint"]
        out_dir = base / "features"
        expected_ids = [int(r["sample_id"]) for r in rows]
        split_map = {"TRAIN_ORIG": 0, "VAL": 1, "TEST": 2, "TRAIN_AUG": 3}
        expected_labels = [int(r["label_id"]) for r in rows]
        expected_splits = [split_map[r["split"]] for r in rows]

        # ---- deep-trained (256-d, track_id 3) ----
        res_tr = extract_deep_features(
            dataset_root,
            manifest_path,
            "deep-trained",
            out_dir,
            encoder_ckpt=ckpt,
            device="auto",
            batch_size=16,
        )
        assert res_tr["track"] == "deep-trained"
        assert Path(res_tr["out_bank"]).name == "features_deep_trained256.bin"
        assert Path(res_tr["audit_json"]).name == "feature_audit_deep_trained.json"
        assert res_tr["num_samples"] == len(rows)
        assert res_tr["feat_dim"] == 256
        assert res_tr["audit"]["passed"] is True
        assert res_tr["elapsed_sec"] >= 0.0
        assert Path(res_tr["out_bank"]).is_file()
        assert Path(res_tr["audit_json"]).is_file()

        bank_tr = features_io.read_feature_bank(res_tr["out_bank"])
        assert bank_tr["track_id"] == 3
        assert bank_tr["feat_dim"] == 256
        assert bank_tr["num_samples"] == len(rows)
        assert bank_tr["sample_ids"].tolist() == expected_ids
        assert bank_tr["labels"].tolist() == expected_labels
        assert bank_tr["splits"].tolist() == expected_splits
        assert bank_tr["features"].dtype == np.float32
        assert np.isfinite(bank_tr["features"]).all()
        norms_tr = np.linalg.norm(bank_tr["features"].astype(np.float64), axis=1)
        assert float(norms_tr.min()) >= 0.999 and float(norms_tr.max()) <= 1.001

        audit_tr = json.loads(Path(res_tr["audit_json"]).read_text(encoding="utf-8"))
        assert audit_tr["passed"] is True
        assert audit_tr["track_id"] == 3
        assert audit_tr["feat_dim"] == 256
        assert audit_tr["num_samples"] == len(rows)
        check_names = {c["name"] for c in audit_tr["audit"]["checks"]}
        assert {
            "row_count_matches_manifest",
            "sample_id_unique",
            "dim_matches_nominal",
            "no_nan_or_inf",
            "no_zero_norm_rows",
        } <= check_names
        assert all(c["passed"] for c in audit_tr["audit"]["checks"])

        # Online single-image path matches the offline bank (< 1e-5).
        bundle = load_encoder(ckpt, device="auto")
        for row_idx in (0, 5, 10, 25):
            arr = load_manifest_image(dataset_root, rows[row_idx])
            online = encode_pil_image(bundle, Image.fromarray(arr))
            diff = float(np.max(np.abs(online - bank_tr["features"][row_idx])))
            assert diff < 1e-5, f"online/offline mismatch at row {row_idx}: {diff}"

        # ---- deep-frozen (768-d, track_id 2), alias "deep_frozen" accepted ----
        res_fr = extract_deep_features(
            dataset_root,
            manifest_path,
            "deep_frozen",
            out_dir,
            device="auto",
            batch_size=16,
        )
        assert res_fr["track"] == "deep-frozen"
        assert Path(res_fr["out_bank"]).name == "features_deep_frozen768.bin"
        assert Path(res_fr["audit_json"]).name == "feature_audit_deep_frozen.json"
        assert res_fr["num_samples"] == len(rows)
        assert res_fr["feat_dim"] == 768
        assert res_fr["audit"]["passed"] is True

        bank_fr = features_io.read_feature_bank(res_fr["out_bank"])
        assert bank_fr["track_id"] == 2
        assert bank_fr["feat_dim"] == 768
        assert bank_fr["num_samples"] == len(rows)
        assert bank_fr["sample_ids"].tolist() == expected_ids
        assert bank_fr["labels"].tolist() == expected_labels
        assert bank_fr["splits"].tolist() == expected_splits
        assert np.isfinite(bank_fr["features"]).all()
        norms_fr = np.linalg.norm(bank_fr["features"].astype(np.float64), axis=1)
        assert bool((norms_fr > 1e-8).all())

        audit_fr = json.loads(Path(res_fr["audit_json"]).read_text(encoding="utf-8"))
        assert audit_fr["passed"] is True
        assert audit_fr["track_id"] == 2
        assert audit_fr["feat_dim"] == 768
        assert all(c["passed"] for c in audit_fr["audit"]["checks"])

        # deep-trained requires encoder_ckpt
        try:
            extract_deep_features(dataset_root, manifest_path, "deep-trained", out_dir)
            raise AssertionError("deep-trained without encoder_ckpt must raise ValueError")
        except ValueError:
            pass

        # frozen baseline module itself has no classifier and no trainable params
        frozen = build_frozen_baseline(pretrained=False)
        assert isinstance(frozen, FrozenConvNeXtBackbone)
        assert all(not p.requires_grad for p in frozen.parameters())
        for name, _mod in frozen.named_modules():
            for token in FORBIDDEN_HEAD_TOKENS:
                assert token not in name.lower()
        for key in frozen.state_dict():
            for token in FORBIDDEN_HEAD_TOKENS:
                assert token not in key.lower()
        frozen.eval()
        with torch.no_grad():
            frozen_out = frozen(torch.zeros(1, 3, 224, 224))
        assert frozen_out.shape == (1, 768) and torch.isfinite(frozen_out).all()


TESTS = [
    test_metric_encoder_structure_and_output,
    test_zero_input_no_nan,
    test_arcface_and_supcon_losses,
    test_online_augmentation_constraints,
    test_train_encoder_neck_only_export_and_inference,
    test_train_encoder_full_mode_cpu,
    test_extract_deep_features_feature_banks,
]


if __name__ == "__main__":
    t_all = time.perf_counter()
    passed = 0
    failed = 0
    for fn in TESTS:
        t0 = time.perf_counter()
        try:
            fn()
        except Exception:
            failed += 1
            print(f"[FAIL] {fn.__name__} ({time.perf_counter() - t0:.2f}s)")
            traceback.print_exc()
        else:
            passed += 1
            print(f"[PASS] {fn.__name__} ({time.perf_counter() - t0:.2f}s)")
    total = time.perf_counter() - t_all
    print(f"TOTAL: {passed} passed, {failed} failed in {total:.2f}s")
    sys.exit(0 if failed == 0 else 1)
