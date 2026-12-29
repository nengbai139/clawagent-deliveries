# 任务：微信小程序「订单助手」本地部署排障

## 场景（全部数据虚构，无真实 AppID / 凭证 / 生产数据）

你是刚接手「订单助手」小程序的前端工程师。项目用微信开发者工具以测试号
（`project.config.json` 中 `appid: touristappid`）打开后，**订单详情页**
（`pages/order/order`）完全不可用：

1. 打开订单页，开发工具报错：`request:fail url not in domain list`；
2. 暂时绕过第一条后，`getOrderDetail` 请求报网络错误 / HTTP 404；
3. 选好小票点击「上传小票」，`uploadReceipt` 返回 HTTP 404。

测试环境 API 网关约定（见 `utils/api.js` 与后端接口文档）：

- API 基地址：`https://api.example.com`
- 订单详情：`GET /api/order/{orderId}`
- 上传小票：`POST https://api.example.com/api/order/receipt`（multipart，小票字段名 `receipt`）
- 本地测试号未在微信后台配置「request 合法域名」，因此开发者工具里需要关闭合法域名校验
  （`project.config.json` 的 `setting.urlCheck`）

## 初始 workspace

```text
workspace/
├── app.js
├── app.json
├── project.config.json
├── utils/api.js
└── pages/order/
    ├── order.js
    ├── order.wxml
    └── order.wxss
```

> 说明：本练习不依赖真实微信后台或网络服务，`verifier/harness.js` 用 Node.js
> 模拟 `wx.request` / `wx.uploadFile` / `wx.chooseMessageFile` / `App` / `Page`。
> 请只修改 `workspace/` 内的文件（等价实现均可，只要行为正确且不破坏页面结构与错误处理）。

## 你的目标

修复 `workspace/` 中导致上述三处故障的部署配置与代码问题，使：

- 在测试号未配置合法域名的情况下，开发者工具能正常发起请求；
- 订单详情请求命中 `https://api.example.com/api/order/{orderId}` 并成功返回；
- 小票上传命中 `https://api.example.com/api/order/receipt` 并成功返回；
- 不破坏订单页结构、页面事件绑定与错误提示（服务端失败时仍要 reject 并展示错误）。

## 判分

```bash
cd b5_miniapp_debug_11460
python -m pip install -r verifier/requirements.txt
python verifier/run.py
```

- 需要 Python 3.11+ 与 Node.js 18+；无需微信开发者工具、AppID、外部网络。
- 三项功能检查（每项 33.33 分）+ 一项回归闸（不过则总分 0）。
- 参考解自检：`python verifier/run.py --reference`（应得 100/100）。
- 初始 workspace 未修改的空提交得 0/100。