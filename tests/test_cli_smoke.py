#!/usr/bin/env python3
"""End-to-end CLI smoke test for the 9 ``rose_detect`` subcommands.

Run with::

    python tests\\test_cli_smoke.py

Every subcommand is executed as a real ``python -m rose_detect <subcommand> ...``
subprocess with ``cwd`` set to the repository root.  The orchestration layer in
turn drives the real native ``build/rose_engine.exe``.  A temporary synthetic
dataset (5 classes x 8 images, 64x64 RGB) is generated inside a
``tempfile.TemporaryDirectory`` so nothing outside the temp dir is written.
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

PYTHON = sys.executable
REPO = Path(__file__).resolve().parent.parent

ORIGINAL_DIR = "Original_Rose_leaf_Disease_Dataset"
CLASS_NAMES = [
    "Black Spot",
    "Downy Mildew",
    "Dry Leaf",
    "Healthy Leaf",
    "Insect Hole",
]
IMAGES_PER_CLASS = 8
IMAGE_SIZE = 64
DIAG_LIMIT = 2000

_YY, _XX = np.mgrid[0:IMAGE_SIZE, 0:IMAGE_SIZE]


def _disc(cx: int, cy: int, r: int) -> np.ndarray:
    return (_XX - cx) ** 2 + (_YY - cy) ** 2 <= r * r


def make_class_image(label_id: int, index: int) -> np.ndarray:
    """Return a 64x64 RGB uint8 image with a class-specific colour/pattern."""
    rng = np.random.default_rng(7000 + label_id * 131 + index)
    img = np.zeros((IMAGE_SIZE, IMAGE_SIZE, 3), dtype=np.float32)

    if label_id == 0:
        # Black Spot: green leaf + dark brown/black spots with yellow halo.
        img[...] = (48, 128, 52)
        for _ in range(10):
            cx, cy = (int(v) for v in rng.integers(6, IMAGE_SIZE - 6, size=2))
            r = int(rng.integers(3, 7))
            img[_disc(cx, cy, r + 2)] = (196, 186, 60)
            img[_disc(cx, cy, r)] = (22, 12, 6)
    elif label_id == 1:
        # Downy Mildew: purple/magenta leaf + pale grey-white patches.
        img[...] = (140, 42, 122)
        for _ in range(7):
            cx, cy = (int(v) for v in rng.integers(5, IMAGE_SIZE - 5, size=2))
            rx, ry = (int(v) for v in rng.integers(5, 11, size=2))
            mask = ((_XX - cx) / float(rx)) ** 2 + ((_YY - cy) / float(ry)) ** 2 <= 1.0
            img[mask] = (214, 206, 226)
    elif label_id == 2:
        # Dry Leaf: yellow-brown blade + dark brown veins/dry streaks.
        img[...] = (198, 154, 44)
        for _ in range(12):
            cx, cy = (int(v) for v in rng.integers(4, IMAGE_SIZE - 4, size=2))
            if rng.random() < 0.5:
                img[max(0, cy - 1):cy + 2, :] = (112, 68, 22)
            else:
                img[:, max(0, cx - 1):cx + 2] = (112, 68, 22)
    elif label_id == 3:
        # Healthy Leaf: uniform bright green + light green veins.
        img[...] = (44, 172, 58)
        img[30:34, :] = (96, 206, 92)
        img[:, 30:34] = (96, 206, 92)
        for off in (-22, 22):
            img[max(0, 32 + off - 1):32 + off + 1, :] = (78, 196, 80)
    else:
        # Insect Hole: muted green + white holes with dark rims.
        img[...] = (62, 122, 94)
        for _ in range(8):
            cx, cy = (int(v) for v in rng.integers(5, IMAGE_SIZE - 5, size=2))
            r = int(rng.integers(3, 7))
            img[_disc(cx, cy, r + 1)] = (26, 24, 18)
            img[_disc(cx, cy, r)] = (248, 248, 248)

    jitter = rng.integers(-12, 13, size=3)
    img = img + jitter[None, None, :]
    img = img + rng.integers(-18, 19, size=(IMAGE_SIZE, IMAGE_SIZE, 3))
    return np.clip(img, 0, 255).astype(np.uint8)


def build_synthetic_dataset(dataset_root: Path) -> None:
    """Create 5 classes x 8 images under ``Original_Rose_leaf_Disease_Dataset``.

    Class 0's Test directory is the misspelled ``Black Sport`` (must map to 0).
    A non-original ``Precessed_Rose_Leaf_Dataset`` is also created and must
    never be mixed into the manifest.
    """
    original_root = dataset_root / ORIGINAL_DIR
    for cid, cname in enumerate(CLASS_NAMES):
        test_dir = "Black Sport" if cid == 0 else cname
        for idx in range(IMAGES_PER_CLASS):
            arr = make_class_image(cid, idx)
            if idx < 5:
                rel = Path("Train") / cname / f"class_{cid}_{idx:02d}.jpg"
            else:
                rel = Path("Test") / test_dir / f"class_{cid}_{idx:02d}.jpg"
            out = original_root / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(arr).save(out, format="JPEG", quality=95)

    variant_root = dataset_root / "Precessed_Rose_Leaf_Dataset"
    for cid, cname in enumerate(CLASS_NAMES):
        arr = make_class_image(cid, 99)
        out = variant_root / "Train" / cname / f"precessed_{cid}.jpg"
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(arr).save(out, format="JPEG", quality=95)


def _clip(text: Optional[str]) -> str:
    return (text or "")[:DIAG_LIMIT]


def run_cli(args: List[Any], timeout: float = 600.0) -> subprocess.CompletedProcess:
    """Run ``python -m rose_detect <args>`` as a real subprocess."""
    cmd = [PYTHON, "-m", "rose_detect"] + [str(a) for a in args]
    return subprocess.run(
        cmd,
        cwd=str(REPO),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


class CliSmokeTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="rose_cli_smoke_")
        cls.tmp = Path(cls._tmp.name)
        cls.dataset_root = cls.tmp / "ros"
        build_synthetic_dataset(cls.dataset_root)

        cls.work_data = cls.tmp / "work_data"
        cls.enc = cls.tmp / "enc"
        cls.features = cls.tmp / "features"
        cls.validate_dir = cls.tmp / "validate"
        cls.exp1 = cls.tmp / "exp1"
        cls.exp2 = cls.tmp / "exp2"
        cls.po = cls.tmp / "po"
        cls.pb = cls.tmp / "pb"
        cls.evidence = cls.tmp / "evidence"

        cls.manifest = cls.work_data / "split_manifest.csv"
        cls.ckpt = cls.enc / "models" / "metric_encoder_convnext_tiny.pt"
        cls.trad_bank = (
            cls.features / "traditional" / "features_traditional64.bin"
        )
        cls.deep_trained_bank = (
            cls.features / "deep_trained" / "features_deep_trained256.bin"
        )
        cls.deep_frozen_bank = (
            cls.features / "deep_frozen" / "features_deep_frozen768.bin"
        )
        cls.scaler = cls.validate_dir / "scaler.bin"
        cls.first_test_row: Optional[Dict[str, str]] = None
        cls._t_start = time.perf_counter()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _check(
        self,
        step: str,
        proc: subprocess.CompletedProcess,
        condition: bool,
        message: str,
    ) -> None:
        if not condition:
            self.fail(
                f"[{step}] assertion failed: {message}\n"
                f"exit code: {proc.returncode}\n"
                f"stdout[:{DIAG_LIMIT}]:\n{_clip(proc.stdout)}\n"
                f"stderr[:{DIAG_LIMIT}]:\n{_clip(proc.stderr)}"
            )

    def _run_ok(
        self, step: str, args: List[Any]
    ) -> Tuple[subprocess.CompletedProcess, Dict[str, Any]]:
        t0 = time.perf_counter()
        proc = run_cli(args)
        elapsed = time.perf_counter() - t0
        if proc.returncode != 0:
            self.fail(
                f"[{step}] subprocess failed with exit code "
                f"{proc.returncode} (expected 0) after {elapsed:.2f}s\n"
                f"cmd: {PYTHON} -m rose_detect "
                f"{' '.join(str(a) for a in args)}\n"
                f"stdout[:{DIAG_LIMIT}]:\n{_clip(proc.stdout)}\n"
                f"stderr[:{DIAG_LIMIT}]:\n{_clip(proc.stderr)}"
            )
        try:
            payload = json.loads(proc.stdout)
        except Exception as exc:  # noqa: BLE001 - diagnostic boundary
            self.fail(
                f"[{step}] stdout is not pure JSON "
                f"({type(exc).__name__}: {exc})\n"
                f"stdout[:{DIAG_LIMIT}]:\n{_clip(proc.stdout)}\n"
                f"stderr[:{DIAG_LIMIT}]:\n{_clip(proc.stderr)}"
            )
        self.__class__._last_elapsed = elapsed
        return proc, payload

    def _report(
        self, step: str, proc: subprocess.CompletedProcess, detail: str
    ) -> None:
        elapsed = getattr(self.__class__, "_last_elapsed", 0.0)
        print(
            f"[CLI-SMOKE] {step}: exit={proc.returncode} "
            f"elapsed={elapsed:.2f}s {detail}",
            flush=True,
        )

    # ------------------------------------------------------------------
    # (a) prepare-data
    # ------------------------------------------------------------------
    def test_01_prepare_data(self) -> None:
        step = "prepare-data"
        proc, payload = self._run_ok(
            step,
            [
                "prepare-data",
                "--dataset-root",
                self.dataset_root,
                "--out-dir",
                self.work_data,
                "--seed",
                "42",
                "--ratios",
                "0.7",
                "0.1",
                "0.2",
                "--aug-factor",
                "5",
            ],
        )

        # stdout must be a single pure JSON object (no progress text around it)
        stripped = proc.stdout.strip()
        self._check(
            step,
            proc,
            stripped.startswith("{") and stripped.endswith("}"),
            "stdout must be a pure JSON object",
        )
        self._check(
            step, proc, payload.get("ok") is True, f"ok={payload.get('ok')!r}"
        )
        self._check(
            step,
            proc,
            payload.get("conservation_asserted") is True,
            f"conservation_asserted={payload.get('conservation_asserted')!r}",
        )
        self._check(
            step,
            proc,
            payload.get("val_aug_count") == 0,
            f"val_aug_count={payload.get('val_aug_count')!r}",
        )
        self._check(
            step,
            proc,
            payload.get("test_aug_count") == 0,
            f"test_aug_count={payload.get('test_aug_count')!r}",
        )

        output_paths = payload.get("output_paths") or {}
        manifest_path_raw = output_paths.get("split_manifest_csv")
        self._check(
            step,
            proc,
            bool(manifest_path_raw),
            f"output_paths.split_manifest_csv={manifest_path_raw!r}",
        )
        manifest_path = Path(str(manifest_path_raw))
        self._check(
            step,
            proc,
            manifest_path.is_file(),
            f"manifest from output_paths does not exist: {manifest_path}",
        )
        self._check(
            step,
            proc,
            manifest_path.resolve() == self.manifest.resolve(),
            f"manifest path mismatch: {manifest_path} vs {self.manifest}",
        )

        with open(self.manifest, "r", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        originals = [r for r in rows if r["split"] != "TRAIN_AUG"]
        self._check(
            step,
            proc,
            len(originals) == 40,
            f"expected 40 original rows, got {len(originals)}",
        )
        self._check(
            step,
            proc,
            all("Precessed" not in r["rel_image_key"] for r in rows),
            "Precessed rows leaked into the manifest",
        )

        black_sport = [
            r for r in originals if "Test/Black Sport/" in r["rel_image_key"]
        ]
        self._check(
            step,
            proc,
            len(black_sport) == 3,
            f"expected 3 Test/Black Sport rows, got {len(black_sport)}",
        )
        self._check(
            step,
            proc,
            all(
                r["label_id"] == "0" and r["label_en"] == "Black Spot"
                for r in black_sport
            ),
            "Test/Black Sport rows must map to label_id=0 / Black Spot",
        )

        for cid in range(5):
            c_rows = [r for r in originals if r["label_id"] == str(cid)]
            n_train = sum(1 for r in c_rows if r["split"] == "TRAIN_ORIG")
            n_val = sum(1 for r in c_rows if r["split"] == "VAL")
            n_test = sum(1 for r in c_rows if r["split"] == "TEST")
            self._check(
                step,
                proc,
                len(c_rows) == 8 and n_val >= 1 and n_test >= 1 and n_train >= 1,
                f"class {cid}: total={len(c_rows)} train={n_train} "
                f"val={n_val} test={n_test}",
            )

        test_rows = [r for r in rows if r["split"] == "TEST"]
        self._check(
            step,
            proc,
            len(test_rows) == 10,
            f"expected 10 TEST rows, got {len(test_rows)}",
        )
        first_test = test_rows[0]
        self._check(
            step,
            proc,
            (self.dataset_root / first_test["rel_image_key"]).is_file(),
            f"first TEST image missing: "
            f"{self.dataset_root / first_test['rel_image_key']}",
        )
        self.__class__.first_test_row = first_test

        self._report(
            step,
            proc,
            f"ok={payload['ok']} conservation_asserted="
            f"{payload['conservation_asserted']} val_aug_count="
            f"{payload['val_aug_count']} test_aug_count="
            f"{payload['test_aug_count']} manifest_rows={len(rows)} "
            f"first_test=({first_test['sample_id']}, "
            f"{first_test['label_id']}, {first_test['rel_image_key']})",
        )

    # ------------------------------------------------------------------
    # (b) train-encoder
    # ------------------------------------------------------------------
    def test_02_train_encoder(self) -> None:
        step = "train-encoder"
        self._check(
            step,
            subprocess.CompletedProcess(args=[], returncode=0),
            self.manifest.is_file(),
            "prepare-data step must run first and create the manifest",
        )
        proc, payload = self._run_ok(
            step,
            [
                "train-encoder",
                "--dataset-root",
                self.dataset_root,
                "--manifest",
                self.manifest,
                "--out-dir",
                self.enc,
                "--seed",
                "42",
                "--device",
                "cpu",
                "--train-mode",
                "neck-only",
                "--epochs-warmup",
                "1",
                "--epochs-finetune",
                "1",
                "--batch-size",
                "4",
                "--patience",
                "1",
                "--no-progress",
            ],
        )
        self._check(
            step, proc, payload.get("ok") is True, f"ok={payload.get('ok')!r}"
        )
        self._check(
            step,
            proc,
            self.ckpt.is_file(),
            f"checkpoint missing: {self.ckpt}",
        )
        ckpt_from_payload = Path(str(payload.get("checkpoint")))
        self._check(
            step,
            proc,
            ckpt_from_payload.is_file(),
            f"payload checkpoint missing: {ckpt_from_payload}",
        )
        head_audit = payload.get("head_strip_audit") or {}
        self._check(
            step,
            proc,
            head_audit.get("passed") is True,
            f"head_strip_audit.passed={head_audit.get('passed')!r}",
        )
        self._report(
            step,
            proc,
            f"ok={payload['ok']} ckpt_exists={self.ckpt.is_file()} "
            f"head_strip_passed={head_audit.get('passed')} "
            f"best_epoch={payload.get('best_epoch')} "
            f"train_rows={payload.get('train_rows')} "
            f"val_rows={payload.get('val_rows')} "
            f"test_rows_excluded={payload.get('test_rows_excluded_from_training')}",
        )

    # ------------------------------------------------------------------
    # (c) extract-features
    # ------------------------------------------------------------------
    def test_03_extract_features(self) -> None:
        step = "extract-features"
        proc, payload = self._run_ok(
            step,
            [
                "extract-features",
                "--dataset-root",
                self.dataset_root,
                "--manifest",
                self.manifest,
                "--track",
                "all",
                "--out-dir",
                self.features,
                "--encoder-ckpt",
                self.ckpt,
                "--device",
                "cpu",
                "--batch-size",
                "8",
            ],
        )
        self._check(
            step, proc, payload.get("ok") is True, f"ok={payload.get('ok')!r}"
        )
        results = payload.get("results") or {}
        self._check(
            step,
            proc,
            set(results.keys()) == {"traditional", "deep-trained", "deep-frozen"},
            f"results keys={sorted(results.keys())}",
        )
        for label, bank_path in (
            ("traditional64", self.trad_bank),
            ("deep_trained256", self.deep_trained_bank),
            ("deep_frozen768", self.deep_frozen_bank),
        ):
            self._check(
                step,
                proc,
                bank_path.is_file() and bank_path.stat().st_size > 0,
                f"feature bank missing or empty: {label} -> {bank_path}",
            )
        self._report(
            step,
            proc,
            f"ok={payload['ok']} results={sorted(results.keys())} "
            f"trad_bytes={self.trad_bank.stat().st_size} "
            f"deep_trained_bytes={self.deep_trained_bank.stat().st_size} "
            f"deep_frozen_bytes={self.deep_frozen_bank.stat().st_size}",
        )

    # ------------------------------------------------------------------
    # (d) validate
    # ------------------------------------------------------------------
    def test_04_validate(self) -> None:
        step = "validate"
        proc, payload = self._run_ok(
            step,
            [
                "validate",
                "--feature-bank",
                self.deep_trained_bank,
                "--k-grid",
                "1",
                "3",
                "--beta-grid",
                "0.0",
                "--out-dir",
                self.validate_dir,
            ],
        )
        self._check(
            step, proc, payload.get("ok") is True, f"ok={payload.get('ok')!r}"
        )
        best = payload.get("best") or {}
        self._check(
            step,
            proc,
            best.get("k") in (1, 3),
            f"best.k={best.get('k')!r} (expected 1 or 3)",
        )
        self._check(
            step,
            proc,
            self.scaler.is_file() and self.scaler.stat().st_size > 0,
            f"scaler missing or empty: {self.scaler}",
        )
        self._report(
            step,
            proc,
            f"ok={payload['ok']} best_k={best.get('k')} "
            f"best_beta={best.get('beta')} scaler_exists={self.scaler.is_file()} "
            f"scaler_bytes={self.scaler.stat().st_size}",
        )

    # ------------------------------------------------------------------
    # (e) exp1-features
    # ------------------------------------------------------------------
    def test_05_exp1_features(self) -> None:
        step = "exp1-features"
        proc, payload = self._run_ok(
            step,
            [
                "exp1-features",
                "--trad-bank",
                self.trad_bank,
                "--deep-frozen-bank",
                self.deep_frozen_bank,
                "--deep-trained-bank",
                self.deep_trained_bank,
                "--k",
                "1",
                "--beta",
                "0.0",
                "--out-dir",
                self.exp1,
            ],
        )
        self._check(
            step, proc, payload.get("ok") is True, f"ok={payload.get('ok')!r}"
        )
        summary_path = self.exp1 / "exp1_summary.json"
        self._check(
            step,
            proc,
            summary_path.is_file(),
            f"missing exp1_summary.json: {summary_path}",
        )
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        tracks = summary.get("tracks") or []
        self._check(
            step,
            proc,
            len(tracks) == 4,
            f"expected 4 tracks in exp1_summary.json, got {len(tracks)}",
        )
        track_names = [t.get("track") for t in tracks]
        self._check(
            step,
            proc,
            set(track_names)
            == {
                "traditional",
                "deep_frozen",
                "deep_trained",
                "deep_trained_orig_only",
            },
            f"unexpected track names: {track_names}",
        )
        figures = summary.get("figures") or {}
        fig_acc = Path(str(figures.get("exp1_accuracy")))
        fig_cm = Path(str(figures.get("confusion_pair")))
        self._check(
            step,
            proc,
            fig_acc.is_file() and fig_acc.stat().st_size > 0,
            f"exp1 accuracy figure missing: {fig_acc}",
        )
        self._check(
            step,
            proc,
            fig_cm.is_file() and fig_cm.stat().st_size > 0,
            f"exp1 confusion pair figure missing: {fig_cm}",
        )
        self._report(
            step,
            proc,
            f"ok={payload['ok']} tracks={track_names} "
            f"fig_acc_exists={fig_acc.is_file()} "
            f"fig_cm_exists={fig_cm.is_file()}",
        )

    # ------------------------------------------------------------------
    # (f) exp2-structures
    # ------------------------------------------------------------------
    def test_06_exp2_structures(self) -> None:
        step = "exp2-structures"
        proc, payload = self._run_ok(
            step,
            [
                "exp2-structures",
                "--deep-trained-bank",
                self.deep_trained_bank,
                "--k",
                "1",
                "--beta",
                "0.0",
                "--leaf-size",
                "2",
                "--trials",
                "1",
                "--out-dir",
                self.exp2,
            ],
        )
        self._check(
            step, proc, payload.get("ok") is True, f"ok={payload.get('ok')!r}"
        )
        verify_path = self.exp2 / "verify_equiv.json"
        bench_path = self.exp2 / "bench.json"
        self._check(
            step,
            proc,
            verify_path.is_file(),
            f"missing verify_equiv.json: {verify_path}",
        )
        verify = json.loads(verify_path.read_text(encoding="utf-8"))
        self._check(
            step,
            proc,
            verify.get("differences") == 0,
            f"verify_equiv.json differences={verify.get('differences')!r}",
        )
        self._check(
            step,
            proc,
            bench_path.is_file(),
            f"missing bench.json: {bench_path}",
        )
        bench = json.loads(bench_path.read_text(encoding="utf-8"))
        gate = bench.get("equivalence_gate") or {}
        self._check(
            step,
            proc,
            gate.get("passed") is True,
            f"bench.json equivalence_gate.passed={gate.get('passed')!r}",
        )
        self._report(
            step,
            proc,
            f"ok={payload['ok']} verify_differences={verify.get('differences')} "
            f"verify_samples={verify.get('samples_checked')} "
            f"bench_gate_passed={gate.get('passed')} "
            f"bench_gate_differences={gate.get('differences')}",
        )

    # ------------------------------------------------------------------
    # (g) predict-one
    # ------------------------------------------------------------------
    def test_07_predict_one(self) -> None:
        step = "predict-one"
        self._check(
            step,
            subprocess.CompletedProcess(args=[], returncode=0),
            self.first_test_row is not None,
            "prepare-data step must run first and set first_test_row",
        )
        image_path = self.dataset_root / self.first_test_row["rel_image_key"]
        trace_path = self.po / "trace.json"
        figure_path = self.po / "fig.png"
        pred_json_path = self.po / "pred.json"

        proc, payload = self._run_ok(
            step,
            [
                "predict-one",
                "--image",
                image_path,
                "--encoder-ckpt",
                self.ckpt,
                "--train-bank",
                self.deep_trained_bank,
                "--scaler",
                self.scaler,
                "--k",
                "1",
                "--beta",
                "0.0",
                "--retrieval-mode",
                "balltree",
                "--leaf-size",
                "2",
                "--compare-modes",
                "--trace-out",
                trace_path,
                "--figure-out",
                figure_path,
                "--out-json",
                pred_json_path,
            ],
        )
        self._check(
            step, proc, payload.get("ok") is True, f"ok={payload.get('ok')!r}"
        )
        result = payload.get("result") or {}
        prediction = result.get("prediction") or {}
        compare_modes = prediction.get("compare_modes") or {}
        self._check(
            step,
            proc,
            result.get("leaf_size") == 2,
            f"result.leaf_size={result.get('leaf_size')!r}",
        )
        self._check(
            step,
            proc,
            compare_modes.get("equivalent") is True,
            f"prediction.compare_modes.equivalent="
            f"{compare_modes.get('equivalent')!r}",
        )
        self._check(
            step,
            proc,
            compare_modes.get("differences") == 0,
            f"prediction.compare_modes.differences="
            f"{compare_modes.get('differences')!r}",
        )
        neighbors = prediction.get("neighbors") or []
        self._check(
            step,
            proc,
            len(neighbors) > 0,
            f"prediction.neighbors is empty: {neighbors!r}",
        )
        for label, path in (
            ("trace.json", trace_path),
            ("fig.png", figure_path),
            ("pred.json", pred_json_path),
        ):
            self._check(
                step,
                proc,
                path.is_file() and path.stat().st_size > 0,
                f"missing or empty artifact {label}: {path}",
            )
        self._report(
            step,
            proc,
            f"ok={payload['ok']} "
            f"compare_equivalent={compare_modes.get('equivalent')} "
            f"compare_differences={compare_modes.get('differences')} "
            f"leaf_size={result.get('leaf_size')} "
            f"neighbors={len(neighbors)} pred_label="
            f"{prediction.get('pred_label')} "
            f"trace_exists={trace_path.is_file()} "
            f"fig_exists={figure_path.is_file()} "
            f"pred_json_exists={pred_json_path.is_file()}",
        )

    # ------------------------------------------------------------------
    # (h) predict-batch
    # ------------------------------------------------------------------
    def test_08_predict_batch(self) -> None:
        step = "predict-batch"
        proc, payload = self._run_ok(
            step,
            [
                "predict-batch",
                "--feature-bank",
                self.deep_trained_bank,
                "--manifest",
                self.manifest,
                "--k",
                "1",
                "--beta",
                "0.0",
                "--retrieval-mode",
                "balltree",
                "--out-dir",
                self.pb,
                "--verify-online-subset",
                "3",
                "--dataset-root",
                self.dataset_root,
                "--encoder-ckpt",
                self.ckpt,
            ],
        )
        self._check(
            step, proc, payload.get("ok") is True, f"ok={payload.get('ok')!r}"
        )
        cm_verification = payload.get("cm_verification") or {}
        self._check(
            step,
            proc,
            cm_verification.get("passed") is True,
            f"cm_verification.passed="
            f"{cm_verification.get('passed')!r} "
            f"checks={cm_verification.get('checks')!r}",
        )
        self._check(
            step,
            proc,
            payload.get("online_offline_passed") is True,
            f"online_offline_passed="
            f"{payload.get('online_offline_passed')!r}",
        )
        for label, path in (
            ("pred_test.csv", self.pb / "pred_test.csv"),
            ("confusion_matrix_test.csv", self.pb / "confusion_matrix_test.csv"),
            ("confusion_graph.json", self.pb / "confusion_graph.json"),
        ):
            self._check(
                step,
                proc,
                path.is_file() and path.stat().st_size > 0,
                f"missing or empty artifact {label}: {path}",
            )
        self._report(
            step,
            proc,
            f"ok={payload['ok']} "
            f"cm_verification_passed={cm_verification.get('passed')} "
            f"online_offline_passed={payload.get('online_offline_passed')} "
            f"total={payload.get('total')} correct={payload.get('correct')} "
            f"accuracy={payload.get('accuracy')} "
            f"pred_csv_exists={(self.pb / 'pred_test.csv').is_file()} "
            f"cm_csv_exists="
            f"{(self.pb / 'confusion_matrix_test.csv').is_file()} "
            f"graph_json_exists="
            f"{(self.pb / 'confusion_graph.json').is_file()}",
        )

    # ------------------------------------------------------------------
    # (i) export-evidence
    # ------------------------------------------------------------------
    def test_09_export_evidence(self) -> None:
        step = "export-evidence"
        self._check(
            step,
            subprocess.CompletedProcess(args=[], returncode=0),
            self.first_test_row is not None,
            "prepare-data step must run first and set first_test_row",
        )
        sample_id = int(self.first_test_row["sample_id"])
        proc, payload = self._run_ok(
            step,
            [
                "export-evidence",
                "--out-dir",
                self.evidence,
                "--deep-trained-bank",
                self.deep_trained_bank,
                "--sample-id",
                str(sample_id),
                "--e-dist",
                "2.0",
                "--encoder-ckpt",
                self.ckpt,
            ],
        )
        self._check(
            step, proc, payload.get("ok") is True, f"ok={payload.get('ok')!r}"
        )
        index_path = self.evidence / "evidence_index.json"
        self._check(
            step,
            proc,
            index_path.is_file(),
            f"missing evidence_index.json: {index_path}",
        )
        index = json.loads(index_path.read_text(encoding="utf-8"))
        head_audit = index.get("head_strip_static_audit") or {}
        self._check(
            step,
            proc,
            head_audit.get("passed") is True,
            f"head_strip_static_audit.passed={head_audit.get('passed')!r}",
        )
        figures = index.get("figures") or {}
        required_figures = (
            "fig1_system_flow",
            "figS1_balltree_state",
            "figS2_heap_state",
            "figA1_ae_flow",
        )
        for fig_key in required_figures:
            fig_path = Path(str(figures.get(fig_key)))
            self._check(
                step,
                proc,
                fig_path.is_file() and fig_path.stat().st_size > 0,
                f"missing or empty figure {fig_key}: {fig_path}",
            )
        self._report(
            step,
            proc,
            f"ok={payload['ok']} "
            f"head_strip_static_audit_passed={head_audit.get('passed')} "
            f"figures_present="
            f"{[k for k in required_figures if Path(str(figures.get(k))).is_file()]} "
            f"source_compliance_passed="
            f"{(index.get('source_compliance_audit') or {}).get('passed')} "
            f"total_elapsed={time.perf_counter() - self._t_start:.2f}s",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
