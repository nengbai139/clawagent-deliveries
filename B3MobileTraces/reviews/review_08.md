版本号: 1.0.0
场景名: 沙丘滑降
轨迹: trace_08.mp4

# 试玩评审 review_08

- 轨迹三件套: `traces/trace_08.mp4` / `traces/inputs_08.json` / `traces/result_08.json`
- 场景代号: `DuneDescent`
- 难度: 专家（expert）
- 操作总数: 269，错误数: 22，错误率: 0.0818，P95 操作耗时: 1613ms

## 玩家评价
移动端单手操作可行，滑动响应与轨迹一致；高难度段建议增加存档点。

## 发现的问题
失败后立即重试时，上一局结果状态在新一局首帧短暂残留。

## Bug 复现
1. 启动版本 1.0.0，进入场景「沙丘滑降」（DuneDescent）。
2. 回放 `trace_08.mp4`，定位到帧号 10（时间戳 333ms，操作 `tap`）。
3. 按 `inputs_08.json` 中同帧号的坐标执行操作，`result_08.json` 记录 result=103。

## 关联信息
- 版本: 1.0.0
- 场景: 沙丘滑降
- 轨迹文件: traces/trace_08.mp4
- 输入文件: traces/inputs_08.json
- 结果文件: traces/result_08.json
