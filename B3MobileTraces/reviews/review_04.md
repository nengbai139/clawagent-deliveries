版本号: 1.0.0
场景名: 齿轮高塔
轨迹: trace_04.mp4

# 试玩评审 review_04

- 轨迹三件套: `traces/trace_04.mp4` / `traces/inputs_04.json` / `traces/result_04.json`
- 场景代号: `GearTower`
- 难度: 专家（expert）
- 操作总数: 269，错误数: 34，错误率: 0.1264，P95 操作耗时: 1655ms

## 玩家评价
画面层次清晰，帧率稳定；第 40 秒后的连续跳跃对拇指跨度要求偏高。

## 发现的问题
长按操作结束后的滑动手势，起点坐标沿用了上一次触点位置。

## Bug 复现
1. 启动版本 1.0.0，进入场景「齿轮高塔」（GearTower）。
2. 回放 `trace_04.mp4`，定位到帧号 10（时间戳 333ms，操作 `hold`）。
3. 按 `inputs_04.json` 中同帧号的坐标执行操作，`result_04.json` 记录 result=102。

## 关联信息
- 版本: 1.0.0
- 场景: 齿轮高塔
- 轨迹文件: traces/trace_04.mp4
- 输入文件: traces/inputs_04.json
- 结果文件: traces/result_04.json
