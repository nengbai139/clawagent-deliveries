"""脱敏工具库：识别并替换中文姓名 / 手机号 / 身份证号 / 银行卡号 / 详细地址。

替换为〔类型_序号〕占位符（类型 ∈ 姓名 / 电话 / 身份证 / 银行卡 / 地址），
可在受控环境用 restore() 回填。供任务 1（Agent 会话）与任务 3（工作台）以
Python SDK 形式调用：把用户 / 模型文本送入大模型前先 `redact(text)`。

识别顺序（先具体后宽泛，避免数字类型互吞）：
  身份证（18 位，含出生日期校验） → 手机号（11 位，可带空格 / 连字符）
  → 银行卡号（16–19 位） → 详细地址 → 中文姓名（结合上下文）。
"""

from __future__ import annotations

import re
from collections import defaultdict

# ── 数字类 PII ────────────────────────────────────────────────
# 手机号：1[3-9] 开头，中间允许 - 或空格（138 0013 8000 / 138-0013-8000）
PHONE_RE = re.compile(r"(?<!\d)(1[3-9]\d[-\s]?\d{4}[-\s]?\d{4})(?!\d)")

# 身份证：18 位，含行政区划 + 出生日期 + 校验位（X 大小写均可）
ID_RE = re.compile(
    r"(?<!\d)"
    r"([1-9]\d{5}(?:18|19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx])"
    r"(?!\d)"
)

# 银行卡：16–19 位（身份证已在前面替换，不会到这里）
BANK_RE = re.compile(r"(?<!\d)(\d{16,19})(?!\d)")

# ── 详细地址 ──────────────────────────────────────────────────
# 行政区段 / 路街道段 / 楼宇段 / 门牌段；前缀负向排除「地址/住址」这类标签词，
# 避免「地址朝阳区」把标签当区名吞掉。
_LABEL = r"(?:地址|住址|联系地址|现住址|家庭住址|户籍地址)"
_ADMIN = rf"(?!{_LABEL})[一-龥]{{2,8}}(?:省|自治区|特别行政区|市|自治州|地区|盟|县|区|旗|镇|乡|街道|办事处)"
_ROAD = rf"(?!{_LABEL})[一-龥]{{2,12}}(?:路|街|道|巷|弄|胡同|大街|大道|桥)"
_BUILDING = rf"(?!{_LABEL})[一-龥]{{2,12}}(?:小区|花园|公寓|大厦|广场|中心|苑|园)"
_NUM = r"\d{1,6}(?:号楼|单元|号|栋|幢|室|楼|层|座)"

_SEGMENT = rf"(?:{_ADMIN}|{_ROAD}|{_BUILDING}|{_NUM})"
# 一个地址 = 至少一个地址段，段与段之间允许最多 4 个中文字符粘连（如「6号院3号楼」）
ADDRESS_RE = re.compile(
    rf"(?<![0-9一-龥])"
    rf"(?P<addr>{_SEGMENT}(?:(?:[一-龥]{{0,4}}){_SEGMENT})*)"
)

# ── 中文姓名 ──────────────────────────────────────────────────
_SURNAMES = (
    "王李张刘陈杨黄赵吴周徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾肖田董袁"
    "潘于蒋蔡余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦"
    "邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤"
)
_COMPOUND = (
    "欧阳|司马|诸葛|上官|东方|皇甫|尉迟|公孙|令狐|慕容|司徒|夏侯|呼延|百里|长孙|独孤"
)
NAME_RE = re.compile(rf"(?:{_COMPOUND}|[{_SURNAMES}])[一-龥]{{1,2}}")

# 外文姓名（拉丁字母，2–4 个词，首字母大写）——「外文姓名」边界样本用
LATIN_NAME_RE = re.compile(
    r"(?<![A-Za-z])([A-Z][a-z]{1,15}(?:[\s-][A-Z][a-z]{1,15}){1,3})(?![A-Za-z])"
)

# 名字前常见的上下文（用于降低「王庄路」这类地名被当成姓名的误报）。
# 注意：**不含逗号** —— 逗号后面接「方便」「谢谢」这类词时不应被当成人名。
_NAME_CONTEXT_PREFIX = "：:（(【[、 \t\n的叫做是姓名与和同联系咨询应聘本人你他她人者"

# 常见「姓氏 + 2 字」但其实是地名 / 普通词的黑名单
_NAME_BLOCKLIST = {
    "王府井", "长安街", "长白山", "张家口", "石家庄", "王家庄",
    "陈家沟", "李家村", "吴江路", "徐家汇",
}


def _name_context_ok(text: str, start: int, end: int) -> bool:
    """名字能否成立：前面紧邻上下文指示词，或整串就是一个名字（孤立字段）。"""
    # 整串即名字（后面只剩标点 / 空白）⇒ 孤立字段，例如「王小明」
    if start == 0 and text[end:].strip("，。！？；：、 \t\n") == "":
        return True
    if start == 0:
        return False
    prev = text[start - 1]
    if prev in _NAME_CONTEXT_PREFIX:
        return True
    # 前面是「姓名 / 联系人 / 本人 / 我是 / 我叫 / 应聘 / 骑手」等指示词
    for kw in ("姓名", "联系人", "本人", "我是", "我叫", "应聘", "骑手", "姓", "名", "叫"):
        if start >= len(kw) and text[start - len(kw):start] == kw:
            return True
    return False


def redact(text: str) -> tuple[str, dict[str, str]]:
    """脱敏文本，返回 (替换后文本, {占位符: 原值})。

    mapping 只能交给受控环境回填；严禁与脱敏后文本一起送入大模型。
    """
    mapping: dict[str, str] = {}
    counters: defaultdict[str, int] = defaultdict(int)

    def _sub(match: re.Match, kind: str) -> str:
        counters[kind] += 1
        placeholder = f"〔{kind}_{counters[kind]}〕"
        mapping[placeholder] = match.group(0)
        return placeholder

    # 数字类：先身份证，再手机号，再银行卡（避免 18 位身份证被当成银行卡）
    text = ID_RE.sub(lambda m: _sub(m, "身份证"), text)
    text = PHONE_RE.sub(lambda m: _sub(m, "电话"), text)
    text = BANK_RE.sub(lambda m: _sub(m, "银行卡"), text)

    # 详细地址
    text = ADDRESS_RE.sub(lambda m: _sub(m, "地址"), text)

    # 中文姓名（结合上下文；地址 / 数字占位符里不会误中）
    def _sub_name(match: re.Match) -> str:
        word = match.group(0)
        if word in _NAME_BLOCKLIST:
            return word
        if not _name_context_ok(text, match.start(), match.end()):
            return word
        return _sub(match, "姓名")

    text = NAME_RE.sub(_sub_name, text)

    # 外文姓名（拉丁字母）；与中文姓名共用「姓名」占位符类型
    text = LATIN_NAME_RE.sub(lambda m: _sub(m, "姓名"), text)

    return text, mapping


def restore(text: str, mapping: dict[str, str]) -> str:
    """在受控环境把占位符回填为原值（反向操作）。"""
    for placeholder, original in mapping.items():
        text = text.replace(placeholder, original)
    return text
