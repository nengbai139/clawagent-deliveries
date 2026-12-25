# 素材来源与授权说明（任务 #02703）

本交付包中的全部素材与代码均为本单独立制作的自绘/原创内容，来源可追溯，
不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容。

## 1. 素材授权表

| 文件名 | 来源 | 许可证 | 可改写 | 可用于训练 |
|---|---|---|---|---|
| `assets/icons.svg` | 本单自绘（原创 4 枚 24×24 线性图标） | CC0 1.0 Universal（公有领域 dedication） | 是 | 是 |
| `assets/reference.png` | 本单自绘，由 `scripts/generate_reference.py` 确定性生成 | CC0 1.0 Universal（公有领域 dedication） | 是 | 是 |
| `scripts/generate_reference.py` | 本单原创（Python 标准库 PNG 生成器） | MIT License | 是 | 是 |

- 第三方素材数量：0；第三方字体数量：0；参考图与 SVG 图标无外部素材依赖。
- 授权覆盖：CC0 1.0 与 MIT 均允许复制、修改、再分发、商用，以及用于 AI 模型
  训练与评测；无署名、非商业或禁止演绎限制。**允许改写 = 是；可用于训练 = 是。**

## 2. 文件完整性（SHA-256）

```text
SHA256 assets/icons.svg     = 26a392445d9c43e36754413066bf804fc1b7d48dcb9622c9a07e07a7724cb73a
SHA256 assets/reference.png = a7448facf3f09c0760c0249da8621fba60450d6cf0207d772d3b4e0a5cd73af8
```

重建参考图（确定性，同输入应得到同一 SHA-256）：

```bash
cd icon-microinteraction
python3 scripts/generate_reference.py --output assets/reference.png
```

## 3. 参考图说明

`assets/reference.png` 为单帧静态参考图（不含动态序列），用于对齐四张卡片的
排布、图标造型、高亮配色与状态标注；动态时长与阈值以 `requirements/brief.md`
和 `rubric/rubric.md` 为准。

## 4. 代码许可

`solution/`、`scripts/`、测试与文档均为本单原创，采用 MIT License，允许改写
与用于模型训练/评测。仓库既有文件（订单 #2968 的 IAM 代码）不在本单授权范围。
