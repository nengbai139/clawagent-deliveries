版本号: 1.0.0
场景名: 磁暴广场
轨迹: trace_09.mp4

# 试玩评审 review_09

- 轨迹三件套: `traces/trace_09.mp4` / `traces/inputs_09.json` / `traces/result_09.json`
- 场景代号: `MagnetPlaza`
- 难度: 专家（expert）
- 操作总数: 269，错误数: 20，错误率: 0.0743，P95 操作耗时: 1633ms

## 玩家评价
关卡美术统一，危险区域颜色对比明确；高速滑行段转向判定略严。

## 发现的问题
连续三次点击同一位置时，第三次点击的反馈音效缺失。

## Bug 复现
1. 启动版本 1.0.0，进入场景「磁暴广场」（MagnetPlaza）。
2. 回放 `trace_09.mp4`，定位到帧号 20（时间戳 667ms，操作 `hold`）。
3. 按 `inputs_09.json` 中同帧号的坐标执行操作，`result_09.json` 记录 result=103。

## 关联信息
- 版本: 1.0.0
- 场景: 磁暴广场
- 轨迹文件: traces/trace_09.mp4
- 输入文件: traces/inputs_09.json
- 结果文件: traces/result_09.json
