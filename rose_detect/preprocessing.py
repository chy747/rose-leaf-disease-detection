"""Unified, path-less rose leaf image decoding and preprocessing.

Both offline feature extraction (deep / traditional) and online single-image
prediction call these functions.  Paths are only used to read bytes; once
``decode_rgb_image`` returns, no path or filename is ever carried forward.
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Union

import numpy as np
from PIL import Image, ImageOps

from .constants import IMAGE_SIZE


class ImageDecodeError(ValueError):
    """Raised when image bytes cannot be decoded into a valid RGB leaf image."""


def read_image_bytes(path: Union[str, Path]) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def decode_rgb_image(data: bytes, min_size: int = 16) -> Image.Image:
    """Decode image bytes -> EXIF-corrected RGB PIL image.

    ``verify()`` and ``load()`` both run so truncated/corrupt files are rejected.
    Alpha / palette channels are stripped by converting to 3-channel RGB.
    """
    if not data:
        raise ImageDecodeError("empty image bytes")
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            im = ImageOps.exif_transpose(im)
            if im.mode != "RGB":
                im = im.convert("RGB")
            w, h = im.size
            if w < min_size or h < min_size:
                raise ImageDecodeError(f"image too small: {w}x{h} (< {min_size}px)")
            return im.copy()
    except ImageDecodeError:
        raise
    except Exception as exc:  # Pillow raises many different exception types
        raise ImageDecodeError(f"cannot decode image: {exc}") from exc


def resize_whole_leaf(img: Image.Image, size: int = IMAGE_SIZE) -> Image.Image:
    """Whole-leaf bilinear resize to (size, size).  CenterCrop is explicitly forbidden."""
    if img.mode != "RGB":
        img = img.convert("RGB")
    return img.resize((size, size), Image.Resampling.BILINEAR)


def preprocess_rgb(img: Image.Image, size: int = IMAGE_SIZE) -> np.ndarray:
    """Path-less unified preprocessing -> uint8 array (size, size, 3), RGB order."""
    return np.asarray(resize_whole_leaf(img, size), dtype=np.uint8)


def preprocess_bytes(data: bytes, size: int = IMAGE_SIZE) -> np.ndarray:
    return preprocess_rgb(decode_rgb_image(data), size=size)


def preprocess_file(path: Union[str, Path], size: int = IMAGE_SIZE) -> np.ndarray:
    return preprocess_bytes(read_image_bytes(path), size=size)


def preprocess_image_for_model(img: Image.Image, size: int = IMAGE_SIZE) -> np.ndarray:
    """Return float32 CHW in [0, 1] (RGB) for torchvision transforms."""
    arr = preprocess_rgb(img, size=size)
    return np.transpose(arr.astype(np.float32) / 255.0, (2, 0, 1))
