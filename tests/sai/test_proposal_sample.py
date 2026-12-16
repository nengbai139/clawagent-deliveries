"""Word 模板与虚构企业样张测试（订单 2630 / S5-SAI-038）。

覆盖验收标准 3（样张为虚构企业，全文正则扫描不含手机号/邮箱格式字符串），
以及模板样式、九章占位符、样张内容完整性等可复核项。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from docx import Document

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import scan_sample as scanner  # noqa: E402

TEMPLATE_PATH = ROOT / "templates" / "sai" / "proposal_v1.docx"
SAMPLE_DOCX = ROOT / "samples" / "sai" / "proposal_sample.docx"
SAMPLE_PDF = ROOT / "samples" / "sai" / "proposal_sample.pdf"
CONFIG_PATH = ROOT / "proposal_sections.yaml"


def _config() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def test_sample_uses_fictional_company_and_has_no_phone_or_email():
    """验收标准 3：样张（docx + PDF）为虚构企业，全文无手机号/邮箱格式字符串。"""
    docx_text = scanner.extract_docx_text(SAMPLE_DOCX)
    pdf_text = scanner.extract_pdf_text(SAMPLE_PDF)

    assert "星河科技（虚构）" in docx_text
    assert "星河科技（虚构）" in pdf_text
    # 虚构样张不得出现真实客户或真实个人信息（仅使用虚构标记）
    assert "星河科技" in docx_text

    for label, text in (("docx", docx_text), ("pdf", pdf_text)):
        phones = scanner.PHONE_RE.findall(text)
        emails = scanner.EMAIL_RE.findall(text)
        assert phones == [], f"{label} 出现手机号格式字符串: {phones}"
        assert emails == [], f"{label} 出现邮箱格式字符串: {emails}"

    code, lines, marker = scanner.scan_files([SAMPLE_DOCX, SAMPLE_PDF])
    assert code == 0
    assert marker is True
    joined = "\n".join(lines)
    assert "phone count = 0, email count = 0" in joined


def test_scan_sample_cli_exits_zero_and_prints_zero_counts():
    """验收标准 3：复跑 `python scan_sample.py` 得到 0 计数并退出 0。"""
    result = subprocess.run(
        [sys.executable, str(ROOT / "scan_sample.py")],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "phone count = 0, email count = 0" in result.stdout
    assert "fictional company marker present = True" in result.stdout
    assert "samples/sai/proposal_sample.docx" in result.stdout
    assert "samples/sai/proposal_sample.pdf" in result.stdout
    # 证据输出不含构建机绝对路径
    assert str(ROOT) not in result.stdout


def test_scanner_positive_control_detects_phone_and_email(tmp_path):
    """阴性对照：扫描器确实能抓到手机号与邮箱格式字符串，不是恒绿。"""
    fake_phone = "13800138000"
    fake_email = "fake.user@example.com"
    assert scanner.count_sensitive(f"联系 {fake_phone} 或 {fake_email}") == (1, 1)

    doc_path = tmp_path / "leaky.docx"
    doc = Document()
    doc.add_paragraph(f"虚构测试坏样本：手机 {fake_phone}，邮箱 {fake_email}")
    doc.save(str(doc_path))
    code, lines, _ = scanner.scan_files([doc_path], require_marker=False)
    assert code == 1
    assert any("phone count = 1, email count = 1" in line for line in lines)


def test_sample_docx_contains_all_nine_chapters_and_metadata():
    """样张填充全部 9 章内容：封面元数据 + 第 2-9 章标题与内容。"""
    config = _config()
    doc = Document(str(SAMPLE_DOCX))
    paragraphs = [p.text for p in doc.paragraphs]
    full = "\n".join(paragraphs)
    table_text = "\n".join(
        cell.text for table in doc.tables for row in table.rows for cell in row.cells
    )
    combined = full + "\n" + table_text

    # 第 1 章封面（程序填充）
    assert "1 封面" in paragraphs
    assert "客户企业名：星河科技（虚构）" in full
    assert "方案编号：SAI-2630-DEMO-001" in full
    assert "日期：2026-12-16" in full

    # 第 2-9 章
    heading1 = [p.text for p in doc.paragraphs if p.style.name == "Heading 1"]
    expected = [f"{s['chapter']} {s['title']}" for s in config["sections"] if s["chapter"] != 1]
    assert heading1 == expected

    # 各章关键内容与数据源口径
    assert "已确认的沟通纪要" in combined
    assert "A 型独立办公室" in combined and "60 个" in combined
    assert "基础会员权益" in combined
    assert "人工智能与软件" in combined
    assert "2027-01-15" in combined and "2026-12-16" in combined
    assert "QT-2630-001" in combined and "4400000" in combined
    assert "AI 未参与本章生成" in combined
    assert "入驻需要准备哪些材料" in combined
    assert "陈默（虚构）" in combined and "由业务员填写" in combined


def test_sample_docx_quote_table_is_integer_cents():
    """第 7 章报价表金额列为「分」整数，合计等于明细之和。"""
    doc = Document(str(SAMPLE_DOCX))
    quote_table = None
    for table in doc.tables:
        header = [c.text for c in table.rows[0].cells]
        if "金额（分）" in header:
            quote_table = table
            break
    assert quote_table is not None, "样张缺少第 7 章商务报价计算结果表"
    rows = [[c.text for c in row.cells] for row in quote_table.rows[1:]]
    amounts = [int(r[3]) for r in rows if r[0] != "合计"]
    total = int(next(r[3] for r in rows if r[0] == "合计"))
    assert all(str(a).isdigit() for a in amounts)
    assert sum(amounts) == total == 4400000
    # 单价 × 数量 等于金额（金额单位为分）
    qty = {"2 间": 2, "48 个": 48, "1 项": 1}
    for r in rows:
        if r[0] == "合计":
            continue
        assert int(r[2]) * qty[r[1]] == int(r[3])


def test_sample_pdf_contains_all_nine_chapters():
    """PDF 样张可解析，包含虚构企业标记、方案编号与第 1-9 章内容。"""
    from pypdf import PdfReader

    reader = PdfReader(str(SAMPLE_PDF))
    assert len(reader.pages) >= 5
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "星河科技（虚构）" in text
    assert "SAI-2630-DEMO-001" in text
    assert "1 封面" in text
    for s in _config()["sections"]:
        if s["chapter"] == 1:
            continue
        assert f"{s['chapter']} {s['title']}" in text
    assert "4400000" in text
    assert "陈默（虚构）" in text


def test_template_has_required_styles_and_header_footer():
    """Word 模板预留标题、正文、表格、页眉页脚样式（品牌占位来自 S2-BRAND mock）。"""
    doc = Document(str(TEMPLATE_PATH))
    style_names = {s.name for s in doc.styles}
    for required in (
        "Heading 1",
        "Heading 2",
        "Heading 3",
        "Normal",
        "Proposal Body",
        "Proposal Table Text",
        "Table Grid",
        "Header",
        "Footer",
    ):
        assert required in style_names, f"模板缺少样式: {required}"

    section = doc.sections[0]
    header_text = section.header.paragraphs[0].text
    footer_text = section.footer.paragraphs[0].text
    assert "{{brand.name}}" in header_text
    assert "{{cover.proposal_no}}" in footer_text
    assert "{{brand.name}}" in footer_text
    # 模板表格使用表格样式
    assert doc.tables and all(t.style.name == "Table Grid" for t in doc.tables)


def test_template_has_placeholder_for_each_of_nine_sections():
    """模板替身记号与 YAML 九章 section_key 一一对应。"""
    config = _config()
    doc = Document(str(TEMPLATE_PATH))
    chunks = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                chunks.append(cell.text)
    full = "\n".join(chunks)

    assert "{{cover.customer_name}}" in full
    assert "{{cover.proposal_no}}" in full
    assert "{{cover.date}}" in full
    for section in config["sections"]:
        token = "{{" + section["section_key"] + "}}"
        assert token in full, f"模板缺少占位符 {token}"

    # 占位符索引表有 9 行，章节号与 section_key 对应
    index_table = doc.tables[0]
    row_keys = [row.cells[1].text for row in index_table.rows[1:]]
    assert row_keys == [s["section_key"] for s in config["sections"]]
    row_placeholders = [row.cells[2].text for row in index_table.rows[1:]]
    assert row_placeholders == ["{{" + s["section_key"] + "}}" for s in config["sections"]]


def test_sample_uses_template_styles():
    """样张沿用模板样式（标题 1/2/3、正文、表格），品牌占位可替换。"""
    doc = Document(str(SAMPLE_DOCX))
    used = {p.style.name for p in doc.paragraphs}
    assert "Heading 1" in used
    assert "Heading 2" in used
    assert "Proposal Body" in used
    assert "Title" in used
    assert doc.tables and all(t.style.name == "Table Grid" for t in doc.tables)
    assert not any("{{" in p.text for p in doc.paragraphs), "样张不应残留占位符"
