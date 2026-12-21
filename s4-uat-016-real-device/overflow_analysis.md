# 最大字号布局溢出量化清单（Android，fs=1.63）

> 数据来源：小程序内置 `utils/checks.js` 的 `measurePage`（`wx.createSelectorQuery` 实测
> `.text-check`/`.card-check` 外层 vs `-inner` 内层尺寸），逐页采集。
> 采集口径：DevTools 模拟器 375dp 宽（iPhone 12/13 mini 档），fontSizeSetting=26px → 倍率 1.63。
> 真机 HONOR 400 逻辑宽 361dp，比采集口径的 375dp 仅窄 3.7%——溢出「有无」与方向结论完全一致，
> 具体像素值真机会更紧。真机 12 页截图（`screenshots/android-real/`）为最终实锤证据。

## 汇总

| 页 | 文本溢出 | 卡片溢出 | 溢出方向 |
|---|---|---|---|
| home | 2 | 0 | 横（ellipsis 截断） |
| event-list | 4 | 0 | 横 |
| event-detail | 2 | 0 | **竖（固定高裁切）** |
| resource-match | 3 | 0 | 横 |
| opportunity-detail | 2 | 0 | **竖（固定高裁切）** |
| 其余 7 页 | 0 | 0 | — |
| **合计** | **13** | 0 | — |

## 明细

### 横向溢出（文本被 `ellipsis` 截断，wOver=true）
- home：`event-title-0`、`event-title-1`（活动标题，287→388px 超宽）
- event-list：`event-title-0/1/2/3`（列表活动标题，282~287→332~499px 超宽）
- resource-match：`match-name-0/1/2`（对接资源名，227~230→277~333px 超宽）

### 纵向溢出（固定高容器内文字被裁切，hOver=true）
- event-detail：`eventdetail-title`（52→78px）、`eventdetail-desc`（82→110px）
- opportunity-detail：`opp-title-text`（52→78px）、`opp-desc`（82→110px）

## 说明

1. **纵向裁切最严重**：event-detail / opportunity-detail 的标题与简介在最大字号下
   高度翻 1.5 倍（52→78、82→110），但容器用固定 rpx 高度（不随字号缩放），
   导致文字被裁切 —— 这是适老化必须修的点。
2. **横向截断**：活动标题/资源名在 410dp 宽下已 `ellipsis` 截断，真机 361dp 更窄，
   截断更早。
3. `.tap-check` 点击目标在 measurePage 里全部返回 `0x0`，这是 TDesign 自定义组件
   在页面级 selectorQuery 下取不到 rect 的**测量局限**，不是真实的 0 尺寸可点区域，
   点击目标大小需另用组件级 `.in(component)` 或真机 TalkBack 走查确认。
