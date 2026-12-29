#!/usr/bin/env python3
"""Measure contiguous vs channels_last inference for the ConvNeXt-Tiny metric encoder.

This is an empirical probe only: it never modifies the model weights or the
default inference layout. It exists so the negative result recorded in
docs/OPTIMIZATION_REPORT.md can be reproduced from an artifact.

Usage::

    python scripts/eval_channels_last.py --artifacts artifacts \
        --out artifacts/optimization/channels_last_probe.json
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _time_ms(fn, warmup: int, iters: int, cuda: bool) -> List[float]:
    import torch

    for _ in range(warmup):
        fn()
    if cuda:
        torch.cuda.synchronize()
    out: List[float] = []

    for _ in range(iters):
        t0 = time.perf_counter()
        fn()
        if cuda:
            torch.cuda.synchronize()
        out.append((time.perf_counter() - t0) * 1000.0)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="contiguous vs channels_last encoder inference probe")
    ap.add_argument("--artifacts", default="artifacts")
    ap.add_argument("--out", default=None)
    ap.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
    args = ap.parse_args(argv)

    import torch

    from rose_detect.encoder import load_encoder, resolve_device

    artifacts = Path(args.artifacts)
    out_path = Path(args.out) if args.out else artifacts / "optimization" / "channels_last_probe.json"
    ckpt = artifacts / "train_encoder" / "models" / "metric_encoder_convnext_tiny.pt"
    bundle = load_encoder(ckpt, device=args.device)
    model = bundle["model"]
    dev = resolve_device(args.device)
    is_cuda = dev.type == "cuda"

    torch.manual_seed(42)
    x = torch.randn(64, 3, 224, 224, device=dev)

    def measure(memory_format, batch_size: int, warmup: int, iters: int) -> Dict[str, Any]:
        model.to(memory_format=memory_format)
        xb = x[:batch_size].to(memory_format=memory_format)
        model.eval()
        trials = _time_ms(lambda: model(xb), warmup, iters, is_cuda)
        return {
            "memory_format": str(memory_format),
            "batch_size": int(batch_size),
            "warmup": int(warmup),
            "iters": int(iters),
            "trials_ms": trials,
            "median_ms": float(statistics.median(trials)),
            "mean_ms": float(statistics.mean(trials)),
        }

    b64_contig = measure(torch.contiguous_format, 64, 3, 10)
    b64_cl = measure(torch.channels_last, 64, 3, 10)
    b1_contig = measure(torch.contiguous_format, 1, 5, 50)
    b1_cl = measure(torch.channels_last, 1, 5, 50)

    # Output equivalence check (informational: both layouts compute the same embedding up to FP order).
    model.to(memory_format=torch.contiguous_format)
    with torch.no_grad():
        y_contig = model(x.contiguous())
        model.to(memory_format=torch.channels_last)
        y_cl = model(x.to(memory_format=torch.channels_last))
    max_abs_diff = float((y_contig - y_cl).abs().max().item())
    model.to(memory_format=torch.contiguous_format)

    b64_speedup = b64_contig["median_ms"] / b64_cl["median_ms"] if b64_cl["median_ms"] > 0 else None
    b1_speedup = b1_contig["median_ms"] / b1_cl["median_ms"] if b1_cl["median_ms"] > 0 else None
    improved = (
        b64_cl["median_ms"] < b64_contig["median_ms"] and b1_cl["median_ms"] < b1_contig["median_ms"]
    )
    summary = {
        "experiment": "channels_last_probe",
        "encoder_ckpt": str(ckpt),
        "device": str(dev),
        "torch_version": torch.__version__,
        "cuda_device_name": torch.cuda.get_device_name(dev) if is_dev_cuda(torch, dev) else None,
        "input_shape": [64, 3, 224, 224],
        "output_shape": list(y_contig.shape),
        "output_max_abs_diff_channels_last_vs_contiguous": max_abs_diff,
        "batch_64": {"contiguous": b64_contig, "channels_last": b64_cl, "speedup_contiguous_over_channels_last": b64_speedup},
        "batch_1": {"contiguous": b1_contig, "channels_last": b1_cl, "speedup_contiguous_over_channels_last": b1_speedup},
        "conclusions": {
            "channels_last_faster_on_both_batch_sizes": bool(improved),
            "decision": "keep default contiguous format (channels_last shows no consistent gain)"
            if not improved
            else "channels_last faster on both batch sizes; review before adopting",
        },
    }
    _write_json(out_path, summary)
    print(
        "[channels_last] batch=64 contiguous=%.3f ms channels_last=%.3f ms speedup=%.3fx"
        % (b64_contig["median_ms"], b64_cl["median_ms"], b64_speedup or 0.0)
    )
    print(
        "[channels_last] batch=1  contiguous=%.3f ms channels_last=%.3f ms speedup=%.3fx"
        % (b1_contig["median_ms"], b1_cl["median_ms"], b1_speedup or 0.0)
    )
    print(
        "[channels_last] output max abs diff=%.6e decision=%s"
        % (max_abs_diff, summary["conclusions"]["decision"])
    )
    print(json.dumps({"out": str(out_path), "conclusions": summary["conclusions"]}, ensure_ascii=False))
    return 0


def is_dev_cuda(torch_mod, dev) -> bool:
    return bool(getattr(dev, "type", "") == "cuda" and torch_mod.cuda.is_available())


if __name__ == "__main__":
    raise SystemExit(main())
