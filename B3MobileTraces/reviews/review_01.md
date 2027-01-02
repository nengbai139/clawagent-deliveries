版本号: 1.0.0
场景名: 矿车回廊
轨迹: trace_01.mp4

# 试玩评审 review_01

- 轨迹三件套: `traces/trace_01.mp4` / `traces/inputs_01.json` / `traces/result_01.json`
- 场景代号: `MinecartCorridor`
- 难度: 专家（expert）
- 操作总数: 269，错误数: 15，错误率: 0.0558，P95 操作耗时: 1601ms

## 玩家评价
专家级节奏紧凑，前 30 秒容错低但判定稳定；连续冲刺段操作反馈与画面一致。

## 发现的问题
高速滑动时，画面角色与输入坐标存在 1 帧级视觉滞后（未超过 50ms 对齐容差）。

## Bug 复现
1. 启动版本 1.0.0，进入场景「矿车回廊」（MinecartCorridor）。
2. 回放 `trace_01.mp4`，定位到帧号 220（时间戳 7333ms，操作 `hold`）。
3. 按 `inputs_01.json` 中同帧号的坐标执行操作，`result_01.json` 记录 result=102。

## 关联信息
- 版本: 1.0.0
- 场景: 矿车回廊
- 轨迹文件: traces/trace_01.mp4
- 输入文件: traces/inputs_01.json
- 结果文件: traces/result_01.json
