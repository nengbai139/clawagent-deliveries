"""订单 2963 · 生成会员列表压测用的**虚构**种子数据。

* 固定随机种子 ⇒ 每次生成的文件内容一致（便于 sha256 校验）；
* 企业名一律带「虚构」前缀，联系人姓名一律带「（虚构）」后缀 ⇒ 不含任何真实信息；
* 字段与 S2-CRM 会员对象对齐：id / org_id / site_id / enterprise_name / industry /
  lifecycle_status / contacts[] / created_at / updated_at / deleted_at。

跑法::

    python3 perf/member-list/generate_seed.py          # 写出 members.seed.json
    python3 perf/member-list/generate_seed.py --count 500
"""

from __future__ import annotations

import argparse
import json
import random
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

SEED_VERSION = "members.seed.v1"
OUT_PATH = Path(__file__).with_name("members.seed.json")
RANDOM_SEED = 20231201

INDUSTRIES = [
    "智能制造",
    "新能源",
    "数字服务",
    "生物医药",
    "现代农业",
    "文化创意",
    "供应链物流",
    "新材料",
]

LIFECYCLE_STATUSES = ["prospect", "active", "dormant", "churned"]

PREFIXES = [
    "星原", "澜川", "沐光", "恒屿", "启程", "智岩", "云栖", "拓野",
    "越光", "沧澜", "青禾", "磐石", "嘉禾", "明川", "远洋", "天穹",
    "苍柏", "锦程", "澄海", "岚山", "昭华", "润泽", "曦光", "松涛",
]

SUFFIXES = {
    "智能制造": ["智能装备", "精密制造", "工业机器人"],
    "新能源": ["新能源科技", "储能技术", "光伏技术"],
    "数字服务": ["数据服务", "软件服务", "信息服务"],
    "生物医药": ["生物科技", "医疗器械", "生命科学"],
    "现代农业": ["现代农业", "生态农业", "食品科技"],
    "文化创意": ["文创设计", "数字内容", "品牌策划"],
    "供应链物流": ["供应链管理", "冷链物流", "仓储服务"],
    "新材料": ["新材料", "复合材料", "先进材料"],
}

SURNAMES = ["王", "李", "张", "刘", "陈", "杨", "赵", "黄", "周", "吴", "徐", "孙"]
GIVEN_NAMES = ["文博", "思远", "嘉宁", "若彤", "致远", "书瑶", "一鸣", "清和", "知远", "南星"]
TITLES = ["市场总监", "技术负责人", "运营经理", "总经理", "商务经理", "产品经理"]

BASE_TIME = datetime(2024, 1, 1, tzinfo=timezone.utc)


def build_member(rng: random.Random, index: int) -> dict:
    industry = INDUSTRIES[index % len(INDUSTRIES)]
    suffix = rng.choice(SUFFIXES[industry])
    enterprise_name = "虚构" + rng.choice(PREFIXES) + suffix + "有限公司"

    contact_count = rng.randint(1, 3)
    contacts = []
    for i in range(contact_count):
        name = rng.choice(SURNAMES) + rng.choice(GIVEN_NAMES) + "（虚构）"
        contacts.append(
            {
                "name": name,
                "title": rng.choice(TITLES),
                "is_primary": i == 0,
            }
        )

    created = BASE_TIME + timedelta(hours=rng.randint(0, 24 * 900))
    updated = created + timedelta(hours=rng.randint(0, 24 * 120))

    return {
        # UUID 需要稳定可复现 ⇒ 用命名空间派生
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "member-space://perf/" + str(index))),
        "org_id": "org-perf-001",
        "site_id": "site-perf-%02d" % (index % 3 + 1),
        "enterprise_name": enterprise_name,
        "industry": industry,
        "lifecycle_status": rng.choice(LIFECYCLE_STATUSES),
        "contacts": contacts,
        "created_at": created.isoformat().replace("+00:00", "Z"),
        "updated_at": updated.isoformat().replace("+00:00", "Z"),
        "deleted_at": None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="生成虚构会员种子数据")
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument("--out", default=str(OUT_PATH))
    args = parser.parse_args()

    rng = random.Random(RANDOM_SEED)
    members = [build_member(rng, i) for i in range(args.count)]
    payload = {
        "seed_version": SEED_VERSION,
        "generator": "perf/member-list/generate_seed.py",
        "random_seed": RANDOM_SEED,
        "count": len(members),
        "note": "全部为虚构数据，不含任何真实企业或联系人信息",
        "industries": INDUSTRIES,
        "lifecycle_statuses": LIFECYCLE_STATUSES,
        "members": members,
    }
    Path(args.out).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("已生成 %d 条虚构会员种子：%s" % (len(members), args.out))


if __name__ == "__main__":
    main()
