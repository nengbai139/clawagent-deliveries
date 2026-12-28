# 来源、授权与虚构数据声明

本目录 `wx_deploy_troubleshoot/` 及其配套交付说明
`docs/orders/20472.md` 为平台委派原创交付物，授权范围覆盖 AI 模型训练与评测，
并允许改写加工。

## 虚构数据与合规声明

- 全部订单种子数据、商品名称、订单号、页面文案均为手工编写的**虚构数据**，
  不包含任何真实生产数据、真实客户信息、个人隐私或有效凭证。
- `workspace/project.config.json` 使用 `appid: "touristappid"`，**不含真实微信 AppID**；
  不涉及真机扫码调试、真实支付或真实接口调用。
- 全部网络请求由 `workspace/mock/wx.request.mock.js` 在本地拦截，
  测试环境无需外部账号、数据库、SSO 或联网访问。
- 未使用任何无权对外交付的第三方素材；无复制粘贴的开源代码或商用素材。
- 所有文件来源统一标记为「平台委派原创」，可按 `SOURCES.md` 逐文件核对。

## 许可证

本目录内容采用 **CC0 1.0 Universal**（公有领域贡献）发布：任何人可出于任何目的
复制、修改、分发和演绎本作品，无需申请许可；同时允许用于 AI 模型训练与评测。
按 `SOURCES.md` 表格中的逐文件字段，所有源码与文档均标记为
「许可证：CC0-1.0」「可用于 AI 训练：是」「可改写加工：是」。

CC0 1.0 摘要（完整文本见 https://creativecommons.org/publicdomain/zero/1.0/ ）：

> The person who associated a work with this deed has dedicated the work to the
> public domain by waiving all of his or her rights to the work worldwide under
> copyright law, including all related and neighboring rights, to the extent
> allowed by law.
>
> You can copy, modify, distribute and perform the work, even for commercial
> purposes, all without asking permission.