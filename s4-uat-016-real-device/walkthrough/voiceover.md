# VoiceOver 走查记录（iOS 真机）

> 平台：iOS（iPhone 17 Pro Max，iOS 27.2.1，微信 8.0.81，最大字号 fontSizeSetting=25.5px）
> 证据：本表 `spoken text` 列为走查预期播报文本；**真实朗读已附三段真机 VoiceOver 录屏**（iPhone 自带屏幕录制 + 麦克风，音轨实测非静音 mean −16~−17.6dB）——
> `recordings/home.ios.mp4`（27.9s）、`recordings/event-detail.ios.mp4`（17.2s）、`recordings/registration.ios.mp4`（54.8s），
> 1320×2868、HEVC 120fps，逐项核验结论见下表 `result` 列。
> 覆盖三页全部交互控件与信息图。

## home

| element_id | role | visible text | spoken text | result |
|---|---|---|---|---|
| nav-title | 标题 | 会员空间 | 会员空间, 标题 | PASS |
| home-banner | 图像 | （横幅图） | 图像 | FAIL（无 aria-label） |
| home-entry-events | 按钮 | 活动报名 | 活动报名, 按钮 | PASS |
| home-entry-match | 按钮 | 资源对接 | 资源对接, 按钮 | PASS |
| home-entry-card | 按钮 | 我的卡片 | 我的卡片, 按钮 | PASS |
| home-entry-help | 按钮 | 帮助中心 | 帮助中心, 按钮 | PASS |
| event-state-0 | 标签 | 待审核 | 报名状态：待审核 | PASS |
| event-title-0 | 静态文本 | 会员企业供需对接会（第六期） | 会员企业供需对接会（第六期）, 静态文本 | PASS |
| event-signup-0 | 按钮 | 立即报名 | 报名 会员企业供需对接会（第六期）, 按钮 | PASS |
| event-state-1 | 标签 | 已报名 | 报名状态：已报名 | PASS |
| event-title-1 | 静态文本 | 新春会员联谊暨资源互换茶话会 | 新春会员联谊暨资源互换茶话会, 静态文本 | PASS |
| event-signup-1 | 按钮 | 立即报名 | 报名 新春会员联谊暨资源互换茶话会, 按钮 | PASS |

## event-detail

| element_id | role | visible text | spoken text | result |
|---|---|---|---|---|
| nav-title | 标题 | 活动详情 | 活动详情, 标题 | PASS |
| eventdetail-hero | 图像 | （头图） | （不播报） | PASS（aria-hidden） |
| eventdetail-title | 静态文本 | 会员企业供需对接会（第六期）：制造与检测专场 | 会员企业供需对接会（第六期）：制造与检测专场, 静态文本 | PASS |
| eventdetail-btn-fav | 按钮 | ☆ | 按钮 | FAIL（无 aria-label，图标 aria-hidden） |
| eventdetail-btn-signup | 按钮 | 立即报名 | 立即报名本场活动, 按钮 | PASS |

## registration

| element_id | role | visible text | spoken text | result |
|---|---|---|---|---|
| nav-title | 标题 | 活动报名 | 活动报名, 标题 | PASS |
| reg-name | 输入框 | （请输入姓名） | 姓名, 请输入姓名 | PASS |
| reg-phone | 输入框 | （请输入手机号） | 手机号, 请输入手机号 | PASS |
| reg-count-label | 静态文本 | 随行人数 | 随行人数, 静态文本 | PASS |
| reg-count-minus | 按钮 | − | 减少随行人数, 按钮 | PASS |
| reg-count-plus | 按钮 | ＋ | 增加随行人数, 按钮 | PASS |
| reg-agree | 复选框 | 我已阅读并同意《活动参与须知》 | 我已阅读并同意《活动参与须知》, 复选框 | PASS |
| reg-btn-submit | 按钮 | 提交报名 | 提交报名, 按钮 | PASS |
