版本号: 1.0.0
场景名: 暗涌水道
轨迹: trace_05.mp4

# 试玩评审 review_05

- 轨迹三件套: `traces/trace_05.mp4` / `traces/inputs_05.json` / `traces/result_05.json`
- 场景代号: `UndercurrentChannel`
- 难度: 专家（expert）
- 操作总数: 269，错误数: 36，错误率: 0.1338，P95 操作耗时: 1626ms

## 玩家评价
专家模式下的计时压力明显，操作反馈及时；建议加强边界落点的视觉提示。

## 发现的问题
专家难度下第 45 秒左右的移动平台边缘，角色站立判定偏窄。

## Bug 复现
1. 启动版本 1.0.0，进入场景「暗涌水道」（UndercurrentChannel）。
2. 回放 `trace_05.mp4`，定位到帧号 60（时间戳 2000ms，操作 `hold`）。
3. 按 `inputs_05.json` 中同帧号的坐标执行操作，`result_05.json` 记录 result=101。

## 关联信息
- 版本: 1.0.0
- 场景: 暗涌水道
- 轨迹文件: traces/trace_05.mp4
- 输入文件: traces/inputs_05.json
- 结果文件: traces/result_05.json
