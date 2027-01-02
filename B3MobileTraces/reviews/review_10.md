版本号: 1.0.0
场景名: 藤蔓深井
轨迹: trace_10.mp4

# 试玩评审 review_10

- 轨迹三件套: `traces/trace_10.mp4` / `traces/inputs_10.json` / `traces/result_10.json`
- 场景代号: `VineShaft`
- 难度: 专家（expert）
- 操作总数: 269，错误数: 23，错误率: 0.0855，P95 操作耗时: 1616ms

## 玩家评价
专家难度下重试动力足，失败提示清楚；长按类操作缺少进度可视化。

## 发现的问题
长按过程中轻微移动手指会被识别为滑动，导致提前松开。

## Bug 复现
1. 启动版本 1.0.0，进入场景「藤蔓深井」（VineShaft）。
2. 回放 `trace_10.mp4`，定位到帧号 50（时间戳 1667ms，操作 `tap`）。
3. 按 `inputs_10.json` 中同帧号的坐标执行操作，`result_10.json` 记录 result=102。

## 关联信息
- 版本: 1.0.0
- 场景: 藤蔓深井
- 轨迹文件: traces/trace_10.mp4
- 输入文件: traces/inputs_10.json
- 结果文件: traces/result_10.json
