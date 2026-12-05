"""统一身份模块（S2-IAM）的**接口桩**：报备方身份从哪儿来。

⚠️ **本单依赖 S2-IAM**（任务书「依赖」一节：身份、角色与数据范围）。按任务书
   要求，**先用接口桩/mock 先行**，等 S2-IAM 的接口定稿后替换实现即可
   ⇒ 接口层（`app/api/ref/reports.py`）与业务层（`app/ref/service.py`）**不用改**。

本桩的约定：
- 报备方带 `Authorization: Bearer <access_token>` 上来；
- 令牌用**平台自己的**签发/校验工具（`app/iam/auth/tokens.py`，HS256，密钥
  `APP_TOKEN_SECRET`）⇒ 令牌是**签名校验过**的，不是随便一串字符串；
- 令牌载荷里：`sub` = 报备方在统一身份模块里的主体标识；`org_id` = 所属组织；
  额外声明 `reporter_type`（`channel` 渠道方 / `introducer` 转介绍人），
  没声明时默认 `channel`；
- 报备方在平台里的角色（能否提报、能不能看到哪些数据）由 S2-IAM 决定 ⇒
  本单只按「主体 = 报备方」做数据范围隔离（**只看得到自己的报备**）。

真实实现（S2-IAM 合入后）只要满足 `ReporterIdentityProvider` 协议即可。
"""

from __future__ import annotations

from dataclasses import dataclass

from app.iam.auth.tokens import TokenError, decode_access_token
from app.ref.models import REPORTER_TYPE_CHANNEL, REPORTER_TYPES

DEFAULT_ORG_ID = "org-001"
DEFAULT_SITE_ID = "site-001"


@dataclass(frozen=True)
class ReporterIdentity:
    """报备方身份（来自统一身份模块）。"""

    iam_subject: str
    reporter_type: str = REPORTER_TYPE_CHANNEL
    org_id: str = DEFAULT_ORG_ID
    site_id: str | None = DEFAULT_SITE_ID
    display_name: str | None = None


class ReporterIdentityProvider:
    """统一身份模块的取身份接口（协议）。

    `resolve` 返回 `None` ⇒ 令牌无效 / 已失效 ⇒ 接口层回 401。
    """

    def resolve(self, *, token: str) -> ReporterIdentity | None:  # pragma: no cover
        raise NotImplementedError


class StubReporterIdentityProvider(ReporterIdentityProvider):
    """S2-IAM 的接口桩：校验平台签发的 access_token，取出报备方身份。"""

    def __init__(
        self,
        *,
        secret: str,
        default_org_id: str = DEFAULT_ORG_ID,
        default_site_id: str | None = DEFAULT_SITE_ID,
    ) -> None:
        self._secret = secret
        self._default_org_id = default_org_id
        self._default_site_id = default_site_id

    def resolve(self, *, token: str) -> ReporterIdentity | None:
        token = (token or "").strip()
        if not token:
            return None
        try:
            payload = decode_access_token(token, self._secret)
        except TokenError:
            return None

        subject = str(payload.get("sub") or "").strip()
        if not subject:
            return None

        reporter_type = str(payload.get("reporter_type") or REPORTER_TYPE_CHANNEL).strip()
        if reporter_type not in REPORTER_TYPES:
            reporter_type = REPORTER_TYPE_CHANNEL

        return ReporterIdentity(
            iam_subject=subject,
            reporter_type=reporter_type,
            org_id=str(payload.get("org_id") or self._default_org_id),
            site_id=str(payload.get("site_id") or self._default_site_id),
            display_name=payload.get("name"),
        )
