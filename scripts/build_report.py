"""Build the offline single-file HTML delivery dashboard.

Usage:
  python scripts/build_report.py --artifacts artifacts --out artifacts/report/dashboard.html

The command collects all measured artifacts, renders the standalone HTML report
(all CSS inline, all figures embedded as base64 data URIs), writes it as UTF-8
with LF line endings, and prints a JSON summary to stdout.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rose_detect.report import build_dashboard  # noqa: E402

_SECTION_RE = re.compile(r'<section id="([^"]+)"')
_IMAGE_RE = re.compile(r'src="data:image/[A-Za-z0-9.+-]+;base64,')


def _extract_sections(html_text: str) -> List[str]:
    return _SECTION_RE.findall(html_text)


def _count_images(html_text: str) -> int:
    return len(_IMAGE_RE.findall(html_text))


def main(argv: Optional[Sequence[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:
            pass

    parser = argparse.ArgumentParser(
        description="生成离线单文件 HTML 可视化交付报告（无 CDN / 无外链资源）"
    )
    parser.add_argument(
        "--artifacts",
        default="artifacts",
        help="artifacts 目录（默认：artifacts）",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="输出 HTML 路径（默认：<artifacts>/report/dashboard.html）",
    )
    args = parser.parse_args(argv)

    artifacts_dir = Path(args.artifacts)
    out_path = (
        Path(args.out)
        if args.out is not None
        else artifacts_dir / "report" / "dashboard.html"
    )

    built = build_dashboard(artifacts_dir, out_path)
    raw = built.read_bytes()
    html_text = raw.decode("utf-8")
    summary: Dict[str, Any] = {
        "ok": True,
        "out": str(built),
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "sections": _extract_sections(html_text),
        "images_embedded": _count_images(html_text),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
