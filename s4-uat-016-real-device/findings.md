# 走查结论（P0/P1 判定汇总）

> 判定依据：系统最大字号（iOS 1.5× / Android 1.625×）下 12 页真机截图 + 三页读屏走查。
> 量化数据见 `overflow_analysis.md`（measurePage 实测 13 处文本溢出）。

## P0（严重：文字被裁切，不可读）

| # | 元素 | 位置 | 问题 | 建议改法 |
|---|---|---|---|---|
| P0-1 | `eventdetail-title` / `eventdetail-desc` | event-detail | 标题 52→78px、简介 82→110px，固定高容器不随字号缩放，最大字号下文字被纵向裁切 | 容器高改 `calc(Nrpx * var(--fs))` 或去掉固定高、改 `min-height` |
| P0-2 | `opp-title-text` / `opp-desc` | opportunity-detail | 同上，标题/简介被纵向裁切 | 同上 |

## P1（重要：文字被截断 / 读屏识别缺失）

| # | 元素 | 位置 | 问题 | 建议改法 |
|---|---|---|---|---|
| P1-1 | `event-title-*` | home / event-list | 活动标题横向溢出，`ellipsis` 截断（真机 361dp 更早截断） | 标题容器放宽或改多行 `clamp2` |
| P1-2 | `match-name-*` | resource-match | 资源名横向溢出被截断 | 同上 |
| P1-3 | `home-banner`（横幅图） | home | 无 `aria-label` 且未 `aria-hidden`，TalkBack/VoiceOver 仅读「图像」 | 补 `aria-label` 或 `aria-hidden="true"` |
| P1-4 | `eventdetail-btn-fav`（收藏 ☆） | event-detail | 无 `aria-label`，图标 `aria-hidden`，读屏仅读「按钮」 | 补 `aria-label="收藏"` / `aria-label="已收藏"` |

## 说明

- 纵向裁切（P0）是最严重的适老化缺陷：核心信息（标题、简介）在最大字号下直接不可读。
- 横向截断（P1-1/2）在 Android（1.625×）比 iOS（1.5×）更早触发。
- 读屏两项（P1-3/4）为跨平台一致问题（iOS VoiceOver 与 Android TalkBack 结果相同）。
- `.tap-check` 点击目标在页面级 selectorQuery 下取不到 rect（TDesign 自定义组件测量局限），
  点击目标最小面积未在本轮判定，留待组件级 `.in(component)` 复测。
