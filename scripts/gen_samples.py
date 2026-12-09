#!/usr/bin/env python3
"""生成脱敏工具库的合成样本集（≥200 条，全部为合成数据，不含任何真实个人信息）。

输出：samples/redact_samples.csv（列：text,label）
label ∈ phone | id_card | bank_card | name | address | none，可逗号组合。

覆盖边界：带空格 / 连字符的手机号、身份证 X/x 校验位、地址中英文数字混写、外文姓名。
"""

from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "samples" / "redact_samples.csv"

# 手机号（全部 1[3-9] 开头的合成号码；含空格 / 连字符边界）
_PHONE_CORES = [
    "13800138000", "13900139000", "15801234567", "17712345678",
    "18600186000", "13612344321", "15000150000", "18912341234",
    "13511112222", "15900009999", "18701010101", "18202020202",
    "13300001111", "15366667777", "17655554444", "18533332222",
    "18000000001", "19876543210", "15612348765", "13187654321",
]
# 身份证（合成：110105 等行政区划 + 出生日期 + 校验位；校验位按 GB 11643 计算）
_ID_WEIGHTS = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
_ID_CODES = "10X98765432"


def _id_check(prefix17: str) -> str:
    total = sum(int(ch) * w for ch, w in zip(prefix17, _ID_WEIGHTS))
    return _ID_CODES[total % 11]


# 校验位「故意取错」⇒ 生成的 18 位号码**绝无可能是真实身份证**（纯合成样本）。
_WRONG = {"0": "1", "1": "2", "2": "3", "3": "4", "4": "5", "5": "6", "6": "7", "7": "8", "8": "9", "9": "0", "X": "0"}


def _gen_id(area: str, birth: str, seq: str) -> str:
    prefix17 = area + birth + seq
    return prefix17 + _WRONG[_id_check(prefix17)]


_ID_BASES = [
    _gen_id("110105", "19900307", "851"),
    _gen_id("110105", "19950618", "042"),
    _gen_id("310115", "19881230", "336"),
    _gen_id("440106", "19970701", "774"),
    _gen_id("330106", "19991111", "628"),
    _gen_id("510107", "19900202", "195"),
    _gen_id("320505", "20010315", "563"),
    _gen_id("110108", "19940404", "907"),
    _gen_id("440305", "19890606", "123"),
    _gen_id("500105", "20020808", "789"),
    # 边界：末位 X / x（大小写校验位）
    "11010519900307851X",
    "11010519950618042x",
]

# 银行卡（合成：9999 起头，16–19 位连续数字，非真实 BIN）
_BANK_BASES = [
    "9999991234567890", "999999987654321012", "9999888877776666",
    "9999000011112222", "999911112222333344", "9999555566667777",
    "9999123412341234", "9999567856785678", "99993333444455556",
    "9999444455556666777",
]

# 中文姓名（合成：常见姓氏 / 复姓 + 1–2 字名）
_SURNAMES = ["王", "李", "张", "刘", "陈", "杨", "黄", "赵", "吴", "周", "徐", "孙", "马", "朱", "胡"]
_GIVEN_1 = ["强", "伟", "敏", "静", "磊", "军", "洋", "杰", "娜", "涛", "峰", "宇", "晨", "欣", "鹏"]
_GIVEN_2 = ["小明", "小华", "丽丽", "建国", "志强", "文静", "思远", "雨桐", "子涵", "浩然", "佳琪", "天宇", "婉婷", "俊杰", "梦瑶"]
_COMPOUND = ["欧阳", "司马", "诸葛", "上官", "东方", "皇甫", "令狐", "慕容"]
_GIVEN_COMPOUND = ["娜娜", "杰", "亮", "云", "婉儿", "浩然", "冲", "雪"]

# 外文姓名（合成）
_FOREIGN = [
    "John Smith", "Zhang Wei", "Alice Brown", "David Lee", "Wang Xiaoming",
    "Chen Wei", "Emily Johnson", "Michael Wang", "Sarah Chen", "Liu Yang",
]

# 地址（合成：行政区 + 街道 + 路 + 门牌 的常见组合，中英文数字混写）
_ADMIN = ["北京市朝阳区", "北京市海淀区", "上海市浦东新区", "广州市天河区", "深圳市南山区", "杭州市西湖区", "成都市武侯区", "南京市鼓楼区"]
_STREET = ["望京街道", "中关村街道", "陆家嘴街道", "五山街道", "西丽街道", "文新街道", "玉林街道", "湖南路街道"]
_ROAD = ["阜通东大街", "中山路", "人民路", "建设路", "博云路", "科苑路", "天河路", "深南大道", "文三路", "中央大街"]
_DOOR = ["6号", "88号", "3号楼", "2单元", "502室", "12栋", "1801室", "9号院", "101室", "27栋3单元"]


def _phone_samples() -> list[tuple[str, str]]:
    rows = []
    for i, core in enumerate(_PHONE_CORES):
        rows.append((core, "phone"))
        if i % 3 == 0:
            rows.append((f"{core[:3]}-{core[3:7]}-{core[7:]}", "phone"))
        if i % 3 == 1:
            rows.append((f"{core[:3]} {core[3:7]} {core[7:]}", "phone"))
        rows.append((f"我的手机号是{core}，方便联系", "phone"))
    return rows


def _id_samples() -> list[tuple[str, str]]:
    rows = []
    for i, cid in enumerate(_ID_BASES):
        rows.append((cid, "id_card"))
        if i % 2 == 0:
            rows.append((f"身份证号码：{cid}", "id_card"))
        rows.append((f"证件号{cid}请核对", "id_card"))
    return rows


def _bank_samples() -> list[tuple[str, str]]:
    rows = []
    for i, card in enumerate(_BANK_BASES):
        rows.append((card, "bank_card"))
        rows.append((f"银行卡号{card}", "bank_card"))
    # 16–19 位补齐
    rows.append(("999966667777888899", "bank_card"))
    rows.append(("99997777888899990000", "bank_card"))
    return rows


def _name_samples() -> list[tuple[str, str]]:
    rows = []
    for s in _SURNAMES:
        rows.append((f"{s}{_GIVEN_1[len(rows) % len(_GIVEN_1)]}", "name"))
    for s in _SURNAMES:
        rows.append((f"我叫{s}{_GIVEN_2[len(rows) % len(_GIVEN_2)]}", "name"))
    for s in _SURNAMES:
        rows.append((f"姓名：{s}{_GIVEN_2[(len(rows) + 1) % len(_GIVEN_2)]}", "name"))
    for c in _COMPOUND:
        rows.append((f"{c}{_GIVEN_COMPOUND[len(rows) % len(_GIVEN_COMPOUND)]}", "name"))
    rows.append(("联系人王强，请尽快联系", "name"))
    rows.append(("本人李伟提交报名", "name"))
    rows.append(("骑手赵敏已到站", "name"))
    rows.append(("应聘张杰的简历", "name"))
    for f in _FOREIGN:
        rows.append((f, "name"))
        rows.append((f"我叫{f}，来自海外", "name"))
    return rows


def _address_samples() -> list[tuple[str, str]]:
    rows = []
    for i in range(len(_ADMIN) * 2):
        a = _ADMIN[i % len(_ADMIN)]
        st = _STREET[(i + 1) % len(_STREET)]
        rd = _ROAD[(i + 2) % len(_ROAD)]
        door = _DOOR[(i + 3) % len(_DOOR)]
        rows.append((f"{a}{st}{rd}{door}", "address"))
        rows.append((f"住址：{a}{st}{rd}{door}", "address"))
    for rd in _ROAD:
        rows.append((f"{rd}{_DOOR[len(rows) % len(_DOOR)]}", "address"))
    rows.append(("上海市浦东新区阳光公寓2号楼3单元401室", "address"))
    rows.append(("广州市天河区珠江新城花城大道88号", "address"))
    rows.append(("深圳市南山区科技园南区10栋5层502", "address"))
    return rows


def _none_samples() -> list[tuple[str, str]]:
    return [
        ("今天天气不错，我想找一份兼职工作", "none"),
        ("请问骑手入职需要准备哪些材料", "none"),
        ("面试时间可以改到明天下午吗", "none"),
        ("这份工作的薪资待遇怎么样", "none"),
        ("我已经提交了报名信息，请查收", "none"),
        ("谢谢你的耐心解答", "none"),
        ("附近有地铁站吗", "none"),
        ("工作时间是每天八小时", "none"),
        ("电动车需要自己准备吗", "none"),
        ("请提供一下报名链接", "none"),
        ("审核大概需要多久", "none"),
        ("我会尽快回复你", "none"),
        ("这个岗位还在招聘吗", "none"),
        ("感谢配合，祝顺利", "none"),
        ("请保持电话畅通等待通知", "none"),
        ("资料已收到", "none"),
        ("明天上午有空吗", "none"),
        ("请准时参加", "none"),
        ("收到，谢谢", "none"),
        ("好的，我了解了", "none"),
    ]


def main() -> None:
    rows = (
        _phone_samples() + _id_samples() + _bank_samples()
        + _name_samples() + _address_samples() + _none_samples()
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["text", "label"])
        for text, label in rows:
            writer.writerow([text, label])
    print(f"写入了 {len(rows)} 条样本到 {OUT.relative_to(ROOT)}")
    from collections import Counter

    print(Counter(label for _, label in rows))


if __name__ == "__main__":
    main()
