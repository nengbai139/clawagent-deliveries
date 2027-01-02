版本号: 1.0.0
场景名: 钟摆大厅
轨迹: trace_11.mp4

# 试玩评审 review_11

- 轨迹三件套: `traces/trace_11.mp4` / `traces/inputs_11.json` / `traces/result_11.json`
- 场景代号: `PendulumHall`
- 难度: 专家（expert）
- 操作总数: 269，错误数: 35，错误率: 0.1301，P95 操作耗时: 1643ms

## 玩家评价
节奏变化丰富，触控采样与轨迹对齐；Boss 段连续操作对帧率敏感。

## 发现的问题
钟摆命中判定与视觉边缘存在约 6px 偏差。

## Bug 复现
1. 启动版本 1.0.0，进入场景「钟摆大厅」（PendulumHall）。
2. 回放 `trace_11.mp4`，定位到帧号 110（时间戳 3667ms，操作 `swipe`）。
3. 按 `inputs_11.json` 中同帧号的坐标执行操作，`result_11.json` 记录 result=103。

## 关联信息
- 版本: 1.0.0
- 场景: 钟摆大厅
- 轨迹文件: traces/trace_11.mp4
- 输入文件: traces/inputs_11.json
- 结果文件: traces/result_11.json
