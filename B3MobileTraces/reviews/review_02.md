版本号: 1.0.0
场景名: 熔岩吊桥
轨迹: trace_02.mp4

# 试玩评审 review_02

- 轨迹三件套: `traces/trace_02.mp4` / `traces/inputs_02.json` / `traces/result_02.json`
- 场景代号: `LavaSuspensionBridge`
- 难度: 专家（expert）
- 操作总数: 269，错误数: 22，错误率: 0.0818，P95 操作耗时: 1554ms

## 玩家评价
关卡辨识度高，移动端竖屏触控区域宽敞；中段陷阱提示略弱，需要二次尝试。

## 发现的问题
贴近屏幕右侧边缘（x > 1040）的点击偶发被判定为越界（result=102）。

## Bug 复现
1. 启动版本 1.0.0，进入场景「熔岩吊桥」（LavaSuspensionBridge）。
2. 回放 `trace_02.mp4`，定位到帧号 80（时间戳 2667ms，操作 `swipe`）。
3. 按 `inputs_02.json` 中同帧号的坐标执行操作，`result_02.json` 记录 result=103。

## 关联信息
- 版本: 1.0.0
- 场景: 熔岩吊桥
- 轨迹文件: traces/trace_02.mp4
- 输入文件: traces/inputs_02.json
- 结果文件: traces/result_02.json
