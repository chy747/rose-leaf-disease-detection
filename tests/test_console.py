"""Tests for the offline visual console (pure stdlib HTTP server + UI + report).

Run with:
    python tests/test_console.py
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import hashlib
import io
import json
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rose_detect.console import (  # noqa: E402
    RoseConsole,
    create_server,
    inspect_dataset_root,
    safe_extract_zip,
)
from rose_detect.console_ui import build_html  # noqa: E402

ARTIFACTS = ROOT / "artifacts"


def _candidate_dataset_roots() -> List[Path]:
    home = Path.home()
    return [
        home / "OneDrive" / "Desktop" / "选题3-数据集",
        home / "Desktop" / "选题3-数据集",
        Path.cwd() / "选题3-数据集",
        Path.cwd().parent / "选题3-数据集",
    ]


def _find_real_dataset() -> Optional[Path]:
    for cand in _candidate_dataset_roots():
        try:
            if cand.is_dir() and inspect_dataset_root(cand).get("valid"):
                return cand
        except Exception:
            continue
    return None


REAL_DATASET = _find_real_dataset()


def _make_synthetic_dataset(base: Path) -> Path:
    """Create a tiny 5-class dataset with the 'Black Sport' spelling and a decoy dir."""
    root = base / "my_dataset"
    orig = root / "ros" / "Original_Rose_leaf_Disease_Dataset"
    files = [
        ("Train", "Black Spot", "a.jpg"),
        ("Train", "Black Spot", "b.png"),
        ("Train", "Downy Mildew", "c.jpg"),
        ("Train", "Dry Leaf", "d.jpg"),
        ("Train", "Healthy Leaf", "e.jpg"),
        ("Train", "Insect Hole", "f.jpg"),
        ("Test", "Black Sport", "g.jpg"),
        ("Test", "Healthy Leaf", "h.jpg"),
    ]
    for split, label, name in files:
        p = orig / split / label / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"fake-image-bytes")
    decoy = root / "ros" / "Precessed_Rose_Leaf_Dataset" / "Train" / "Black Spot" / "decoy.jpg"
    decoy.parent.mkdir(parents=True, exist_ok=True)
    decoy.write_bytes(b"decoy")
    return root


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


class ConsoleStaticTests(unittest.TestCase):
    def test_ui_html_static_assets_and_chinese_buttons(self) -> None:
        page = build_html()
        self.assertGreater(len(page), 20000)
        self.assertIn("玫瑰花叶病虫害检测", page)
        for label in [
            "可视化操控台",
            "导入数据集",
            "一键完整训练并评测",
            "生成玫瑰花叶病虫害检测报告",
            "单图识别",
            "批量测试",
            "结果对比",
            "系统自检",
            "开始识别",
            "取消任务",
        ]:
            self.assertIn(label, page, msg=f"missing button/label: {label}")
        # fully offline: no external scripts, styles, fonts or URLs
        self.assertNotIn("http://", page)
        self.assertNotIn("https://", page)
        self.assertNotIn("<script src=", page.lower())
        self.assertNotIn("<link ", page.lower())
        self.assertNotIn("@import", page)
        self.assertIn("<style>", page)
        self.assertIn("<script>", page)

    def test_inspect_dataset_synthetic_merges_black_sport(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = _make_synthetic_dataset(Path(td))
            info = inspect_dataset_root(root)
            self.assertTrue(info["valid"], msg=info)
            self.assertTrue(str(info["original_root"]).endswith("Original_Rose_leaf_Disease_Dataset"))
            self.assertEqual(info["total_images"], 8)
            self.assertEqual(info["total_images_all"], 8)
            self.assertEqual(
                info["class_counts"],
                {"黑斑病": 3, "霜霉病": 1, "干叶": 1, "健康叶": 2, "虫孔": 1},
            )
            # decoy directory outside the original root is not counted
            self.assertNotIn("decoy", json.dumps(info, ensure_ascii=False))
            # invalid directory gives a clear error instead of raising
            bad = inspect_dataset_root(Path(td) / "missing")
            self.assertFalse(bad["valid"])
            self.assertTrue(bad["error"])
            empty_dir = Path(td) / "empty_dir"
            empty_dir.mkdir()
            empty = inspect_dataset_root(empty_dir)
            self.assertFalse(empty["valid"])

    @unittest.skipUnless(REAL_DATASET is not None, "real dataset not present")
    def test_inspect_real_dataset(self) -> None:
        info = inspect_dataset_root(REAL_DATASET)
        self.assertTrue(info["valid"])
        self.assertEqual(info["total_images"], 2458)
        self.assertEqual(info["total_images_all"], 2458)
        self.assertEqual(
            info["class_counts"],
            {"黑斑病": 335, "霜霉病": 316, "干叶": 712, "健康叶": 668, "虫孔": 427},
        )
        self.assertIn("Black Sport", info["raw_class_dirs"])
        # The repository manifest was prepared with the inner ros directory while
        # the UI imports the parent dataset folder; downstream commands must
        # receive the base that resolves rel_image_key.
        console = RoseConsole(
            artifacts=ARTIFACTS,
            dataset_root=REAL_DATASET,
            reports_dir=Path(tempfile.gettempdir()) / "rose_console_unused_reports3",
        )
        row = console.first_test_row()
        self.assertIsNotNone(row)
        base = Path(console.manifest_dataset_root())
        self.assertTrue((base / str(row["rel_image_key"])).is_file())
        cmd = console.build_steps("predict_batch", {})[0]["cmd"]
        self.assertEqual(cmd[cmd.index("--dataset-root") + 1], str(base))

    def test_zip_extraction_safe_and_dataset_import(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # malicious archive with path traversal is refused
            bad_zip = tmp / "bad.zip"
            with zipfile.ZipFile(bad_zip, "w") as zf:
                zf.writestr("../evil.txt", b"nope")
            with self.assertRaises(ValueError):
                safe_extract_zip(bad_zip, tmp / "dest_bad")
            self.assertFalse((tmp / "evil.txt").exists())
            # valid archive: build from synthetic dataset
            src_root = _make_synthetic_dataset(tmp)
            good_zip = tmp / "good.zip"
            with zipfile.ZipFile(good_zip, "w") as zf:
                for f in sorted(src_root.rglob("*")):
                    if f.is_file():
                        zf.write(f, f.relative_to(src_root).as_posix())
            data = good_zip.read_bytes()
            console = RoseConsole(
                artifacts=ARTIFACTS,
                reports_dir=tmp / "reports",
                uploads_dir=tmp / "uploads",
                outputs_dir=tmp / "outputs",
                state_file=tmp / "state.json",
            )
            info = console.import_dataset_zip(data, "good.zip")
            self.assertTrue(info["valid"])
            self.assertEqual(info["total_images"], 8)
            state = _read_json(tmp / "state.json")
            self.assertEqual(state["dataset_root"], console.dataset_root)

    def test_task_catalog_and_deferred_full_pipeline(self) -> None:
        for task in [
            "selfcheck",
            "prepare",
            "train",
            "extract",
            "validate",
            "exp1",
            "exp2",
            "predict_one",
            "predict_batch",
            "export_evidence",
            "generate_report",
            "quick_evaluate",
            "full_pipeline",
        ]:
            self.assertIn(task, RoseConsole.TASK_LABELS)
        console = RoseConsole(
            artifacts=ARTIFACTS,
            dataset_root=REAL_DATASET,
            reports_dir=Path(tempfile.gettempdir()) / "rose_console_unused_reports",
        )
        steps = console.build_steps("full_pipeline", {})
        self.assertEqual(len(steps), 10)
        self.assertTrue(all("deferred" in s for s in steps))
        selfcheck = console.build_steps("selfcheck", {})
        self.assertEqual(len(selfcheck), 3)
        self.assertIn("version", selfcheck[1]["cmd"])
        self.assertIn("test-ds", selfcheck[2]["cmd"])
        with self.assertRaises(ValueError):
            console.build_steps("no_such_task", {})

    def test_report_generation_real_artifacts(self) -> None:
        console = RoseConsole(
            artifacts=ARTIFACTS,
            dataset_root=REAL_DATASET or "",
            reports_dir=Path(tempfile.gettempdir()) / "rose_console_unused_reports2",
        )
        with tempfile.TemporaryDirectory() as td:
            info = console.generate_report(td)
            p = Path(info["path"])
            self.assertTrue(p.is_file())
            raw = p.read_bytes()
            self.assertEqual(len(raw), info["bytes"])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), info["sha256"])
            text = raw.decode("utf-8")
            self.assertIn("玫瑰花叶病虫害检测报告", text)
            for zh in ["黑斑病", "霜霉病", "干叶", "健康叶", "虫孔"]:
                self.assertIn(zh, text)
            self.assertIn("99.80%", text)
            self.assertIn("489", text)
            self.assertIn("490", text)
            self.assertIn("91.84%", text)
            self.assertIn("98.16%", text)
            self.assertIn("8.99", text)
            self.assertIn("混淆矩阵", text)
            self.assertIn("R02422", text)
            self.assertIn("叶容量 = 16", text)
            self.assertIn("data:image/", text)
            self.assertNotIn("http://", text)
            self.assertNotIn("https://", text)
            self.assertNotIn("<script src=", text.lower())
            latest = Path(info["latest_path"])
            self.assertTrue(latest.is_file())
            self.assertEqual(latest.read_bytes(), raw)

    def test_report_generation_empty_artifacts_no_crash(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            console = RoseConsole(artifacts=Path(td) / "empty_artifacts", dataset_root="")
            info = console.generate_report(Path(td) / "reports")
            text = Path(info["path"]).read_text(encoding="utf-8")
            self.assertIn("玫瑰花叶病虫害检测报告", text)
            self.assertIn("尚未", text)
            self.assertNotIn("http://", text)
            self.assertNotIn("https://", text)

    def test_cli_help_lists_console(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-m", "rose_detect", "--help"],
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("console", proc.stdout)
        proc2 = subprocess.run(
            [sys.executable, "-m", "rose_detect", "console", "--help"],
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        self.assertEqual(proc2.returncode, 0, msg=proc2.stderr)
        for flag in ["--host", "--port", "--artifacts", "--dataset-root", "--no-browser"]:
            self.assertIn(flag, proc2.stdout)


class ConsoleHTTPTests(unittest.TestCase):
    def _start_server(self, td: Path, dataset_root: Optional[Path]) -> Any:
        server = create_server(
            host="127.0.0.1",
            port=0,
            artifacts=ARTIFACTS,
            dataset_root=dataset_root,
            reports_dir=td / "reports",
            uploads_dir=td / "uploads",
            outputs_dir=td / "outputs",
            state_file=td / "state.json",
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def _get(self, base: str, path: str, timeout: float = 60.0) -> Any:
        return urllib.request.urlopen(base + path, timeout=timeout)

    def _post_json(self, base: str, path: str, obj: Dict[str, Any], timeout: float = 60.0) -> Any:
        req = urllib.request.Request(
            base + path,
            data=json.dumps(obj).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        return urllib.request.urlopen(req, timeout=timeout)

    def test_http_end_to_end_selfcheck_report_and_security(self) -> None:
        with tempfile.TemporaryDirectory() as td_raw:
            td = Path(td_raw)
            server = self._start_server(td, REAL_DATASET)
            base = f"http://127.0.0.1:{server.server_address[1]}"
            with self._get(base, "/") as r:
                page = r.read().decode("utf-8")
                self.assertEqual(r.status, 200)
                self.assertIn("可视化操控台", page)
            with self._get(base, "/api/status") as r:
                status = json.loads(r.read().decode("utf-8"))
                self.assertTrue(status["ok"])
                self.assertTrue(status["engine"]["ok"])
                self.assertTrue(status["model"]["ready"])
                if REAL_DATASET is not None:
                    self.assertTrue(status["dataset"]["valid"])
            with self._get(base, "/api/results") as r:
                res = json.loads(r.read().decode("utf-8"))["results"]
                self.assertEqual(len(res["exp1"]["tracks"]), 4)
                self.assertEqual(res["predict_batch"]["summary"]["correct"], 489)
                self.assertEqual(res["predict_batch"]["summary"]["total"], 490)
            with self._get(base, "/api/samples") as r:
                samples = json.loads(r.read().decode("utf-8"))["samples"]
                self.assertEqual(len(samples), 30)
                self.assertEqual(samples[0]["display_id"], "R00005")
            # start selfcheck job and poll until done
            with self._post_json(base, "/api/job/start", {"task": "selfcheck"}) as r:
                job0 = json.loads(r.read().decode("utf-8"))["job"]
                self.assertEqual(job0["state"], "running")
            job: Dict[str, Any] = {}
            for _ in range(120):
                with self._get(base, "/api/job") as r:
                    job = json.loads(r.read().decode("utf-8"))["job"]
                if job["state"] != "running":
                    break
                threading.Event().wait(0.25)
            self.assertEqual(job["state"], "success", msg=job.get("logs", [])[-5:])
            self.assertEqual(job["exit_code"], 0)
            self.assertEqual(len(job["steps"]), 3)
            self.assertTrue(all(s["status"] == "success" and s["exit_code"] == 0 for s in job["steps"]))
            log_text = "\n".join(job["logs"])
            self.assertIn('"passed":34', log_text)
            self.assertIn('"failed":0', log_text)
            # generate a Chinese detection report through the API
            with self._post_json(base, "/api/report/generate", {}) as r:
                rep = json.loads(r.read().decode("utf-8"))["report"]
                self.assertGreater(rep["bytes"], 100000)
                self.assertIn("rose_leaf_detection_report_", rep["name"])
            with self._get(base, rep["url"]) as r:
                html_bytes = r.read()
                self.assertEqual(r.status, 200)
                self.assertEqual(len(html_bytes), rep["bytes"])
                self.assertIn("玫瑰花叶病虫害检测报告", html_bytes.decode("utf-8"))
            # reports listing
            with self._get(base, "/api/reports") as r:
                reports = json.loads(r.read().decode("utf-8"))["reports"]
                self.assertEqual(len(reports), 1)
                self.assertEqual(reports[0]["name"], rep["name"])
            # security: artifact path traversal is rejected
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self._get(base, "/api/artifact_file?path=../rose_detect/cli.py")
            self.assertEqual(ctx.exception.code, 400)
            ctx.exception.close()
            # invalid dataset import returns 400 with Chinese error
            with self.assertRaises(urllib.error.HTTPError) as ctx2:
                self._post_json(base, "/api/dataset/import", {"path": str(td / "missing")})
            self.assertEqual(ctx2.exception.code, 400)
            body = json.loads(ctx2.exception.read().decode("utf-8"))
            self.assertFalse(body["ok"])
            self.assertIn("目录不存在", body["error"])
            ctx2.exception.close()
            # unknown task returns 400
            with self.assertRaises(urllib.error.HTTPError) as ctx3:
                self._post_json(base, "/api/job/start", {"task": "no_such_task"})
            self.assertEqual(ctx3.exception.code, 400)
            ctx3.exception.close()

    @unittest.skipUnless(REAL_DATASET is not None, "real dataset not present")
    def test_http_predict_sample_and_invalid_image_upload(self) -> None:
        with tempfile.TemporaryDirectory() as td_raw:
            td = Path(td_raw)
            server = self._start_server(td, REAL_DATASET)
            base = f"http://127.0.0.1:{server.server_address[1]}"
            with self._post_json(base, "/api/predict_sample", {"sample_id": 6}, timeout=180) as r:
                payload = json.loads(r.read().decode("utf-8"))
                pred = payload["prediction"]
                self.assertEqual(pred["pred_label"], 0)
                self.assertEqual(pred["pred_zh"], "黑斑病")
                self.assertEqual(pred["compare_equivalence"], "PASS (0 diffs)")
                self.assertEqual(pred["top1"]["sample_id"], 22)
                self.assertEqual(pred["leaf_size"], 16)
                self.assertTrue(str(pred["image_data_url"]).startswith("data:image/jpeg;base64,"))
                self.assertTrue(pred["figure_url"].startswith("/api/artifact_file?path="))
                with self._get(base, pred["figure_url"]) as fr:
                    self.assertEqual(fr.status, 200)
                    self.assertGreater(len(fr.read()), 1000)
            # invalid image bytes are rejected with 400
            req = urllib.request.Request(
                base + "/api/predict_image?filename=bad.jpg",
                data=b"this is not an image",
                headers={"Content-Type": "application/octet-stream"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=60)
            self.assertEqual(ctx.exception.code, 400)
            body = json.loads(ctx.exception.read().decode("utf-8"))
            self.assertIn("不是有效的图片", body["error"])
            ctx.exception.close()

    def test_http_dataset_import_synthetic(self) -> None:
        with tempfile.TemporaryDirectory() as td_raw:
            td = Path(td_raw)
            ds = _make_synthetic_dataset(td)
            server = self._start_server(td, None)
            base = f"http://127.0.0.1:{server.server_address[1]}"
            with self._post_json(base, "/api/dataset/import", {"path": str(ds)}) as r:
                payload = json.loads(r.read().decode("utf-8"))
                self.assertTrue(payload["ok"])
                self.assertTrue(payload["dataset"]["valid"])
                self.assertEqual(payload["dataset"]["total_images"], 8)
                self.assertEqual(payload["dataset"]["class_counts"]["黑斑病"], 3)
            with self._get(base, "/api/status") as r:
                status = json.loads(r.read().decode("utf-8"))
                self.assertTrue(status["dataset"]["valid"])
                self.assertEqual(status["dataset_root"], str(ds))
            # upload a ZIP through the streaming HTTP endpoint
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                for f in sorted(ds.rglob("*")):
                    if f.is_file():
                        zf.write(f, (Path("zip_ds") / f.relative_to(ds)).as_posix())
            req = urllib.request.Request(
                base + "/api/dataset/upload?filename=synthetic.zip",
                data=buf.getvalue(),
                headers={"Content-Type": "application/zip"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=60) as r:
                uploaded = json.loads(r.read().decode("utf-8"))
            self.assertTrue(uploaded["ok"])
            self.assertTrue(uploaded["dataset"]["valid"])
            self.assertEqual(uploaded["dataset"]["total_images"], 8)
            self.assertTrue(uploaded["dataset_root"].startswith(str(td)))
            # empty ZIP upload is rejected with 400
            req2 = urllib.request.Request(
                base + "/api/dataset/upload?filename=empty.zip",
                data=b"",
                headers={"Content-Type": "application/zip"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req2, timeout=60)
            self.assertEqual(ctx.exception.code, 400)
            ctx.exception.close()
            # non-ZIP upload is rejected with 400 and a Chinese error message
            req3 = urllib.request.Request(
                base + "/api/dataset/upload?filename=notzip.zip",
                data=b"this is not a zip file",
                headers={"Content-Type": "application/zip"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx3:
                urllib.request.urlopen(req3, timeout=60)
            self.assertEqual(ctx3.exception.code, 400)
            body3 = json.loads(ctx3.exception.read().decode("utf-8"))
            self.assertIn("不是有效的 ZIP", body3["error"])
            ctx3.exception.close()

    def test_http_job_cancel_idle_and_running_no_deadlock(self) -> None:
        with tempfile.TemporaryDirectory() as td_raw:
            td = Path(td_raw)
            server = self._start_server(td, REAL_DATASET)
            base = f"http://127.0.0.1:{server.server_address[1]}"
            # cancelling while idle must return promptly with idle state
            with self._post_json(base, "/api/job/cancel", {}, timeout=10) as r:
                idle_job = json.loads(r.read().decode("utf-8"))["job"]
                self.assertEqual(idle_job["state"], "idle")
            # inject a slow step to exercise real cancellation of a running subprocess
            server.console.build_steps = lambda task, params: [
                {
                    "name": "长任务取消测试",
                    "cmd": [sys.executable, "-c", "import time; time.sleep(30)"],
                }
            ]
            with self._post_json(base, "/api/job/start", {"task": "selfcheck"}, timeout=10) as r:
                job0 = json.loads(r.read().decode("utf-8"))["job"]
                self.assertEqual(job0["state"], "running")
            threading.Event().wait(0.5)
            with self._post_json(base, "/api/job/cancel", {}, timeout=10) as r:
                self.assertEqual(r.status, 200)
            job: Dict[str, Any] = {}
            for _ in range(80):
                with self._get(base, "/api/job", timeout=10) as r:
                    job = json.loads(r.read().decode("utf-8"))["job"]
                if job["state"] != "running":
                    break
                threading.Event().wait(0.25)
            self.assertEqual(job["state"], "cancelled", msg=job.get("logs", [])[-5:])
            self.assertEqual(job["steps"][0]["status"], "cancelled")
            # server must remain responsive after cancellation
            with self._get(base, "/api/status", timeout=10) as r:
                self.assertEqual(r.status, 200)


if __name__ == "__main__":
    unittest.main(verbosity=2)
