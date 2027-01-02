版本号: 1.0.0
场景名: 风暴栈道
轨迹: trace_06.mp4

# 试玩评审 review_06

- 轨迹三件套: `traces/trace_06.mp4` / `traces/inputs_06.json` / `traces/result_06.json`
- 场景代号: `StormWalkway`
- 难度: 专家（expert）
- 操作总数: 269，错误数: 15，错误率: 0.0558，P95 操作耗时: 1634ms

## 玩家评价
整体手感流畅，连续操作时坐标判定准确；少数快速连点被识别为误触。

## 发现的问题
触控采样帧间隔固定为 10 帧，极快手势的中间轨迹未被采样。

## Bug 复现
1. 启动版本 1.0.0，进入场景「风暴栈道」（StormWalkway）。
2. 回放 `trace_06.mp4`，定位到帧号 90（时间戳 3000ms，操作 `tap`）。
3. 按 `inputs_06.json` 中同帧号的坐标执行操作，`result_06.json` 记录 result=101。

## 关联信息
- 版本: 1.0.0
- 场景: 风暴栈道
- 轨迹文件: traces/trace_06.mp4
- 输入文件: traces/inputs_06.json
- 结果文件: traces/result_06.json
