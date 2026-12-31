"""Regression tests for the review fixes on branch fix/review-issues-v2.

Covers: P0-1 checkpoint validation, P1-1 request guard, P1-2 upload/extract
limits, P1-3 open-set rejection, P1-4 accuracy-source labelling, P0-2 variant
dataset ZIP rejection, JobManager heartbeat logging and the preflight
"browse" profile.  All tests are offline: synthetic checkpoints, synthetic ZIP
archives and injected dependency probes only (no GPU, no real dataset, no
real 108 MB weight file).

Run with:
    python -m pytest tests/test_review_fixes.py -q -p no:cacheprovider
"""
from __future__ import annotations

import hashlib
import http.client
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from unittest import mock

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rose_detect import console as console_mod  # noqa: E402
from rose_detect.console import (  # noqa: E402
    MAX_UPLOAD_BYTES,
    RoseConsole,
    create_server,
    inspect_checkpoint_file,
    safe_extract_zip,
)
from rose_detect.preflight import run_preflight  # noqa: E402
from rose_detect.predict import (  # noqa: E402
    assess_rejection,
    load_reject_thresholds,
    softmax_confidence,
)

# --- shared synthetic payloads ----------------------------------------------

# A 134-byte Git LFS pointer text file, like the one git leaves behind when
# the real ~108 MB weight file was never pulled.
_LFS_POINTER_BASE = (
    b"version https://git-lfs.github.com/spec/v1\n"
    b"oid sha256:88cb35e0e0dd4118f802b1ea665b9491c5a6a58d5a77b1a4ff5dadc12b1c7821\n"
)
LFS_POINTER = _LFS_POINTER_BASE + b"#" * (134 - len(_LFS_POINTER_BASE))
assert len(LFS_POINTER) == 134  # 134 字节的 LFS 指针文本文件

# Just above console.MIN_CHECKPOINT_BYTES (10 MiB).
BIG_CHECKPOINT = 10 * 1024 * 1024 + 4096


def _big_zeros() -> bytes:
    return b"\x00" * BIG_CHECKPOINT


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _make_zip(entries: Dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _make_console(td: Path) -> RoseConsole:
    return RoseConsole(
        artifacts=td / "artifacts",
        reports_dir=td / "reports",
        uploads_dir=td / "uploads",
        outputs_dir=td / "outputs",
        state_file=td / "state.json",
    )


# --- P0-1: checkpoint file validation ----------------------------------------


class CheckpointFileTests(unittest.TestCase):
    """inspect_checkpoint_file must catch LFS pointers, tiny and tampered files."""

    def test_lfs_pointer_text_file_is_detected(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            p = Path(raw) / "metric_encoder_convnext_tiny.pt"
            p.write_bytes(LFS_POINTER)
            info = inspect_checkpoint_file(p)
            self.assertFalse(info["ok"])
            self.assertTrue(info["is_lfs_pointer"])
            self.assertEqual(info["bytes"], 134)
            self.assertIn("git lfs pull", info["reason"])

    def test_small_non_lfs_file_is_suspected_corrupt(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            p = Path(raw) / "tiny.pt"
            p.write_bytes(b"definitely-not-a-108MB-checkpoint")
            info = inspect_checkpoint_file(p)
            self.assertFalse(info["ok"])
            self.assertFalse(info["is_lfs_pointer"])
            self.assertIn("过小", info["reason"])
            self.assertIn("疑似", info["reason"])

    def test_sha256_mismatch_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            p = Path(raw) / "weights.pt"
            data = _big_zeros()
            p.write_bytes(data)
            info = inspect_checkpoint_file(p, expected_sha256="0" * 64)
            self.assertFalse(info["ok"])
            self.assertIn("SHA-256", info["reason"])
            self.assertEqual(info["sha256"], _sha256(data))

    def test_valid_checkpoint_with_matching_sha_passes(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            p = Path(raw) / "weights.pt"
            data = _big_zeros()
            p.write_bytes(data)
            info = inspect_checkpoint_file(p, expected_sha256=_sha256(data))
            self.assertTrue(info["ok"], msg=info)
            self.assertTrue(info["sha256"])


class ModelInfoTests(unittest.TestCase):
    """RoseConsole.model_info / _require_model over a synthetic artifacts tree."""

    METADATA: Dict[str, Any] = {
        "num_params_total": 28594752,
        "best_epoch": 42,
        "best_val_acc": 0.9816,
        "best_val_margin_ratio": 8.99,
        "train_rows": 1966,
        "val_rows": 490,
        "test_rows_excluded_from_training": 490,
        "train_mode": "full_train",
        "device": "cuda:0",
    }

    def _write_models(self, td: Path, ckpt_bytes: bytes, metadata: Dict[str, Any]) -> None:
        models = td / "artifacts" / "train_encoder" / "models"
        models.mkdir(parents=True, exist_ok=True)
        (models / "metric_encoder_convnext_tiny.pt").write_bytes(ckpt_bytes)
        (models / "metric_encoder_metadata.json").write_text(
            json.dumps(metadata, ensure_ascii=False), encoding="utf-8"
        )

    def test_model_info_missing_metadata_and_checkpoint(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            console = _make_console(Path(raw))
            info = console.model_info()
            self.assertFalse(info["ready"])
            self.assertIn("尚未训练模型", info["error"])

    def test_model_info_lfs_pointer_hint(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            td = Path(raw)
            console = _make_console(td)
            self._write_models(td, LFS_POINTER, {"checkpoint_sha256": "f" * 64})
            info = console.model_info()
            self.assertFalse(info["ready"])
            self.assertTrue(info["is_lfs_pointer"])
            self.assertIn("LFS", info["error"])
            self.assertIn("git lfs pull", info["fix_hint"])
            with self.assertRaises(RuntimeError) as ctx:
                console._require_model()
            self.assertIn("LFS", str(ctx.exception))

    def test_model_info_tiny_checkpoint_hint(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            td = Path(raw)
            console = _make_console(td)
            self._write_models(td, b"not-big-enough", {"checkpoint_sha256": "f" * 64})
            info = console.model_info()
            self.assertFalse(info["ready"])
            self.assertFalse(info["is_lfs_pointer"])
            self.assertIn("疑似", info["error"])

    def test_model_info_sha_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            td = Path(raw)
            console = _make_console(td)
            meta = dict(self.METADATA)
            meta["checkpoint_sha256"] = "0" * 64  # wrong digest
            self._write_models(td, _big_zeros(), meta)
            info = console.model_info()
            self.assertFalse(info["ready"])
            self.assertIn("SHA-256", info["error"])

    def test_model_info_valid_checkpoint(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            td = Path(raw)
            console = _make_console(td)
            data = _big_zeros()
            meta = dict(self.METADATA)
            meta["checkpoint_sha256"] = _sha256(data)
            self._write_models(td, data, meta)
            info = console.model_info()
            self.assertTrue(info["ready"], msg=info)
            self.assertTrue(info["checkpoint_verified"])
            self.assertEqual(info["checkpoint_bytes"], BIG_CHECKPOINT)
            for key in (
                "num_params_total", "best_epoch", "best_val_acc",
                "train_rows", "val_rows", "train_mode", "device",
            ):
                self.assertEqual(info[key], meta[key], msg=key)
            console._require_model()  # must not raise


# --- P1-1 / P1-2 / P0-2 over the real HTTP layer -----------------------------


class GuardAndUploadHTTPTests(unittest.TestCase):
    """_guard CSRF checks, upload size limits and variant-ZIP upload via HTTP."""

    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        td = Path(self._td.name)
        self.server = create_server(
            host="127.0.0.1",
            port=0,
            artifacts=td / "artifacts",
            dataset_root=None,
            reports_dir=td / "reports",
            uploads_dir=td / "uploads",
            outputs_dir=td / "outputs",
            state_file=td / "state.json",
        )
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.port = int(self.server.server_address[1])

    def _request(self, method: str, path: str, headers: Optional[Dict[str, str]] = None, body: bytes = b"") -> Tuple[int, bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            conn.request(method, path, body=body or None, headers=headers or {})
            resp = conn.getresponse()
            return resp.status, resp.read()
        finally:
            conn.close()

    def _post_declared_only(self, path: str, content_type: str) -> Tuple[int, bytes]:
        """POST with a forged huge Content-Length header and no actual body."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            conn.request(
                "POST",
                path,
                body=None,
                headers={
                    "Content-Type": content_type,
                    "Content-Length": str(MAX_UPLOAD_BYTES + 1024),
                },
            )
            resp = conn.getresponse()
            return resp.status, resp.read()
        finally:
            conn.close()

    @staticmethod
    def _error_of(body: bytes) -> str:
        return str(json.loads(body.decode("utf-8")).get("error") or "")

    # -- P1-1 _guard ------------------------------------------------------
    def test_post_with_evil_origin_is_403(self) -> None:
        status, body = self._request(
            "POST",
            "/api/job/cancel",
            headers={"Content-Type": "application/json", "Origin": "http://evil.example"},
        )
        self.assertEqual(status, 403)
        self.assertIn("Origin", self._error_of(body))

    def test_post_with_cross_site_sec_fetch_is_403(self) -> None:
        status, body = self._request(
            "POST",
            "/api/job/cancel",
            headers={"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
        )
        self.assertEqual(status, 403)
        self.assertIn("Sec-Fetch-Site", self._error_of(body))

    def test_get_with_evil_host_is_403(self) -> None:
        status, body = self._request("GET", "/api/status", headers={"Host": "evil.example:8765"})
        self.assertEqual(status, 403)
        self.assertIn("Host", self._error_of(body))

    def test_same_origin_post_and_get_are_allowed(self) -> None:
        status, body = self._request(
            "POST",
            "/api/job/cancel",
            headers={
                "Content-Type": "application/json",
                "Origin": f"http://127.0.0.1:{self.port}",
                "Sec-Fetch-Site": "same-origin",
            },
            body=b"{}",
        )
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body.decode("utf-8"))["ok"])
        status, _ = self._request("GET", "/api/status")
        self.assertEqual(status, 200)

    # -- P1-2 upload body limits ------------------------------------------
    def test_upload_declared_content_length_over_2gb_is_400(self) -> None:
        self.assertEqual(MAX_UPLOAD_BYTES, 2 * 1024 * 1024 * 1024)
        status, body = self._post_declared_only(
            "/api/dataset/upload?filename=big.zip", "application/zip"
        )
        self.assertEqual(status, 400)
        self.assertIn("上限", self._error_of(body))

    def test_json_endpoint_declared_content_length_over_2gb_is_400(self) -> None:
        status, body = self._post_declared_only("/api/dataset/import", "application/json")
        self.assertEqual(status, 400)
        self.assertIn("上限", self._error_of(body))

    # -- P0-2 variant-only ZIP upload -------------------------------------
    def test_augmented_only_zip_upload_is_rejected(self) -> None:
        zip_data = _make_zip({
            "Augmented_Train_Rose_Leaf_Dataset/Train/Black Spot/a.jpg": b"fake-image",
            "Augmented_Train_Rose_Leaf_Dataset/Train/Healthy Leaf/b.jpg": b"fake-image",
            "Augmented_Train_Rose_Leaf_Dataset/Test/Black Spot/c.jpg": b"fake-image",
        })
        status, body = self._request(
            "POST",
            "/api/dataset/upload?filename=augmented.zip",
            headers={
                "Content-Type": "application/zip",
                "Origin": f"http://127.0.0.1:{self.port}",
            },
            body=zip_data,
        )
        self.assertEqual(status, 400)
        err = self._error_of(body)
        self.assertIn("Original_Rose_leaf_Disease_Dataset", err)
        self.assertIn("Augmented", err)


class SafeExtractLimitTests(unittest.TestCase):
    """safe_extract_zip enforces file-count and total-byte caps (P1-2)."""

    def test_file_count_limit_rejects_zip(self) -> None:
        self.assertEqual(console_mod.MAX_EXTRACTED_FILES, 60000)
        entries = {f"n/{i:06d}.txt": b"x" for i in range(4)}
        with tempfile.TemporaryDirectory() as raw:
            td = Path(raw)
            z = td / "many.zip"
            z.write_bytes(_make_zip(entries))
            with mock.patch.object(console_mod, "MAX_EXTRACTED_FILES", 3):
                with self.assertRaises(ValueError) as ctx:
                    safe_extract_zip(z, td / "out")
            self.assertIn("文件数超过上限", str(ctx.exception))
            extracted = [p for p in (td / "out").rglob("*") if p.is_file()]
            self.assertEqual(len(extracted), 3)

    def test_total_bytes_limit_rejects_zip(self) -> None:
        self.assertEqual(console_mod.MAX_EXTRACTED_BYTES, 4 * 1024 * 1024 * 1024)
        entries = {"a.bin": b"x" * 24, "b.bin": b"x" * 24}
        with tempfile.TemporaryDirectory() as raw:
            td = Path(raw)
            z = td / "big.zip"
            z.write_bytes(_make_zip(entries))
            with mock.patch.object(console_mod, "MAX_EXTRACTED_BYTES", 32):
                with self.assertRaises(ValueError) as ctx:
                    safe_extract_zip(z, td / "out")
            self.assertIn("总大小超过上限", str(ctx.exception))
            extracted = [p for p in (td / "out").rglob("*") if p.is_file()]
            self.assertEqual(len(extracted), 1)


class VariantDatasetZipImportTests(unittest.TestCase):
    """P0-2: import_dataset_zip_file must reject variant-only ZIPs."""

    VARIANT_ZIP_ENTRIES = {
        "Augmented_Train_Rose_Leaf_Dataset/Train/Black Spot/a.jpg": b"fake-image",
        "Augmented_Train_Rose_Leaf_Dataset/Train/Healthy Leaf/b.jpg": b"fake-image",
        "Augmented_Train_Rose_Leaf_Dataset/Test/Black Spot/c.jpg": b"fake-image",
    }

    def test_import_augmented_only_zip_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            td = Path(raw)
            z = td / "augmented.zip"
            z.write_bytes(_make_zip(self.VARIANT_ZIP_ENTRIES))
            console = _make_console(td)
            with self.assertRaises(ValueError) as ctx:
                console.import_dataset_zip_file(z, "augmented.zip")
            err = str(ctx.exception)
            self.assertIn("Original_Rose_leaf_Disease_Dataset", err)
            self.assertIn("Augmented", err)


# --- P1-3: open-set rejection ------------------------------------------------


class SoftmaxConfidenceTests(unittest.TestCase):
    def test_returns_none_without_usable_neighbors(self) -> None:
        self.assertIsNone(softmax_confidence({}))
        self.assertIsNone(softmax_confidence({"neighbors": []}))
        self.assertIsNone(softmax_confidence({"neighbors": [{"label": 0}]}))

    def test_value_lies_in_unit_interval(self) -> None:
        cases = [
            {
                "neighbors": [
                    {"dist": 0.1, "label": 0},
                    {"dist": 0.5, "label": 1},
                    {"dist": 0.9, "label": 1},
                ],
                "pred_label": 0,
                "votes": [2, 1],
                "k_used": 3,
            },
            {
                "neighbors": [
                    {"dist": 3.2, "label": 4},
                    {"dist": 3.3, "label": 2},
                    {"dist": 9.9, "label": 1},
                ],
                "pred_label": 4,
                "votes": [0, 0, 0, 0, 3],
                "k_used": 3,
            },
        ]
        for pred in cases:
            conf = softmax_confidence(pred)
            self.assertIsNotNone(conf)
            self.assertGreaterEqual(conf, 0.0)
            self.assertLessEqual(conf, 1.0)

    def test_unanimous_neighbors_give_full_confidence(self) -> None:
        pred = {
            "neighbors": [{"dist": 0.2, "label": 3}] * 5,
            "pred_label": 3,
            "votes": [0, 0, 0, 5, 0],
            "k_used": 5,
        }
        self.assertAlmostEqual(softmax_confidence(pred), 1.0)


class AssessRejectionTests(unittest.TestCase):
    @staticmethod
    def _pred(d1: float, d2: float) -> Dict[str, Any]:
        return {
            "neighbors": [
                {"dist": d1, "label": 0},
                {"dist": d2, "label": 1},
            ]
        }

    def test_tau_abs_exceeded_rejects(self) -> None:
        res = assess_rejection(self._pred(0.9, 1.5), tau_abs=0.5, tau_ratio=None)
        self.assertTrue(res["rejected"])
        self.assertIn("top1_dist", str(res["reason"]))
        self.assertIn("tau_abs", str(res["reason"]))

    def test_tau_abs_within_bound_passes(self) -> None:
        res = assess_rejection(self._pred(0.3, 0.8), tau_abs=0.5, tau_ratio=None)
        self.assertFalse(res["rejected"])
        self.assertIsNone(res["reason"])
        self.assertEqual(res["top1_dist"], 0.3)
        self.assertEqual(res["top2_dist_other_class"], 0.8)

    def test_tau_ratio_exceeded_rejects(self) -> None:
        # d1 / d2_other = 2.0 / 1.0 = 2.0 > 1.5
        res = assess_rejection(self._pred(2.0, 1.0), tau_abs=None, tau_ratio=1.5)
        self.assertTrue(res["rejected"])
        self.assertIn("tau_ratio", str(res["reason"]))

    def test_tau_ratio_within_bound_passes(self) -> None:
        res = assess_rejection(self._pred(1.1, 1.0), tau_abs=None, tau_ratio=1.5)
        self.assertFalse(res["rejected"])
        self.assertIsNone(res["reason"])

    def test_closed_set_no_thresholds_passes_everything(self) -> None:
        res = assess_rejection(self._pred(99.0, 1.0), tau_abs=None, tau_ratio=None)
        self.assertFalse(res["rejected"])
        self.assertIsNone(res["reason"])


class LoadRejectThresholdsTests(unittest.TestCase):
    def test_load_from_explicit_path_filters_keys(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            p = Path(raw) / "reject_thresholds.json"
            p.write_text(
                json.dumps({
                    "tau_abs": 0.55,
                    "tau_ratio": 1.23,
                    "source": "unit-test",
                    "percentile": 95,
                    "junk": "must be dropped",
                }),
                encoding="utf-8",
            )
            res = load_reject_thresholds(path=p)
            self.assertEqual(
                res,
                {"tau_abs": 0.55, "tau_ratio": 1.23, "source": "unit-test", "percentile": 95},
            )

    def test_load_from_env_variable(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            p = Path(raw) / "reject_env.json"
            p.write_text(json.dumps({"tau_abs": 0.7, "tau_ratio": 2.0}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"ROSE_REJECT_THRESHOLDS": str(p)}):
                res = load_reject_thresholds()
            self.assertEqual(res["tau_abs"], 0.7)
            self.assertEqual(res["tau_ratio"], 2.0)


# --- P1-4: accuracy source labelling -----------------------------------------


class AccuracySourceTests(unittest.TestCase):
    def _write_manifest(self, td: Path, content: bytes = b"image,label\nx.jpg,0\n") -> None:
        d = td / "artifacts" / "work_data"
        d.mkdir(parents=True, exist_ok=True)
        (d / "split_manifest.csv").write_bytes(content)

    def _write_pb(self, td: Path, manifest_sha: Optional[str]) -> None:
        d = td / "artifacts" / "predict_batch"
        d.mkdir(parents=True, exist_ok=True)
        (d / "predict_batch.json").write_text(
            json.dumps(
                {
                    "accuracy": 0.998,
                    "correct": 489,
                    "total": 490,
                    "provenance": {
                        "manifest_sha256": manifest_sha,
                        "generated_at": "2026-01-01 00:00:00",
                        "host": "unit-test",
                        "dataset_root": str(td),
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def test_missing_predict_batch_is_not_available(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            info = _make_console(Path(raw))._accuracy_source()
            self.assertFalse(info["available"])
            self.assertFalse(info["is_current"])

    def test_matching_manifest_is_current_then_stale_after_change(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            td = Path(raw)
            self._write_manifest(td)
            manifest = td / "artifacts" / "work_data" / "split_manifest.csv"
            sha = hashlib.sha256(manifest.read_bytes()).hexdigest()
            self._write_pb(td, sha)
            info = _make_console(td)._accuracy_source()
            self.assertTrue(info["available"])
            self.assertTrue(info["is_current"], msg=info)
            self.assertEqual(info["accuracy"], 0.998)
            self.assertEqual(info["correct"], 489)
            self.assertEqual(info["total"], 490)
            self.assertEqual(info["label"], "本机现场评测结果")
            # changing the manifest must flip the result to a stale artefact
            with manifest.open("ab") as fh:
                fh.write(b"y.jpg,1\n")
            info2 = _make_console(td)._accuracy_source()
            self.assertTrue(info2["available"])
            self.assertFalse(info2["is_current"])
            self.assertEqual(info2["label"], "历史产物（非本机最新评测）")

    def test_recorded_sha_mismatch_is_stale(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            td = Path(raw)
            self._write_manifest(td)
            self._write_pb(td, "deadbeef" + "0" * 56)
            info = _make_console(td)._accuracy_source()
            self.assertTrue(info["available"])
            self.assertFalse(info["is_current"])
            self.assertEqual(info["label"], "历史产物（非本机最新评测）")


# --- JobManager heartbeat ----------------------------------------------------


class JobManagerHeartbeatTests(unittest.TestCase):
    def test_heartbeat_logged_and_job_succeeds(self) -> None:
        from rose_detect.console import JobManager

        self.assertEqual(JobManager.HEARTBEAT_SEC, 60.0)
        with tempfile.TemporaryDirectory() as raw:
            console = _make_console(Path(raw))
            jm = console.jobs
            jm.HEARTBEAT_SEC = 0.2  # instance override for a fast test
            job: Dict[str, Any] = {
                "id": "hbtest0001",
                "task": "unit_test",
                "label": "心跳测试任务",
                "params": {},
                "state": "running",
                "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "finished_at": None,
                "exit_code": None,
                "current_step_index": -1,
                "steps": [
                    {"name": "静默步骤", "status": "pending", "exit_code": None, "elapsed_sec": None}
                ],
                "logs": [],
                "_started_ts": time.time(),
                "_finished_ts": None,
                "_cancel_requested": False,
                "result": {},
                "error": None,
            }
            steps = [
                {"name": "静默步骤", "cmd": [sys.executable, "-c", "import time; time.sleep(1.0)"]}
            ]
            jm._run(job, steps)
            self.assertEqual(job["state"], "success", msg="\n".join(job["logs"][-10:]))
            self.assertEqual(job["exit_code"], 0)
            self.assertEqual(job["steps"][0]["status"], "success")
            heartbeat = [line for line in job["logs"] if "[心跳]" in line]
            self.assertTrue(heartbeat, msg="\n".join(job["logs"]))
            self.assertIn("仍在运行", heartbeat[0])


# --- preflight browse profile --------------------------------------------------


class PreflightBrowseProfileTests(unittest.TestCase):
    def _probe_missing_everything(self, profile: str) -> Dict[str, Any]:
        return run_preflight(
            profile=profile,
            module_finder=lambda name: None,  # every import looks missing
            which_fn=lambda name: None,  # no build tools on PATH
            engine_probe=lambda: {"ok": False, "error": "engine not built"},
        )

    def test_browse_profile_passes_without_torch(self) -> None:
        report = self._probe_missing_everything("browse")
        self.assertTrue(report["ok"], msg=json.dumps(report["missing_required"]))
        self.assertEqual(report["missing_required"], [])
        self.assertIn("pkg:torch", report["missing_optional"])
        self.assertTrue(report["install_commands"])

    def test_runtime_profile_fails_without_torch(self) -> None:
        report = self._probe_missing_everything("runtime")
        self.assertFalse(report["ok"])
        self.assertIn("pkg:numpy", report["missing_required"])
        self.assertIn("pkg:torch", report["missing_required"])
        self.assertIn("engine", report["missing_required"])

    def test_unknown_profile_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            run_preflight(profile="no_such_profile")


if __name__ == "__main__":
    unittest.main(verbosity=2)
