#!/usr/bin/env python3
"""Tests for the environment preflight gate (``rose_detect.preflight``).

Run with:
    python tests/test_preflight.py
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rose_detect import preflight  # noqa: E402

ENGINE = ROOT / ("build/rose_engine.exe" if os.name == "nt" else "build/rose_engine")


def _finder_missing(*modules: str):
    missing = set(modules)

    def finder(name: str):
        return None if name in missing else object()

    return finder


def _which_none(name: str):
    return None


class PreflightReportTests(unittest.TestCase):
    def setUp(self) -> None:
        preflight.reset_cache()

    def test_runtime_report_structure(self) -> None:
        report = preflight.run_preflight("runtime")
        self.assertIn("checks", report)
        self.assertIn("missing_required", report)
        self.assertIn("install_commands", report)
        self.assertEqual(report["profile"], "runtime")
        ids = {c["id"] for c in report["checks"]}
        for expected in ("python", "engine", "pkg:numpy", "pkg:torch", "cmake", "compiler", "make", "dataset"):
            self.assertIn(expected, ids)
        self.assertIsInstance(report["ok"], bool)
        json.dumps(report, ensure_ascii=False)

    @unittest.skipUnless(ENGINE.is_file(), "engine binary not built")
    def test_runtime_ok_with_built_engine(self) -> None:
        report = preflight.run_preflight("runtime")
        engine = [c for c in report["checks"] if c["id"] == "engine"][0]
        self.assertEqual(engine["status"], "ok", msg=engine.get("detail"))

    def test_missing_required_package_blocks(self) -> None:
        report = preflight.run_preflight("runtime", module_finder=_finder_missing("torch"))
        self.assertFalse(report["ok"])
        self.assertIn("pkg:torch", report["missing_required"])
        text = preflight.format_report(report)
        self.assertIn("缺失的必需项", text)
        self.assertIn("pip install", text)

    def test_build_profile_requires_build_tools(self) -> None:
        runtime = preflight.run_preflight("runtime", which_fn=_which_none)
        build = preflight.run_preflight("build", which_fn=_which_none)
        runtime_opt = set(runtime["missing_optional"])
        build_req = set(build["missing_required"])
        self.assertIn("cmake", runtime_opt)
        self.assertNotIn("cmake", runtime["missing_required"])
        self.assertIn("cmake", build_req)
        self.assertIn("compiler", build_req)
        self.assertIn("make", build_req)

    def test_missing_engine_gives_build_command(self) -> None:
        report = preflight.run_preflight(
            "runtime",
            engine_probe=lambda: {"ok": False, "path": None, "error": "not found", "version": None},
        )
        self.assertFalse(report["ok"])
        self.assertIn("engine", report["missing_required"])
        cmds = [c for c in report["checks"] if c["id"] == "engine"][0]["commands"]
        self.assertTrue(cmds)
        joined = " ".join(cmds)
        self.assertTrue("build.ps1" in joined or "build.sh" in joined)
        self.assertIn("安装命令", preflight.format_report(report))


class PreflightCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        preflight.reset_cache()

    def tearDown(self) -> None:
        preflight.reset_cache()

    def test_cache_reuses_report(self) -> None:
        calls = {"n": 0}
        real = preflight.run_preflight

        def counting(*args, **kwargs):
            calls["n"] += 1
            return real(*args, **kwargs)

        with mock.patch.object(preflight, "run_preflight", side_effect=counting):
            first = preflight.cached_report("runtime")
            second = preflight.cached_report("runtime")
        self.assertEqual(calls["n"], 1)
        self.assertEqual(first["generated_at"], second["generated_at"])

    def test_enforce_returns_report_only_when_blocked(self) -> None:
        blocked = preflight.run_preflight("runtime", module_finder=_finder_missing("numpy"))
        with mock.patch.object(preflight, "cached_report", return_value=blocked):
            self.assertIsNotNone(preflight.enforce_preflight("runtime"))
        ok_report = preflight.run_preflight("runtime")
        with mock.patch.object(preflight, "cached_report", return_value=ok_report):
            self.assertIsNone(preflight.enforce_preflight("runtime"))


class PreflightCliTests(unittest.TestCase):
    def test_cli_preflight_json(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "rose_detect", "preflight", "--json"],
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr[-800:])
        data = json.loads(proc.stdout)
        self.assertIn("checks", data)
        self.assertTrue(any(c["id"] == "engine" for c in data["checks"]))

    def test_cli_preflight_text_contains_header(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "rose_detect", "preflight"],
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr[-800:])
        self.assertIn("运行环境预检", proc.stdout)

    def test_cli_blocked_returns_3(self) -> None:
        import tempfile

        script = (
            "import sys\n"
            f"sys.path.insert(0, {str(ROOT)!r})\n"
            "from rose_detect import preflight\n"
            "fake = {'ok': False, 'profile': 'runtime', 'missing_required': ['engine'],\n"
            "        'install_commands': ['echo build'],\n"
            "        'checks': [{'id': 'engine', 'name': 'C11 engine', 'status': 'missing',\n"
            "                    'required': True, 'detail': 'not found', 'commands': ['echo build']}]}\n"
            "preflight.run_preflight = lambda *a, **k: fake\n"
            "from rose_detect.cli import main\n"
            "sys.exit(main(['prepare-data', '--dataset-root', '.', '--out-dir', "
            f"{str(ROOT / 'artifacts' / '__preflight_blocked__')!r}]))\n"
        )
        with tempfile.TemporaryDirectory() as td:
            script_path = Path(td) / "blocked_probe.py"
            script_path.write_text(script, encoding="utf-8")
            env = dict(os.environ)
            env.pop("ROSE_SKIP_PREFLIGHT", None)
            proc = subprocess.run(
                [sys.executable, "-B", str(script_path)],
                cwd=str(ROOT),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=180,
            )
        self.assertEqual(proc.returncode, 3, msg=proc.stderr[-800:])
        self.assertIn("已阻止继续使用系统", proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
