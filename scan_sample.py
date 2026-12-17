#!/usr/bin/env python3
"""虚构企业样张隐私扫描（订单 2630 / S5-SAI-038）。

用法：
    python scan_sample.py [样张.docx 样张.pdf ...]

默认扫描 samples/sai/proposal_sample.docx 与 samples/sai/proposal_sample.pdf：
    - 全文（段落 + 表格 + 页眉页脚；PDF 逐页文本）正则匹配手机号 1[3-9]\\d{9}
      与邮箱 \\S+@\\S+\\.\\S+，任一命中即失败（退出码 1）；
    - 必须出现虚构企业标记「星河科技（虚构）」，否则失败（退出码 1）。

输出格式（验收标准 3 的判据）：
    phone count = 0, email count = 0
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Iterable

PHONE_RE = re.compile(r"1[3-9]\d{9}")
EMAIL_RE = re.compile(r"\S+@\S+\.\S+")
FICTIONAL_COMPANY_MARKER = "星河科技（虚构）"

ROOT = Path(__file__).resolve().parent
DEFAULT_DOCX = ROOT / "samples" / "sai" / "proposal_sample.docx"
DEFAULT_PDF = ROOT / "samples" / "sai" / "proposal_sample.pdf"


def _docx_table_text(table) -> list[str]:
    texts: list[str] = []
    for row in table.rows:
        for cell in row.cells:
            texts.extend(p.text for p in cell.paragraphs)
            for nested in cell.tables:
                texts.extend(_docx_table_text(nested))
    return texts


def extract_docx_text(path: str | Path) -> str:
    """提取 docx 正文段落、表格（含嵌套）、页眉页脚及文档属性的全部文本。"""
    from docx import Document

    doc = Document(str(path))
    chunks: list[str] = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        chunks.extend(_docx_table_text(table))
    for section in doc.sections:
        for hf in (section.header, section.footer):
            chunks.extend(p.text for p in hf.paragraphs)
            for table in hf.tables:
                chunks.extend(_docx_table_text(table))
    props = doc.core_properties
    for value in (props.title, props.subject, props.author, props.comments):
        if value:
            chunks.append(str(value))
    return "\n".join(chunks)


def extract_pdf_text(path: str | Path) -> str:
    """提取 PDF 逐页文本（依赖 pypdf）。"""
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def extract_text(path: str | Path) -> str:
    suffix = Path(path).suffix.lower()
    if suffix == ".docx":
        return extract_docx_text(path)
    if suffix == ".pdf":
        return extract_pdf_text(path)
    raise ValueError(f"不支持的样张格式: {path}")


def count_sensitive(text: str) -> tuple[int, int]:
    """返回 (手机号匹配数, 邮箱匹配数)。"""
    return len(PHONE_RE.findall(text)), len(EMAIL_RE.findall(text))


def _display_path(path: Path) -> str:
    """输出用仓库相对路径（便于评审在任意工作目录复核）。"""
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def scan_files(paths: Iterable[str | Path], *, require_marker: bool = True) -> tuple[int, list[str], bool]:
    """扫描若干文件，返回 (退出码, 输出行, 是否出现虚构企业标记)。"""
    total_phone = 0
    total_email = 0
    lines: list[str] = []
    marker_found = False

    for raw_path in paths:
        path = Path(raw_path)
        shown = _display_path(path)
        if not path.is_file():
            lines.append(f"missing sample file: {shown}")
            return 1, lines, marker_found
        text = extract_text(path)
        phones, emails = count_sensitive(text)
        total_phone += phones
        total_email += emails
        if FICTIONAL_COMPANY_MARKER in text:
            marker_found = marker_found or True
        lines.append(f"scanned {shown}: phone={phones}, email={emails}")
        if phones or emails:
            lines.append(f"FAIL: sensitive pattern found in {shown}")

    lines.append(f"phone count = {total_phone}, email count = {total_email}")
    lines.append(f"fictional company marker present = {marker_found} ({FICTIONAL_COMPANY_MARKER})")

    failed = total_phone > 0 or total_email > 0 or (require_marker and not marker_found)
    return (1 if failed else 0), lines, marker_found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="扫描虚构企业样张中的手机号/邮箱格式字符串")
    parser.add_argument(
        "files",
        nargs="*",
        help="样张文件（默认 samples/sai/proposal_sample.docx 与 .pdf）",
    )
    args = parser.parse_args(argv)
    paths = [Path(p) for p in args.files] if args.files else [DEFAULT_DOCX, DEFAULT_PDF]

    code, lines, _ = scan_files(paths)
    for line in lines:
        print(line)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
