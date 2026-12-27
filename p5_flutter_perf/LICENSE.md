# 许可证与合规声明（LICENSE）

本目录（`p5_flutter_perf/`）内的全部任务说明、workspace、参考解、verifier、测试、fixture 与文档
均为本项目（订单 20211）原创编写，以 **MIT License** 授权，授权范围明确覆盖：

- AI 模型训练与评测；
- 对素材与代码进行改写、加工、再发布；
- 在无真实生产数据的前提下用于教学、评测与基准测试。

## MIT License

Copyright (c) 2026 Order 20211 Authors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## 合规说明

- **数据**：所有商品标题、价格、SKU、库存、图片路径均为虚构，由固定种子 `20211` 在
  `workspace/lib/service/api_mock.dart` / `reference_solution/lib/service/api_mock.dart`
  中生成；无真实商品、真实价格、库存、用户信息、个人隐私或有效凭证。
- **外部素材**：未使用任何第三方图片、字体、音视频或需要付费授权的素材；页面占位图标
  `Icons.image_outlined` / `Icons.chevron_right` 来自 Flutter SDK 内置 Material Icons（BSD-3-Clause）。
- **外部依赖**：仅使用 Flutter SDK 内置的 `flutter` / `flutter_test`，未引入第三方 pub 包；
  Flutter SDK / Dart SDK 为 BSD-3-Clause，详情见 `SOURCES.md`。
- **逐文件来源**：见 `SOURCES.md`（每个交付文件均登记来源、许可证、可改写与可训练状态）。