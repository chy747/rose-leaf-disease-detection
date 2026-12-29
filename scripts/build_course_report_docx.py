#!/usr/bin/env python3
"""Build docs/COURSE_DESIGN_REPORT.docx from docs/COURSE_DESIGN_REPORT.md.

The Markdown file is the single source of truth.  This converter intentionally
supports only the constructs used by the report: ATX headings, GFM tables,
fenced code blocks, standalone images, bullet/numbered lists, blockquotes and
inline bold/code spans.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

REPO_ROOT = Path(__file__).resolve().parent.parent

BODY_LATIN = "Times New Roman"
BODY_EA = "宋体"
HEAD_LATIN = "Arial"
HEAD_EA = "微软雅黑"
CODE_FONT = "Consolas"

INLINE_RE = re.compile(r"(\*\*.*?\*\*|`[^`]*`)")
IMAGE_RE = re.compile(r"^!\[(.*?)\]\((.*?)\)\s*$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
BULLET_RE = re.compile(r"^(\s*)[-*]\s+(.*)$")
NUMBER_RE = re.compile(r"^(\s*)\d+\.\s+(.*)$")

REQUIRED_SECTIONS = [
    "所选方案（勾选一项）",
    "1　设计目标与总体方案",
    "1.1　摘要",
    "1.2　选型说明与任务边界",
    "1.3　系统总体设计",
    "2　数据准备与特征表示",
    "2.1　标签映射与样本清点",
    "2.2　样本记录与特征构建",
    "3　数据结构选型与自主实现",
    "3.1　结构一　MetricBallTree（环形边界度量球树）",
    "3.2　结构二　TopKMaxHeap（定容大根堆）",
    "3.3　结构测试记录",
    "3.4　结构图与操作前后对照",
    "4　核心算法设计与验证　／　方案三",
    "4.1　视觉模型与特征库",
    "4.2　自主分类与验证选参",
    "4.3　实验一：传统特征与深度特征",
    "4.4　算法流程图与逐步核验（所选方案填写）",
    "5　对照实验与复杂度分析",
    "5.1　实验设计与正确性检查",
    "5.2　运行开销与重复计时",
    "5.3　理论与实测对照",
    "6　分类结果与系统演示",
    "6.1　单图预测与参数变更",
    "6.2　批量预测与五分类混淆矩阵",
    "6.3　误分案例与原因分析",
    "7　总结、分工与运行复现",
    "7.1　设计结论与反思",
    "7.2　个人分工与答辩准备",
    "7.3　从源代码复现实验",
    "7.4　参考资料与提交核对",
    "7.5　个人过程记录与迭代佐证",
    "附录　过程学习抽查单（教师填写）",
    "附录　课程设计评价表（教师填写）",
]

FORBIDDEN_MARKERS = [
    "〔概括五分类任务",
    "建议完成实验后填写",
    "填写说明",
    "仅选本方案的组保留本页",
    "〔填写〕",
    "〔插入",
    "〔说明",
    "〔若现场",
    "〔请结合",
    "□　方案一　传统图像特征与 K 近邻分类（基础型）",
    "□　方案二　传统图像特征与二叉决策树分类（综合型）",
    "4　核心算法设计与验证　／　方案一",
    "4　核心算法设计与验证　／　方案二",
]

REQUIRED_MARKERS = [
    "☑　方案三　深度视觉特征提取与数据结构优化（创新型）",
]

NO_PAGE_BREAK_BEFORE = {"所选方案（勾选一项）"}


def _style_run(
    run: Any,
    *,
    size: float = 10.5,
    bold: bool = False,
    italic: bool = False,
    font: str = BODY_LATIN,
    east_asia: str = BODY_EA,
    color: Tuple[int, int, int] | None = None,
) -> None:
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    if color is not None:
        run.font.color.rgb = RGBColor(*color)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:eastAsia"), east_asia)


def _add_inline_runs(
    paragraph: Any,
    text: str,
    *,
    size: float = 10.5,
    bold: bool = False,
    italic: bool = False,
    color: Tuple[int, int, int] | None = None,
) -> None:
    for token in INLINE_RE.split(text):
        if not token:
            continue
        if token.startswith("**") and token.endswith("**") and len(token) >= 4:
            run = paragraph.add_run(token[2:-2])
            _style_run(
                run,
                size=size,
                bold=True,
                italic=italic,
                color=color,
            )
        elif token.startswith("`") and token.endswith("`") and len(token) >= 2:
            run = paragraph.add_run(token[1:-1])
            _style_run(
                run,
                size=max(7.0, size - 0.8),
                bold=bold,
                italic=italic,
                font=CODE_FONT,
                east_asia=CODE_FONT,
                color=color,
            )
        else:
            run = paragraph.add_run(token)
            _style_run(
                run,
                size=size,
                bold=bold,
                italic=italic,
                color=color,
            )


def _shade_cell(cell: Any, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def _set_repeat_header(row: Any) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    tr_pr.append(el)


def _set_cant_split(row: Any) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:cantSplit")
    tr_pr.append(el)


def _add_table(doc: Any, rows: Sequence[Sequence[str]]) -> None:
    ncols = len(rows[0])
    table = doc.add_table(rows=len(rows), cols=ncols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True

    if ncols <= 2:
        font_size = 9.5
    elif ncols <= 4:
        font_size = 9.0
    else:
        font_size = 8.0

    for ri, row in enumerate(rows):
        for ci in range(ncols):
            text = row[ci] if ci < len(row) else ""
            cell = table.cell(ri, ci)
            cell.text = ""
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.space_before = Pt(0)
            paragraph.paragraph_format.space_after = Pt(0)
            paragraph.paragraph_format.line_spacing = 1.0
            _add_inline_runs(
                paragraph,
                text,
                size=font_size,
                bold=(ri == 0),
            )
            if ri == 0:
                _shade_cell(cell, "D9E2F3")
        _set_cant_split(table.rows[ri])
    _set_repeat_header(table.rows[0])


def _add_code_block(doc: Any, lines: Sequence[str]) -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.left_indent = Cm(0.25)
    paragraph.paragraph_format.right_indent = Cm(0.1)
    paragraph.paragraph_format.space_before = Pt(3)
    paragraph.paragraph_format.space_after = Pt(5)
    paragraph.paragraph_format.line_spacing = 1.0
    paragraph.paragraph_format.keep_together = True

    p_pr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), "F2F2F2")
    p_pr.append(shd)

    for idx, line in enumerate(lines):
        run = paragraph.add_run(line)
        _style_run(run, size=8.0, font=CODE_FONT, east_asia=CODE_FONT)
        if idx < len(lines) - 1:
            run.add_break()


def _add_image(doc: Any, alt: str, rel_path: str, base_dir: Path) -> str:
    path = (base_dir / rel_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"image not found: {path}")
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(6)
    paragraph.paragraph_format.space_after = Pt(2)
    run = paragraph.add_run()
    run.add_picture(str(path), width=Cm(16.2))

    caption = doc.add_paragraph()
    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_after = Pt(8)
    cap_run = caption.add_run(alt)
    _style_run(cap_run, size=9.0, italic=True, color=(0x40, 0x40, 0x40))
    return rel_path


def _add_heading(doc: Any, text: str, level: int, *, page_break: bool) -> None:
    if page_break:
        doc.add_page_break()
    paragraph = doc.add_paragraph(style=f"Heading {level}")
    paragraph.paragraph_format.keep_with_next = True
    if level == 1:
        paragraph.paragraph_format.space_before = Pt(10)
        paragraph.paragraph_format.space_after = Pt(7)
        size = 16.0
    elif level == 2:
        paragraph.paragraph_format.space_before = Pt(8)
        paragraph.paragraph_format.space_after = Pt(4)
        size = 13.0
    else:
        paragraph.paragraph_format.space_before = Pt(6)
        paragraph.paragraph_format.space_after = Pt(3)
        size = 11.5
    run = paragraph.add_run(text)
    _style_run(
        run,
        size=size,
        bold=True,
        font=HEAD_LATIN,
        east_asia=HEAD_EA,
        color=(0, 0, 0),
    )


def _add_title(doc: Any, text: str) -> None:
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(20)
    paragraph.paragraph_format.space_after = Pt(12)
    run = paragraph.add_run(text)
    _style_run(
        run,
        size=22.0,
        bold=True,
        font=HEAD_LATIN,
        east_asia="黑体",
        color=(0, 0, 0),
    )


def _add_footer_page_number(section: Any) -> None:
    footer = section.footer
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run_begin = paragraph.add_run()
    _style_run(run_begin, size=9.0)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    run_begin._r.append(fld_begin)

    run_instr = paragraph.add_run()
    _style_run(run_instr, size=9.0)
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    run_instr._r.append(instr)

    run_end = paragraph.add_run()
    _style_run(run_end, size=9.0)
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run_end._r.append(fld_end)


def build_docx(md_path: Path, out_path: Path, repo_root: Path) -> Dict[str, Any]:
    text = md_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    doc = Document()

    # Page setup: A4, comfortable margins for dense tables.
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    _add_footer_page_number(section)

    # Normal style defaults.
    normal = doc.styles["Normal"]
    normal.font.name = BODY_LATIN
    normal.font.size = Pt(10.5)
    normal_el = normal.element
    normal_rpr = normal_el.get_or_add_rPr()
    normal_rfonts = normal_rpr.find(qn("w:rFonts"))
    if normal_rfonts is None:
        normal_rfonts = OxmlElement("w:rFonts")
        normal_rpr.insert(0, normal_rfonts)
    normal_rfonts.set(qn("w:eastAsia"), BODY_EA)

    doc.core_properties.title = "《数据结构》课程设计报告：基于机器视觉的玫瑰花叶病虫害检测系统"
    doc.core_properties.author = "课程设计项目组"

    i = 0
    seen_title = False
    seen_table = False
    images: List[str] = []

    while i < len(lines):
        line = lines[i]

        # Fenced code block.
        if line.strip().startswith("```"):
            code_lines: List[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            if i < len(lines):
                i += 1
            _add_code_block(doc, code_lines)
            continue

        # Blank line.
        if not line.strip():
            i += 1
            continue

        # Heading.
        match = HEADING_RE.match(line)
        if match:
            level = len(match.group(1))
            heading_text = match.group(2).strip()
            if level == 1 and not seen_title:
                _add_title(doc, heading_text)
                seen_title = True
            else:
                doc_level = max(1, level - 1)
                _add_heading(
                    doc,
                    heading_text,
                    doc_level,
                    page_break=(
                        doc_level == 1
                        and heading_text not in NO_PAGE_BREAK_BEFORE
                    ),
                )
            i += 1
            continue

        # GFM table.
        if (
            line.strip().startswith("|")
            and i + 1 < len(lines)
            and lines[i + 1].strip().startswith("|")
            and "---" in lines[i + 1]
        ):
            table_lines: List[str] = []
            j = i
            while j < len(lines) and lines[j].strip().startswith("|"):
                table_lines.append(lines[j].strip())
                j += 1
            rows: List[List[str]] = []
            for row_idx, row_line in enumerate(table_lines):
                if row_idx == 1:
                    continue
                cells = [
                    cell.strip()
                    for cell in row_line.strip("|").split("|")
                ]
                rows.append(cells)
            _add_table(doc, rows)
            seen_table = True
            i = j
            continue

        # Standalone image.
        image_match = IMAGE_RE.match(line.strip())
        if image_match:
            alt, rel_path = image_match.group(1), image_match.group(2)
            images.append(_add_image(doc, alt, rel_path, md_path.parent))
            i += 1
            continue

        # Horizontal rule.
        if re.match(r"^-{3,}\s*$", line.strip()):
            i += 1
            continue

        # Blockquote.
        if line.lstrip().startswith(">"):
            paragraph = doc.add_paragraph()
            paragraph.paragraph_format.left_indent = Cm(0.75)
            paragraph.paragraph_format.space_after = Pt(3)
            _add_inline_runs(
                paragraph,
                line.lstrip()[1:].strip(),
                size=10.5,
                italic=True,
                color=(0x55, 0x55, 0x55),
            )
            i += 1
            continue

        # Bullet list (including nested bullets).
        bullet_match = BULLET_RE.match(line)
        if bullet_match:
            indent = len(bullet_match.group(1))
            paragraph = doc.add_paragraph(style="List Bullet")
            paragraph.paragraph_format.left_indent = Cm(0.65 + (0.55 if indent >= 2 else 0.0))
            paragraph.paragraph_format.space_after = Pt(2)
            _add_inline_runs(
                paragraph,
                bullet_match.group(2),
                size=10.5,
            )
            i += 1
            continue

        # Numbered list.
        number_match = NUMBER_RE.match(line)
        if number_match:
            indent = len(number_match.group(1))
            paragraph = doc.add_paragraph(style="List Number")
            paragraph.paragraph_format.left_indent = Cm(0.65 + (0.55 if indent >= 2 else 0.0))
            paragraph.paragraph_format.space_after = Pt(2)
            _add_inline_runs(
                paragraph,
                number_match.group(2),
                size=10.5,
            )
            i += 1
            continue

        # Plan-selection checkboxes: no first-line indent.
        if line.strip().startswith(("□", "☑")):
            paragraph = doc.add_paragraph()
            paragraph.paragraph_format.space_before = Pt(2)
            paragraph.paragraph_format.space_after = Pt(2)
            _add_inline_runs(paragraph, line.strip(), size=11.5)
        # Cover matter before the first table is centered.
        elif not seen_table:
            paragraph = doc.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.space_after = Pt(5)
            _add_inline_runs(paragraph, line.strip(), size=12.0)
        else:
            paragraph = doc.add_paragraph()
            paragraph.paragraph_format.first_line_indent = Pt(21)
            paragraph.paragraph_format.line_spacing = 1.25
            paragraph.paragraph_format.space_after = Pt(4)
            _add_inline_runs(paragraph, line, size=10.5)
        i += 1

    _set_document_properties(doc)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    _normalize_app_metadata(out_path)
    return {"images": images}


def _set_document_properties(doc: Any) -> None:
    """Write honest core properties instead of the python-docx template defaults."""
    cp = doc.core_properties
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    cp.title = "《数据结构》课程设计报告：基于机器视觉的玫瑰花叶病虫害检测系统"
    cp.subject = "《数据结构》课程设计报告（方案三：深度视觉特征提取与数据结构优化）"
    cp.author = "〔请填写〕"
    cp.last_modified_by = "scripts/build_course_report_docx.py"
    cp.category = "课程设计报告"
    cp.keywords = "玫瑰花叶病虫害；图像分类；深度度量学习；FW-KkNN；度量球树；大根堆"
    cp.comments = (
        "Source: docs/COURSE_DESIGN_REPORT.md; generated by "
        "scripts/build_course_report_docx.py (python-docx)."
    )
    cp.revision = 1
    cp.created = now
    cp.modified = now


def _normalize_app_metadata(out_path: Path) -> None:
    """Replace template app.xml defaults (Word for Mac, Pages=1) with honest metadata.

    python-docx starts from a stock template whose docProps/app.xml claims
    ``Microsoft Macintosh Word`` and ``<Pages>1</Pages>``.  The real page count is
    only known after Word renders the document, so the unreliable counters are
    removed and Application is set to the actual generator.
    """
    with zipfile.ZipFile(out_path, "r") as zin:
        infos = zin.infolist()
        blobs = {info.filename: zin.read(info.filename) for info in infos}
    app_xml = blobs.get("docProps/app.xml")
    if app_xml is not None:
        text = app_xml.decode("utf-8")
        text = re.sub(
            r"<Application>.*?</Application>",
            "<Application>python-docx</Application>",
            text,
        )
        text = re.sub(r"<AppVersion>.*?</AppVersion>", "", text)
        for tag in ("Pages", "Words", "Characters", "Lines", "Paragraphs", "TotalTime"):
            text = re.sub(rf"<{tag}>.*?</{tag}>", "", text)
        blobs["docProps/app.xml"] = text.encode("utf-8")
    tmp_path = out_path.with_name(out_path.name + ".tmp")
    with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in infos:
            zout.writestr(info.filename, blobs[info.filename])
    tmp_path.replace(out_path)


def _display_path(path: Path) -> str:
    """Return a repo-relative POSIX path, or the absolute path when outside the repo."""
    try:
        return str(path.resolve().relative_to(REPO_ROOT.resolve())).replace("\\", "/")
    except ValueError:
        return str(path.resolve())


def _collect_docx_text(doc: Any) -> str:
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the course design report DOCX.")
    parser.add_argument("--md", default="docs/COURSE_DESIGN_REPORT.md")
    parser.add_argument("--out", default="docs/COURSE_DESIGN_REPORT.docx")
    parser.add_argument("--log", default="artifacts/logs/course_report_build.log")
    args = parser.parse_args(argv)

    md_path = Path(args.md)
    if not md_path.is_absolute():
        md_path = (REPO_ROOT / md_path).resolve()
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = (REPO_ROOT / out_path).resolve()
    log_path = Path(args.log)
    if not log_path.is_absolute():
        log_path = (REPO_ROOT / log_path).resolve()

    build_info = build_docx(md_path, out_path, REPO_ROOT)

    # Re-open the generated DOCX to verify the actual artifact.
    reopened = Document(str(out_path))
    full_text = _collect_docx_text(reopened)
    missing_sections = [
        s for s in REQUIRED_SECTIONS if s not in full_text
    ]
    missing_markers = [
        marker for marker in REQUIRED_MARKERS if marker not in full_text
    ]
    found_markers = [
        marker for marker in FORBIDDEN_MARKERS if marker in full_text
    ]
    placeholders = sorted(set(re.findall(r"〔[^〕]*〕", full_text)))

    docx_bytes = out_path.read_bytes()
    ok = (
        not missing_sections
        and not missing_markers
        and not found_markers
        and len(reopened.tables) > 0
        and len(reopened.inline_shapes) > 0
        and len(reopened.paragraphs) > 0
    )

    report: Dict[str, Any] = {
        "ok": bool(ok),
        "command": (
            "python -B scripts/build_course_report_docx.py "
            f"--md {_display_path(md_path)} "
            f"--out {_display_path(out_path)} "
            f"--log {_display_path(log_path)}"
        ),
        "exit_code": 0 if ok else 1,
        "md": _display_path(md_path),
        "docx": _display_path(out_path),
        "md_bytes": md_path.stat().st_size,
        "bytes": len(docx_bytes),
        "sha256": hashlib.sha256(docx_bytes).hexdigest(),
        "paragraphs": len(reopened.paragraphs),
        "tables": len(reopened.tables),
        "inline_shapes": len(reopened.inline_shapes),
        "images_embedded": build_info["images"],
        "sections": REQUIRED_SECTIONS,
        "missing_sections": missing_sections,
        "missing_markers": missing_markers,
        "template_markers_found": found_markers,
        "bracketed_placeholders": placeholders,
    }

    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    log_path.write_text(log_text, encoding="utf-8", newline="\n")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
