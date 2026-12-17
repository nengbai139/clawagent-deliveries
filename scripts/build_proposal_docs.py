#!/usr/bin/env python3
"""生成招商方案书 Word 模板、虚构企业样张（docx + PDF）。

用法：
    python scripts/build_proposal_docs.py

产物：
    templates/sai/proposal_v1.docx
    samples/sai/proposal_sample.docx
    samples/sai/proposal_sample.pdf

样式占位对齐 S2-BRAND（未合入前用 proposal_sections.yaml 里的 brand_style_stub：
主色 #1F4E79、强调色 #2E75B6、中文字体 微软雅黑 / 拉丁字体 Arial）。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import yaml
from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "proposal_sections.yaml"
TEMPLATE_PATH = ROOT / "templates" / "sai" / "proposal_v1.docx"
SAMPLE_DOCX_PATH = ROOT / "samples" / "sai" / "proposal_sample.docx"
SAMPLE_PDF_PATH = ROOT / "samples" / "sai" / "proposal_sample.pdf"
FONT_CANDIDATES = (
    os.getenv("PROPOSAL_PDF_FONT", ""),
    "/var/www/qdbot_app/assets/google_fonts/NotoSansSC-subset.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
)

# 虚构企业样张元数据（全部虚构，无真实个人信息/企业信息）
SAMPLE_META = {
    "company": "星河科技（虚构）",
    "proposal_no": "SAI-2630-DEMO-001",
    "date": "2026-12-16",
    "prepared_by": "会员空间平台招商中心（虚构）",
    "quote_no": "QT-2630-001",
    "lease_start": "2027-01-15",
}

SECTION_CONTENT: dict[str, dict[str, Any]] = {
    "cover": {},
    "needs_understanding": {
        "blocks": [
            ("h2", "2.1 需求摘要"),
            (
                "p",
                "根据 2026-12-10 已确认的沟通纪要与线索需求，星河科技（虚构）计划于 2027 年 1 月"
                "将约 60 人的研发与商务团队迁入会员空间。客户的核心诉求集中在三个方面：一是获得"
                "可灵活扩展的独立办公与开放工位组合；二是接入产业资源对接活动，尤其关注人工智能"
                "与软件、智能制造方向的供需撮合；三是享受统一的会员服务与政策申报辅导。",
            ),
            ("h2", "2.2 规模与配置判断"),
            (
                "p",
                "结合客户现有团队结构与未来 6 个月的招聘计划，建议采用「2 间独立办公室 + 48 个"
                "开放工位」的配置，总工位数 60 个；同时在开放工位区预留 10 个可扩展工位，便于"
                "团队扩张时快速调整，无需重新签约。",
            ),
            ("h2", "2.3 关键假设"),
            (
                "bullets",
                [
                    "团队规模以已确认纪要中的 60 人测算，不含外部顾问与短期驻场人员。",
                    "入驻时间以 2027-01-15 起租为基准，具体日期以双方签署的合同为准。",
                    "本方案仅依据已确认纪要与线索需求，不引用任何未确认的口头承诺。",
                ],
            ),
        ]
    },
    "space_plan": {
        "blocks": [
            (
                "p",
                "基于线索需求与已审批报价项，推荐采用 A 型独立办公室与开放工位区组合的方案："
                "既满足研发团队的专注办公需求，也为商务团队的协作讨论留出共享空间。",
            ),
            (
                "table",
                {
                    "headers": ["房型 / 空间", "数量", "工位数", "说明"],
                    "rows": [
                        ["A 型独立办公室", "2 间", "12 个", "每间 6 工位，含独立门禁与会议角"],
                        ["开放工位区 B", "48 个", "48 个", "含 4 个可升降工位与 2 个共享打印位"],
                        ["合计", "—", "60 个", "数据来源：已审批报价单报价项（程序填充）"],
                    ],
                    "widths": [40, 22, 24, 84],
                },
            ),
            (
                "note",
                "本章推荐文字由 AI 起草；房型与工位数由程序从报价项填入，未由 AI 改写。",
            ),
        ]
    },
    "member_benefits": {
        "blocks": [
            (
                "p",
                "本章从已发布的权益库中选取适合 60 人研发与商务团队的会员权益，并按入驻周期串联说明。",
            ),
            (
                "bullets",
                [
                    "基础会员权益：前台接待与访客登记、每日 2 小时共享会议室额度、企业快递代收。",
                    "成长会员权益：每季度 1 次政策与资质申报辅导、优先报名会员空间产业活动。",
                    "产业会员权益：每季度 2 场产业资源对接会、1 次按资源类别的供需信息定向推送。",
                ],
            ),
            (
                "p",
                "串联说明：基础会员权益自起租日起生效；成长会员权益与产业会员权益在完成会员档案"
                "登记后 3 个工作日内开通，并按季度由运营团队提醒使用进度。",
            ),
        ]
    },
    "industry_resource_plan": {
        "blocks": [
            (
                "p",
                "本章仅引用产业资源类别，不涉及任何具体企业名称。入驻后 12 个月内，围绕以下"
                "资源类别安排对接活动：",
            ),
            (
                "bullets",
                [
                    "人工智能与软件",
                    "智能制造与高端装备",
                    "供应链与现代物流",
                    "投融资服务",
                    "政策与人才服务",
                ],
            ),
            (
                "p",
                "每季度组织 1 次类别专场对接，客户可提前 10 个工作日通过会员端提交对接意向，"
                "由运营团队按资源类别完成匹配并反馈对接安排。",
            ),
        ]
    },
    "onboarding_timeline": {
        "blocks": [
            (
                "p",
                "以下流程说明为固定文字；时间表由程序按起租日期（2027-01-15）生成里程碑。",
            ),
            (
                "table",
                {
                    "headers": ["里程碑", "相对起租日", "日期", "说明"],
                    "rows": [
                        ["提交入驻资料", "T-30", "2026-12-16", "企业证照（虚构示例）与团队名单"],
                        ["合同签署", "T-15", "2026-12-31", "完成租赁合同与会员协议"],
                        ["进场准备", "T-7", "2027-01-08", "门禁、网络与工位核验"],
                        ["起租交付", "T0", "2027-01-15", "正式起租并交付钥匙"],
                        ["开业辅导", "T+7", "2027-01-22", "会员权益开通与运营对接"],
                    ],
                    "widths": [36, 26, 32, 76],
                },
            ),
        ]
    },
    "commercial_quote": {
        "blocks": [
            (
                "p",
                "本章只引用已审批报价单的计算结果表（报价单编号 QT-2630-001），AI 未参与本章生成；"
                "金额统一以「分」为单位的整数列示。",
            ),
            (
                "table",
                {
                    "headers": ["报价项", "数量", "单价（分 / 单位）", "金额（分）"],
                    "rows": [
                        ["A 型独立办公室（月）", "2 间", "600000", "1200000"],
                        ["开放工位（月）", "48 个", "50000", "2400000"],
                        ["会员服务费（年）", "1 项", "800000", "800000"],
                        ["合计", "—", "—", "4400000"],
                    ],
                    "widths": [58, 24, 40, 48],
                },
            ),
            ("note", "以上金额不含押金与物业能耗费，最终以已审批报价单及签署合同为准。"),
        ]
    },
    "faq": {
        "blocks": [
            (
                "p",
                "以下内容选自知识库 FAQ（已发布条目），供客户在决策前参考。",
            ),
            ("h2", "入驻需要准备哪些材料？"),
            (
                "p",
                "营业执照副本（虚构示例）、法定代表人授权书、入驻人员名单及门禁信息登记表。",
            ),
            ("h2", "最短租期是多久？"),
            (
                "p",
                "独立办公室最短租期 12 个月，开放工位最短租期 6 个月；具体以报价单与合同约定为准。",
            ),
            ("h2", "会议室如何预约？"),
            (
                "p",
                "通过会员端小程序或前台预约；基础会员每日含 2 小时共享会议室额度，超出部分按公布价目计费。",
            ),
            ("h2", "会员权益何时生效？"),
            (
                "p",
                "基础权益自起租日起生效；成长与产业会员权益在会员档案登记完成后 3 个工作日内开通。",
            ),
            ("h2", "可以协助办理政策申报吗？"),
            (
                "p",
                "可通过成长会员权益预约政策与资质申报辅导，具体申报结果以主管部门审核为准。",
            ),
        ]
    },
    "next_steps_contact": {
        "blocks": [
            (
                "p",
                "下一步：请确认本方案与已审批报价单（QT-2630-001）；确认后 5 个工作日内安排"
                "合同签署与入驻排期。",
            ),
            ("p", "我方联系人（由业务员填写）：陈默（虚构）"),
            ("p", "联系方式（虚构示例）：招商专线 000-0000-0000"),
            ("p", "服务时间：工作日 09:00-18:00"),
        ]
    },
}


def load_config() -> dict[str, Any]:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def _set_east_asia_font(style, east_asia: str, latin: str) -> None:
    style.font.name = latin
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), latin)
    rfonts.set(qn("w:hAnsi"), latin)
    rfonts.set(qn("w:eastAsia"), east_asia)


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    hex_value = value.lstrip("#")
    return int(hex_value[0:2], 16), int(hex_value[2:4], 16), int(hex_value[4:6], 16)


def _configure_styles(doc: Document, brand: dict[str, Any]) -> None:
    east = brand["body_font_east_asia"]
    latin = brand["body_font_latin"]
    heading_east = brand["heading_font_east_asia"]
    heading_latin = brand["heading_font_latin"]
    primary = brand["primary_color"].lstrip("#")
    accent = brand["accent_color"].lstrip("#")
    primary_rgb = RGBColor.from_string(primary)
    accent_rgb = RGBColor.from_string(accent)

    normal = doc.styles["Normal"]
    _set_east_asia_font(normal, east, latin)
    normal.font.size = Pt(10.5)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(6)

    for name, size, color in (
        ("Heading 1", 16, primary_rgb),
        ("Heading 2", 13, accent_rgb),
        ("Heading 3", 11.5, primary_rgb),
    ):
        style = doc.styles[name]
        _set_east_asia_font(style, heading_east, heading_latin)
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = color
        style.paragraph_format.space_before = Pt(12)
        style.paragraph_format.space_after = Pt(6)

    if "Proposal Body" not in [s.name for s in doc.styles]:
        body = doc.styles.add_style("Proposal Body", WD_STYLE_TYPE.PARAGRAPH)
        body.base_style = doc.styles["Normal"]
        _set_east_asia_font(body, east, latin)
        body.font.size = Pt(10.5)
        body.paragraph_format.line_spacing = 1.5
        body.paragraph_format.space_after = Pt(6)

    if "Proposal Table Text" not in [s.name for s in doc.styles]:
        table_text = doc.styles.add_style("Proposal Table Text", WD_STYLE_TYPE.PARAGRAPH)
        table_text.base_style = doc.styles["Normal"]
        _set_east_asia_font(table_text, east, latin)
        table_text.font.size = Pt(9)
        table_text.paragraph_format.line_spacing = 1.15
        table_text.paragraph_format.space_after = Pt(2)

    for name in ("Header", "Footer"):
        style = doc.styles[name]
        _set_east_asia_font(style, east, latin)
        style.font.size = Pt(9)
        style.font.color.rgb = RGBColor(0x59, 0x59, 0x59)

    # 标题样式（封面大标题）
    if "Title" in [s.name for s in doc.styles]:
        title = doc.styles["Title"]
        _set_east_asia_font(title, heading_east, heading_latin)
        title.font.size = Pt(28)
        title.font.bold = True
        title.font.color.rgb = primary_rgb


def _add_page_field(paragraph) -> None:
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_end)


def _shade_cell(cell, hex_color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def _configure_page(doc: Document, brand: dict[str, Any], *, header_text: str, footer_text: str) -> None:
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)

    section.header.is_linked_to_previous = False
    hp = section.header.paragraphs[0]
    hp.text = header_text
    hp.style = doc.styles["Header"]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    section.footer.is_linked_to_previous = False
    fp = section.footer.paragraphs[0]
    fp.style = doc.styles["Footer"]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.add_run(footer_text + " · 第 ")
    _add_page_field(fp)
    fp.add_run(" 页")

    # 品牌色细线（页眉下边框）
    primary = brand["primary_color"].lstrip("#")
    p_pr = hp._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "8")
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), primary)
    borders.append(bottom)
    p_pr.append(borders)


def _add_table(doc: Document, spec: dict[str, Any], primary_hex: str) -> None:
    headers = spec["headers"]
    rows = spec["rows"]
    widths = spec.get("widths") or []
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = doc.styles["Table Grid"]
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True

    hdr = table.rows[0].cells
    for idx, text in enumerate(headers):
        hdr[idx].text = ""
        p = hdr[idx].paragraphs[0]
        p.style = doc.styles["Proposal Table Text"]
        run = p.add_run(str(text))
        run.bold = True
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        _shade_cell(hdr[idx], primary_hex.lstrip("#"))

    for row in rows:
        cells = table.add_row().cells
        for idx, value in enumerate(row):
            cells[idx].text = ""
            p = cells[idx].paragraphs[0]
            p.style = doc.styles["Proposal Table Text"]
            p.add_run(str(value))

    if widths and len(widths) == len(headers):
        for row in table.rows:
            for idx, cell in enumerate(row.cells):
                cell.width = Cm(widths[idx] / 10.0)  # widths 以毫米近似换算（保留可读比例）
    doc.add_paragraph("", style="Normal")


def _add_block(doc: Document, block: tuple[str, Any], primary_hex: str) -> None:
    kind, payload = block
    if kind == "h2":
        doc.add_heading(str(payload), level=2)
    elif kind == "p":
        doc.add_paragraph(str(payload), style="Proposal Body")
    elif kind == "note":
        p = doc.add_paragraph(str(payload), style="Proposal Body")
        for run in p.runs:
            run.italic = True
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
    elif kind == "bullets":
        for item in payload:
            doc.add_paragraph(str(item), style="List Bullet")
    elif kind == "table":
        _add_table(doc, payload, primary_hex)
    else:  # pragma: no cover - 防御未知块类型
        raise ValueError(f"unknown block kind: {kind}")


def build_template(config: dict[str, Any]) -> None:
    brand = config["brand_style_stub"]
    doc = Document()
    _configure_styles(doc, brand)
    _configure_page(
        doc,
        brand,
        header_text="{{brand.name}} · 招商方案书（模板 v1）",
        footer_text="方案编号：{{cover.proposal_no}} · {{brand.name}}",
    )
    doc.core_properties.title = "招商方案书 Word 模板 v1"
    doc.core_properties.author = "会员空间平台（虚构）"
    doc.core_properties.subject = "S5-SAI-038 招商方案书九章结构模板"
    doc.core_properties.comments = "S2-BRAND 未合入前使用 brand_style_stub 替身样式"

    sections = config["sections"]

    # 封面样式与占位符
    title = doc.add_paragraph("招商方案书", style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = doc.add_paragraph("{{cover}}", style="Proposal Body")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph("客户企业名：{{cover.customer_name}}", style="Proposal Body")
    doc.add_paragraph("方案编号：{{cover.proposal_no}}", style="Proposal Body")
    doc.add_paragraph("日期：{{cover.date}}", style="Proposal Body")
    doc.add_paragraph("编制方：{{brand.name}}", style="Proposal Body")
    doc.add_page_break()

    # 占位符索引表：九章与 section_key 一一对应
    doc.add_heading("模板占位符索引", level=1)
    doc.add_paragraph(
        "说明：每一章对应一个 section_key 与一个 {{section_key}} 替身记号；"
        "标题样式 Heading 1-3、正文样式 Proposal Body / Normal、表格样式 Table Grid、"
        "页眉页脚样式 Header / Footer 均已预留（品牌占位来自 S2-BRAND mock）。",
        style="Proposal Body",
    )
    _add_table(
        doc,
        {
            "headers": ["章节", "section_key", "占位符", "filler", "字数上限", "允许数据源"],
            "rows": [
                [
                    str(s["chapter"]),
                    s["section_key"],
                    "{{" + s["section_key"] + "}}",
                    s["filler"],
                    str(s["word_limit"]),
                    "、".join(s["allowed_sources"]),
                ]
                for s in sections
            ],
            "widths": [12, 34, 38, 20, 18, 60],
        },
        brand["primary_color"],
    )
    doc.add_page_break()

    # 第 2-9 章章节模板（第 1 章封面已在上方）
    for s in sections:
        if s["chapter"] == 1:
            continue
        doc.add_heading(f"{s['chapter']} {s['title']}", level=1)
        doc.add_paragraph(
            f"（{{{{{s['section_key']}}}}}；filler={s['filler']}；"
            f"字数上限={s['word_limit']}；允许数据源："
            f"{', '.join(s['allowed_sources'])}）",
            style="Proposal Body",
        )
        if s["chapter"] in (3, 6, 7):
            doc.add_heading("表格占位", level=2)
            _add_table(
                doc,
                {
                    "headers": ["列 1", "列 2", "列 3"],
                    "rows": [[f"{{{{{s['section_key']}.table}}}}", "由程序填充", "由程序填充"]],
                    "widths": [70, 50, 50],
                },
                brand["primary_color"],
            )

    TEMPLATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(TEMPLATE_PATH))


def build_sample_docx(config: dict[str, Any]) -> None:
    brand = config["brand_style_stub"]
    meta = SAMPLE_META
    doc = Document()
    _configure_styles(doc, brand)
    _configure_page(
        doc,
        brand,
        header_text="会员空间平台 · 招商方案书",
        footer_text=f"{meta['company']} · 方案编号：{meta['proposal_no']}",
    )
    doc.core_properties.title = "招商方案书（虚构样张）"
    doc.core_properties.author = meta["prepared_by"]
    doc.core_properties.subject = "S5-SAI-038 虚构企业样张"
    doc.core_properties.comments = "全部内容为虚构测试数据"

    # 第 1 章 封面（程序填充）
    label = doc.add_paragraph("1 封面", style="Proposal Body")
    label.runs[0].font.color.rgb = RGBColor(0x59, 0x59, 0x59)
    title = doc.add_paragraph("招商方案书", style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle = doc.add_paragraph("会员空间平台 · 招商方案书（虚构样张）", style="Proposal Body")
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(f"客户企业名：{meta['company']}", style="Proposal Body")
    doc.add_paragraph(f"方案编号：{meta['proposal_no']}", style="Proposal Body")
    doc.add_paragraph(f"日期：{meta['date']}", style="Proposal Body")
    doc.add_paragraph(f"编制方：{meta['prepared_by']}", style="Proposal Body")
    doc.add_page_break()

    # 第 2-9 章
    for s in config["sections"]:
        if s["chapter"] == 1:
            continue
        doc.add_heading(f"{s['chapter']} {s['title']}", level=1)
        for block in SECTION_CONTENT[s["section_key"]]["blocks"]:
            _add_block(doc, block, brand["primary_color"])

    SAMPLE_DOCX_PATH.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(SAMPLE_DOCX_PATH))


def _find_pdf_font() -> str:
    for candidate in FONT_CANDIDATES:
        if candidate and Path(candidate).is_file():
            return candidate
    raise RuntimeError(
        "找不到可用的中文 TrueType 字体；请设置环境变量 PROPOSAL_PDF_FONT 指向 .ttf/.ttc 字体文件"
    )


def build_sample_pdf(config: dict[str, Any]) -> None:
    from fpdf import FPDF

    meta = SAMPLE_META
    brand = config["brand_style_stub"]
    primary_rgb = _hex_to_rgb(brand["primary_color"])
    accent_rgb = _hex_to_rgb(brand["accent_color"])
    font_path = _find_pdf_font()

    class ProposalPdf(FPDF):
        def header(self) -> None:  # noqa: D401
            self.set_font("NotoSansSC", size=8)
            self.set_text_color(89, 89, 89)
            self.cell(0, 5, "会员空间平台 · 招商方案书", align="R", new_x="LMARGIN", new_y="NEXT")
            self.set_draw_color(*primary_rgb)
            self.set_line_width(0.4)
            self.line(self.l_margin, self.get_y() + 1, self.w - self.r_margin, self.get_y() + 1)
            self.ln(3)

        def footer(self) -> None:  # noqa: D401
            self.set_y(-15)
            self.set_font("NotoSansSC", size=8)
            self.set_text_color(89, 89, 89)
            self.cell(
                0,
                6,
                f"{meta['company']} · 方案编号：{meta['proposal_no']} · 第 {self.page_no()} 页",
                align="C",
            )

    pdf = ProposalPdf(format="A4")
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_font("NotoSansSC", "", font_path)
    pdf.add_page()

    def ensure_space(height: float) -> None:
        if pdf.get_y() + height > pdf.h - 24:
            pdf.add_page()

    def para(text: str, size: float = 10.5, *, bold: bool = False, gray: bool = False, indent: float = 0) -> None:
        pdf.set_font("NotoSansSC", size=size)
        pdf.set_text_color(*(89, 89, 89) if gray else (33, 33, 33))
        pdf.set_x(pdf.l_margin + indent)
        pdf.multi_cell(pdf.w - pdf.l_margin - pdf.r_margin - indent, 7, text, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1.5)

    def heading(text: str, level: int) -> None:
        size = 16 if level == 1 else 12.5
        color = primary_rgb if level == 1 else accent_rgb
        ensure_space(18)
        pdf.ln(2)
        pdf.set_font("NotoSansSC", size=size)
        pdf.set_text_color(*color)
        pdf.multi_cell(pdf.w - pdf.l_margin - pdf.r_margin, 9, text, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)
        pdf.set_text_color(33, 33, 33)

    def render_table(spec: dict[str, Any]) -> None:
        headers = spec["headers"]
        rows = spec["rows"]
        widths = spec.get("widths") or [170 / len(headers)] * len(headers)
        total = sum(widths)
        widths = [w * 170.0 / total for w in widths]
        ensure_space(10 * (len(rows) + 1))

        def draw_row(values: list[str], *, header: bool = False) -> None:
            pdf.set_font("NotoSansSC", size=8.5 if not header else 9)
            if header:
                pdf.set_fill_color(*primary_rgb)
                pdf.set_text_color(255, 255, 255)
            else:
                pdf.set_fill_color(244, 247, 251)
                pdf.set_text_color(33, 33, 33)
            y0 = pdf.get_y()
            x = pdf.l_margin
            line_h = 6
            # 依据各单元格文本估算行高（中文按 1 字符≈字宽，保守换行）
            def estimate_height(text: str, width: float, size: float) -> int:
                per_line = max(1, int(width / (size * 0.36)))
                lines = 1
                for part in str(text).split("\n"):
                    lines += max(0, (len(part) - 1) // per_line)
                return lines * line_h

            row_h = max(
                estimate_height(values[i], widths[i], 8.5) for i in range(len(values))
            ) + 2
            if pdf.get_y() + row_h > pdf.h - 24:
                pdf.add_page()
                pdf.set_fill_color(*primary_rgb)
                pdf.set_text_color(255, 255, 255)
                y0 = pdf.get_y()
            for i, value in enumerate(values):
                pdf.set_xy(x, y0)
                pdf.cell(
                    widths[i],
                    row_h,
                    str(value),
                    border=1,
                    fill=True,
                    align="L",
                )
                x += widths[i]
            pdf.set_xy(pdf.l_margin, y0 + row_h)

        draw_row([str(h) for h in headers], header=True)
        for row in rows:
            draw_row([str(v) for v in row])
        pdf.ln(1)
        pdf.set_text_color(33, 33, 33)

    # 第 1 章 封面
    para("1 封面", size=9, gray=True)
    pdf.ln(10)
    pdf.set_font("NotoSansSC", size=26)
    pdf.set_text_color(*primary_rgb)
    pdf.cell(0, 14, "招商方案书", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    para("会员空间平台 · 招商方案书（虚构样张）", size=11, gray=True)
    pdf.ln(14)
    para(f"客户企业名：{meta['company']}", size=11.5)
    para(f"方案编号：{meta['proposal_no']}", size=11.5)
    para(f"日期：{meta['date']}", size=11.5)
    para(f"编制方：{meta['prepared_by']}", size=11.5)

    for s in config["sections"]:
        if s["chapter"] == 1:
            continue
        pdf.add_page()
        heading(f"{s['chapter']} {s['title']}", 1)
        for block in SECTION_CONTENT[s["section_key"]]["blocks"]:
            kind, payload = block
            if kind == "h2":
                heading(str(payload), 2)
            elif kind == "p":
                para(str(payload))
            elif kind == "note":
                para(str(payload), size=8.5, gray=True)
            elif kind == "bullets":
                for item in payload:
                    para(f"· {item}", indent=2)
            elif kind == "table":
                render_table(payload)

    SAMPLE_PDF_PATH.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(SAMPLE_PDF_PATH))


def main() -> int:
    config = load_config()
    build_template(config)
    build_sample_docx(config)
    build_sample_pdf(config)
    print(f"template: {TEMPLATE_PATH.relative_to(ROOT).as_posix()}")
    print(f"sample docx: {SAMPLE_DOCX_PATH.relative_to(ROOT).as_posix()}")
    print(f"sample pdf: {SAMPLE_PDF_PATH.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
